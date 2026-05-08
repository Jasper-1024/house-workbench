#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin

from sqlalchemy import func, select
from bs4 import BeautifulSoup


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DATA_PIPELINE_SRC = REPO_ROOT / "pipeline" / "src"
BACKEND_SRC = REPO_ROOT / "app" / "backend" / "src"

for candidate in (str(DATA_PIPELINE_SRC), str(BACKEND_SRC)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from house_pipeline.browser_state import FangBrowserStateClient  # noqa: E402
from house_pipeline.city import resolve_fang_city_slug  # noqa: E402
from house_pipeline.fang_parsing import (  # noqa: E402
    extract_hxid_from_fang_floorplan_url,
    extract_mobile_houseprice_parts,
    parse_fang_fangyuan_overview_html,
    parse_fang_mobile_building_sales_html,
    parse_fang_mobile_floorplan_detail_html,
)
from tj_house_backend.config import BackendSettings, load_settings  # noqa: E402
from tj_house_backend.database import (  # noqa: E402
    create_engine_from_settings,
    create_session_factory,
    initialize_database,
)
from tj_house_backend.demo_import import (  # noqa: E402
    import_demo_dataset,
    import_project_supplements,
    load_demo_records,
)
from tj_house_backend.models import (  # noqa: E402
    Project,
    ProjectBuilding,
    ProjectBuildingRoom,
    ProjectBuildingSalesRun,
    ProjectFloorplan,
)


DEFAULT_OUTPUT_ROOT = (
    REPO_ROOT / "pipeline" / "artifacts" / "tmp_live_runs" / "fang-mobile-project-refresh"
)
DEFAULT_CITY: str | None = None
DEFAULT_ANONYMOUS_OVERVIEW_DELAY_SECONDS = 10.0
DEFAULT_AUTHENTICATED_OVERVIEW_DELAY_SECONDS = 30.0
DEFAULT_PROJECT_DETAIL_DELAY_SECONDS = 10.0
DEFAULT_ANONYMOUS_BUILDING_DELAY_SECONDS = 10.0
DEFAULT_AUTHENTICATED_BUILDING_DELAY_SECONDS = 30.0
DEFAULT_AUTHENTICATED_BUILDING_COOLDOWN_EVERY = 3
DEFAULT_AUTHENTICATED_BUILDING_COOLDOWN_SECONDS = 60.0
DEFAULT_AUTHENTICATED_GUARD_MAX_DIFFERING_ROOMS = 3
DEFAULT_FLOORPLAN_DELAY_SECONDS = 10.0
SALES_MODE_ANONYMOUS = "anonymous"
SALES_MODE_AUTHENTICATED = "authenticated"
STAGE_ENABLED = "enabled"
STAGE_DISABLED = "disabled"
ALIAS_SPLIT_RE = re.compile(r"[、,，;；\n]+")
PROJECT_ID_NEWCODE_RE = re.compile(r"(\d{8,})")
NEWCODE_URL_RE = re.compile(r"/loupan/(\d+)(?:[/?._-]|$)")
HAN_VARIANT_TRANSLATION = str.maketrans(
    {
        "蘭": "兰",
        "雲": "云",
        "峯": "峰",
        "錦": "锦",
        "龍": "龙",
        "悅": "悦",
        "華": "华",
        "璽": "玺",
        "國": "国",
        "潤": "润",
        "灣": "湾",
        "滙": "汇",
        "臺": "台",
        "園": "园",
        "廣": "广",
        "萬": "万",
        "東": "东",
        "號": "号",
        "門": "门",
        "鈺": "钰",
    }
)


@dataclass(frozen=True)
class ResolvedProject:
    project_id: str
    display_name: str
    sale_status: str | None
    fang_url: str | None
    fang_alias: str | None
    marketing_name: str | None
    development_name: str | None
    raw_payload: dict[str, Any]
    from_database: bool


@dataclass(frozen=True)
class RefreshDelayProfile:
    sales_mode: str
    overview_delay_seconds: float
    project_detail_delay_seconds: float
    building_delay_seconds: float
    building_cooldown_every: int
    building_cooldown_seconds: float
    floorplan_delay_seconds: float


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Resolve a Fang-backed project by local name, collect mobile building sales "
            "and floorplan enrichment, then import the supplements into SQLite."
        )
    )
    parser.add_argument("--project", required=True, help="Local project name or project_id.")
    parser.add_argument("--browser-state")
    parser.add_argument("--db-path")
    parser.add_argument("--demo-json-path")
    parser.add_argument("--media-root")
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--city")
    parser.add_argument(
        "--sales-stage",
        choices=[STAGE_ENABLED, STAGE_DISABLED],
        default=STAGE_ENABLED,
    )
    parser.add_argument(
        "--floorplan-stage",
        choices=[STAGE_ENABLED, STAGE_DISABLED],
        default=STAGE_DISABLED,
    )
    parser.add_argument(
        "--sales-mode",
        choices=[SALES_MODE_ANONYMOUS, SALES_MODE_AUTHENTICATED],
        default=SALES_MODE_ANONYMOUS,
    )
    parser.add_argument(
        "--overview-delay-seconds",
        type=float,
        default=None,
        help="Delay for the desktop fangyuan overview request. Default depends on --sales-mode.",
    )
    parser.add_argument(
        "--project-detail-delay-seconds",
        type=float,
        default=DEFAULT_PROJECT_DETAIL_DELAY_SECONDS,
        help=(
            "Delay for the mobile project detail page used to discover floorplan cards. "
            f"Default: {DEFAULT_PROJECT_DETAIL_DELAY_SECONDS}s."
        ),
    )
    parser.add_argument(
        "--building-delay-seconds",
        type=float,
        default=None,
        help="Delay for each building sales page. Default depends on --sales-mode.",
    )
    parser.add_argument(
        "--building-cooldown-every",
        type=int,
        default=None,
        help="Extra building cooldown frequency. Default depends on --sales-mode.",
    )
    parser.add_argument(
        "--building-cooldown-seconds",
        type=float,
        default=None,
        help="Extra building cooldown duration. Default depends on --sales-mode.",
    )
    parser.add_argument(
        "--floorplan-delay-seconds",
        type=float,
        default=DEFAULT_FLOORPLAN_DELAY_SECONDS,
        help=f"Delay for each mobile floorplan detail page. Default: {DEFAULT_FLOORPLAN_DELAY_SECONDS}s.",
    )
    parser.add_argument(
        "--authenticated-guard-max-differing-rooms",
        type=int,
        default=DEFAULT_AUTHENTICATED_GUARD_MAX_DIFFERING_ROOMS,
        help=(
            "When replacing existing anonymous sales data with authenticated results, "
            "allow at most this many differing/missing overlapping rooms before blocking import."
        ),
    )
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    return parser.parse_args(argv)


def _normalize_delay_seconds(value: float | None, *, default: float) -> float:
    if value is None:
        return max(default, 0.0)
    return max(float(value), 0.0)


def _normalize_count(value: int | None, *, default: int) -> int:
    if value is None:
        return max(default, 0)
    return max(int(value), 0)


def resolve_delay_profile(args: argparse.Namespace) -> RefreshDelayProfile:
    overview_default = (
        DEFAULT_ANONYMOUS_OVERVIEW_DELAY_SECONDS
        if args.sales_mode == SALES_MODE_ANONYMOUS
        else DEFAULT_AUTHENTICATED_OVERVIEW_DELAY_SECONDS
    )
    building_default = (
        DEFAULT_ANONYMOUS_BUILDING_DELAY_SECONDS
        if args.sales_mode == SALES_MODE_ANONYMOUS
        else DEFAULT_AUTHENTICATED_BUILDING_DELAY_SECONDS
    )
    building_cooldown_every_default = (
        0
        if args.sales_mode == SALES_MODE_ANONYMOUS
        else DEFAULT_AUTHENTICATED_BUILDING_COOLDOWN_EVERY
    )
    building_cooldown_seconds_default = (
        0.0
        if args.sales_mode == SALES_MODE_ANONYMOUS
        else DEFAULT_AUTHENTICATED_BUILDING_COOLDOWN_SECONDS
    )
    return RefreshDelayProfile(
        sales_mode=args.sales_mode,
        overview_delay_seconds=_normalize_delay_seconds(
            args.overview_delay_seconds,
            default=overview_default,
        ),
        project_detail_delay_seconds=_normalize_delay_seconds(
            args.project_detail_delay_seconds,
            default=DEFAULT_PROJECT_DETAIL_DELAY_SECONDS,
        ),
        building_delay_seconds=_normalize_delay_seconds(
            args.building_delay_seconds,
            default=building_default,
        ),
        building_cooldown_every=_normalize_count(
            args.building_cooldown_every,
            default=building_cooldown_every_default,
        ),
        building_cooldown_seconds=_normalize_delay_seconds(
            args.building_cooldown_seconds,
            default=building_cooldown_seconds_default,
        ),
        floorplan_delay_seconds=_normalize_delay_seconds(
            args.floorplan_delay_seconds,
            default=DEFAULT_FLOORPLAN_DELAY_SECONDS,
        ),
    )


def _normalize_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = _normalize_string(value)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def normalize_match_key(value: Any) -> str:
    text = (_normalize_string(value) or "").translate(HAN_VARIANT_TRANSLATION)
    text = re.sub(r"[\s·|｜/\\()（）\-_,.:：]+", "", text)
    return text.lower()


def _decode_raw_payload(raw_value: Any) -> dict[str, Any]:
    if isinstance(raw_value, dict):
        return raw_value
    if not isinstance(raw_value, str) or not raw_value.strip():
        return {}
    try:
        payload = json.loads(raw_value)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _split_aliases(value: Any) -> list[str]:
    text = _normalize_string(value)
    if text is None:
        return []
    return [item for item in (part.strip() for part in ALIAS_SPLIT_RE.split(text)) if item]


def extract_newcode_from_url(url: str | None) -> str | None:
    match = NEWCODE_URL_RE.search(str(url or ""))
    return match.group(1) if match else None


def build_project_search_candidates(record: dict[str, Any]) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    def append(value: Any) -> None:
        text = _normalize_string(value)
        if text is None:
            return
        key = normalize_match_key(text)
        if not key or key in seen:
            return
        seen.add(key)
        candidates.append(text)

    append(record.get("display_name"))
    append(record.get("project_id"))
    append(record.get("marketing_name"))
    append(record.get("development_name"))
    for alias in _split_aliases(record.get("fang_alias")):
        append(alias)
    return candidates


def _project_row_to_record(project: Project) -> dict[str, Any]:
    return {
        "project_id": project.project_id,
        "display_name": project.display_name,
        "sale_status": project.sale_status,
        "fang_url": project.fang_url,
        "fang_alias": project.fang_alias,
        "marketing_name": project.marketing_name,
        "development_name": project.development_name,
        "raw_payload": _decode_raw_payload(project.raw_payload_json),
        "from_database": True,
    }


def _merge_project_records(
    *,
    session_factory,
    demo_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for record in demo_records:
        project_id = _normalize_string(record.get("project_id"))
        if project_id is None:
            continue
        merged[project_id] = {
            "project_id": project_id,
            "display_name": _normalize_string(record.get("display_name")) or project_id,
            "sale_status": _normalize_string(record.get("sale_status")),
            "fang_url": _normalize_string(record.get("fang_url")),
            "fang_alias": _normalize_string(record.get("fang_alias")),
            "marketing_name": _normalize_string(record.get("marketing_name")),
            "development_name": _normalize_string(record.get("development_name")),
            "raw_payload": record,
            "from_database": False,
        }

    with session_factory() as session:
        for project in session.scalars(select(Project)).all():
            current = merged.setdefault(
                project.project_id,
                {
                    "project_id": project.project_id,
                    "display_name": project.display_name or project.project_id,
                    "raw_payload": {},
                    "from_database": False,
                },
            )
            current.update(
                {
                    "display_name": _normalize_string(project.display_name)
                    or current.get("display_name")
                    or project.project_id,
                    "sale_status": _normalize_string(project.sale_status)
                    or current.get("sale_status")
                    or _normalize_string(_decode_raw_payload(project.raw_payload_json).get("sale_status")),
                    "fang_url": _normalize_string(project.fang_url) or current.get("fang_url"),
                    "fang_alias": _normalize_string(project.fang_alias) or current.get("fang_alias"),
                    "marketing_name": _normalize_string(project.marketing_name)
                    or current.get("marketing_name"),
                    "development_name": _normalize_string(project.development_name)
                    or current.get("development_name"),
                    "raw_payload": _decode_raw_payload(project.raw_payload_json)
                    or current.get("raw_payload")
                    or {},
                    "from_database": True,
                }
            )
    return list(merged.values())


def resolve_project_record(
    query: str,
    *,
    session_factory,
    demo_records: list[dict[str, Any]],
) -> ResolvedProject:
    normalized_query = normalize_match_key(query)
    if not normalized_query:
        raise ValueError("project query is empty")

    records = _merge_project_records(session_factory=session_factory, demo_records=demo_records)
    exact_matches: list[dict[str, Any]] = []
    close_matches: list[dict[str, Any]] = []
    for record in records:
        candidates = build_project_search_candidates(record)
        normalized_candidates = [normalize_match_key(item) for item in candidates]
        if normalized_query in normalized_candidates:
            exact_matches.append(record)
            continue
        if any(
            normalized_query in candidate_key or candidate_key in normalized_query
            for candidate_key in normalized_candidates
            if candidate_key
        ):
            close_matches.append(record)

    matches = exact_matches or close_matches
    if not matches:
        raise ValueError(f"unable to resolve project: {query}")
    if len(matches) > 1:
        suggestions = ", ".join(
            sorted(
                {
                    _normalize_string(item.get("display_name")) or _normalize_string(item.get("project_id")) or "unknown"
                    for item in matches
                }
            )
        )
        raise ValueError(f"ambiguous project query {query}: {suggestions}")

    record = matches[0]
    return ResolvedProject(
        project_id=record["project_id"],
        display_name=record["display_name"],
        sale_status=_normalize_string(record.get("sale_status")),
        fang_url=_normalize_string(record.get("fang_url")),
        fang_alias=_normalize_string(record.get("fang_alias")),
        marketing_name=_normalize_string(record.get("marketing_name")),
        development_name=_normalize_string(record.get("development_name")),
        raw_payload=_decode_raw_payload(record.get("raw_payload")),
        from_database=bool(record.get("from_database")),
    )


def _extract_newcode_from_project(project: ResolvedProject) -> str:
    newcode = extract_newcode_from_url(project.fang_url)
    if newcode:
        return newcode

    raw_fang_url = _normalize_string(project.raw_payload.get("fang_url"))
    newcode = extract_newcode_from_url(raw_fang_url)
    if newcode:
        return newcode

    project_id_match = PROJECT_ID_NEWCODE_RE.search(project.project_id)
    if project_id_match:
        return project_id_match.group(1)
    raise ValueError(f"unable to derive newcode for {project.project_id}")


def _collect_project_city_candidates(
    project: ResolvedProject,
    *,
    raw_payload: dict[str, Any],
    existing_buildings: list[dict[str, Any]],
    raw_floorplans: list[dict[str, Any]],
) -> list[str]:
    candidates: list[str] = []

    def append(value: Any) -> None:
        normalized = _normalize_string(value)
        if normalized is not None:
            candidates.append(normalized)

    append(project.fang_url)
    append(raw_payload.get("fang_url"))
    append(raw_payload.get("origin_url"))
    append(raw_payload.get("detail_url"))
    for building in existing_buildings:
        append(building.get("sales_status_url"))
        append(building.get("page_url"))
        append(building.get("referer_url"))
    for floorplan in raw_floorplans:
        append(floorplan.get("detail_url"))
        append(floorplan.get("mobile_detail_url"))
        append(floorplan.get("detail_page_url"))
    return candidates


def _resolve_project_city_slug(
    project: ResolvedProject,
    *,
    requested_city: str | None,
    raw_payload: dict[str, Any],
    existing_buildings: list[dict[str, Any]],
    raw_floorplans: list[dict[str, Any]],
) -> str:
    resolved = resolve_fang_city_slug(
        *_collect_project_city_candidates(
            project,
            raw_payload=raw_payload,
            existing_buildings=existing_buildings,
            raw_floorplans=raw_floorplans,
        ),
        explicit_city=requested_city,
    )
    if resolved is None:
        raise ValueError(
            "unable to infer Fang city slug for "
            f"{project.project_id}; pass --city explicitly"
        )
    return resolved


def _collect_existing_project_state(
    session_factory,
    project_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    with session_factory() as session:
        project = session.get(Project, project_id)
        if project is None:
            return [], [], {}

        buildings = [
            {
                "building_id": building.building_id,
                "building_name": building.building_name,
                "dongid": building.dongid,
                "source_type": building.source_type,
                "sort_order": building.sort_order,
                "point_longitude_gcj02": building.point_longitude_gcj02,
                "point_latitude_gcj02": building.point_latitude_gcj02,
                "point_source": building.point_source,
                "sales_status_url": building.sales_status_url,
                "sale_state": building.sale_state,
                "status_note": building.status_note,
                "source_note": building.source_note,
                "edit_revision": building.edit_revision,
            }
            for building in session.scalars(
                select(ProjectBuilding)
                .where(ProjectBuilding.project_id == project_id)
                .order_by(ProjectBuilding.sort_order.asc(), ProjectBuilding.building_id.asc())
            ).all()
        ]
        floorplans = [
            {
                "floorplan_id": floorplan.floorplan_id,
                "sort_order": floorplan.sort_order,
                "layout_name": floorplan.layout_name,
                "room_text": floorplan.room_text,
                "layout_area_text": floorplan.layout_area_text,
                "layout_area_sqm": floorplan.layout_area_sqm,
                "source_hxid": floorplan.source_hxid,
                "mobile_detail_url": floorplan.mobile_detail_url,
            }
            for floorplan in session.scalars(
                select(ProjectFloorplan)
                .where(ProjectFloorplan.project_id == project_id)
                .order_by(ProjectFloorplan.sort_order.asc(), ProjectFloorplan.floorplan_id.asc())
            ).all()
        ]
        raw_payload = _decode_raw_payload(project.raw_payload_json)
    return buildings, floorplans, raw_payload


def _collect_existing_latest_sales_project_record(
    session_factory,
    project_id: str,
) -> dict[str, Any] | None:
    with session_factory() as session:
        latest_run = session.scalars(
            select(ProjectBuildingSalesRun)
            .where(ProjectBuildingSalesRun.project_id == project_id)
            .order_by(
                ProjectBuildingSalesRun.capture_time.desc(),
                ProjectBuildingSalesRun.sales_run_id.desc(),
            )
        ).first()
        if latest_run is None:
            return None

        room_rows = list(
            session.scalars(
                select(ProjectBuildingRoom)
                .where(ProjectBuildingRoom.project_id == project_id)
                .where(ProjectBuildingRoom.sales_run_id == latest_run.sales_run_id)
                .order_by(
                    ProjectBuildingRoom.building_id.asc(),
                    ProjectBuildingRoom.unit_no.asc(),
                    ProjectBuildingRoom.floor_no.asc(),
                    ProjectBuildingRoom.room_no.asc(),
                    ProjectBuildingRoom.building_room_id.asc(),
                )
            ).all()
        )

    building_records: dict[str, dict[str, Any]] = {}
    building_order: list[str] = []
    for room in room_rows:
        building_id = _normalize_string(room.building_id)
        if building_id is None:
            continue
        current = building_records.setdefault(
            building_id,
            {
                "building_id": room.building_id,
                "building_name": room.building_name,
                "dongid": room.dongid,
                "rooms": [],
            },
        )
        if building_id not in building_order:
            building_order.append(building_id)
        current["rooms"].append(
            {
                "room_label": room.room_label,
                "unit_no": room.unit_no,
                "floor_no": room.floor_no,
                "room_no": room.room_no,
                "status_code": room.status_code,
                "status_color": room.status_color,
                "building_area_text": room.building_area_text,
                "building_area_sqm": room.building_area_sqm,
                "source_hxid": room.source_hxid,
                "room_detail_url": room.room_detail_url,
                "source_html_path": room.source_html_path,
            }
        )

    return {
        "project_id": project_id,
        "sales_runs": [
            {
                "sales_run_id": latest_run.sales_run_id,
                "source_name": latest_run.source_name,
                "capture_time": latest_run.capture_time,
                "status": latest_run.status,
                "note": latest_run.note,
                "buildings": [building_records[building_id] for building_id in building_order],
            }
        ],
    }


def _normalize_room_status_code(value: Any) -> str | None:
    normalized = (_normalize_string(value) or "").lower()
    if not normalized:
        return None
    if normalized in {"unsold", "available", "在售", "待售", "未售"}:
        return "unsold"
    if normalized in {"sold", "售完", "已售"}:
        return "sold"
    if normalized in {"pending", "locked", "锁定", "已锁定", "认购", "待定", "受理"}:
        return "pending"
    if normalized == "unknown":
        return "unknown"
    return normalized


def _build_room_compare_key(room_record: dict[str, Any]) -> str | None:
    room_detail_url = _normalize_string(room_record.get("room_detail_url"))
    if room_detail_url is not None:
        return f"url|{room_detail_url}"

    dongid = _normalize_string(room_record.get("dongid"))
    unit_no = _normalize_string(room_record.get("unit_no")) or ""
    floor_no = _normalize_string(room_record.get("floor_no"))
    room_no = _normalize_string(room_record.get("room_no"))
    if dongid is not None and floor_no is not None and room_no is not None:
        return "|".join((dongid, unit_no, floor_no, room_no))

    room_label = _normalize_string(room_record.get("room_label"))
    if dongid is not None and room_label is not None:
        return f"{dongid}|label|{room_label}"
    return None


def _index_sales_rooms(project_record: dict[str, Any] | None) -> tuple[dict[str, dict[str, Any]], list[str]]:
    indexed: dict[str, dict[str, Any]] = {}
    duplicate_keys: list[str] = []
    if not isinstance(project_record, dict):
        return indexed, duplicate_keys

    sales_runs = project_record.get("sales_runs")
    if not isinstance(sales_runs, list):
        return indexed, duplicate_keys

    for sales_run in sales_runs:
        if not isinstance(sales_run, dict):
            continue
        for building_record in sales_run.get("buildings", []):
            if not isinstance(building_record, dict):
                continue
            for room_record in building_record.get("rooms", []):
                if not isinstance(room_record, dict):
                    continue
                key = _build_room_compare_key(room_record)
                if key is None:
                    continue
                if key in indexed:
                    duplicate_keys.append(key)
                    continue
                indexed[key] = room_record
    return indexed, duplicate_keys


def _serialize_room_compare_sample(
    key: str,
    room_record: dict[str, Any] | None,
) -> dict[str, Any]:
    payload = room_record or {}
    return {
        "room_key": key,
        "dongid": _normalize_string(payload.get("dongid")),
        "building_name": _normalize_string(payload.get("building_name")),
        "unit_no": _normalize_string(payload.get("unit_no")),
        "floor_no": _normalize_string(payload.get("floor_no")),
        "room_no": _normalize_string(payload.get("room_no")),
        "room_label": _normalize_string(payload.get("room_label")),
        "status_code": _normalize_room_status_code(payload.get("status_code")),
        "source_hxid": _normalize_string(payload.get("source_hxid")),
        "building_area_sqm": _normalize_float(payload.get("building_area_sqm")),
        "room_detail_url": _normalize_string(payload.get("room_detail_url")),
    }


def _build_authenticated_sales_replacement_guard(
    *,
    existing_project_record: dict[str, Any] | None,
    candidate_project_record: dict[str, Any] | None,
    max_differing_rooms: int,
) -> dict[str, Any]:
    normalized_threshold = max(int(max_differing_rooms), 0)
    if not isinstance(candidate_project_record, dict):
        return {
            "enabled": True,
            "action": "not_applicable",
            "reason": "no_candidate_sales_record",
            "max_differing_rooms": normalized_threshold,
        }
    if not isinstance(existing_project_record, dict):
        return {
            "enabled": True,
            "action": "replace",
            "reason": "no_existing_sales_record",
            "max_differing_rooms": normalized_threshold,
        }

    existing_index, existing_duplicates = _index_sales_rooms(existing_project_record)
    candidate_index, candidate_duplicates = _index_sales_rooms(candidate_project_record)
    existing_keys = set(existing_index)
    candidate_keys = set(candidate_index)
    overlap_keys = sorted(existing_keys & candidate_keys)
    existing_only_keys = sorted(existing_keys - candidate_keys)
    candidate_only_keys = sorted(candidate_keys - existing_keys)

    differing_samples: list[dict[str, Any]] = []
    status_mismatch_count = 0
    hxid_mismatch_count = 0
    area_mismatch_count = 0

    for key in overlap_keys:
        existing_room = existing_index[key]
        candidate_room = candidate_index[key]
        mismatch_reasons: list[str] = []

        existing_status = _normalize_room_status_code(existing_room.get("status_code"))
        candidate_status = _normalize_room_status_code(candidate_room.get("status_code"))
        if existing_status != candidate_status:
            status_mismatch_count += 1
            mismatch_reasons.append("status_code")

        existing_hxid = _normalize_string(existing_room.get("source_hxid"))
        candidate_hxid = _normalize_string(candidate_room.get("source_hxid"))
        if (
            existing_hxid is not None
            and candidate_hxid is not None
            and existing_hxid != candidate_hxid
        ):
            hxid_mismatch_count += 1
            mismatch_reasons.append("source_hxid")

        existing_area = _normalize_float(existing_room.get("building_area_sqm"))
        candidate_area = _normalize_float(candidate_room.get("building_area_sqm"))
        if (
            existing_area is not None
            and candidate_area is not None
            and abs(existing_area - candidate_area) > 0.2
        ):
            area_mismatch_count += 1
            mismatch_reasons.append("building_area_sqm")

        if mismatch_reasons:
            differing_samples.append(
                {
                    "room_key": key,
                    "reasons": mismatch_reasons,
                    "existing": _serialize_room_compare_sample(key, existing_room),
                    "candidate": _serialize_room_compare_sample(key, candidate_room),
                }
            )

    existing_only_samples = [
        _serialize_room_compare_sample(key, existing_index[key])
        for key in existing_only_keys[:10]
    ]
    candidate_only_samples = [
        _serialize_room_compare_sample(key, candidate_index[key])
        for key in candidate_only_keys[:10]
    ]

    overlap_mismatch_count = len(differing_samples)
    difference_count_total = overlap_mismatch_count + len(existing_only_keys)
    blocked_reason: str | None = None
    if existing_index and not overlap_keys:
        blocked_reason = "no_overlap_with_existing_rooms"
    elif difference_count_total > normalized_threshold:
        blocked_reason = "too_many_room_differences"

    return {
        "enabled": True,
        "action": "blocked" if blocked_reason is not None else "replace",
        "reason": blocked_reason or "within_allowed_difference_threshold",
        "max_differing_rooms": normalized_threshold,
        "existing_source_name": (
            _normalize_string(existing_project_record.get("sales_runs", [{}])[0].get("source_name"))
            if isinstance(existing_project_record.get("sales_runs"), list)
            and existing_project_record.get("sales_runs")
            else None
        ),
        "candidate_source_name": (
            _normalize_string(candidate_project_record.get("sales_runs", [{}])[0].get("source_name"))
            if isinstance(candidate_project_record.get("sales_runs"), list)
            and candidate_project_record.get("sales_runs")
            else None
        ),
        "existing_room_count": len(existing_keys),
        "candidate_room_count": len(candidate_keys),
        "overlap_room_count": len(overlap_keys),
        "existing_only_room_count": len(existing_only_keys),
        "candidate_only_room_count": len(candidate_only_keys),
        "overlap_mismatch_room_count": overlap_mismatch_count,
        "status_mismatch_count": status_mismatch_count,
        "source_hxid_mismatch_count": hxid_mismatch_count,
        "building_area_mismatch_count": area_mismatch_count,
        "difference_count_total": difference_count_total,
        "existing_duplicate_key_count": len(existing_duplicates),
        "candidate_duplicate_key_count": len(candidate_duplicates),
        "overlap_mismatch_samples": differing_samples[:10],
        "existing_only_samples": existing_only_samples,
        "candidate_only_samples": candidate_only_samples,
    }


def merge_building_targets(
    overview_switches: list[dict[str, Any]],
    existing_buildings: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    existing_by_dongid = {
        _normalize_string(item.get("dongid")): item
        for item in existing_buildings
        if _normalize_string(item.get("dongid"))
    }
    existing_by_name = {
        normalize_match_key(item.get("building_name")): item
        for item in existing_buildings
        if normalize_match_key(item.get("building_name"))
    }

    merged: list[dict[str, Any]] = []
    for index, switch in enumerate(overview_switches):
        if not isinstance(switch, dict):
            continue
        dongid = _normalize_string(switch.get("dongid"))
        building_name = _normalize_string(switch.get("building_name"))
        existing = existing_by_dongid.get(dongid) or existing_by_name.get(
            normalize_match_key(building_name)
        )
        item: dict[str, Any] = {}
        if existing is not None:
            item.update(existing)
        for key, value in switch.items():
            if value is None:
                continue
            item[key] = value
        if building_name is not None:
            item["building_name"] = building_name
        if dongid is not None:
            item["dongid"] = dongid
        item["sort_order"] = index
        merged.append(item)
    return merged


def _merge_floorplan_card_groups(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged_by_hxid: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for group in groups:
        for card in group:
            if not isinstance(card, dict):
                continue
            hxid = _normalize_string(card.get("source_hxid") or card.get("hxid"))
            if hxid is None:
                continue
            current = merged_by_hxid.setdefault(
                hxid,
                {
                    "hxid": hxid,
                    "source_hxid": hxid,
                },
            )
            if hxid not in order:
                order.append(hxid)
            for key, value in card.items():
                if value is None or current.get(key) is not None:
                    continue
                current[key] = value
    return [merged_by_hxid[hxid] for hxid in order]


def _attempt_fangyuan_overview(
    *,
    browser_state_path: Path | None,
    fang_url: str | None,
    city: str,
    newcode: str,
    delay_seconds: float,
    timeout_seconds: float,
) -> tuple[str, dict[str, Any], str | None]:
    overview_url = _build_desktop_fangyuan_url(city=city, newcode=newcode)
    try:
        _, overview = _fetch_fangyuan_overview(
            browser_state_path=browser_state_path,
            fang_url=fang_url,
            city=city,
            newcode=newcode,
            delay_seconds=delay_seconds,
            timeout_seconds=timeout_seconds,
        )
        return overview_url, overview, None
    except Exception as exc:
        return overview_url, {}, str(exc)


def _discover_building_targets_from_mobile_floorplans(
    *,
    browser_state_path: Path | None,
    city: str,
    newcode: str,
    delay_seconds: float,
    timeout_seconds: float,
    existing_buildings: list[dict[str, Any]],
    fetch_html_text: Callable[[str, str | None], str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if fetch_html_text is None:
        client = FangBrowserStateClient(
            storage_state_path=browser_state_path,
            page_delay_seconds=max(delay_seconds, 0.0),
            image_delay_seconds=max(delay_seconds, 0.0),
            timeout_seconds=max(timeout_seconds, 1.0),
        )

        def fetch_html_text(url: str, referer: str | None = None) -> str:
            return client.get_html(url, referer=referer).text

    project_detail_url = _build_mobile_project_detail_url(city=city, newcode=newcode)
    all_floorplans_url = _build_mobile_all_floorplans_url(city=city, newcode=newcode)
    floorplan_list_pages = [
        {"kind": "project_detail", "url": project_detail_url, "referer": project_detail_url},
        {"kind": "all_floorplans", "url": all_floorplans_url, "referer": project_detail_url},
    ]

    page_summaries: list[dict[str, Any]] = []
    discovered_floorplan_groups: list[list[dict[str, Any]]] = []
    for page in floorplan_list_pages:
        url = page["url"]
        try:
            html = fetch_html_text(url, page["referer"])
            cards = _extract_mobile_project_floorplan_cards(html, page_url=url)
            discovered_floorplan_groups.append(cards)
            page_summaries.append(
                {
                    "kind": page["kind"],
                    "url": url,
                    "status": "success",
                    "floorplan_card_count": len(cards),
                }
            )
        except Exception as exc:
            page_summaries.append(
                {
                    "kind": page["kind"],
                    "url": url,
                    "status": "error",
                    "error": str(exc),
                    "floorplan_card_count": 0,
                }
            )

    floorplan_cards = _merge_floorplan_card_groups(*discovered_floorplan_groups)
    discovery_summary: dict[str, Any] = {
        "source": "mobile_floorplan_houseprice_fallback",
        "page_summaries": page_summaries,
        "floorplan_card_count": len(floorplan_cards),
        "probed_floorplans": [],
        "probed_houseprice_pages": [],
    }
    if not floorplan_cards:
        return [], discovery_summary

    direct_building_targets: list[dict[str, Any]] = []
    seen_houseprice_urls: set[str] = set()

    for floorplan in floorplan_cards:
        detail_url = _normalize_string(floorplan.get("detail_url"))
        hxid = _normalize_string(floorplan.get("source_hxid") or floorplan.get("hxid"))
        if detail_url is None:
            continue
        try:
            html = fetch_html_text(detail_url, project_detail_url)
            parsed_detail = parse_fang_mobile_floorplan_detail_html(html, detail_url=detail_url)
        except Exception as exc:
            discovery_summary["probed_floorplans"].append(
                {
                    "hxid": hxid,
                    "detail_url": detail_url,
                    "status": "error",
                    "error": str(exc),
                }
            )
            continue

        houseprice_targets = [
            item
            for item in parsed_detail.get("houseprice_targets", [])
            if isinstance(item, dict) and _normalize_string(item.get("houseprice_url"))
        ]
        discovery_summary["probed_floorplans"].append(
            {
                "hxid": hxid,
                "detail_url": detail_url,
                "status": "success",
                "houseprice_url_count": len(houseprice_targets),
            }
        )
        for houseprice_target in houseprice_targets:
            houseprice_url = _normalize_string(houseprice_target.get("houseprice_url"))
            if houseprice_url is None or houseprice_url in seen_houseprice_urls:
                continue
            seen_houseprice_urls.add(houseprice_url)
            _, discovered_dongid = extract_mobile_houseprice_parts(houseprice_url)
            try:
                houseprice_html = fetch_html_text(houseprice_url, detail_url)
                parsed_houseprice = parse_fang_mobile_building_sales_html(
                    houseprice_html,
                    page_url=houseprice_url,
                )
            except Exception as exc:
                discovery_summary["probed_houseprice_pages"].append(
                    {
                        "page_url": houseprice_url,
                        "dongid": discovered_dongid,
                        "status": "error",
                        "error": str(exc),
                    }
                )
                continue

            building_switches = [
                item
                for item in parsed_houseprice.get("building_switches", [])
                if isinstance(item, dict) and _normalize_string(item.get("dongid"))
            ]
            discovery_summary["probed_houseprice_pages"].append(
                {
                    "page_url": houseprice_url,
                    "dongid": discovered_dongid,
                    "status": "success",
                    "building_switch_count": len(building_switches),
                    "room_count": int(parsed_houseprice.get("room_count") or 0),
                }
            )
            if building_switches:
                resolved_switches = []
                for switch in building_switches:
                    dongid = _normalize_string(switch.get("dongid"))
                    if dongid is None:
                        continue
                    resolved_switches.append(
                        {
                            "building_name": _normalize_string(switch.get("building_name")),
                            "dongid": dongid,
                            "page_url": _build_mobile_houseprice_url(
                                city=city,
                                newcode=newcode,
                                dongid=dongid,
                            ),
                            "referer_url": detail_url,
                        }
                    )
                if resolved_switches:
                    discovery_summary["resolved_from"] = "houseprice_building_switches"
                    return merge_building_targets(resolved_switches, existing_buildings), discovery_summary

            current_dongid = _normalize_string(parsed_houseprice.get("dongid")) or discovered_dongid
            if current_dongid is not None:
                direct_building_targets.append(
                    {
                        "building_name": _normalize_string(parsed_houseprice.get("building_name"))
                        or _normalize_string(houseprice_target.get("building_name")),
                        "dongid": current_dongid,
                        "page_url": houseprice_url,
                        "referer_url": detail_url,
                    }
                )

    if direct_building_targets:
        deduped_targets = merge_building_targets(direct_building_targets, existing_buildings)
        discovery_summary["resolved_from"] = "direct_houseprice_urls"
        return deduped_targets, discovery_summary
    return [], discovery_summary


def build_floorplan_targets(
    *,
    sales_project_record: dict[str, Any],
    existing_floorplans: list[dict[str, Any]],
    raw_floorplans: list[dict[str, Any]],
    project_page_floorplans: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    target_order: list[str] = []
    metadata_by_hxid: dict[str, dict[str, Any]] = {}

    def append_hxid(hxid: str | None, payload: dict[str, Any] | None = None) -> None:
        normalized_hxid = _normalize_string(hxid)
        if normalized_hxid is None:
            return
        if normalized_hxid not in metadata_by_hxid:
            metadata_by_hxid[normalized_hxid] = {
                "hxid": normalized_hxid,
                "source_hxid": normalized_hxid,
            }
        if payload:
            for key in (
                "layout_name",
                "room_text",
                "layout_area_text",
                "layout_area_sqm",
                "mobile_detail_url",
                "detail_url",
                "sort_order",
            ):
                if payload.get(key) is None or metadata_by_hxid[normalized_hxid].get(key) is not None:
                    continue
                metadata_by_hxid[normalized_hxid][key] = payload.get(key)
        if normalized_hxid not in target_order:
            target_order.append(normalized_hxid)

    for floorplan in existing_floorplans:
        append_hxid(floorplan.get("source_hxid"), floorplan)

    for raw_floorplan in raw_floorplans:
        append_hxid(raw_floorplan.get("source_hxid") or raw_floorplan.get("hxid"), raw_floorplan)

    for project_page_floorplan in project_page_floorplans or []:
        append_hxid(
            project_page_floorplan.get("source_hxid") or project_page_floorplan.get("hxid"),
            project_page_floorplan,
        )

    sales_runs = sales_project_record.get("sales_runs")
    if isinstance(sales_runs, list):
        for sales_run in sales_runs:
            if not isinstance(sales_run, dict):
                continue
            for building_record in sales_run.get("buildings", []):
                if not isinstance(building_record, dict):
                    continue
                for room_record in building_record.get("rooms", []):
                    if not isinstance(room_record, dict):
                        continue
                    append_hxid(
                        room_record.get("source_hxid") or room_record.get("hxid"),
                        {
                            "layout_area_sqm": room_record.get("building_area_sqm"),
                            "layout_area_text": room_record.get("building_area_text"),
                        },
                    )

    return [metadata_by_hxid[hxid] for hxid in target_order]


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _emit_summary(run_dir: Path, payload: dict[str, Any]) -> None:
    _write_json(run_dir / "summary.json", payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _repo_relative_string(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path.resolve())


def _resolve_path(value: str) -> Path:
    candidate = Path(value).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()
    return (REPO_ROOT / candidate).resolve()


def _resolve_optional_path(value: str | None) -> Path | None:
    normalized = _normalize_string(value)
    if normalized is None:
        return None
    return _resolve_path(normalized)


def _stage_enabled(value: str) -> bool:
    return value == STAGE_ENABLED


def _validate_args(args: argparse.Namespace) -> None:
    sales_stage_enabled = _stage_enabled(args.sales_stage)
    floorplan_stage_enabled = _stage_enabled(args.floorplan_stage)
    if not sales_stage_enabled and not floorplan_stage_enabled:
        raise ValueError("at least one stage must be enabled")
    if args.sales_mode == SALES_MODE_AUTHENTICATED and _normalize_string(args.browser_state) is None:
        raise ValueError("authenticated sales-mode requires --browser-state")


def _run_json_command(command: list[str], *, env: dict[str, str]) -> dict[str, Any]:
    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\n"
            f"stderr:\n{completed.stderr}"
        )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"command did not return json: {' '.join(command)}\nstdout:\n{completed.stdout}"
        ) from exc
    if not isinstance(payload, dict):
        raise RuntimeError(f"unexpected json payload from {' '.join(command)}")
    return payload


def _fetch_fangyuan_overview(
    *,
    browser_state_path: Path | None,
    fang_url: str | None,
    city: str,
    newcode: str,
    delay_seconds: float,
    timeout_seconds: float,
) -> tuple[str, dict[str, Any]]:
    overview_url = _build_desktop_fangyuan_url(city=city, newcode=newcode)
    client = FangBrowserStateClient(
        storage_state_path=browser_state_path,
        page_delay_seconds=max(delay_seconds, 0.0),
        image_delay_seconds=max(delay_seconds, 0.0),
        timeout_seconds=max(timeout_seconds, 1.0),
    )
    response = client.get_html(overview_url, referer=fang_url or overview_url)
    return overview_url, parse_fang_fangyuan_overview_html(response.text)


def _build_desktop_fangyuan_url(*, city: str, newcode: str) -> str:
    return f"https://{city}.newhouse.fang.com/loupan/{newcode}/fangyuan.htm"


def _build_mobile_project_detail_url(*, city: str, newcode: str) -> str:
    return f"https://m.fang.com/xf/{city}/{newcode}.html"


def _build_mobile_all_floorplans_url(*, city: str, newcode: str) -> str:
    return f"https://m.fang.com/xf/{city}/{newcode}/allhuxing.html"


def _build_mobile_houseprice_url(*, city: str, newcode: str, dongid: str) -> str:
    return f"https://m.fang.com/xf/business/houseprice/{city}/{newcode}/{dongid}/"


def _absolute_url(url: str | None, base_url: str | None = None) -> str | None:
    normalized = _normalize_string(url)
    if normalized is None:
        return None
    if normalized.startswith("//"):
        return f"https:{normalized}"
    if normalized.startswith(("http://", "https://")):
        return normalized
    if base_url:
        return urljoin(base_url, normalized)
    if normalized.startswith("/"):
        return f"https://m.fang.com{normalized}"
    return normalized


def _extract_mobile_project_floorplan_cards(
    html: str,
    *,
    page_url: str | None = None,
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    cards_by_hxid: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    for anchor in soup.select("a[href], a[data-href]"):
        detail_url = _absolute_url(
            _normalize_string(anchor.get("data-href")) or _normalize_string(anchor.get("href")),
            page_url,
        )
        hxid = _normalize_string(anchor.get("data-hxid")) or extract_hxid_from_fang_floorplan_url(
            detail_url
        )
        if hxid is None or detail_url is None:
            continue

        current = cards_by_hxid.setdefault(
            hxid,
            {
                "hxid": hxid,
                "source_hxid": hxid,
                "detail_url": detail_url,
                "room_text": None,
                "layout_area_text": None,
                "layout_area_sqm": None,
                "sale_status": None,
                "price_reference_text": None,
            },
        )
        if hxid not in order:
            order.append(hxid)

        sale_status = _normalize_string(
            anchor.select_one(".tag").get_text(" ", strip=True) if anchor.select_one(".tag") else None
        )
        room_text = _normalize_string(
            anchor.select_one(".hx-int").get_text(" ", strip=True)
            if anchor.select_one(".hx-int")
            else (
                anchor.select_one("h2 span").get_text(" ", strip=True)
                if anchor.select_one("h2 span")
                else None
            )
        )
        if room_text is not None and sale_status is not None:
            room_text = _normalize_string(room_text.replace(sale_status, " "))

        area_text = _normalize_string(
            anchor.select_one(".hx-mj span").get_text(" ", strip=True)
            if anchor.select_one(".hx-mj span")
            else None
        )
        price_text = _normalize_string(
            anchor.select_one(".price").get_text(" ", strip=True)
            if anchor.select_one(".price")
            else (
                anchor.select_one(".h-price").get_text(" ", strip=True)
                if anchor.select_one(".h-price")
                else None
            )
        )
        paragraph_texts = [
            _normalize_string(node.get_text(" ", strip=True))
            for node in anchor.select("p")
            if _normalize_string(node.get_text(" ", strip=True))
        ]
        if area_text is None:
            area_text = next((text for text in paragraph_texts if "㎡" in text), None)
        layout_name = _normalize_string(
            anchor.select_one("p.text_js").get_text(" ", strip=True)
            if anchor.select_one("p.text_js")
            else None
        )
        if layout_name is None:
            layout_name = next(
                (
                    text
                    for text in paragraph_texts
                    if "㎡" not in text and "元/" not in text and "万/" not in text
                ),
                None,
            )

        if room_text is not None:
            current["room_text"] = room_text
        if sale_status is not None:
            current["sale_status"] = sale_status
        if area_text is not None:
            current["layout_area_text"] = area_text
            normalized_area = area_text.replace("㎡", "").strip()
            if normalized_area.replace(".", "", 1).isdigit():
                current["layout_area_sqm"] = float(normalized_area)
        if price_text is not None:
            current["price_reference_text"] = price_text
        if layout_name is not None:
            current["layout_name"] = layout_name

    return [cards_by_hxid[hxid] for hxid in order]


def _fetch_mobile_project_floorplans(
    *,
    browser_state_path: Path | None,
    city: str,
    newcode: str,
    delay_seconds: float,
    timeout_seconds: float,
) -> tuple[str, list[dict[str, Any]]]:
    detail_url = f"https://m.fang.com/xf/{city}/{newcode}.html"
    client = FangBrowserStateClient(
        storage_state_path=browser_state_path,
        page_delay_seconds=max(delay_seconds, 0.0),
        image_delay_seconds=max(delay_seconds, 0.0),
        timeout_seconds=max(timeout_seconds, 1.0),
    )
    response = client.get_html(detail_url, referer=detail_url)
    return detail_url, _extract_mobile_project_floorplan_cards(response.text, page_url=detail_url)


def _ensure_base_project_present(
    *,
    settings: BackendSettings,
    engine,
    session_factory,
    project_id: str,
) -> dict[str, Any] | None:
    with session_factory() as session:
        if session.get(Project, project_id) is not None:
            return None

    return import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        boundary_alias_json_path=settings.boundary_alias_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    ).to_dict()


def _collect_post_import_summary(
    *,
    session_factory,
    project_id: str,
) -> dict[str, Any]:
    with session_factory() as session:
        project = session.get(Project, project_id)
        display_name = project.display_name if project is not None else None
        latest_run = session.scalars(
            select(ProjectBuildingSalesRun)
            .where(ProjectBuildingSalesRun.project_id == project_id)
            .order_by(
                ProjectBuildingSalesRun.capture_time.desc(),
                ProjectBuildingSalesRun.sales_run_id.desc(),
            )
        ).first()
        building_count = (
            session.scalar(
                select(func.count()).select_from(ProjectBuilding).where(ProjectBuilding.project_id == project_id)
            )
            or 0
        )
        room_count = (
            session.scalar(
                select(func.count())
                .select_from(ProjectBuildingRoom)
                .where(ProjectBuildingRoom.project_id == project_id)
                .where(
                    ProjectBuildingRoom.sales_run_id
                    == (latest_run.sales_run_id if latest_run is not None else "")
                )
            )
            or 0
        )
        floorplan_count = (
            session.scalar(
                select(func.count()).select_from(ProjectFloorplan).where(ProjectFloorplan.project_id == project_id)
            )
            or 0
        )
        floorplan_hxids = [
            item
            for item in session.scalars(
                select(ProjectFloorplan.source_hxid)
                .where(ProjectFloorplan.project_id == project_id)
                .order_by(ProjectFloorplan.sort_order.asc(), ProjectFloorplan.floorplan_id.asc())
            ).all()
            if _normalize_string(item)
        ]
        status_rows = session.execute(
            select(
                ProjectBuildingRoom.status_code,
                func.count(),
            )
            .where(ProjectBuildingRoom.project_id == project_id)
            .where(
                ProjectBuildingRoom.sales_run_id
                == (latest_run.sales_run_id if latest_run is not None else "")
            )
            .group_by(ProjectBuildingRoom.status_code)
        ).all()

    return {
        "project_id": project_id,
        "display_name": display_name,
        "latest_sales_run_id": latest_run.sales_run_id if latest_run is not None else None,
        "latest_capture_time": latest_run.capture_time if latest_run is not None else None,
        "building_count": int(building_count),
        "room_count": int(room_count),
        "floorplan_count": int(floorplan_count),
        "floorplan_hxids": floorplan_hxids,
        "room_status_counts": {(_normalize_string(key) or "unknown"): int(value) for key, value in status_rows},
    }


def _build_skipped_collector_summary(
    *,
    collector: str,
    reason: str,
    note: str,
) -> dict[str, Any]:
    return {
        "collector": collector,
        "status": "skipped",
        "skip_reason": reason,
        "note": note,
    }


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    _validate_args(args)
    delay_profile = resolve_delay_profile(args)
    sales_stage_enabled = _stage_enabled(args.sales_stage)
    floorplan_stage_enabled = _stage_enabled(args.floorplan_stage)
    settings = load_settings().with_overrides(
        database_path=args.db_path if args.db_path else None,
        demo_json_path=args.demo_json_path if args.demo_json_path else None,
        media_root=args.media_root if args.media_root else None,
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    initialize_database(engine, settings.database_path)

    demo_records = load_demo_records(settings.demo_json_path)
    project = resolve_project_record(
        args.project,
        session_factory=session_factory,
        demo_records=demo_records,
    )
    bootstrap_summary = _ensure_base_project_present(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        project_id=project.project_id,
    )
    existing_buildings, existing_floorplans, raw_payload = _collect_existing_project_state(
        session_factory,
        project.project_id,
    )

    newcode = _extract_newcode_from_project(project)
    raw_floorplans = []
    raw_media = raw_payload.get("media")
    if isinstance(raw_media, dict) and isinstance(raw_media.get("floorplans"), list):
        raw_floorplans = [item for item in raw_media["floorplans"] if isinstance(item, dict)]
    resolved_city = _resolve_project_city_slug(
        project,
        requested_city=args.city,
        raw_payload=raw_payload,
        existing_buildings=existing_buildings,
        raw_floorplans=raw_floorplans,
    )

    existing_sales_project_record = _collect_existing_latest_sales_project_record(
        session_factory,
        project.project_id,
    )
    browser_state_path = _resolve_optional_path(args.browser_state)
    sales_browser_state_path = (
        browser_state_path
        if sales_stage_enabled and delay_profile.sales_mode == SALES_MODE_AUTHENTICATED
        else None
    )
    floorplan_browser_state_path = (
        browser_state_path
        if floorplan_stage_enabled and delay_profile.sales_mode == SALES_MODE_AUTHENTICATED
        else None
    )
    output_root = Path(args.output_root).expanduser().resolve()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = output_root / project.project_id / run_id
    targets_dir = run_dir / "targets"
    targets_dir.mkdir(parents=True, exist_ok=True)
    project_payload = {
        "project_id": project.project_id,
        "display_name": project.display_name,
        "sale_status": project.sale_status,
        "fang_url": project.fang_url,
        "newcode": newcode,
        "city": resolved_city,
        "resolved_from_database": project.from_database,
    }
    stage_switches = {
        "sales_stage": args.sales_stage,
        "floorplan_stage": args.floorplan_stage,
        "sales_mode": delay_profile.sales_mode,
    }
    request_delays = {
        "overview_delay_seconds": delay_profile.overview_delay_seconds,
        "project_detail_delay_seconds": delay_profile.project_detail_delay_seconds,
        "building_delay_seconds": delay_profile.building_delay_seconds,
        "building_cooldown_every": delay_profile.building_cooldown_every,
        "building_cooldown_seconds": delay_profile.building_cooldown_seconds,
        "floorplan_delay_seconds": delay_profile.floorplan_delay_seconds,
    }

    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [
            str(DATA_PIPELINE_SRC),
            str(BACKEND_SRC),
            env.get("PYTHONPATH", ""),
        ]
    ).rstrip(os.pathsep)
    overview_url: str | None = None
    overview: dict[str, Any] = {}
    overview_error: str | None = None
    building_switches: list[dict[str, Any]] = []
    building_discovery: dict[str, Any] = {
        "source": "stage_disabled" if not sales_stage_enabled else "uninitialized",
        "building_count": len(existing_buildings),
    }
    building_targets: list[dict[str, Any]] = []
    building_targets_path: Path | None = None
    building_sales_projects_path: Path | None = None
    sales_replacement_guard: dict[str, Any] | None = None
    sales_replacement_guard_path: Path | None = None
    sales_project_record = existing_sales_project_record or {
        "project_id": project.project_id,
        "sales_runs": [],
    }

    if sales_stage_enabled:
        overview_url, overview, overview_error = _attempt_fangyuan_overview(
            browser_state_path=sales_browser_state_path,
            fang_url=project.fang_url,
            city=resolved_city,
            newcode=newcode,
            delay_seconds=delay_profile.overview_delay_seconds,
            timeout_seconds=args.timeout_seconds,
        )
        building_switches = [
            item
            for item in overview.get("building_switches", [])
            if isinstance(item, dict) and _normalize_string(item.get("dongid"))
        ]
        if building_switches:
            building_targets = merge_building_targets(building_switches, existing_buildings)
            building_discovery = {
                "source": "fangyuan_overview",
                "building_switch_count": len(building_switches),
            }
        elif existing_buildings:
            building_targets = existing_buildings
            building_discovery = {
                "source": "existing_buildings",
                "building_count": len(existing_buildings),
            }
        else:
            building_targets, building_discovery = _discover_building_targets_from_mobile_floorplans(
                browser_state_path=sales_browser_state_path,
                city=resolved_city,
                newcode=newcode,
                delay_seconds=delay_profile.project_detail_delay_seconds,
                timeout_seconds=args.timeout_seconds,
                existing_buildings=existing_buildings,
            )

        if not building_targets:
            building_sales_summary = _build_skipped_collector_summary(
                collector="fang-mobile-building-sales",
                reason="no_building_targets",
                note="No discoverable building sales targets for this project.",
            )
        else:
            building_targets_payload = [
                {
                    "project_id": project.project_id,
                    "newcode": newcode,
                    "buildings": building_targets,
                }
            ]
            building_targets_path = targets_dir / "building-sales.targets.json"
            _write_json(building_targets_path, building_targets_payload)

            building_sales_command = [
                sys.executable,
                str(REPO_ROOT / "pipeline" / "scripts" / "collect_fang_mobile_building_sales.py"),
                "--targets-json",
                str(building_targets_path),
                "--output-root",
                str(run_dir / "building-sales"),
                "--city",
                resolved_city,
                "--request-mode",
                delay_profile.sales_mode,
                "--delay-seconds",
                str(delay_profile.building_delay_seconds),
                "--building-cooldown-every",
                str(delay_profile.building_cooldown_every),
                "--building-cooldown-seconds",
                str(delay_profile.building_cooldown_seconds),
                "--timeout-seconds",
                str(args.timeout_seconds),
            ]
            if sales_browser_state_path is not None:
                building_sales_command.extend(["--browser-state", str(sales_browser_state_path)])
            building_sales_summary = _run_json_command(building_sales_command, env=env)

            building_sales_room_count = int(building_sales_summary.get("room_count") or 0)
            if building_sales_room_count > 0:
                building_sales_projects_path = _resolve_path(
                    str(building_sales_summary["projects_json_path"])
                )
                building_sales_projects = json.loads(
                    building_sales_projects_path.read_text(encoding="utf-8")
                )
                collector_sales_project_record = next(
                    (
                        item
                        for item in building_sales_projects
                        if isinstance(item, dict) and item.get("project_id") == project.project_id
                    ),
                    None,
                )
                if not isinstance(collector_sales_project_record, dict):
                    raise ValueError(f"sales collector did not return project {project.project_id}")
                sales_project_record = collector_sales_project_record
                if delay_profile.sales_mode == SALES_MODE_AUTHENTICATED:
                    sales_replacement_guard = _build_authenticated_sales_replacement_guard(
                        existing_project_record=existing_sales_project_record,
                        candidate_project_record=collector_sales_project_record,
                        max_differing_rooms=args.authenticated_guard_max_differing_rooms,
                    )
                    sales_replacement_guard_path = run_dir / "comparison" / "sales-replacement-guard.json"
                    _write_json(sales_replacement_guard_path, sales_replacement_guard)
    else:
        building_sales_summary = _build_skipped_collector_summary(
            collector="fang-mobile-building-sales",
            reason="stage_disabled",
            note="Building-sales collection is disabled for this run.",
        )

    mobile_project_detail_url: str | None = None
    project_page_floorplans: list[dict[str, Any]] = []
    floorplan_targets: list[dict[str, Any]] = []
    floorplan_targets_path: Path | None = None
    floorplan_enrichment_projects_path: Path | None = None
    if not floorplan_stage_enabled:
        floorplan_enrichment_summary = _build_skipped_collector_summary(
            collector="fang-mobile-floorplan-enrichment",
            reason="stage_disabled",
            note="Floorplan enrichment is disabled for this run.",
        )
    else:
        mobile_project_detail_url, project_page_floorplans = _fetch_mobile_project_floorplans(
            browser_state_path=floorplan_browser_state_path,
            city=resolved_city,
            newcode=newcode,
            delay_seconds=delay_profile.project_detail_delay_seconds,
            timeout_seconds=args.timeout_seconds,
        )
        floorplan_targets = build_floorplan_targets(
            sales_project_record=sales_project_record,
            existing_floorplans=existing_floorplans,
            raw_floorplans=raw_floorplans,
            project_page_floorplans=project_page_floorplans,
        )
        if not floorplan_targets:
            floorplan_enrichment_summary = _build_skipped_collector_summary(
                collector="fang-mobile-floorplan-enrichment",
                reason="no_floorplan_targets",
                note="No mobile floorplan hxid targets were discoverable for this project.",
            )
        else:
            floorplan_targets_payload = [
                {
                    "project_id": project.project_id,
                    "newcode": newcode,
                    "floorplans": floorplan_targets,
                }
            ]
            floorplan_targets_path = targets_dir / "floorplan-enrichment.targets.json"
            _write_json(floorplan_targets_path, floorplan_targets_payload)

            floorplan_command = [
                sys.executable,
                str(REPO_ROOT / "pipeline" / "scripts" / "collect_fang_mobile_floorplan_enrichment.py"),
                "--targets-json",
                str(floorplan_targets_path),
                "--output-root",
                str(run_dir / "floorplan-enrichment"),
                "--city",
                resolved_city,
                "--request-mode",
                delay_profile.sales_mode,
                "--delay-seconds",
                str(delay_profile.floorplan_delay_seconds),
                "--timeout-seconds",
                str(args.timeout_seconds),
            ]
            if floorplan_browser_state_path is not None:
                floorplan_command.extend(["--browser-state", str(floorplan_browser_state_path)])
            floorplan_enrichment_summary = _run_json_command(
                floorplan_command,
                env=env,
            )
            if int(floorplan_enrichment_summary.get("floorplan_count") or 0) > 0:
                floorplan_enrichment_projects_path = _resolve_path(
                    str(floorplan_enrichment_summary["projects_json_path"])
                )
            else:
                floorplan_enrichment_summary = _build_skipped_collector_summary(
                    collector="fang-mobile-floorplan-enrichment",
                    reason="no_floorplan_results",
                    note="The mobile floorplan collector completed but returned no floorplan records.",
                )
    guard_blocked = bool(
        isinstance(sales_replacement_guard, dict)
        and sales_replacement_guard.get("action") == "blocked"
    )
    import_summary = None
    if (
        not guard_blocked
        and (building_sales_projects_path is not None or floorplan_enrichment_projects_path is not None)
    ):
        import_summary = import_project_supplements(
            engine=engine,
            session_factory=session_factory,
            database_path=settings.database_path,
            building_sales_json_path=building_sales_projects_path,
            floorplan_enrichment_json_path=floorplan_enrichment_projects_path,
            media_root=settings.media_root,
        ).to_dict()

    imported_any = building_sales_projects_path is not None or floorplan_enrichment_projects_path is not None
    final_status = "success"
    if guard_blocked:
        final_status = "error"
    elif not imported_any:
        final_status = "skipped"
    elif floorplan_stage_enabled and floorplan_enrichment_projects_path is None:
        final_status = "partial"
    elif sales_stage_enabled and building_sales_projects_path is None:
        final_status = "partial"

    final_summary = {
        "status": final_status,
        "project": project_payload,
        "bootstrap_summary": bootstrap_summary,
        "overview": {
            "fangyuan_url": overview_url,
            "building_switch_count": len(building_switches),
            "error": overview_error,
        },
        "building_discovery": building_discovery,
        "stage_switches": stage_switches,
        "request_delays": request_delays,
        "mobile_project_detail": (
            {
                "detail_url": mobile_project_detail_url,
                "floorplan_card_count": len(project_page_floorplans),
            }
            if mobile_project_detail_url is not None
            else None
        ),
        "targets": {
            "building_targets_path": (
                _repo_relative_string(building_targets_path)
                if building_targets_path is not None
                else None
            ),
            "building_target_count": len(building_targets),
            "floorplan_targets_path": (
                _repo_relative_string(floorplan_targets_path)
                if floorplan_targets_path is not None
                else None
            ),
            "floorplan_target_count": len(floorplan_targets),
        },
        "collectors": {
            "building_sales": building_sales_summary,
            "floorplan_enrichment": floorplan_enrichment_summary,
        },
        "sales_replacement_guard": sales_replacement_guard,
        "sales_replacement_guard_path": (
            _repo_relative_string(sales_replacement_guard_path)
            if sales_replacement_guard_path is not None
            else None
        ),
        "import": import_summary,
        "post_import": _collect_post_import_summary(
            session_factory=session_factory,
            project_id=project.project_id,
        ),
    }
    _emit_summary(run_dir, final_summary)


if __name__ == "__main__":
    main()
