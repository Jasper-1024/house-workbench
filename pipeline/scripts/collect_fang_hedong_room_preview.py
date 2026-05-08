from __future__ import annotations

import argparse
import csv
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse

import requests

from tj_house_pipeline.fang_parsing import (
    parse_fang_fangyuan_overview_html,
    parse_fang_room_matrix_html,
    parse_fang_yfyj_html,
)


NEW_ROOM_PREVIEW_FIELDS = [
    "building_switch_count",
    "project_total_rooms",
    "current_building_unit_count",
    "current_building_household_count",
    "current_building_floor_count",
    "room_count",
    "status_counts",
    "status_color",
    "room_detail_path",
]


@dataclass
class FangBrowserStateClient:
    storage_state_path: Path
    delay_seconds: float
    timeout_seconds: float

    def __post_init__(self) -> None:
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
            self._session.cookies.set(
                cookie["name"],
                cookie["value"],
                domain=cookie["domain"],
                path=cookie.get("path", "/"),
            )
        self._last_request_at = 0.0

    def get(self, url: str, *, referer: str | None = None) -> requests.Response:
        now = time.monotonic()
        elapsed = now - self._last_request_at
        if self._last_request_at and elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

        headers = {"Referer": referer} if referer else {}
        response = self._session.get(url, headers=headers, timeout=self.timeout_seconds)
        response.encoding = response.encoding or "utf-8"
        self._last_request_at = time.monotonic()
        response.raise_for_status()
        return response


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect Fang Hedong room preview matrices.")
    parser.add_argument(
        "--projects-json",
        required=True,
        help="Path to the existing Hedong project list JSON.",
    )
    parser.add_argument(
        "--browser-state",
        required=True,
        help="Path to the saved Fang browser storage state JSON.",
    )
    parser.add_argument(
        "--output-root",
        required=True,
        help="Directory where the new preserved run should be created.",
    )
    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=2.2,
        help="Low-frequency delay between Fang requests.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=30.0,
        help="HTTP timeout for Fang requests.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Optional project limit for a probe run. Use 0 for all projects.",
    )
    return parser.parse_args()


def _extract_dongid_from_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    values = parse_qs(parsed.query).get("dongid", [])
    return str(values[0]).strip() if values else None


def _load_projects(path: Path) -> List[Dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("projects json must be a list")
    return [item for item in raw if isinstance(item, dict)]


def _build_run_dir(output_root: Path) -> Path:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "raw_pages" / "fangyuan_overview").mkdir(parents=True, exist_ok=True)
    (run_dir / "raw_pages" / "fangyuan_preview").mkdir(parents=True, exist_ok=True)
    (run_dir / "parsed").mkdir(parents=True, exist_ok=True)
    return run_dir


def _choose_sample_dongid(
    *,
    project: Dict[str, Any],
    overview: Dict[str, Any],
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
        dongid = str(switch.get("dongid") or "").strip()
        if dongid:
            return dongid, "fangyuan_first_building"

    return None, "missing"


def _write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    fieldnames: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            serialized = {}
            for key, value in row.items():
                if isinstance(value, (dict, list)):
                    serialized[key] = json.dumps(value, ensure_ascii=False)
                else:
                    serialized[key] = value
            writer.writerow(serialized)


def main() -> None:
    args = _parse_args()
    projects_json = Path(args.projects_json).resolve()
    browser_state = Path(args.browser_state).resolve()
    output_root = Path(args.output_root).resolve()

    projects = _load_projects(projects_json)
    if args.limit and args.limit > 0:
        projects = projects[: args.limit]
    run_dir = _build_run_dir(output_root)
    client = FangBrowserStateClient(
        storage_state_path=browser_state,
        delay_seconds=max(args.delay_seconds, 0.0),
        timeout_seconds=max(args.timeout_seconds, 1.0),
    )

    results: List[Dict[str, Any]] = []
    for project in projects:
        newcode = str(project.get("newcode") or "").strip()
        title = str(project.get("title") or "").strip()
        origin_url = str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm").strip()
        overview_url = f"https://tj.newhouse.fang.com/loupan/{newcode}/fangyuan.htm"

        record: Dict[str, Any] = {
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
            overview_response = client.get(overview_url, referer=origin_url)
            overview_path = run_dir / "raw_pages" / "fangyuan_overview" / f"{newcode}.html"
            overview_path.write_text(overview_response.text, encoding="utf-8")
            overview = parse_fang_fangyuan_overview_html(overview_response.text)
            record["fangyuan_overview_status"] = "success"
            record["fangyuan_overview_path"] = str(overview_path)
            record["fangyuan_building_switch_count"] = overview.get("building_switch_count")
            record["fangyuan_total_rooms"] = overview.get("project_total_rooms")
            record["fangyuan_total_rooms_text"] = overview.get("project_total_rooms_text")

            sample_dongid, sample_dongid_source = _choose_sample_dongid(project=project, overview=overview)
            record["sample_dongid"] = sample_dongid
            record["sample_dongid_source"] = sample_dongid_source

            parsed_overview_path = run_dir / "parsed" / f"{newcode}.fangyuan_overview.json"
            parsed_overview_path.write_text(json.dumps(overview, ensure_ascii=False, indent=2), encoding="utf-8")

            if sample_dongid:
                preview_url = f"{overview_url}?dongid={sample_dongid}"
                preview_response = client.get(preview_url, referer=overview_url)
                preview_path = run_dir / "raw_pages" / "fangyuan_preview" / f"{newcode}.{sample_dongid}.html"
                preview_path.write_text(preview_response.text, encoding="utf-8")
                preview = parse_fang_room_matrix_html(preview_response.text, base_url=preview_url)

                record["fangyuan_preview_url"] = preview_url
                record["fangyuan_preview_status"] = "success"
                record["fangyuan_preview_path"] = str(preview_path)
                record["preview_current_building_title"] = preview.get("current_building_title")
                record["preview_current_building_summary_text"] = preview.get("current_building_summary_text")
                record["preview_unit_count"] = preview.get("current_building_unit_count")
                record["preview_household_count"] = preview.get("current_building_household_count")
                record["preview_floor_count"] = preview.get("current_building_floor_count")
                record["preview_visible_floor_labels"] = preview.get("floor_labels")
                record["preview_visible_unit_columns"] = preview.get("unit_columns")
                record["preview_room_count"] = preview.get("room_count")
                record["preview_status_counts"] = preview.get("status_counts")
                first_room = preview.get("room_cells", [None])[0] if preview.get("room_cells") else None
                if isinstance(first_room, dict):
                    record["preview_first_room_number"] = first_room.get("room_number")
                    record["preview_first_room_area_sqm"] = first_room.get("area_sqm")
                    record["preview_first_room_unit_price_yuan_per_sqm"] = first_room.get(
                        "unit_price_yuan_per_sqm"
                    )
                    record["preview_first_room_status"] = first_room.get("sale_status")
                    record["preview_first_room_status_color"] = first_room.get("status_color")
                    record["preview_first_room_detail_path"] = first_room.get("room_detail_path")

                parsed_preview_path = run_dir / "parsed" / f"{newcode}.{sample_dongid}.fangyuan_preview.json"
                parsed_preview_path.write_text(json.dumps(preview, ensure_ascii=False, indent=2), encoding="utf-8")
            else:
                record["fangyuan_preview_status"] = "no_dongid"
        except Exception as error:
            if record["fangyuan_overview_status"] is None:
                record["fangyuan_overview_status"] = f"error:{type(error).__name__}"
            else:
                record["fangyuan_preview_status"] = f"error:{type(error).__name__}"
            record["error"] = str(error)

        results.append(record)

    summary = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "project_count": len(results),
        "overview_success": sum(1 for row in results if row.get("fangyuan_overview_status") == "success"),
        "preview_success": sum(1 for row in results if row.get("fangyuan_preview_status") == "success"),
        "preview_with_rooms": sum(1 for row in results if (row.get("preview_room_count") or 0) > 0),
        "preview_with_total_rooms": sum(1 for row in results if row.get("fangyuan_total_rooms")),
        "preview_with_unit_count": sum(1 for row in results if row.get("preview_unit_count")),
        "preview_with_area": sum(1 for row in results if row.get("preview_first_room_area_sqm") is not None),
        "preview_with_unit_price": sum(
            1 for row in results if row.get("preview_first_room_unit_price_yuan_per_sqm") is not None
        ),
        "sample_dongid_sources": {
            source: sum(1 for row in results if row.get("sample_dongid_source") == source)
            for source in sorted({str(row.get("sample_dongid_source")) for row in results})
        },
        "new_room_preview_fields": NEW_ROOM_PREVIEW_FIELDS,
    }

    json_path = run_dir / "hedong_room_preview_projects.json"
    csv_path = run_dir / "hedong_room_preview_projects.csv"
    summary_path = run_dir / "summary.json"
    json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_csv(csv_path, results)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({"run_dir": str(run_dir), "summary": summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
