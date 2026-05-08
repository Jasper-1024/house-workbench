from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import (
    ProjectBuilding,
    ProjectBuildingFloorplan,
    ProjectBuildingRoom,
    ProjectBuildingRoomStatusOverride,
    ProjectBuildingSalesRun,
    ProjectFloorplan,
    ProjectFloorplanMobileSupplement,
)


def _normalize_string(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    stripped = value.strip()
    return stripped or None


def _normalize_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _normalize_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(float(value.strip()))
        except ValueError:
            return None
    return None


def _serialize_json_text(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _build_hash_id(prefix: str, *parts: Any) -> str:
    fingerprint = "|".join("" if part is None else str(part) for part in parts)
    digest = hashlib.sha1(fingerprint.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}:{digest}"


def _floor_sort_key(value: str) -> tuple[int, str]:
    normalized = _normalize_string(value) or ""
    try:
        return (0, f"{int(normalized):09d}")
    except ValueError:
        return (1, normalized)


def normalize_room_status_code(
    *,
    status_code: Any,
    status_color: Any = None,
) -> str:
    normalized = (_normalize_string(status_code) or "").lower()
    if normalized in {
        "unsold",
        "available",
        "在售",
        "待售",
        "未售",
        "可售",
    }:
        return "available"
    if normalized in {"sold", "售完", "已售"}:
        return "sold"
    if normalized in {"pending", "locked", "锁定", "已锁定", "认购", "待定"}:
        return "pending"

    color = (_normalize_string(status_color) or "").lower()
    if color in {"#33cc00", "#00cc33", "rgb(51,204,0)"}:
        return "available"
    if color in {"#ff0000", "rgb(255,0,0)"}:
        return "sold"
    if color in {"#ffcc99", "#ff9900", "rgb(255,204,153)"}:
        return "pending"
    return "unknown"


def normalize_manual_room_status_code(status_code: Any) -> str:
    normalized = normalize_room_status_code(status_code=status_code)
    if normalized not in {"available", "sold"}:
        raise ValueError("building-sales edit only supports available and sold statuses")
    return normalized


def build_room_status_color(status_code: Any) -> str | None:
    normalized = normalize_room_status_code(status_code=status_code)
    if normalized == "available":
        return "#33CC00"
    if normalized == "sold":
        return "#FF0000"
    if normalized == "pending":
        return "#FFCC99"
    return None


def build_room_status_override_id(
    *,
    project_id: str,
    building_id: str,
    unit_no: Any,
    floor_no: Any,
    room_no: Any,
    room_label: Any,
) -> str:
    return _build_hash_id(
        f"{project_id}:building-room-status-override",
        project_id,
        building_id,
        _normalize_string(unit_no),
        _normalize_string(floor_no),
        _normalize_string(room_no),
        _normalize_string(room_label),
    )


def build_room_status_override_id_from_room(room: Any) -> str:
    project_id = _normalize_string(getattr(room, "project_id", None))
    building_id = _normalize_string(getattr(room, "building_id", None))
    if not project_id or not building_id:
        raise ValueError("room is missing project_id or building_id")
    return build_room_status_override_id(
        project_id=project_id,
        building_id=building_id,
        unit_no=getattr(room, "unit_no", None),
        floor_no=getattr(room, "floor_no", None),
        room_no=getattr(room, "room_no", None),
        room_label=getattr(room, "room_label", None),
    )


def _find_matching_floorplan(
    session: Session,
    *,
    project_id: str,
    source_hxid: str | None,
    area_sqm: float | None,
) -> tuple[ProjectFloorplan | None, str | None]:
    if source_hxid is not None:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(
                ProjectFloorplan.project_id == project_id,
                ProjectFloorplan.source_hxid == source_hxid,
            )
        )
        if floorplan is not None:
            return floorplan, "hxid"
        floorplan = session.scalar(
            select(ProjectFloorplan)
            .join(
                ProjectFloorplanMobileSupplement,
                ProjectFloorplanMobileSupplement.floorplan_id == ProjectFloorplan.floorplan_id,
            )
            .where(
                ProjectFloorplan.project_id == project_id,
                ProjectFloorplanMobileSupplement.source_hxid == source_hxid,
            )
        )
        if floorplan is not None:
            return floorplan, "mobile_hxid"

    if area_sqm is None:
        return None, None

    candidates = list(
        session.scalars(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == project_id)
        ).all()
    )
    best_match: ProjectFloorplan | None = None
    best_distance: float | None = None
    for candidate in candidates:
        if source_hxid is not None and _normalize_string(candidate.source_hxid) is not None:
            continue
        candidate_area = _normalize_float(candidate.layout_area_sqm)
        if candidate_area is None:
            continue
        distance = abs(candidate_area - area_sqm)
        if best_distance is None or distance < best_distance:
            best_match = candidate
            best_distance = distance
    if best_match is not None and best_distance is not None and best_distance <= 0.5:
        return best_match, "area_fallback"
    return None, None


def _build_building_floorplan_id(
    building_id: str,
    *,
    floorplan_id: str | None,
    source_hxid: str | None,
    area_sqm: float | None,
) -> str:
    return _build_hash_id(
        f"{building_id}:floorplan",
        building_id,
        floorplan_id,
        source_hxid,
        area_sqm,
    )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _select_latest_successful_sales_run(
    session: Session,
    *,
    project_id: str,
) -> ProjectBuildingSalesRun | None:
    sales_runs = list(
        session.scalars(
            select(ProjectBuildingSalesRun).where(ProjectBuildingSalesRun.project_id == project_id)
        ).all()
    )
    successful_runs = [
        sales_run
        for sales_run in sales_runs
        if _normalize_string(sales_run.status) in {"success", "partial"}
    ]
    successful_runs.sort(
        key=lambda item: (_normalize_string(item.capture_time) or "", item.sales_run_id),
        reverse=True,
    )
    return successful_runs[0] if successful_runs else None


def _effective_status_code_for_room(
    room: ProjectBuildingRoom,
    override_by_id: dict[str, ProjectBuildingRoomStatusOverride],
) -> str:
    override = override_by_id.get(build_room_status_override_id_from_room(room))
    if override is not None:
        return normalize_room_status_code(
            status_code=override.status_code,
            status_color=override.status_color,
        )
    return normalize_room_status_code(
        status_code=room.status_code,
        status_color=room.status_color,
    )


def refresh_project_building_sales_projection(
    session: Session,
    *,
    project_id: str,
) -> None:
    session.flush()
    existing_summary_values = {
        summary.building_floorplan_id: (
            _normalize_string(summary.price_text),
            _normalize_string(summary.price_source),
        )
        for summary in session.scalars(
            select(ProjectBuildingFloorplan).where(ProjectBuildingFloorplan.project_id == project_id)
        ).all()
    }
    session.execute(
        delete(ProjectBuildingFloorplan).where(ProjectBuildingFloorplan.project_id == project_id)
    )

    latest_run = _select_latest_successful_sales_run(session, project_id=project_id)
    buildings = list(
        session.scalars(select(ProjectBuilding).where(ProjectBuilding.project_id == project_id)).all()
    )
    if latest_run is None:
        for building in buildings:
            building.sale_state = building.sale_state or "unknown"
        return

    room_snapshots = list(
        session.scalars(
            select(ProjectBuildingRoom).where(ProjectBuildingRoom.sales_run_id == latest_run.sales_run_id)
        ).all()
    )
    override_by_id = {
        item.room_status_override_id: item
        for item in session.scalars(
            select(ProjectBuildingRoomStatusOverride).where(
                ProjectBuildingRoomStatusOverride.project_id == project_id
            )
        ).all()
    }
    floorplans = list(
        session.scalars(select(ProjectFloorplan).where(ProjectFloorplan.project_id == project_id)).all()
    )
    mobile_supplements_by_floorplan_id = {
        supplement.floorplan_id: supplement
        for supplement in session.scalars(
            select(ProjectFloorplanMobileSupplement).where(
                ProjectFloorplanMobileSupplement.project_id == project_id
            )
        ).all()
    }
    floorplans_by_hxid = {
        floorplan.source_hxid: floorplan
        for floorplan in floorplans
        if _normalize_string(floorplan.source_hxid)
    }
    for floorplan in floorplans:
        supplement = mobile_supplements_by_floorplan_id.get(floorplan.floorplan_id)
        source_hxid = _normalize_string(supplement.source_hxid) if supplement is not None else None
        if source_hxid is not None and source_hxid not in floorplans_by_hxid:
            floorplans_by_hxid[source_hxid] = floorplan

    for building in buildings:
        building_rooms = [room for room in room_snapshots if room.building_id == building.building_id]
        grouped: dict[str, dict[str, Any]] = {}
        for room in building_rooms:
            source_hxid = _normalize_string(room.source_hxid)
            matched_floorplan = floorplans_by_hxid.get(source_hxid) if source_hxid else None
            match_method = "hxid" if matched_floorplan is not None and source_hxid else None
            if matched_floorplan is None:
                matched_floorplan, match_method = _find_matching_floorplan(
                    session,
                    project_id=project_id,
                    source_hxid=source_hxid,
                    area_sqm=_normalize_float(room.building_area_sqm),
                )

            summary_id = _build_building_floorplan_id(
                building.building_id,
                floorplan_id=matched_floorplan.floorplan_id if matched_floorplan is not None else None,
                source_hxid=source_hxid,
                area_sqm=_normalize_float(room.building_area_sqm),
            )
            bucket = grouped.setdefault(
                summary_id,
                {
                    "floorplan": matched_floorplan,
                    "source_hxid": source_hxid,
                    "match_method": match_method,
                    "available_room_count": 0,
                    "sold_room_count": 0,
                    "pending_room_count": 0,
                    "unknown_room_count": 0,
                    "available_floors": set(),
                },
            )
            status_code = _effective_status_code_for_room(room, override_by_id)
            if status_code == "available":
                bucket["available_room_count"] += 1
                floor_no = _normalize_string(room.floor_no)
                if floor_no is not None:
                    bucket["available_floors"].add(floor_no)
            elif status_code == "sold":
                bucket["sold_room_count"] += 1
            elif status_code == "pending":
                bucket["pending_room_count"] += 1
            else:
                bucket["unknown_room_count"] += 1

        available_total = 0
        pending_total = 0
        sold_total = 0
        for summary_id, bucket in grouped.items():
            floorplan = bucket["floorplan"]
            preserved_price_text, preserved_price_source = existing_summary_values.get(
                summary_id,
                (None, None),
            )
            summary = ProjectBuildingFloorplan(
                building_floorplan_id=summary_id,
                project_id=project_id,
                building_id=building.building_id,
                floorplan_id=floorplan.floorplan_id if floorplan is not None else None,
                sales_run_id=latest_run.sales_run_id,
                source_hxid=bucket["source_hxid"],
                match_method=bucket["match_method"],
                available_room_count=bucket["available_room_count"],
                sold_room_count=bucket["sold_room_count"],
                pending_room_count=bucket["pending_room_count"],
                unknown_room_count=bucket["unknown_room_count"],
                available_floors_json=_serialize_json_text(
                    sorted(bucket["available_floors"], key=_floor_sort_key)
                ),
                price_text=preserved_price_text,
                price_source=preserved_price_source,
                updated_at=latest_run.capture_time,
            )
            session.add(summary)
            available_total += bucket["available_room_count"]
            pending_total += bucket["pending_room_count"]
            sold_total += bucket["sold_room_count"]

        if available_total > 0:
            building.sale_state = "available"
        elif pending_total > 0:
            building.sale_state = "mixed"
        elif sold_total > 0:
            building.sale_state = "sold_out"
        else:
            building.sale_state = "unknown"


def save_building_sales_edit_session(
    session: Session,
    *,
    project_id: str,
    room_updates: list[dict[str, Any]],
) -> None:
    seen_room_ids: set[str] = set()
    for item in room_updates:
        building_room_id = _normalize_string(item.get("building_room_id"))
        if building_room_id is None:
            raise ValueError("building-sales room update is missing building_room_id")
        if building_room_id in seen_room_ids:
            raise ValueError(f"duplicate building-sales room update for {building_room_id}")
        seen_room_ids.add(building_room_id)

        room = session.scalar(
            select(ProjectBuildingRoom).where(
                ProjectBuildingRoom.project_id == project_id,
                ProjectBuildingRoom.building_room_id == building_room_id,
            )
        )
        if room is None:
            raise LookupError(f"project building room not found: {building_room_id}")

        next_status_code = normalize_manual_room_status_code(item.get("status_code"))
        source_status_code = normalize_room_status_code(
            status_code=room.status_code,
            status_color=room.status_color,
        )
        override_id = build_room_status_override_id_from_room(room)
        override = session.get(ProjectBuildingRoomStatusOverride, override_id)

        if next_status_code == source_status_code:
            if override is not None:
                session.delete(override)
            continue

        if override is None:
            override = ProjectBuildingRoomStatusOverride(
                room_status_override_id=override_id,
                project_id=project_id,
                building_id=room.building_id,
            )
            session.add(override)

        override.unit_no = _normalize_string(room.unit_no)
        override.floor_no = _normalize_string(room.floor_no)
        override.room_no = _normalize_string(room.room_no)
        override.room_label = _normalize_string(room.room_label)
        override.status_code = next_status_code
        override.status_color = build_room_status_color(next_status_code)
        override.source_building_room_id = room.building_room_id
        override.updated_at = _utc_now_iso()

    refresh_project_building_sales_projection(session, project_id=project_id)
