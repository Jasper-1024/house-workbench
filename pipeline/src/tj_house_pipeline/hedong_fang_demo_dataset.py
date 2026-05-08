from __future__ import annotations

import calendar
import csv
import json
import re
import shutil
import sys
from dataclasses import dataclass
from http.client import IncompleteRead
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .fang_parsing import (
    derive_floorplan_candidate_urls,
    parse_fang_detail_html,
    parse_fang_floorplan_detail_html,
    parse_fang_yfyj_html,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
YEAR_RE = re.compile(r"(20\d{2})")
DISTRICT_RE = re.compile(
    r"(和平区|河东区|河西区|南开区|河北区|红桥区|东丽区|西青区|津南区|北辰区|武清区|宝坻区|滨海新区|宁河区|静海区|蓟州区|保税区|河东|河西|和平|南开|河北|红桥|东丽|西青|津南|北辰|武清|宝坻|滨海新区|宁河|静海|蓟州)"
)
MEDIA_DOWNLOAD_TIMEOUT_SECONDS = 20
MEDIA_DOWNLOAD_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
    ),
    "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
    "Referer": "https://tj.newhouse.fang.com/",
}

try:
    from prcoords import bd_gcj as _prcoords_bd_gcj
    from prcoords import bd_wgs as _prcoords_bd_wgs
except ImportError:
    _vendor_root = Path(__file__).resolve().parents[2] / ".vendor" / "prcoords"
    if _vendor_root.exists():
        sys.path.insert(0, str(_vendor_root))
        from prcoords import bd_gcj as _prcoords_bd_gcj
        from prcoords import bd_wgs as _prcoords_bd_wgs
    else:  # pragma: no cover - exercised in runtime environments only
        _prcoords_bd_gcj = None
        _prcoords_bd_wgs = None


CSV_FIELDS = [
    "project_id",
    "newcode",
    "display_name",
    "district",
    "address",
    "sale_status",
    "property_type_text",
    "house_type_text",
    "price_unit_yuan_per_sqm",
    "price_unit_text",
    "price_total_min_wan",
    "price_total_max_wan",
    "price_total_text",
    "finish_date",
    "finish_date_text",
    "finish_buildings_text",
    "finish_year",
    "longitude_wgs84",
    "latitude_wgs84",
    "longitude_gcj02",
    "latitude_gcj02",
    "floorplan_count",
    "photo_count",
    "preview_room_count",
    "preview_status_counts",
]


@dataclass(frozen=True)
class FangDistrictDatasetConfig:
    projects_json_path: Path
    room_preview_json_path: Path
    album_projects_json_path: Path | None
    floorplan_projects_json_path: Path | None
    delivery_projects_json_path: Path | None
    output_json_path: Path
    output_csv_path: Path
    media_root: Path
    media_url_prefix: str
    media_namespace: str = "hedong-fang-demo"


def build_fang_district_dataset(config: FangDistrictDatasetConfig) -> dict[str, Any]:
    project_rows = _load_json_list(config.projects_json_path)
    preview_by_newcode = {
        str(item.get("newcode")): item for item in _load_json_list(config.room_preview_json_path)
    }
    album_by_newcode: dict[str, dict[str, Any]] = {}
    if config.album_projects_json_path is not None and config.album_projects_json_path.is_file():
        album_by_newcode = {
            str(item.get("newcode")): item
            for item in _load_json_list(config.album_projects_json_path)
        }
    floorplan_by_newcode: dict[str, dict[str, Any]] = {}
    if config.floorplan_projects_json_path is not None and config.floorplan_projects_json_path.is_file():
        floorplan_by_newcode = {
            str(item.get("newcode")): item
            for item in _load_json_list(config.floorplan_projects_json_path)
        }
    delivery_by_newcode: dict[str, dict[str, Any]] = {}
    if config.delivery_projects_json_path is not None and config.delivery_projects_json_path.is_file():
        delivery_by_newcode = {
            str(item.get("newcode")): item
            for item in _load_json_list(config.delivery_projects_json_path)
        }

    dataset_rows: list[dict[str, Any]] = []
    floorplan_asset_count = 0
    photo_asset_count = 0
    for project in project_rows:
        record = _build_project_record(
            project=project,
            preview_record=preview_by_newcode.get(str(project.get("newcode") or "")),
            album_record=album_by_newcode.get(str(project.get("newcode") or "")),
            floorplan_record=floorplan_by_newcode.get(str(project.get("newcode") or "")),
            delivery_record=delivery_by_newcode.get(str(project.get("newcode") or "")),
            media_root=config.media_root,
            media_url_prefix=config.media_url_prefix,
            media_namespace=config.media_namespace,
        )
        floorplan_asset_count += len(record["media"]["floorplans"])
        photo_asset_count += len(record["media"]["photos"])
        dataset_rows.append(record)

    config.output_json_path.parent.mkdir(parents=True, exist_ok=True)
    config.output_csv_path.parent.mkdir(parents=True, exist_ok=True)
    config.output_json_path.write_text(
        json.dumps(dataset_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _write_csv(config.output_csv_path, dataset_rows)

    return {
        "project_count": len(dataset_rows),
        "floorplan_asset_count": floorplan_asset_count,
        "photo_asset_count": photo_asset_count,
        "output_json_path": str(config.output_json_path),
        "output_csv_path": str(config.output_csv_path),
        "media_root": str(config.media_root),
        "media_namespace": config.media_namespace,
    }


HedongFangDemoDatasetConfig = FangDistrictDatasetConfig


def build_hedong_fang_demo_dataset(config: FangDistrictDatasetConfig) -> dict[str, Any]:
    return build_fang_district_dataset(config)


def _build_project_record(
    *,
    project: dict[str, Any],
    preview_record: dict[str, Any] | None,
    album_record: dict[str, Any] | None,
    floorplan_record: dict[str, Any] | None,
    delivery_record: dict[str, Any] | None,
    media_root: Path,
    media_url_prefix: str,
    media_namespace: str,
) -> dict[str, Any]:
    newcode = str(project.get("newcode") or "").strip()
    if not newcode:
        raise ValueError("project is missing newcode")

    title = _clean_text(project.get("title")) or newcode
    detail_path = _resolve_optional_path(project.get("detail_path")) or Path()
    yfyj_path = _resolve_optional_path(project.get("yfyj_path")) or Path()
    coords_path = _resolve_optional_path(project.get("coords_path")) or Path()

    detail = {}
    if detail_path.is_file():
        detail = parse_fang_detail_html(
            detail_path.read_text(encoding="utf-8", errors="ignore"),
            detail_url=str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm"),
        )

    yfyj_items: list[dict[str, Any]] = []
    if yfyj_path.is_file():
        yfyj_items = parse_fang_yfyj_html(
            yfyj_path.read_text(encoding="utf-8", errors="ignore"),
            base_url=f"https://tj.newhouse.fang.com/loupan/{newcode}/house/ajax/yfyjshow.htm",
        )

    coords_payload = _load_json_dict(coords_path) if coords_path.is_file() else {}
    coords_data = coords_payload.get("data") if isinstance(coords_payload.get("data"), dict) else {}

    bd_lon = _to_optional_float(coords_data.get("baidu_coord_x"))
    bd_lat = _to_optional_float(coords_data.get("baidu_coord_y"))
    gcj_lon, gcj_lat = _bd09_to_gcj02_optional(bd_lon, bd_lat)
    wgs_lon, wgs_lat = _bd09_to_wgs84_optional(bd_lon, bd_lat)

    floorplan_assets = _sync_floorplan_assets(
        newcode=newcode,
        title=title,
        layouts=detail.get("layouts") if isinstance(detail.get("layouts"), list) else [],
        floorplan_record=floorplan_record,
        source_root=detail_path.parent.parent.parent / "floorplans",
        media_root=media_root,
        media_url_prefix=media_url_prefix,
        media_namespace=media_namespace,
    )
    photo_assets = _sync_album_photo_assets(
        newcode=newcode,
        album_record=album_record,
        media_root=media_root,
        media_url_prefix=media_url_prefix,
        media_namespace=media_namespace,
    )

    district = _normalize_district(
        detail.get("district"),
        coords_data.get("District"),
        detail.get("address"),
        project.get("list_address_text"),
        coords_data.get("Address"),
    )
    delivery_payload = _load_delivery_detail_payload(delivery_record)
    delivery_detail = delivery_payload.get("detail") if isinstance(delivery_payload, dict) else {}
    if not isinstance(delivery_detail, dict):
        delivery_detail = {}
    finish_date_text = (
        _clean_text(delivery_detail.get("finish_date_text"))
        or _clean_text(detail.get("finish_date_text"))
    )
    finish_buildings_text = _clean_text(delivery_detail.get("finish_buildings_text"))
    finish_date = (
        _clean_text(delivery_detail.get("finish_date"))
        or _clean_text(detail.get("finish_date"))
        or _clean_text(project.get("detail_finish_date"))
        or _normalize_partial_finish_date(finish_date_text)
    )
    preview_payload = _load_preview_payload(preview_record)
    album_payload = _load_album_payload(album_record)
    floorplan_payload = _load_floorplan_detail_payload(floorplan_record)

    return {
        "project_id": f"fang-{newcode}",
        "newcode": newcode,
        "display_name": title,
        "development_name": _first_nonempty(_split_aliases(coords_data.get("esf_ProjName")), _split_aliases(coords_data.get("nicknames")), [title]),
        "marketing_name": title,
        "district": district,
        "address": _first_nonempty(
            [_clean_text(detail.get("address"))],
            [_clean_text(coords_data.get("Address"))],
            [_clean_text(project.get("list_address_text"))],
        ),
        "longitude": wgs_lon,
        "latitude": wgs_lat,
        "longitude_wgs84": wgs_lon,
        "latitude_wgs84": wgs_lat,
        "longitude_gcj02": gcj_lon,
        "latitude_gcj02": gcj_lat,
        "coordinate_system": "WGS-84" if wgs_lon is not None and wgs_lat is not None else None,
        "coordinate_status": "precomputed" if wgs_lon is not None and gcj_lon is not None else "missing",
        "coordinate_source": "PRCoords.bd_wgs+bd_gcj" if wgs_lon is not None and gcj_lon is not None else None,
        "source_baidu_longitude": bd_lon,
        "source_baidu_latitude": bd_lat,
        "official_latest_issue_date": None,
        "official_permit_count": 0,
        "official_sale_area_total": None,
        "official_developer_names": [],
        "official_project_names": [],
        "official_permit_numbers": [],
        "official_usage_types": [],
        "official_sample_bjh": None,
        "sale_status": _clean_text(detail.get("sale_status")) or _clean_text(project.get("detail_sale_status")) or _clean_text(project.get("list_status")),
        "property_type_text": _clean_text(detail.get("property_type")) or _clean_text(coords_data.get("operastion")) or _clean_text(project.get("detail_property_type")),
        "house_type_text": _clean_text(project.get("list_house_type_text")),
        "area_min_sqm": _layout_area_min(floorplan_assets),
        "area_max_sqm": _layout_area_max(floorplan_assets),
        "area_range_text": _build_area_range_text(floorplan_assets),
        "price_unit_yuan_per_sqm": _parse_first_number(detail.get("price_text")) or _parse_first_number(project.get("list_unit_price_text")),
        "price_unit_text": _clean_text(detail.get("price_text")) or _clean_text(project.get("list_unit_price_text")),
        "price_total_min_wan": _parse_price_total_min(project.get("list_total_price_text")),
        "price_total_max_wan": _parse_price_total_max(project.get("list_total_price_text")),
        "price_total_text": _clean_text(project.get("list_total_price_text")),
        "finish_date": finish_date,
        "finish_date_text": finish_date_text,
        "finish_buildings_text": finish_buildings_text,
        "finish_year": _parse_year(finish_date),
        "match_confidence": "fang_source_only",
        "match_basis": "Current demo baseline is built directly from Fang Hedong district new-house pages.",
        "source_main": "fang",
        "source_aux": "fang_room_preview",
        "fang_url": str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm"),
        "fang_alias": ",".join(_split_aliases(coords_data.get("nicknames"))),
        "media": {
            "floorplans": floorplan_assets,
            "photos": photo_assets,
        },
        "fang_data": {
            "detail": {
                "price_text": _clean_text(detail.get("price_text")),
                "developer": _clean_text(detail.get("developer")) or _clean_text(coords_data.get("developerAll")),
                "build_category": _clean_text(detail.get("build_category")) or _clean_text(coords_data.get("buildCategory")),
                "decoration_status": _clean_text(detail.get("decoration_status")) or _clean_text(coords_data.get("FixStatus")),
                "finish_date_text": _clean_text(detail.get("finish_date_text")),
                "finish_detail_url": _clean_text(detail.get("finish_detail_url")),
                "detail_status": _clean_text(project.get("detail_status")),
                "detail_path": _repo_relative_string(detail_path),
            },
            "coords": {
                "address": _clean_text(coords_data.get("Address")),
                "building_description": _clean_text(coords_data.get("BuildingDes")),
                "house_feature": _split_aliases(coords_data.get("house_feature")),
                "live_time_text": _clean_text((coords_data.get("livehistory") or {}).get("livetime")),
                "manager": _clean_text(coords_data.get("manager")),
                "cover_image_url": _clean_text(coords_data.get("lprobot")),
                "artifact_path": _repo_relative_string(coords_path),
            },
            "yfyj_items": yfyj_items,
            "room_preview": preview_payload,
            "album": album_payload,
            "floorplan_details": floorplan_payload,
            "delivery_detail": delivery_payload,
        },
        "storage": {
            "media_root_relative": media_namespace,
            "media_url_prefix": media_url_prefix,
            "artifact_roots": {
                "detail_path": _repo_relative_string(detail_path),
                "yfyj_path": _repo_relative_string(yfyj_path),
                "coords_path": _repo_relative_string(coords_path),
                "delivery_detail_path": _clean_text(delivery_record.get("delivery_detail_path"))
                if delivery_record
                else None,
            },
        },
    }


def _sync_floorplan_assets(
    *,
    newcode: str,
    title: str,
    layouts: list[dict[str, Any]],
    floorplan_record: dict[str, Any] | None,
    source_root: Path,
    media_root: Path,
    media_url_prefix: str,
    media_namespace: str,
) -> list[dict[str, Any]]:
    source_dir = source_root / _slugify(title)
    source_files = sorted(
        file_path
        for file_path in source_dir.glob("*")
        if file_path.is_file() and file_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )
    target_dir = media_root / media_namespace / "floorplans" / newcode
    target_dir.mkdir(parents=True, exist_ok=True)
    detail_manifest = _load_floorplan_detail_manifest(floorplan_record)

    assets: list[dict[str, Any]] = []
    entry_count = max(len(layouts), len(source_files), len(detail_manifest))
    for index in range(entry_count):
        layout = layouts[index] if index < len(layouts) else {}
        source_file = source_files[index] if index < len(source_files) else None
        detail_item = _match_floorplan_detail(
            layout=layout,
            detail_manifest=detail_manifest,
            index=index,
        )
        detail_artifact_path = _resolve_optional_path(detail_item.get("detail_path"))
        price_reference_text = _clean_text(detail_item.get("price_total_text"))
        price_reference_kind = _classify_floorplan_price_reference(price_reference_text)
        layout_area_sqm = (
            _to_optional_float(layout.get("layout_area_sqm"))
            or _to_optional_float(detail_item.get("building_area_sqm"))
        )
        effective_total_text, effective_total_min_wan, effective_total_max_wan, effective_total_source = (
            _derive_effective_floorplan_total_price(
                price_reference_text=price_reference_text,
                price_reference_kind=price_reference_kind,
                layout_area_sqm=layout_area_sqm,
            )
        )
        detail_image_items = (
            detail_item.get("image_items") if isinstance(detail_item.get("image_items"), list) else []
        )
        has_explicit_detail_images = bool(detail_image_items)
        layout_detail_image = _pick_floorplan_detail_image(
            detail_image_items,
            kind="layout",
        )
        review_detail_image = _pick_floorplan_detail_image(
            detail_image_items,
            kind="review",
        )
        media_file_name = None
        media_relative_path = None
        media_url = None
        layout_source_urls = _build_floorplan_media_source_urls(
            source_image_url=_clean_text(layout_detail_image.get("source_image_url")) if layout_detail_image else None,
            image_url=_clean_text(layout_detail_image.get("image_url")) if layout_detail_image else None,
            thumbnail_url=(
                _clean_text(layout_detail_image.get("thumbnail_url"))
                if layout_detail_image
                else _clean_text(layout.get("thumbnail_url"))
            ),
            prefer_source_image_url=True,
        )
        layout_source_url = layout_source_urls[0] if layout_source_urls else None
        layout_source_artifact_path = detail_artifact_path if layout_source_url else source_file
        image_items: list[dict[str, Any]] = []
        if layout_source_url or source_file is not None:
            extension = _infer_media_extension(
                layout_source_url,
                fallback=(source_file.suffix.lower() if source_file is not None else ".jpg"),
            )
            media_file_name = f"{index + 1:02d}{extension}"
            target_path = target_dir / media_file_name
            selected_layout_source_url = None
            if layout_source_urls:
                selected_layout_source_url = _download_first_media_asset(
                    layout_source_urls,
                    target_path,
                )
            elif source_file is not None:
                target_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_file, target_path)
                selected_layout_source_url = None

            if target_path.is_file() and (selected_layout_source_url is not None or source_file is not None):
                media_relative_path = str(
                    Path(media_namespace) / "floorplans" / newcode / media_file_name
                )
                media_url = f"{media_url_prefix.rstrip('/')}/floorplans/{newcode}/{media_file_name}"
                image_items.append(
                    {
                        "kind": "layout",
                        "label": "户型图",
                        "sort_order": 1,
                        "media_file_name": media_file_name,
                        "media_relative_path": media_relative_path,
                        "media_url": media_url,
                        "source_image_url": selected_layout_source_url,
                        "source_thumbnail_url": (
                            _clean_text(layout_detail_image.get("thumbnail_url"))
                            if layout_detail_image
                            else _clean_text(layout.get("thumbnail_url"))
                        ),
                        "source_artifact_path": _repo_relative_string(layout_source_artifact_path),
                    }
                )

        detail_image_urls = _build_floorplan_media_source_urls(
            source_image_url=_clean_text(review_detail_image.get("source_image_url")) if review_detail_image else None,
            image_url=(
                _clean_text(review_detail_image.get("image_url"))
                if review_detail_image
                else (
                    _clean_text(detail_item.get("source_image_url"))
                    or _clean_text(detail_item.get("image_url"))
                )
                if not has_explicit_detail_images
                else None
            ),
            thumbnail_url=_clean_text(review_detail_image.get("thumbnail_url")) if review_detail_image else None,
        )
        detail_image_url = detail_image_urls[0] if detail_image_urls else None
        detail_media_file_name = None
        detail_media_relative_path = None
        detail_media_url = None
        selected_detail_image_url = None
        if detail_image_url:
            detail_extension = _infer_media_extension(detail_image_url, fallback=".png")
            detail_media_file_name = f"{index + 1:02d}-review{detail_extension}"
            detail_target_path = target_dir / detail_media_file_name
            selected_detail_image_url = _download_first_media_asset(
                detail_image_urls,
                detail_target_path,
            )
            if selected_detail_image_url:
                detail_media_relative_path = str(
                    Path(media_namespace) / "floorplans" / newcode / detail_media_file_name
                )
                detail_media_url = (
                    f"{media_url_prefix.rstrip('/')}/floorplans/{newcode}/{detail_media_file_name}"
                )
                image_items.append(
                    {
                        "kind": "review",
                        "label": "评测图",
                        "sort_order": 0,
                        "media_file_name": detail_media_file_name,
                        "media_relative_path": detail_media_relative_path,
                        "media_url": detail_media_url,
                        "source_image_url": selected_detail_image_url,
                        "source_thumbnail_url": (
                            _clean_text(review_detail_image.get("thumbnail_url"))
                            if review_detail_image
                            else None
                        ),
                        "source_artifact_path": _repo_relative_string(detail_artifact_path),
                    }
                )
                image_items.sort(key=lambda item: _to_optional_int(item.get("sort_order")) or 0)

        assets.append(
            {
                "sort_order": index,
                "layout_name": _clean_text(layout.get("layout_name")) or _clean_text(detail_item.get("layout_name")),
                "layout_structure": _clean_text(layout.get("layout_structure")),
                "room_text": _clean_text(detail_item.get("room_text")),
                "layout_area_text": _clean_text(layout.get("layout_area_text")) or _clean_text(detail_item.get("building_area_text")),
                "layout_area_sqm": layout_area_sqm,
                "layout_tags": _merge_text_lists(
                    layout.get("layout_tags") if isinstance(layout.get("layout_tags"), list) else [],
                    detail_item.get("layout_tags") if isinstance(detail_item.get("layout_tags"), list) else [],
                ),
                "sale_status": _clean_text(layout.get("sale_status")) or _clean_text(detail_item.get("sale_status")),
                "thumbnail_url": _clean_text(layout.get("thumbnail_url")),
                "detail_page_url": _clean_text(layout.get("detail_page_url")),
                "detail_fetch_status": _clean_text(detail_item.get("detail_status")),
                "detail_source_artifact_path": _repo_relative_string(detail_artifact_path),
                "detail_image_url": selected_detail_image_url if detail_media_relative_path else detail_image_url,
                "detail_media_file_name": detail_media_file_name,
                "detail_media_relative_path": detail_media_relative_path,
                "detail_media_url": detail_media_url,
                "building_distribution_text": _clean_text(detail_item.get("building_distribution_text")),
                "building_distribution": detail_item.get("building_distribution")
                if isinstance(detail_item.get("building_distribution"), list)
                else [],
                "price_reference_text": price_reference_text,
                "price_reference_kind": price_reference_kind,
                "price_total_text": price_reference_text if price_reference_kind == "total_wan" else None,
                "price_total_min_wan": (
                    _parse_price_total_min(price_reference_text)
                    if price_reference_kind == "total_wan"
                    else None
                ),
                "price_total_max_wan": (
                    _parse_price_total_max(price_reference_text)
                    if price_reference_kind == "total_wan"
                    else None
                ),
                "price_unit_text": (
                    price_reference_text
                    if price_reference_kind in {"unit_price", "unit_price_implicit"}
                    else None
                ),
                "price_total_effective_text": effective_total_text,
                "price_total_effective_min_wan": effective_total_min_wan,
                "price_total_effective_max_wan": effective_total_max_wan,
                "price_total_effective_source": effective_total_source,
                "source_artifact_path": _repo_relative_string(layout_source_artifact_path),
                "media_file_name": media_file_name,
                "media_relative_path": media_relative_path,
                "media_url": media_url,
                "image_items": image_items,
            }
        )
    return assets


def _load_preview_payload(preview_record: dict[str, Any] | None) -> dict[str, Any] | None:
    if not preview_record:
        return None

    payload: dict[str, Any] = {
        "summary": {
            "sample_dongid": _clean_text(preview_record.get("sample_dongid")),
            "sample_dongid_source": _clean_text(preview_record.get("sample_dongid_source")),
            "preview_status": _clean_text(preview_record.get("fangyuan_preview_status")),
            "preview_current_building_title": _clean_text(preview_record.get("preview_current_building_title")),
            "preview_current_building_summary_text": _clean_text(
                preview_record.get("preview_current_building_summary_text")
            ),
            "project_total_rooms": _to_optional_int(preview_record.get("fangyuan_total_rooms")),
            "building_switch_count": _to_optional_int(preview_record.get("fangyuan_building_switch_count")),
            "preview_unit_count": _to_optional_int(preview_record.get("preview_unit_count")),
            "preview_household_count": _to_optional_int(preview_record.get("preview_household_count")),
            "preview_floor_count": _to_optional_int(preview_record.get("preview_floor_count")),
            "preview_room_count": _to_optional_int(preview_record.get("preview_room_count")),
            "preview_status_counts": preview_record.get("preview_status_counts")
            if isinstance(preview_record.get("preview_status_counts"), dict)
            else {},
            "preview_first_room_number": _clean_text(preview_record.get("preview_first_room_number")),
            "preview_first_room_area_sqm": _to_optional_float(
                preview_record.get("preview_first_room_area_sqm")
            ),
            "preview_first_room_unit_price_yuan_per_sqm": _to_optional_float(
                preview_record.get("preview_first_room_unit_price_yuan_per_sqm")
            ),
            "preview_first_room_status": _clean_text(preview_record.get("preview_first_room_status")),
            "preview_first_room_status_color": _clean_text(
                preview_record.get("preview_first_room_status_color")
            ),
            "preview_first_room_detail_path": _clean_text(
                preview_record.get("preview_first_room_detail_path")
            ),
        }
    }

    preview_path = _resolve_optional_path(preview_record.get("fangyuan_preview_path")) or Path()
    if preview_path.name:
        preview_json_candidate = preview_path.with_suffix(".json")
        if preview_json_candidate.is_file():
            payload["sample_preview"] = _load_json_dict(preview_json_candidate)

    parsed_preview_path = _resolve_parsed_preview_path(preview_path)
    if parsed_preview_path is not None and parsed_preview_path.is_file():
        payload["sample_preview"] = _load_json_dict(parsed_preview_path)

    overview_path = _resolve_optional_path(preview_record.get("fangyuan_overview_path")) or Path()
    parsed_overview_path = _resolve_parsed_overview_path(overview_path)
    if parsed_overview_path is not None and parsed_overview_path.is_file():
        payload["overview"] = _load_json_dict(parsed_overview_path)

    return payload


def _load_album_payload(album_record: dict[str, Any] | None) -> dict[str, Any] | None:
    if not album_record:
        return None

    payload: dict[str, Any] = {
        "summary": {
            "album_status": _clean_text(album_record.get("album_status")),
            "album_url": _clean_text(album_record.get("album_url")),
            "declared_category_count": _to_optional_int(album_record.get("declared_category_count")),
            "category_count": _to_optional_int(album_record.get("category_count")),
            "declared_photo_count": _to_optional_int(album_record.get("declared_photo_count")),
            "photo_item_count": _to_optional_int(album_record.get("photo_item_count")),
            "download_success_count": _to_optional_int(album_record.get("download_success_count")),
            "download_failure_count": _to_optional_int(album_record.get("download_failure_count")),
            "downloaded_photo_count": _to_optional_int(album_record.get("downloaded_photo_count")),
            "album_root_path": _clean_text(album_record.get("album_root_path")),
            "album_manifest_path": _clean_text(album_record.get("album_manifest_path")),
        }
    }

    manifest_path = _resolve_optional_path(album_record.get("album_manifest_path"))
    if manifest_path is not None and manifest_path.is_file():
        manifest = _load_json_dict(manifest_path)
        payload["categories"] = manifest.get("categories") if isinstance(manifest.get("categories"), list) else []

    return payload


def _load_floorplan_detail_payload(floorplan_record: dict[str, Any] | None) -> dict[str, Any] | None:
    if not floorplan_record:
        return None

    return {
        "summary": {
            "floorplan_detail_status": _clean_text(floorplan_record.get("floorplan_detail_status")),
            "detail_page_count": _to_optional_int(floorplan_record.get("detail_page_count")),
            "detail_success_count": _to_optional_int(floorplan_record.get("detail_success_count")),
            "detail_failure_count": _to_optional_int(floorplan_record.get("detail_failure_count")),
            "price_total_count": _to_optional_int(floorplan_record.get("price_total_count")),
            "building_distribution_count": _to_optional_int(
                floorplan_record.get("building_distribution_count")
            ),
            "floorplan_detail_manifest_path": _clean_text(
                floorplan_record.get("floorplan_detail_manifest_path")
            ),
        }
    }


def _load_delivery_detail_payload(delivery_record: dict[str, Any] | None) -> dict[str, Any] | None:
    if not delivery_record:
        return None

    payload: dict[str, Any] = {
        "summary": {
            "delivery_detail_status": _clean_text(delivery_record.get("delivery_detail_status")),
            "finish_detail_url": _clean_text(delivery_record.get("finish_detail_url")),
            "delivery_detail_path": _clean_text(delivery_record.get("delivery_detail_path")),
            "delivery_detail_parsed_path": _clean_text(
                delivery_record.get("delivery_detail_parsed_path")
            ),
        }
    }

    parsed_path = _resolve_optional_path(delivery_record.get("delivery_detail_parsed_path"))
    if parsed_path is not None and parsed_path.is_file():
        payload["detail"] = _load_json_dict(parsed_path)

    return payload


def _resolve_parsed_preview_path(preview_path: Path) -> Path | None:
    if not preview_path.name:
        return None
    run_dir = preview_path.parents[2] if len(preview_path.parents) >= 3 else None
    if run_dir is None:
        return None
    stem = preview_path.stem
    return run_dir / "parsed" / f"{stem}.fangyuan_preview.json"


def _resolve_parsed_overview_path(overview_path: Path) -> Path | None:
    if not overview_path.name:
        return None
    run_dir = overview_path.parents[2] if len(overview_path.parents) >= 3 else None
    if run_dir is None:
        return None
    return run_dir / "parsed" / f"{overview_path.stem}.fangyuan_overview.json"


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "project_id": row.get("project_id"),
                    "newcode": row.get("newcode"),
                    "display_name": row.get("display_name"),
                    "district": row.get("district"),
                    "address": row.get("address"),
                    "sale_status": row.get("sale_status"),
                    "property_type_text": row.get("property_type_text"),
                    "house_type_text": row.get("house_type_text"),
                    "price_unit_yuan_per_sqm": row.get("price_unit_yuan_per_sqm"),
                    "price_unit_text": row.get("price_unit_text"),
                    "price_total_min_wan": row.get("price_total_min_wan"),
                    "price_total_max_wan": row.get("price_total_max_wan"),
                    "price_total_text": row.get("price_total_text"),
                    "finish_date": row.get("finish_date"),
                    "finish_date_text": row.get("finish_date_text"),
                    "finish_buildings_text": row.get("finish_buildings_text"),
                    "finish_year": row.get("finish_year"),
                    "longitude_wgs84": row.get("longitude_wgs84"),
                    "latitude_wgs84": row.get("latitude_wgs84"),
                    "longitude_gcj02": row.get("longitude_gcj02"),
                    "latitude_gcj02": row.get("latitude_gcj02"),
                    "floorplan_count": len((row.get("media") or {}).get("floorplans", [])),
                    "photo_count": len((row.get("media") or {}).get("photos", [])),
                    "preview_room_count": ((row.get("fang_data") or {}).get("room_preview") or {}).get(
                        "summary",
                        {},
                    ).get("preview_room_count"),
                    "preview_status_counts": json.dumps(
                        ((row.get("fang_data") or {}).get("room_preview") or {}).get(
                            "summary",
                            {},
                        ).get("preview_status_counts", {}),
                        ensure_ascii=False,
                    ),
                }
            )


def _sync_album_photo_assets(
    *,
    newcode: str,
    album_record: dict[str, Any] | None,
    media_root: Path,
    media_url_prefix: str,
    media_namespace: str,
) -> list[dict[str, Any]]:
    manifest_path = _resolve_optional_path(album_record.get("album_manifest_path")) if album_record else None
    if manifest_path is None or not manifest_path.is_file():
        return []

    manifest = _load_json_dict(manifest_path)
    photo_items = manifest.get("photos") if isinstance(manifest.get("photos"), list) else []

    assets: list[dict[str, Any]] = []
    category_indexes: dict[str, int] = {}
    for item in photo_items:
        if not isinstance(item, dict):
            continue
        category_code = _clean_text(item.get("category_code"))
        category_name = _clean_text(item.get("category_name"))
        if category_code == "900" or category_name == "户型":
            continue

        source_file = _resolve_optional_path(item.get("download_path"))
        if source_file is None or not source_file.is_file():
            continue

        category_segment = _build_photo_category_segment(category_code, category_name)
        category_indexes[category_segment] = category_indexes.get(category_segment, 0) + 1
        media_index = category_indexes[category_segment]
        extension = source_file.suffix.lower() or ".jpg"
        media_file_name = f"{media_index:02d}{extension}"
        target_dir = media_root / media_namespace / "photos" / newcode / category_segment
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / media_file_name
        shutil.copy2(source_file, target_path)

        media_relative_path = str(
            Path(media_namespace) / "photos" / newcode / category_segment / media_file_name
        )
        media_url = (
            f"{media_url_prefix.rstrip('/')}/photos/{newcode}/{category_segment}/{media_file_name}"
        )
        assets.append(
            {
                "sort_order": _to_optional_int(item.get("sort_order")) or (media_index - 1),
                "category_code": category_code,
                "category_name": category_name,
                "title": _clean_text(item.get("title")),
                "page_url": _clean_text(item.get("page_url")),
                "detail_page_url": _clean_text(item.get("detail_page_url")),
                "viewer_url": _clean_text(item.get("viewer_url")),
                "source_image_url": _clean_text(item.get("source_image_url")),
                "thumbnail_url": _clean_text(item.get("thumbnail_url")),
                "source_artifact_path": _repo_relative_string(source_file),
                "media_file_name": media_file_name,
                "media_relative_path": media_relative_path,
                "media_url": media_url,
            }
        )

    return assets


def _load_floorplan_detail_manifest(
    floorplan_record: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    manifest_path = (
        _resolve_optional_path(floorplan_record.get("floorplan_detail_manifest_path"))
        if floorplan_record
        else None
    )
    if manifest_path is None or not manifest_path.is_file():
        return []

    manifest = _load_json_dict(manifest_path)
    items = manifest.get("floorplans")
    if not isinstance(items, list):
        return []
    return [
        _refresh_floorplan_detail_item(item)
        for item in items
        if isinstance(item, dict)
    ]


def _refresh_floorplan_detail_item(item: dict[str, Any]) -> dict[str, Any]:
    detail_path = _resolve_optional_path(item.get("detail_path"))
    if detail_path is None or not detail_path.is_file():
        return item

    parsed = parse_fang_floorplan_detail_html(
        detail_path.read_text(encoding="utf-8", errors="ignore"),
        detail_url=_clean_text(item.get("detail_page_url")),
    )
    refreshed = dict(item)
    refreshed.update(parsed)
    refreshed["detail_path"] = str(detail_path)
    return refreshed


def _match_floorplan_detail(
    *,
    layout: dict[str, Any],
    detail_manifest: list[dict[str, Any]],
    index: int,
) -> dict[str, Any]:
    layout_url = _clean_text(layout.get("detail_page_url"))
    if layout_url:
        for item in detail_manifest:
            if _clean_text(item.get("detail_page_url")) == layout_url:
                return item

    for item in detail_manifest:
        if _to_optional_int(item.get("sort_order")) == index:
            return item

    return {}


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


def _repo_relative_string(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return str(path.resolve().relative_to(Path(__file__).resolve().parents[3]))
    except ValueError:
        return str(path.resolve())


def _resolve_optional_path(value: Any) -> Path | None:
    text = _clean_text(value)
    if not text:
        return None

    path = Path(text).expanduser()
    if path.exists():
        return path.resolve()

    normalized = path.as_posix()
    if normalized.startswith("/workspace/home/"):
        remapped = REPO_ROOT / normalized.removeprefix("/workspace/home/")
        if remapped.exists():
            return remapped.resolve()

    return path.resolve()


def _infer_media_extension(url: str | None, *, fallback: str) -> str:
    normalized_url = _clean_text(url)
    if not normalized_url:
        return fallback

    suffix = Path(urlparse(normalized_url).path).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
        return suffix
    return fallback


def _build_floorplan_media_source_urls(
    *,
    source_image_url: str | None,
    image_url: str | None,
    thumbnail_url: str | None,
    prefer_source_image_url: bool = False,
) -> list[str]:
    preferred_image_url = _clean_text(image_url)
    if preferred_image_url is not None and "/viewimage/" not in preferred_image_url:
        preferred_image_url = None
    preferred_source_image_url = _clean_text(source_image_url)

    candidates: list[str] = []
    for candidate in [source_image_url, image_url]:
        cleaned = _clean_text(candidate)
        if cleaned:
            candidates.append(cleaned)

    candidates.extend(derive_floorplan_candidate_urls(image_url))
    candidates.extend(derive_floorplan_candidate_urls(thumbnail_url))
    if not candidates:
        return []

    deduped: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        deduped.append(candidate)

    def _score(candidate: str) -> tuple[int, int]:
        if prefer_source_image_url and preferred_source_image_url and candidate == preferred_source_image_url:
            return (0, 0)
        if preferred_image_url and candidate == preferred_image_url:
            return (1 if prefer_source_image_url else 0, 0)
        if "/1400x1050." in candidate:
            return (2 if prefer_source_image_url else 1, 0)
        if "/900x600." in candidate:
            return (3 if prefer_source_image_url else 2, 0)
        if "/800x800." in candidate:
            return (4 if prefer_source_image_url else 3, 0)
        if "/748x600." in candidate:
            return (5 if prefer_source_image_url else 4, 0)
        if preferred_source_image_url and candidate == preferred_source_image_url:
            return (6 if prefer_source_image_url else 5, 0)
        if "/viewimage/" not in candidate:
            return (7 if prefer_source_image_url else 6, 0)
        if re.search(r"/viewimage/.+/200x150\.", candidate):
            return (8 if prefer_source_image_url else 7, 0)
        if re.search(r"/viewimage/.+/174x116\.", candidate):
            return (9 if prefer_source_image_url else 8, 0)
        if re.search(r"/viewimage/.+/148x110\.", candidate):
            return (10 if prefer_source_image_url else 9, 0)
        if re.search(r"/viewimage/.+/262x262\.", candidate):
            return (11 if prefer_source_image_url else 10, 0)
        if re.search(r"/viewimage/.+/124x82\.", candidate):
            return (12 if prefer_source_image_url else 11, 0)
        return (13 if prefer_source_image_url else 12, len(candidate))

    return sorted(deduped, key=_score)


def _pick_floorplan_detail_image(
    image_items: list[dict[str, Any]],
    *,
    kind: str,
) -> dict[str, Any] | None:
    normalized_kind = _clean_text(kind)
    if not normalized_kind:
        return None

    for item in image_items:
        if _clean_text(item.get("kind")) == normalized_kind:
            return item

    if normalized_kind == "review":
        return None

    for item in image_items:
        if _clean_text(item.get("kind")) != "review":
            return item
    return image_items[-1] if image_items else None


def _download_media_asset(source_url: str | None, target_path: Path) -> bool:
    normalized_url = _clean_text(source_url)
    if not normalized_url:
        return False

    request = Request(normalized_url, headers=MEDIA_DOWNLOAD_HEADERS)
    try:
        with urlopen(request, timeout=MEDIA_DOWNLOAD_TIMEOUT_SECONDS) as response:
            content = response.read()
    except (HTTPError, URLError, TimeoutError, OSError, IncompleteRead):
        return False

    if not content:
        return False

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(content)
    return True


def _download_first_media_asset(source_urls: list[str], target_path: Path) -> str | None:
    for source_url in source_urls:
        if _download_media_asset(source_url, target_path):
            return source_url
    return None


def _clean_text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _merge_text_lists(*values: list[Any]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for items in values:
        for item in items:
            cleaned = _clean_text(item)
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            output.append(cleaned)
    return output


def _classify_floorplan_price_reference(value: str | None) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    if "万" in text or "/套" in text:
        return "total_wan"
    if "元/平方米" in text or "元/㎡" in text:
        return "unit_price"
    numbers = [_to_optional_float(number) for number in NUMBER_RE.findall(text)]
    numeric_values = [number for number in numbers if number is not None]
    if numeric_values and max(numeric_values) > 1000:
        return "unit_price_implicit"
    return "unknown"


def _derive_effective_floorplan_total_price(
    *,
    price_reference_text: str | None,
    price_reference_kind: str | None,
    layout_area_sqm: float | None,
) -> tuple[str | None, float | None, float | None, str | None]:
    if price_reference_kind == "total_wan":
        return (
            price_reference_text,
            _parse_price_total_min(price_reference_text),
            _parse_price_total_max(price_reference_text),
            "detail_total_wan",
        )

    if price_reference_kind not in {"unit_price", "unit_price_implicit"} or layout_area_sqm is None:
        return None, None, None, None

    unit_min = _parse_price_unit_min(price_reference_text)
    unit_max = _parse_price_unit_max(price_reference_text) or unit_min
    if unit_min is None:
        return None, None, None, None

    total_min = unit_min * layout_area_sqm / 10000
    total_max = unit_max * layout_area_sqm / 10000 if unit_max is not None else None
    if total_max is not None and total_max < total_min:
        total_min, total_max = total_max, total_min

    if total_max is None or total_max == total_min:
        total_text = f"{_format_wan_value(total_min)}万(按单价×建面估算)"
    else:
        total_text = (
            f"{_format_wan_value(total_min)}-{_format_wan_value(total_max)}万"
            "(按单价×建面估算)"
        )
    return total_text, total_min, total_max, "detail_unit_price_area_estimate"


def _parse_price_unit_min(value: Any) -> float | None:
    numbers = NUMBER_RE.findall(str(value or ""))
    if not numbers:
        return None
    return float(numbers[0])


def _parse_price_unit_max(value: Any) -> float | None:
    numbers = NUMBER_RE.findall(str(value or ""))
    if len(numbers) < 2:
        return None
    return float(numbers[1])


def _format_wan_value(value: float) -> str:
    rounded = round(value, 1)
    return str(int(rounded)) if float(rounded).is_integer() else f"{rounded:.1f}".rstrip("0").rstrip(".")


def _split_aliases(value: Any) -> list[str]:
    text = _clean_text(value)
    if not text:
        return []
    output: list[str] = []
    seen: set[str] = set()
    for item in re.split(r"[，,、|/]+", text):
        cleaned = _clean_text(item)
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        output.append(cleaned)
    return output


def _first_nonempty(*groups: list[str | None]) -> str | None:
    for group in groups:
        for item in group:
            cleaned = _clean_text(item)
            if cleaned:
                return cleaned
    return None


def _slugify(value: Any) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", str(value or "").strip(), flags=re.UNICODE)
    text = re.sub(r"_+", "_", text).strip("_")
    return text[:80] or "item"


def _build_photo_category_segment(category_code: str | None, category_name: str | None) -> str:
    parts = [part for part in [category_code, _slugify(category_name)] if part]
    return "_".join(parts) or "misc"


def _to_optional_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_optional_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_first_number(value: Any) -> float | None:
    match = NUMBER_RE.search(str(value or ""))
    return float(match.group(0)) if match else None


def _parse_year(value: Any) -> int | None:
    match = YEAR_RE.search(str(value or ""))
    return int(match.group(1)) if match else None


def _normalize_partial_finish_date(value: Any) -> str | None:
    text = str(value or "")
    match = re.search(r"([0-9]{4})年([0-9]{1,2})月(?:([0-9]{1,2})日)?", text)
    if not match:
        return None

    year = int(match.group(1))
    month = int(match.group(2))
    day = int(match.group(3)) if match.group(3) else calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}-{day:02d}"


def _parse_price_total_min(value: Any) -> float | None:
    text = str(value or "")
    if "万" not in text and "/套" not in text:
        return None
    numbers = NUMBER_RE.findall(text)
    if not numbers:
        return None
    return float(numbers[0])


def _parse_price_total_max(value: Any) -> float | None:
    text = str(value or "")
    if "万" not in text and "/套" not in text:
        return None
    numbers = NUMBER_RE.findall(text)
    if len(numbers) < 2:
        return None
    return float(numbers[1])


def _normalize_district(*values: Any) -> str | None:
    for value in values:
        match = DISTRICT_RE.search(str(value or ""))
        if not match:
            continue
        district = match.group(1)
        if district.endswith("区") or district == "滨海新区":
            return district
        return f"{district}区"
    return None


def _layout_area_min(floorplans: list[dict[str, Any]]) -> float | None:
    areas = [
        _to_optional_float(item.get("layout_area_sqm"))
        for item in floorplans
        if _to_optional_float(item.get("layout_area_sqm")) is not None
    ]
    return min(areas) if areas else None


def _layout_area_max(floorplans: list[dict[str, Any]]) -> float | None:
    areas = [
        _to_optional_float(item.get("layout_area_sqm"))
        for item in floorplans
        if _to_optional_float(item.get("layout_area_sqm")) is not None
    ]
    return max(areas) if areas else None


def _build_area_range_text(floorplans: list[dict[str, Any]]) -> str | None:
    min_area = _layout_area_min(floorplans)
    max_area = _layout_area_max(floorplans)
    if min_area is None or max_area is None:
        return None
    if min_area == max_area:
        return f"{int(min_area) if float(min_area).is_integer() else min_area}㎡"
    return f"{int(min_area) if float(min_area).is_integer() else min_area}-{int(max_area) if float(max_area).is_integer() else max_area}㎡"


def _bd09_to_gcj02_optional(longitude: float | None, latitude: float | None) -> tuple[float | None, float | None]:
    if longitude is None or latitude is None:
        return None, None
    if _prcoords_bd_gcj is None:
        raise RuntimeError("PRCoords is required for BD-09 -> GCJ-02 conversion")
    point = _prcoords_bd_gcj((latitude, longitude))
    return point.lon, point.lat


def _bd09_to_wgs84_optional(longitude: float | None, latitude: float | None) -> tuple[float | None, float | None]:
    if longitude is None or latitude is None:
        return None, None
    if _prcoords_bd_wgs is None:
        raise RuntimeError("PRCoords is required for BD-09 -> WGS-84 conversion")
    point = _prcoords_bd_wgs((latitude, longitude))
    return point.lon, point.lat
