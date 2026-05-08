from __future__ import annotations

import csv
import json
import mimetypes
import shutil
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests

from tj_house_pipeline.fang_parsing import (
    extract_hxid_from_fang_floorplan_url,
    parse_fang_album_html,
    parse_fang_delivery_detail_html,
    parse_fang_detail_html,
    parse_fang_district_list_html,
    parse_fang_fangyuan_overview_html,
    parse_fang_floorplan_detail_html,
    parse_fang_room_matrix_html,
    parse_fang_yfyj_html,
)
from tj_house_pipeline.hedong_fang_demo_dataset import (
    FangDistrictDatasetConfig,
    build_fang_district_dataset,
)
from tj_house_pipeline.tianjin_newhouse_baseline import (
    _fetch_fang_detail_bundle,
    _is_verification_text,
)


ROLLOUT_ORDER = [
    "hedong",
    "nankai",
    "hexi",
    "hebei",
    "hongqiao",
    "heping",
    "xiqing",
    "jinnan",
    "dongli",
    "beichen",
]


@dataclass(frozen=True)
class FangDistrictTarget:
    slug: str
    label: str
    start_url: str


@dataclass(frozen=True)
class FangDistrictRequestConfig:
    page_delay_seconds: float
    image_delay_seconds: float
    timeout_seconds: float
    max_list_pages: int = 0


@dataclass(frozen=True)
class FangDistrictMediaConfig:
    media_root: Path
    media_url_prefix: str
    media_namespace: str


@dataclass(frozen=True)
class FangDistrictExportConfig:
    reference_output_json: Path | None
    reference_output_csv: Path | None


@dataclass(frozen=True)
class FangDistrictBundleConfig:
    output_root: Path
    browser_state_path: Path
    district: FangDistrictTarget
    request: FangDistrictRequestConfig
    media: FangDistrictMediaConfig
    export: FangDistrictExportConfig


@dataclass
class FangBrowserStateClient:
    storage_state_path: Path | None
    page_delay_seconds: float
    image_delay_seconds: float
    timeout_seconds: float

    def __post_init__(self) -> None:
        state: dict[str, Any] = {}
        if self.storage_state_path is not None:
            state = json.loads(self.storage_state_path.read_text(encoding="utf-8"))
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/135.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            }
        )
        for cookie in state.get("cookies", []):
            if not isinstance(cookie, dict):
                continue
            self._session.cookies.set(
                cookie.get("name"),
                cookie.get("value"),
                domain=cookie.get("domain"),
                path=cookie.get("path", "/"),
            )
        self._last_request_at = 0.0
        self.request_count = 0

    def get(self, url: str, *, headers: dict[str, str] | None = None, binary: bool = False) -> requests.Response:
        delay_seconds = self.image_delay_seconds if binary else self.page_delay_seconds
        self._sleep_if_needed(delay_seconds)
        response = self._session.get(url, headers=headers or {}, timeout=self.timeout_seconds, stream=False)
        if not binary:
            response.encoding = response.encoding or "utf-8"
        self._last_request_at = time.monotonic()
        self.request_count += 1
        return response

    def get_html(self, url: str, *, referer: str | None = None) -> requests.Response:
        headers = {"Referer": referer} if referer else None
        response = self.get(url, headers=headers)
        response.raise_for_status()
        return response

    def download_file(self, url: str, destination: Path, *, referer: str | None = None) -> str:
        self._sleep_if_needed(self.image_delay_seconds)
        headers = {"Referer": referer} if referer else {}
        with self._session.get(url, headers=headers, timeout=self.timeout_seconds, stream=True) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=65536):
                    if chunk:
                        handle.write(chunk)
        self._last_request_at = time.monotonic()
        self.request_count += 1
        return content_type

    def _sleep_if_needed(self, delay_seconds: float) -> None:
        delay_seconds = max(delay_seconds, 0.0)
        if delay_seconds <= 0:
            return
        now = time.monotonic()
        elapsed = now - self._last_request_at
        if self._last_request_at and elapsed < delay_seconds:
            time.sleep(delay_seconds - elapsed)


def build_fang_district_bundle(config_path: str) -> dict[str, Any]:
    config = load_fang_district_bundle_config(config_path)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = config.output_root / config.district.slug / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    _write_json(run_dir / "bundle_config.resolved.json", _config_to_jsonable(config))

    client = FangBrowserStateClient(
        storage_state_path=config.browser_state_path,
        page_delay_seconds=config.request.page_delay_seconds,
        image_delay_seconds=config.request.image_delay_seconds,
        timeout_seconds=config.request.timeout_seconds,
    )

    list_stage = _collect_list_stage(config=config, client=client, run_dir=run_dir)
    preview_stage = _collect_room_preview_stage(
        district_slug=config.district.slug,
        projects=list_stage["projects"],
        client=client,
        run_dir=run_dir,
    )
    album_stage = _collect_album_stage(
        district_slug=config.district.slug,
        projects=list_stage["projects"],
        client=client,
        run_dir=run_dir,
    )
    floorplan_stage = _collect_floorplan_detail_stage(
        district_slug=config.district.slug,
        projects=list_stage["projects"],
        client=client,
        run_dir=run_dir,
    )
    delivery_stage = _collect_delivery_stage(
        district_slug=config.district.slug,
        projects=list_stage["projects"],
        client=client,
        run_dir=run_dir,
    )
    export_stage = _build_export_stage(
        config=config,
        run_dir=run_dir,
        projects_json_path=Path(list_stage["projects_json"]),
        room_preview_json_path=Path(preview_stage["projects_json"]),
        album_projects_json_path=Path(album_stage["projects_json"]),
        floorplan_projects_json_path=Path(floorplan_stage["projects_json"]),
        delivery_projects_json_path=Path(delivery_stage["projects_json"]),
    )

    dataset_rows = _load_json_list(Path(export_stage["output_json_path"]))
    return _write_bundle_summary(
        config=config,
        run_dir=run_dir,
        request_count_total=client.request_count,
        list_stage_summary=list_stage["summary"],
        preview_stage_summary=preview_stage["summary"],
        album_stage_summary=album_stage["summary"],
        floorplan_stage_summary=floorplan_stage["summary"],
        delivery_stage_summary=delivery_stage["summary"],
        export_stage=export_stage,
        dataset_rows=dataset_rows,
    )


def finalize_fang_district_bundle(config_path: str, *, run_dir_path: str) -> dict[str, Any]:
    config = load_fang_district_bundle_config(config_path)
    run_dir = Path(run_dir_path).expanduser().resolve()
    if not run_dir.is_dir():
        raise ValueError(f"run_dir does not exist: {run_dir}")

    list_stage_summary = _load_json_dict(run_dir / "list_stage" / "summary.json")
    preview_stage_summary = _load_json_dict(run_dir / "room_preview" / "summary.json")
    album_stage_summary = _load_json_dict(run_dir / "album_media" / "summary.json")
    floorplan_stage_summary = _load_json_dict(run_dir / "floorplan_details" / "summary.json")
    delivery_stage_summary = _load_json_dict(run_dir / "delivery_details" / "summary.json")

    export_stage = _build_export_stage(
        config=config,
        run_dir=run_dir,
        projects_json_path=run_dir / "list_stage" / f"{config.district.slug}_projects.json",
        room_preview_json_path=run_dir / "room_preview" / f"{config.district.slug}_room_preview_projects.json",
        album_projects_json_path=run_dir / "album_media" / f"{config.district.slug}_album_projects.json",
        floorplan_projects_json_path=run_dir / "floorplan_details" / f"{config.district.slug}_floorplan_detail_projects.json",
        delivery_projects_json_path=run_dir / "delivery_details" / f"{config.district.slug}_delivery_detail_projects.json",
    )
    dataset_rows = _load_json_list(Path(export_stage["output_json_path"]))
    return _write_bundle_summary(
        config=config,
        run_dir=run_dir,
        request_count_total=None,
        list_stage_summary=list_stage_summary,
        preview_stage_summary=preview_stage_summary,
        album_stage_summary=album_stage_summary,
        floorplan_stage_summary=floorplan_stage_summary,
        delivery_stage_summary=delivery_stage_summary,
        export_stage=export_stage,
        dataset_rows=dataset_rows,
    )


def load_fang_district_bundle_config(path: str) -> FangDistrictBundleConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("fang district bundle config root must be a JSON object")

    district_raw = raw.get("district")
    if not isinstance(district_raw, dict):
        raise ValueError("district config is required")
    request_raw = raw.get("request", {}) if isinstance(raw.get("request"), dict) else {}
    media_raw = raw.get("media", {}) if isinstance(raw.get("media"), dict) else {}
    export_raw = raw.get("export", {}) if isinstance(raw.get("export"), dict) else {}

    output_root = _resolve_path(config_path, raw.get("output_root", "../artifacts/preserved_runs/fang-urban-districts"))
    browser_state_path = _resolve_path(config_path, raw.get("browser_state_path"))
    if browser_state_path is None or not browser_state_path.is_file():
        raise ValueError("browser_state_path must point to an existing Fang browser state JSON")

    district_slug = str(district_raw.get("slug") or "").strip()
    district_label = str(district_raw.get("label") or "").strip()
    start_url = str(district_raw.get("start_url") or "").strip()
    if not district_slug or not district_label or not start_url:
        raise ValueError("district.slug, district.label, and district.start_url are required")

    media_root = _resolve_path(config_path, media_raw.get("media_root", "../../tj-house-runtime/state/media"))
    media_url_prefix = str(media_raw.get("media_url_prefix") or "").strip() or f"/media/fang-{district_slug}"
    media_namespace = str(media_raw.get("media_namespace") or "").strip() or f"fang-{district_slug}"

    return FangDistrictBundleConfig(
        output_root=output_root,
        browser_state_path=browser_state_path,
        district=FangDistrictTarget(
            slug=district_slug,
            label=district_label,
            start_url=start_url,
        ),
        request=FangDistrictRequestConfig(
            page_delay_seconds=max(float(request_raw.get("page_delay_seconds", 2.2)), 0.0),
            image_delay_seconds=max(float(request_raw.get("image_delay_seconds", 0.35)), 0.0),
            timeout_seconds=max(float(request_raw.get("timeout_seconds", 30.0)), 1.0),
            max_list_pages=max(int(request_raw.get("max_list_pages", 0)), 0),
        ),
        media=FangDistrictMediaConfig(
            media_root=media_root,
            media_url_prefix=media_url_prefix,
            media_namespace=media_namespace,
        ),
        export=FangDistrictExportConfig(
            reference_output_json=_resolve_optional_path(config_path, export_raw.get("reference_output_json")),
            reference_output_csv=_resolve_optional_path(config_path, export_raw.get("reference_output_csv")),
        ),
    )


def _collect_list_stage(
    *,
    config: FangDistrictBundleConfig,
    client: FangBrowserStateClient,
    run_dir: Path,
) -> dict[str, Any]:
    stage_dir = run_dir / "list_stage"
    list_pages_dir = stage_dir / "list_pages"
    raw_root = stage_dir / "fang_raw"
    detail_root = raw_root / "detail_html"
    yfyj_root = raw_root / "yfyj"
    coords_root = raw_root / "coords"
    blocked_root = raw_root / "blocked"
    floorplan_root = stage_dir / "floorplans"
    for path in [list_pages_dir, detail_root, yfyj_root, coords_root, blocked_root, floorplan_root]:
        path.mkdir(parents=True, exist_ok=True)

    page_url = config.district.start_url
    page_index = 0
    seen_page_urls: set[str] = set()
    candidates: list[dict[str, Any]] = []
    parsed_pages: list[dict[str, Any]] = []

    while page_url and page_url not in seen_page_urls:
        if config.request.max_list_pages and page_index >= config.request.max_list_pages:
            break
        seen_page_urls.add(page_url)
        page_index += 1

        response = client.get_html(
            page_url,
            referer=config.district.start_url if page_index > 1 else "https://tj.newhouse.fang.com/house/s/",
        )
        raw_path = list_pages_dir / f"page_{page_index}.html"
        raw_path.write_text(response.text, encoding="utf-8")
        if _is_verification_text(response.text):
            raise RuntimeError(f"verification page encountered while fetching district list: {page_url}")

        parsed = parse_fang_district_list_html(response.text, page_url=page_url)
        parsed_pages.append(parsed)
        candidates.extend(parsed.get("projects", []))
        page_url = str(parsed.get("next_page_url") or "").strip() or None

    deduped_candidates = _dedupe_candidates(candidates)
    _write_json(stage_dir / "list_candidates.raw.json", candidates)
    _write_json(stage_dir / "list_candidates.deduped.json", deduped_candidates)

    rows: list[dict[str, Any]] = []
    for index, candidate in enumerate(deduped_candidates, start=1):
        detail_outcome = _fetch_fang_detail_bundle(
            client=client,
            candidate=candidate,
            detail_root=detail_root,
            yfyj_root=yfyj_root,
            coords_root=coords_root,
            blocked_root=blocked_root,
            floorplan_root=floorplan_root,
        )
        rows.append(_build_list_stage_row(index=index, candidate=candidate, detail_outcome=detail_outcome))

    json_path = stage_dir / f"{config.district.slug}_projects.json"
    csv_path = stage_dir / f"{config.district.slug}_projects.csv"
    _write_json(json_path, rows)
    _write_csv(csv_path, rows)

    summary = {
        "page_count": page_index,
        "candidate_count_raw": len(candidates),
        "candidate_count_unique": len(deduped_candidates),
        "project_count": len(rows),
        "detail_success_count": sum(1 for row in rows if row.get("detail_status") == "success"),
        "coords_success_count": sum(1 for row in rows if row.get("coords_status") == "success"),
        "blocked_count": sum(1 for row in rows if row.get("blocked_any")),
        "run_dir": _repo_relative_string(stage_dir),
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
    }
    _write_json(stage_dir / "summary.json", summary)
    return {
        "projects": rows,
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
        "summary": summary,
        "parsed_pages": parsed_pages,
    }


def _build_list_stage_row(
    *,
    index: int,
    candidate: dict[str, Any],
    detail_outcome: dict[str, Any],
) -> dict[str, Any]:
    detail = detail_outcome.get("detail") if isinstance(detail_outcome.get("detail"), dict) else {}
    yfyj_items = detail_outcome.get("yfyj_items") if isinstance(detail_outcome.get("yfyj_items"), list) else []
    coords_payload = detail_outcome.get("coords_payload") if isinstance(detail_outcome.get("coords_payload"), dict) else {}
    coords_data = coords_payload.get("data") if isinstance(coords_payload.get("data"), dict) else {}
    blocked_any = any(
        status == "blocked"
        for status in [
            detail_outcome.get("detail_status"),
            detail_outcome.get("yfyj_status"),
            detail_outcome.get("coords_status"),
        ]
    )

    return {
        "index": index,
        "newcode": candidate.get("newcode"),
        "title": candidate.get("title"),
        "origin_url": candidate.get("origin_url"),
        "list_status": candidate.get("status"),
        "list_unit_price_text": candidate.get("unit_price_text"),
        "list_total_price_text": candidate.get("total_price_text"),
        "list_house_type_text": candidate.get("house_type_text"),
        "list_address_text": candidate.get("address_text"),
        "detail_status": detail_outcome.get("detail_status"),
        "yfyj_status": detail_outcome.get("yfyj_status"),
        "coords_status": detail_outcome.get("coords_status"),
        "blocked_any": blocked_any,
        "detail_sale_status": detail.get("sale_status"),
        "detail_price_text": detail.get("price_text"),
        "detail_developer": detail.get("developer"),
        "detail_address": detail.get("address"),
        "detail_finish_date": detail.get("finish_date"),
        "detail_property_type": detail.get("property_type"),
        "detail_build_category": detail.get("build_category"),
        "detail_decoration_status": detail.get("decoration_status"),
        "layout_count": len(detail.get("layouts")) if isinstance(detail.get("layouts"), list) else 0,
        "layout_name_count": sum(
            1
            for layout in detail.get("layouts", [])
            if isinstance(layout, dict) and layout.get("layout_name")
        )
        if isinstance(detail.get("layouts"), list)
        else 0,
        "layout_structure_count": sum(
            1
            for layout in detail.get("layouts", [])
            if isinstance(layout, dict) and layout.get("layout_structure")
        )
        if isinstance(detail.get("layouts"), list)
        else 0,
        "floorplan_image_count": sum(
            1
            for layout in detail.get("layouts", [])
            if isinstance(layout, dict) and layout.get("thumbnail_url")
        )
        if isinstance(detail.get("layouts"), list)
        else 0,
        "yfyj_item_count": len(yfyj_items),
        "coords_has_baidu": bool(coords_data.get("baidu_coord_x") and coords_data.get("baidu_coord_y")),
        "coords_district": coords_data.get("District"),
        "coords_address": coords_data.get("Address"),
        "coords_build_category": coords_data.get("buildCategory"),
        "coords_fix_status": coords_data.get("FixStatus"),
        "coords_operastion": coords_data.get("operastion"),
        "detail_path": detail_outcome.get("detail_path"),
        "yfyj_path": detail_outcome.get("yfyj_path"),
        "coords_path": detail_outcome.get("coords_path"),
    }


def _collect_room_preview_stage(
    *,
    district_slug: str,
    projects: list[dict[str, Any]],
    client: FangBrowserStateClient,
    run_dir: Path,
) -> dict[str, Any]:
    stage_dir = run_dir / "room_preview"
    (stage_dir / "raw_pages" / "fangyuan_overview").mkdir(parents=True, exist_ok=True)
    (stage_dir / "raw_pages" / "fangyuan_preview").mkdir(parents=True, exist_ok=True)
    (stage_dir / "parsed").mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for project in projects:
        newcode = str(project.get("newcode") or "").strip()
        title = str(project.get("title") or "").strip()
        origin_url = str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm").strip()
        overview_url = f"https://tj.newhouse.fang.com/loupan/{newcode}/fangyuan.htm"
        row: dict[str, Any] = {
            "newcode": newcode or None,
            "title": title or None,
            "origin_url": origin_url or None,
            "list_status": project.get("list_status"),
            "list_unit_price_text": project.get("list_unit_price_text"),
            "list_total_price_text": project.get("list_total_price_text"),
            "detail_sale_status": project.get("detail_sale_status"),
            "detail_price_text": project.get("detail_price_text"),
            "detail_finish_date": project.get("detail_finish_date"),
            "layout_count": project.get("layout_count"),
            "yfyj_item_count": project.get("yfyj_item_count"),
            "fangyuan_overview_url": overview_url,
            "fangyuan_overview_status": None,
            "fangyuan_overview_path": None,
            "fangyuan_building_switch_count": None,
            "fangyuan_total_rooms": None,
            "fangyuan_total_rooms_text": None,
            "sample_dongid": None,
            "sample_dongid_source": None,
            "fangyuan_preview_url": None,
            "fangyuan_preview_status": None,
            "fangyuan_preview_path": None,
            "preview_current_building_title": None,
            "preview_current_building_summary_text": None,
            "preview_unit_count": None,
            "preview_household_count": None,
            "preview_floor_count": None,
            "preview_visible_floor_labels": None,
            "preview_visible_unit_columns": None,
            "preview_room_count": None,
            "preview_status_counts": None,
            "preview_first_room_number": None,
            "preview_first_room_area_sqm": None,
            "preview_first_room_unit_price_yuan_per_sqm": None,
            "preview_first_room_status": None,
            "preview_first_room_status_color": None,
            "preview_first_room_detail_path": None,
        }

        try:
            overview_response = client.get_html(overview_url, referer=origin_url)
            overview_path = stage_dir / "raw_pages" / "fangyuan_overview" / f"{newcode}.html"
            overview_path.write_text(overview_response.text, encoding="utf-8")
            overview = parse_fang_fangyuan_overview_html(overview_response.text)
            row["fangyuan_overview_status"] = "success"
            row["fangyuan_overview_path"] = str(overview_path)
            row["fangyuan_building_switch_count"] = overview.get("building_switch_count")
            row["fangyuan_total_rooms"] = overview.get("project_total_rooms")
            row["fangyuan_total_rooms_text"] = overview.get("project_total_rooms_text")
            _write_json(stage_dir / "parsed" / f"{newcode}.fangyuan_overview.json", overview)

            sample_dongid, sample_source = _choose_sample_dongid(project=project, overview=overview)
            row["sample_dongid"] = sample_dongid
            row["sample_dongid_source"] = sample_source
            if not sample_dongid:
                row["fangyuan_preview_status"] = "missing_dongid"
                rows.append(row)
                continue

            preview_url = f"https://tj.newhouse.fang.com/loupan/{newcode}/fangyuan.htm?dongid={sample_dongid}"
            row["fangyuan_preview_url"] = preview_url
            preview_response = client.get_html(preview_url, referer=overview_url)
            preview_path = stage_dir / "raw_pages" / "fangyuan_preview" / f"{newcode}.{sample_dongid}.html"
            preview_path.write_text(preview_response.text, encoding="utf-8")
            preview = parse_fang_room_matrix_html(preview_response.text, base_url=preview_url)
            _write_json(stage_dir / "parsed" / f"{newcode}.{sample_dongid}.fangyuan_preview.json", preview)

            room_cells = preview.get("room_cells") if isinstance(preview.get("room_cells"), list) else []
            first_room = room_cells[0] if room_cells else {}
            row["fangyuan_preview_status"] = "success"
            row["fangyuan_preview_path"] = str(preview_path)
            row["preview_current_building_title"] = preview.get("current_building_title")
            row["preview_current_building_summary_text"] = preview.get("current_building_summary_text")
            row["preview_unit_count"] = preview.get("current_building_unit_count")
            row["preview_household_count"] = preview.get("current_building_household_count")
            row["preview_floor_count"] = preview.get("current_building_floor_count")
            row["preview_visible_floor_labels"] = preview.get("floor_labels")
            row["preview_visible_unit_columns"] = preview.get("unit_columns")
            row["preview_room_count"] = preview.get("room_count")
            row["preview_status_counts"] = preview.get("status_counts")
            row["preview_first_room_number"] = first_room.get("room_number")
            row["preview_first_room_area_sqm"] = first_room.get("area_sqm")
            row["preview_first_room_unit_price_yuan_per_sqm"] = first_room.get("unit_price_yuan_per_sqm")
            row["preview_first_room_status"] = first_room.get("sale_status")
            row["preview_first_room_status_color"] = first_room.get("status_color")
            row["preview_first_room_detail_path"] = first_room.get("room_detail_path")
        except Exception as exc:  # pragma: no cover - runtime collection only
            row["fangyuan_preview_status"] = f"error:{exc}"

        rows.append(row)

    json_path = stage_dir / f"{district_slug}_room_preview_projects.json"
    csv_path = stage_dir / f"{district_slug}_room_preview_projects.csv"
    _write_json(json_path, rows)
    _write_csv(csv_path, rows)

    summary = {
        "project_count": len(rows),
        "success_count": sum(1 for row in rows if row.get("fangyuan_preview_status") == "success"),
        "missing_dongid_count": sum(1 for row in rows if row.get("fangyuan_preview_status") == "missing_dongid"),
        "run_dir": _repo_relative_string(stage_dir),
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
    }
    _write_json(stage_dir / "summary.json", summary)
    return {
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
        "summary": summary,
    }


def _collect_album_stage(
    *,
    district_slug: str,
    projects: list[dict[str, Any]],
    client: FangBrowserStateClient,
    run_dir: Path,
) -> dict[str, Any]:
    stage_dir = run_dir / "album_media"
    (stage_dir / "raw_pages" / "album").mkdir(parents=True, exist_ok=True)
    (stage_dir / "parsed").mkdir(parents=True, exist_ok=True)
    (stage_dir / "photos").mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for project in projects:
        newcode = str(project.get("newcode") or "").strip()
        title = str(project.get("title") or "").strip()
        origin_url = str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm").strip()
        album_url = f"https://tj.newhouse.fang.com/loupan/{newcode}/photo/"
        project_raw_root = stage_dir / "raw_pages" / "album" / newcode
        row: dict[str, Any] = {
            "newcode": newcode or None,
            "title": title or None,
            "origin_url": origin_url or None,
            "album_url": album_url,
            "album_status": None,
            "album_root_path": None,
            "album_manifest_path": None,
            "declared_category_count": 0,
            "category_count": 0,
            "declared_photo_count": 0,
            "photo_item_count": 0,
            "download_success_count": 0,
            "download_failure_count": 0,
            "downloaded_photo_count": 0,
            "category_names": [],
        }

        try:
            root_path = project_raw_root / "album.html"
            root_parsed = _collect_album_page(
                client=client,
                url=album_url,
                referer=origin_url,
                raw_path=root_path,
            )
            _write_json(stage_dir / "parsed" / f"{newcode}.album_root.json", root_parsed)
            row["album_root_path"] = str(root_path)

            pages_by_category: dict[str, dict[str, Any]] = {}
            current_code = str(root_parsed.get("current_category_code") or "").strip()
            if current_code:
                pages_by_category[current_code] = root_parsed

            for category in root_parsed.get("categories") if isinstance(root_parsed.get("categories"), list) else []:
                if not isinstance(category, dict):
                    continue
                category_code = str(category.get("category_code") or "").strip()
                category_url = str(category.get("url") or "").strip()
                if not category_code or not category_url or category_code in pages_by_category:
                    continue
                page_path = project_raw_root / f"list_{category_code}.html"
                category_parsed = _collect_album_page(
                    client=client,
                    url=category_url,
                    referer=album_url,
                    raw_path=page_path,
                )
                _write_json(stage_dir / "parsed" / f"{newcode}.list_{category_code}.json", category_parsed)
                pages_by_category[category_code] = category_parsed

            manifest = _build_album_manifest(
                project=project,
                pages_by_category=pages_by_category,
                stage_dir=stage_dir,
                client=client,
            )
            manifest_path = stage_dir / "parsed" / f"{newcode}.album_manifest.json"
            _write_json(manifest_path, manifest)

            photos = manifest.get("photos") if isinstance(manifest.get("photos"), list) else []
            row["album_status"] = "success"
            row["album_manifest_path"] = str(manifest_path)
            row["declared_category_count"] = manifest.get("declared_category_count")
            row["category_count"] = len(manifest.get("categories") if isinstance(manifest.get("categories"), list) else [])
            row["declared_photo_count"] = manifest.get("declared_photo_count")
            row["photo_item_count"] = len(photos)
            row["download_success_count"] = sum(
                1 for item in photos if isinstance(item, dict) and item.get("download_status") == "success"
            )
            row["download_failure_count"] = sum(
                1 for item in photos if isinstance(item, dict) and item.get("download_status") == "error"
            )
            row["downloaded_photo_count"] = row["download_success_count"]
            row["category_names"] = [
                category.get("category_name")
                for category in manifest.get("categories", [])
                if isinstance(category, dict)
            ]
        except Exception as exc:  # pragma: no cover - runtime collection only
            row["album_status"] = f"error:{exc}"

        rows.append(row)

    json_path = stage_dir / f"{district_slug}_album_projects.json"
    csv_path = stage_dir / f"{district_slug}_album_projects.csv"
    _write_json(json_path, rows)
    _write_csv(csv_path, rows)

    summary = {
        "project_count": len(rows),
        "success_count": sum(1 for row in rows if row.get("album_status") == "success"),
        "photo_item_count": sum(int(row.get("photo_item_count") or 0) for row in rows),
        "download_success_count": sum(int(row.get("download_success_count") or 0) for row in rows),
        "download_failure_count": sum(int(row.get("download_failure_count") or 0) for row in rows),
        "run_dir": _repo_relative_string(stage_dir),
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
    }
    _write_json(stage_dir / "summary.json", summary)
    return {
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
        "summary": summary,
    }


def _collect_floorplan_detail_stage(
    *,
    district_slug: str,
    projects: list[dict[str, Any]],
    client: FangBrowserStateClient,
    run_dir: Path,
) -> dict[str, Any]:
    stage_dir = run_dir / "floorplan_details"
    (stage_dir / "raw_pages" / "floorplan_detail").mkdir(parents=True, exist_ok=True)
    (stage_dir / "parsed").mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for project in projects:
        newcode = str(project.get("newcode") or "").strip()
        title = str(project.get("title") or "").strip()
        origin_url = str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm").strip()
        detail_path = Path(str(project.get("detail_path") or "")).expanduser().resolve()
        row: dict[str, Any] = {
            "newcode": newcode or None,
            "title": title or None,
            "origin_url": origin_url or None,
            "floorplan_detail_status": None,
            "detail_page_count": 0,
            "detail_success_count": 0,
            "detail_failure_count": 0,
            "price_total_count": 0,
            "building_distribution_count": 0,
            "floorplan_detail_manifest_path": None,
        }

        try:
            if not detail_path.is_file():
                raise FileNotFoundError(f"missing detail_path: {detail_path}")

            detail = parse_fang_detail_html(
                detail_path.read_text(encoding="utf-8", errors="ignore"),
                detail_url=origin_url,
            )
            layouts = detail.get("layouts") if isinstance(detail.get("layouts"), list) else []

            floorplans: list[dict[str, Any]] = []
            detail_page_count = 0
            success_count = 0
            failure_count = 0
            price_total_count = 0
            building_distribution_count = 0
            for index, layout in enumerate(layouts):
                detail_page_url = str(layout.get("detail_page_url") or "").strip()
                hxid = extract_hxid_from_fang_floorplan_url(detail_page_url)
                item: dict[str, Any] = {
                    "sort_order": index,
                    "layout_name": layout.get("layout_name"),
                    "layout_structure": layout.get("layout_structure"),
                    "layout_area_text": layout.get("layout_area_text"),
                    "layout_area_sqm": layout.get("layout_area_sqm"),
                    "detail_page_url": detail_page_url or None,
                    "hxid": hxid,
                    "detail_status": None,
                    "detail_error": None,
                    "detail_path": None,
                }
                if not detail_page_url:
                    item["detail_status"] = "missing_detail_page_url"
                    failure_count += 1
                    floorplans.append(item)
                    continue

                detail_page_count += 1
                raw_name = f"{hxid or f'layout_{index + 1:02d}'}.html"
                raw_path = stage_dir / "raw_pages" / "floorplan_detail" / newcode / raw_name
                try:
                    response = client.get_html(detail_page_url, referer=origin_url)
                    raw_path.parent.mkdir(parents=True, exist_ok=True)
                    raw_path.write_text(response.text, encoding="utf-8")
                    parsed = parse_fang_floorplan_detail_html(response.text, detail_url=detail_page_url)
                    parsed_path = stage_dir / "parsed" / f"{newcode}.{hxid or index}.floorplan_detail.json"
                    _write_json(parsed_path, parsed)
                    item.update(parsed)
                    item["detail_status"] = "success"
                    item["detail_path"] = str(raw_path)
                    success_count += 1
                    if parsed.get("price_total_text"):
                        price_total_count += 1
                    if parsed.get("building_distribution_text"):
                        building_distribution_count += 1
                except Exception as exc:  # pragma: no cover - runtime collection only
                    item["detail_status"] = "error"
                    item["detail_error"] = str(exc)
                    failure_count += 1
                floorplans.append(item)

            manifest = {
                "newcode": newcode or None,
                "title": title or None,
                "origin_url": origin_url or None,
                "floorplan_count": len(floorplans),
                "floorplans": floorplans,
            }
            manifest_path = stage_dir / "parsed" / f"{newcode}.floorplan_detail_manifest.json"
            _write_json(manifest_path, manifest)

            row["detail_page_count"] = detail_page_count
            row["detail_success_count"] = success_count
            row["detail_failure_count"] = failure_count
            row["price_total_count"] = price_total_count
            row["building_distribution_count"] = building_distribution_count
            row["floorplan_detail_manifest_path"] = str(manifest_path)
            if detail_page_count == 0:
                row["floorplan_detail_status"] = "missing"
            elif failure_count == 0:
                row["floorplan_detail_status"] = "success"
            elif success_count > 0:
                row["floorplan_detail_status"] = "partial"
            else:
                row["floorplan_detail_status"] = "error"
        except Exception as exc:  # pragma: no cover - runtime collection only
            row["floorplan_detail_status"] = f"error:{exc}"

        rows.append(row)

    json_path = stage_dir / f"{district_slug}_floorplan_detail_projects.json"
    csv_path = stage_dir / f"{district_slug}_floorplan_detail_projects.csv"
    _write_json(json_path, rows)
    _write_csv(csv_path, rows)

    summary = {
        "project_count": len(rows),
        "success_count": sum(1 for row in rows if row.get("floorplan_detail_status") == "success"),
        "detail_page_count": sum(int(row.get("detail_page_count") or 0) for row in rows),
        "detail_success_count": sum(int(row.get("detail_success_count") or 0) for row in rows),
        "detail_failure_count": sum(int(row.get("detail_failure_count") or 0) for row in rows),
        "price_total_count": sum(int(row.get("price_total_count") or 0) for row in rows),
        "building_distribution_count": sum(int(row.get("building_distribution_count") or 0) for row in rows),
        "run_dir": _repo_relative_string(stage_dir),
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
    }
    _write_json(stage_dir / "summary.json", summary)
    return {
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
        "summary": summary,
    }


def _collect_delivery_stage(
    *,
    district_slug: str,
    projects: list[dict[str, Any]],
    client: FangBrowserStateClient,
    run_dir: Path,
) -> dict[str, Any]:
    stage_dir = run_dir / "delivery_details"
    (stage_dir / "raw_pages" / "housedetail").mkdir(parents=True, exist_ok=True)
    (stage_dir / "raw_pages" / "delivery_detail").mkdir(parents=True, exist_ok=True)
    (stage_dir / "parsed").mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for project in projects:
        newcode = str(project.get("newcode") or "").strip()
        title = str(project.get("title") or "").strip()
        origin_url = str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm").strip()
        row: dict[str, Any] = {
            "newcode": newcode or None,
            "title": title or None,
            "origin_url": origin_url or None,
            "housedetail_url": f"https://tj.newhouse.fang.com/loupan/{newcode}/housedetail.htm" if newcode else None,
            "housedetail_path": None,
            "finish_detail_url": None,
            "delivery_detail_status": None,
            "delivery_detail_error": None,
            "finish_date": None,
            "finish_date_text": None,
            "finish_buildings_text": None,
            "finish_detail_text": None,
            "delivery_detail_path": None,
            "delivery_detail_parsed_path": None,
        }

        try:
            housedetail_url = str(row.get("housedetail_url") or "").strip()
            if not housedetail_url:
                raise ValueError("missing housedetail_url")

            housedetail_path = stage_dir / "raw_pages" / "housedetail" / f"{newcode}.html"
            housedetail_response = client.get_html(housedetail_url, referer=origin_url or None)
            housedetail_path.write_text(housedetail_response.text, encoding="utf-8")
            row["housedetail_path"] = str(housedetail_path)

            detail = parse_fang_detail_html(housedetail_response.text, detail_url=housedetail_url)
            finish_detail_url = str(detail.get("finish_detail_url") or "").strip()
            row["finish_detail_url"] = finish_detail_url or None
            if not finish_detail_url:
                row["delivery_detail_status"] = "missing"
                row["finish_date"] = detail.get("finish_date")
                row["finish_date_text"] = detail.get("finish_date_text")
                rows.append(row)
                continue

            raw_path = stage_dir / "raw_pages" / "delivery_detail" / f"{newcode}.html"
            response = client.get_html(finish_detail_url, referer=housedetail_url)
            raw_path.write_text(response.text, encoding="utf-8")
            parsed = parse_fang_delivery_detail_html(response.text, detail_url=finish_detail_url)
            parsed_path = stage_dir / "parsed" / f"{newcode}.delivery_detail.json"
            _write_json(parsed_path, parsed)

            row["delivery_detail_status"] = "success"
            row["finish_date"] = parsed.get("finish_date")
            row["finish_date_text"] = parsed.get("finish_date_text")
            row["finish_buildings_text"] = parsed.get("finish_buildings_text")
            row["finish_detail_text"] = parsed.get("finish_detail_text")
            row["delivery_detail_path"] = str(raw_path)
            row["delivery_detail_parsed_path"] = str(parsed_path)
        except Exception as exc:  # pragma: no cover - runtime collection only
            row["delivery_detail_status"] = "error"
            row["delivery_detail_error"] = str(exc)

        rows.append(row)

    json_path = stage_dir / f"{district_slug}_delivery_detail_projects.json"
    csv_path = stage_dir / f"{district_slug}_delivery_detail_projects.csv"
    _write_json(json_path, rows)
    _write_csv(csv_path, rows)

    summary = {
        "project_count": len(rows),
        "success_count": sum(1 for row in rows if row.get("delivery_detail_status") == "success"),
        "missing_count": sum(1 for row in rows if row.get("delivery_detail_status") == "missing"),
        "error_count": sum(1 for row in rows if row.get("delivery_detail_status") == "error"),
        "run_dir": _repo_relative_string(stage_dir),
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
    }
    _write_json(stage_dir / "summary.json", summary)
    return {
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
        "summary": summary,
    }


def _build_export_stage(
    *,
    config: FangDistrictBundleConfig,
    run_dir: Path,
    projects_json_path: Path,
    room_preview_json_path: Path,
    album_projects_json_path: Path,
    floorplan_projects_json_path: Path,
    delivery_projects_json_path: Path,
) -> dict[str, Any]:
    stage_dir = run_dir / "exports"
    stage_dir.mkdir(parents=True, exist_ok=True)
    output_json_path = stage_dir / f"{config.district.slug}-fang-demo-projects.json"
    output_csv_path = stage_dir / f"{config.district.slug}-fang-demo-projects.csv"

    summary = build_fang_district_dataset(
        FangDistrictDatasetConfig(
            projects_json_path=projects_json_path,
            room_preview_json_path=room_preview_json_path,
            album_projects_json_path=album_projects_json_path,
            floorplan_projects_json_path=floorplan_projects_json_path,
            delivery_projects_json_path=delivery_projects_json_path,
            output_json_path=output_json_path,
            output_csv_path=output_csv_path,
            media_root=config.media.media_root,
            media_url_prefix=config.media.media_url_prefix,
            media_namespace=config.media.media_namespace,
        )
    )

    copied_outputs: dict[str, str] = {}
    if config.export.reference_output_json is not None:
        config.export.reference_output_json.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(output_json_path, config.export.reference_output_json)
        copied_outputs["reference_output_json"] = str(config.export.reference_output_json)
    if config.export.reference_output_csv is not None:
        config.export.reference_output_csv.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(output_csv_path, config.export.reference_output_csv)
        copied_outputs["reference_output_csv"] = str(config.export.reference_output_csv)

    final_summary = {
        **summary,
        "run_dir": _repo_relative_string(stage_dir),
        "output_json_path": str(output_json_path),
        "output_csv_path": str(output_csv_path),
        "copied_outputs": copied_outputs,
    }
    _write_json(stage_dir / "summary.json", final_summary)
    return final_summary


def _collect_album_page(
    *,
    client: FangBrowserStateClient,
    url: str,
    referer: str | None,
    raw_path: Path,
) -> dict[str, Any]:
    response = client.get_html(url, referer=referer)
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(response.text, encoding="utf-8")
    if _is_verification_text(response.text):
        raise RuntimeError(f"verification page encountered while fetching album page: {url}")
    return parse_fang_album_html(response.text, page_url=url)


def _build_album_manifest(
    *,
    project: dict[str, Any],
    pages_by_category: dict[str, dict[str, Any]],
    stage_dir: Path,
    client: FangBrowserStateClient,
) -> dict[str, Any]:
    newcode = str(project.get("newcode") or "").strip()
    title = str(project.get("title") or "").strip()
    photos: list[dict[str, Any]] = []

    for category_code, payload in pages_by_category.items():
        category_name = str(payload.get("current_category_name") or category_code).strip() or category_code
        category_segment = f"{category_code}_{_slugify(category_name)}"
        page_url = str(payload.get("page_url") or "").strip() or None
        items = payload.get("images") if isinstance(payload.get("images"), list) else []
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            source_url = str(item.get("image_url") or "").strip()
            target_path = None
            download_status = "missing_image_url"
            error = None
            if source_url:
                extension = _guess_extension(source_url)
                target_path = stage_dir / "photos" / newcode / category_segment / f"{index:02d}{extension}"
                try:
                    client.download_file(
                        source_url,
                        target_path,
                        referer=str(item.get("detail_page_url") or page_url or project.get("origin_url") or ""),
                    )
                    download_status = "success"
                except Exception as exc:  # pragma: no cover - runtime collection only
                    error = str(exc)
                    download_status = "error"

            photos.append(
                {
                    "category_code": category_code,
                    "category_name": category_name,
                    "sort_order": item.get("sort_order"),
                    "title": item.get("title"),
                    "page_url": page_url,
                    "detail_page_url": item.get("detail_page_url"),
                    "viewer_url": item.get("viewer_url"),
                    "thumbnail_url": item.get("thumbnail_url"),
                    "source_image_url": source_url or None,
                    "download_status": download_status,
                    "download_error": error,
                    "download_path": str(target_path) if target_path is not None else None,
                }
            )

    categories = []
    declared_category_count = 0
    declared_photo_count = 0
    for payload in pages_by_category.values():
        declared_category_count = max(
            declared_category_count,
            int(payload.get("category_count") or 0),
        )
        for category in payload.get("categories") if isinstance(payload.get("categories"), list) else []:
            if not isinstance(category, dict):
                continue
            code = str(category.get("category_code") or "").strip()
            if code and not any(existing.get("category_code") == code for existing in categories):
                categories.append(category)
                if isinstance(category.get("declared_count"), int):
                    declared_photo_count += int(category["declared_count"])

    return {
        "newcode": newcode,
        "title": title or None,
        "album_url": f"https://tj.newhouse.fang.com/loupan/{newcode}/photo/",
        "categories": categories,
        "declared_category_count": declared_category_count,
        "declared_photo_count": declared_photo_count,
        "photo_count": len(photos),
        "photos": photos,
    }


def _choose_sample_dongid(
    *,
    project: dict[str, Any],
    overview: dict[str, Any],
) -> tuple[str | None, str]:
    yfyj_path = Path(str(project.get("yfyj_path") or "")).expanduser()
    if yfyj_path.is_file():
        rows = parse_fang_yfyj_html(yfyj_path.read_text(encoding="utf-8", errors="ignore"))
        for row in rows:
            dongid = _extract_dongid_from_url(row.get("href"))
            if dongid:
                return dongid, "yfyj_first_item"

    if overview.get("current_building_dongid"):
        return str(overview["current_building_dongid"]), "fangyuan_current_building"

    for switch in overview.get("building_switches", []):
        if not isinstance(switch, dict):
            continue
        dongid = str(switch.get("dongid") or "").strip()
        if dongid:
            return dongid, "fangyuan_first_building"

    return None, "missing"


def _extract_dongid_from_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    values = parse_qs(parsed.query).get("dongid", [])
    return str(values[0]).strip() if values else None


def _dedupe_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in candidates:
        newcode = str(item.get("newcode") or "").strip()
        if not newcode or newcode in seen:
            continue
        seen.add(newcode)
        rows.append(item)
    return rows


def _summarize_dataset_coverage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def has_coords(row: dict[str, Any]) -> bool:
        return row.get("longitude_gcj02") is not None and row.get("latitude_gcj02") is not None

    def has_floorplans(row: dict[str, Any]) -> bool:
        return bool(((row.get("media") or {}).get("floorplans") or []))

    def has_photos(row: dict[str, Any]) -> bool:
        return bool(((row.get("media") or {}).get("photos") or []))

    def has_floorplan_detail(row: dict[str, Any]) -> bool:
        summary = (((row.get("fang_data") or {}).get("floorplan_details") or {}).get("summary") or {})
        return bool(summary.get("detail_success_count"))

    def has_room_preview(row: dict[str, Any]) -> bool:
        summary = (((row.get("fang_data") or {}).get("room_preview") or {}).get("summary") or {})
        return bool(summary.get("preview_status"))

    def has_delivery(row: dict[str, Any]) -> bool:
        return bool(row.get("finish_date") or row.get("finish_date_text"))

    return {
        "project_count": len(rows),
        "coordinate_projects": sum(1 for row in rows if has_coords(row)),
        "floorplan_projects": sum(1 for row in rows if has_floorplans(row)),
        "album_projects": sum(1 for row in rows if has_photos(row)),
        "floorplan_detail_projects": sum(1 for row in rows if has_floorplan_detail(row)),
        "room_preview_projects": sum(1 for row in rows if has_room_preview(row)),
        "delivery_projects": sum(1 for row in rows if has_delivery(row)),
    }


def _write_bundle_summary(
    *,
    config: FangDistrictBundleConfig,
    run_dir: Path,
    request_count_total: int | None,
    list_stage_summary: dict[str, Any],
    preview_stage_summary: dict[str, Any],
    album_stage_summary: dict[str, Any],
    floorplan_stage_summary: dict[str, Any],
    delivery_stage_summary: dict[str, Any],
    export_stage: dict[str, Any],
    dataset_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    coverage = _summarize_dataset_coverage(dataset_rows)

    next_district = None
    if config.district.slug in ROLLOUT_ORDER:
        index = ROLLOUT_ORDER.index(config.district.slug)
        if index + 1 < len(ROLLOUT_ORDER):
            next_district = ROLLOUT_ORDER[index + 1]

    summary = {
        "run_id": run_dir.name,
        "district_slug": config.district.slug,
        "district_label": config.district.label,
        "run_dir": _repo_relative_string(run_dir),
        "request_count_total": request_count_total,
        "list_stage": list_stage_summary,
        "room_preview_stage": preview_stage_summary,
        "album_stage": album_stage_summary,
        "floorplan_detail_stage": floorplan_stage_summary,
        "delivery_stage": delivery_stage_summary,
        "export_stage": export_stage,
        "coverage_verification": coverage,
        "next_district_slug": next_district,
        "notes": [
            "Current Fang mainline is district-first and scoped to Tianjin urban districts only.",
            "Raw list/detail/yfyj/coords/media artifacts are preserved under this district run.",
            "Runtime stays offline after this export; frontend/backend read only local SQLite/media.",
        ],
    }
    _write_json(run_dir / "summary.json", summary)
    return summary


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            serialized: dict[str, Any] = {}
            for key, value in row.items():
                serialized[key] = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
            writer.writerow(serialized)


def _load_json_list(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError(f"{path} must contain a JSON list")
    return [item for item in payload if isinstance(item, dict)]


def _load_json_dict(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def _resolve_path(config_path: Path, value: Any) -> Path:
    if not value:
        raise ValueError("missing required path value")
    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        path = (config_path.parent / path).resolve()
    return path


def _resolve_optional_path(config_path: Path, value: Any) -> Path | None:
    text = str(value or "").strip()
    if not text:
        return None
    return _resolve_path(config_path, text)


def _config_to_jsonable(config: FangDistrictBundleConfig) -> dict[str, Any]:
    payload = asdict(config)
    for section in ["output_root", "browser_state_path"]:
        if isinstance(payload.get(section), Path):
            payload[section] = str(payload[section])
    media = payload.get("media")
    if isinstance(media, dict) and isinstance(media.get("media_root"), Path):
        media["media_root"] = str(media["media_root"])
    export = payload.get("export")
    if isinstance(export, dict):
        for key in ["reference_output_json", "reference_output_csv"]:
            if isinstance(export.get(key), Path):
                export[key] = str(export[key])
    return payload


def _slugify(value: Any) -> str:
    text = "".join(
        char
        if char.isalnum() or char in {"_", "-"} or "\u4e00" <= char <= "\u9fff"
        else "_"
        for char in str(value or "")
    )
    text = "_".join(part for part in text.split("_") if part)
    return text[:80] or "item"


def _guess_extension(url: str, content_type: str | None = None) -> str:
    path = urlparse(url).path
    suffix = Path(path).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        return suffix
    guessed = mimetypes.guess_extension(content_type or "", strict=False)
    return guessed or ".jpg"


def _repo_relative_string(path: Path) -> str:
    repo_root = Path(__file__).resolve().parents[2]
    try:
        return str(path.resolve().relative_to(repo_root))
    except ValueError:
        return str(path.resolve())
