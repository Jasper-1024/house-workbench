from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session, selectinload

from .boundary_geometry import (
    boundary_geometry_matches,
    build_boundary_geometry_hash,
    canonicalize_boundary_geometry,
)
from .coordinates import gcj02_to_wgs84
from .metro_commute import (
    LEGACY_TRANSIT_TARGET_CODE_BY_LABEL,
    LEGACY_TRANSIT_TARGET_LABEL_BY_CODE,
    build_metro_commute_compatibility_fields,
    normalize_metro_commute_targets,
    normalize_target_code,
    resolve_metro_commute_targets,
)
from .models import (
    Development,
    ManualOverride,
    Permit,
    Project,
    ProjectBoundary,
    ProjectBoundaryCandidate,
    ProjectBoundaryOverride,
    ProjectBuilding,
    ProjectBuildingFloorplan,
    ProjectPointCandidate,
    ProjectPointOverride,
    SourceValue,
)
from .projection import build_project_from_normalized

POINT_OVERRIDE_FIELDS = (
    "longitude",
    "latitude",
    "longitude_wgs84",
    "latitude_wgs84",
    "longitude_gcj02",
    "latitude_gcj02",
    "coordinate_system",
    "coordinate_status",
    "coordinate_source",
)

BOUNDARY_OVERRIDE_FIELDS = (
    "display_name",
    "query",
    "boundary_type",
    "source",
    "source_detail",
    "confidence",
    "captured_at",
    "source_artifact_path",
    "notes_json",
    "geometry_gcj02_json",
    "geometry_wgs84_json",
    "geometry_bd09ll_json",
    "geometry_bd_mercator_json",
)

EDITABLE_PROJECT_FIELDS = (
    "display_name",
    "fang_alias",
    "district",
    "address",
    "sale_status",
    "price_unit_text",
    "price_total_text",
    "finish_date",
    "house_type_text",
    "area_range_text",
    "metro_station_name",
    "metro_walking_distance_meters",
    "metro_commute_targets",
    "metro_commute_hub_code",
    "metro_commute_minutes",
)
NUMERIC_EDITABLE_PROJECT_FIELDS = (
    "metro_walking_distance_meters",
    "metro_commute_minutes",
)

CANDIDATE_REVIEW_PENDING = "pending"
CANDIDATE_REVIEW_ACCEPTED = "accepted"
CANDIDATE_REVIEW_REJECTED = "rejected"

OVERRIDE_SOURCE_CANDIDATE_ACCEPT = "candidate_accept"
OVERRIDE_SOURCE_MANUAL_DRAG = "manual_drag"
BOUNDARY_OVERRIDE_SOURCE_CANDIDATE_SELECT = "candidate_select"
BOUNDARY_OVERRIDE_SOURCE_MANUAL_DRAFT = "manual_boundary_draft"
BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR = "manual_boundary_clear"
LOCAL_PROJECT_CREATE_DISPLAY_NAME = "待命名小区"
LOCAL_PROJECT_CREATE_SOURCE = "local_project_editor_map_create"
LOCAL_PROJECT_CREATE_STATUS = "local_manual_seed"
LOCAL_PROJECT_CREATE_MATCH_BASIS = "manually_created_from_map_context_menu"
LOCAL_PROJECT_CREATE_SOURCE_MAIN = "local_manual_create"
MANUAL_BUILDING_POINT_SOURCE = "local_project_editor_manual_drag"
MANUAL_BUILDING_SOURCE_TYPE = "local_project_editor_manual_add"


@dataclass(frozen=True)
class ProjectBoundaryCandidateGroup:
    group_id: str
    geometry_hash: str | None
    representative: ProjectBoundaryCandidate
    members: list[ProjectBoundaryCandidate]
    selected: bool
    effective: bool
    source_backed: bool
    source_candidate_id: str | None


@dataclass(frozen=True)
class ProjectEditBundle:
    project: Project
    source_project: Development
    source_effective_project: Project
    source_boundary: ProjectBoundary | None
    effective_boundary: ProjectBoundary | ProjectBoundaryOverride | None
    boundary_override: ProjectBoundaryOverride | None
    boundary_candidates: list[ProjectBoundaryCandidate]
    boundary_candidate_groups: list[ProjectBoundaryCandidateGroup]
    boundary_draft: ProjectBoundaryOverride | None
    selected_boundary_group_id: str | None
    selected_boundary_candidate_id: str | None


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _decode_json_text(raw_value: str | None) -> dict[str, Any] | None:
    if not raw_value:
        return None
    try:
        payload = json.loads(raw_value)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _load_json_object_records(path: Path | None, *, label: str) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError(f"{label} input must contain a JSON list")

    records: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError(f"{label} input must contain only JSON objects")
        records.append(item)
    return records


def unique_ids(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered


def _build_boundary_record_from_source(
    *,
    project_id: str,
    boundary: ProjectBoundary,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "project_id": project_id,
        "candidate_scope": "source_boundary",
        "boundary_type": boundary.boundary_type,
        "source": boundary.source,
        "source_detail": boundary.source_detail,
        "confidence": boundary.confidence,
        "captured_at": boundary.captured_at,
        "source_artifact_path": boundary.source_artifact_path,
    }
    if boundary.notes_json:
        payload["notes"] = json.loads(boundary.notes_json)
    if boundary.geometry_gcj02_json:
        payload["geometry_gcj02"] = json.loads(boundary.geometry_gcj02_json)
    if boundary.geometry_wgs84_json:
        payload["geometry_wgs84"] = json.loads(boundary.geometry_wgs84_json)
    if boundary.geometry_bd09ll_json:
        payload["geometry_bd09ll"] = json.loads(boundary.geometry_bd09ll_json)
    if boundary.geometry_bd_mercator_json:
        payload["geometry_bd_mercator"] = json.loads(boundary.geometry_bd_mercator_json)
    return payload


def build_point_candidate_id(record: dict[str, Any]) -> str:
    project_id = record.get("project_id")
    if not project_id or not isinstance(project_id, str):
        raise ValueError("project point candidate is missing a valid project_id")

    composite = "|".join(
        [
            project_id,
            str(record.get("query_source") or ""),
            str(record.get("query") or ""),
            str(record.get("amap_id") or ""),
        ]
    )
    return f"{project_id}:{hashlib.sha1(composite.encode('utf-8')).hexdigest()[:16]}"


def build_boundary_candidate_id(record: dict[str, Any]) -> str:
    project_id = record.get("project_id")
    if not project_id or not isinstance(project_id, str):
        raise ValueError("project boundary candidate is missing a valid project_id")

    composite = "|".join(
        [
            project_id,
            str(record.get("candidate_scope") or ""),
            str(record.get("boundary_type") or ""),
            str(record.get("source") or ""),
            str(record.get("source_detail") or ""),
        ]
    )
    return f"{project_id}:{hashlib.sha1(composite.encode('utf-8')).hexdigest()[:16]}"


def build_source_boundary_candidate_id(boundary: ProjectBoundary | None) -> str | None:
    if boundary is None:
        return None
    return build_boundary_candidate_id(
        _build_boundary_record_from_source(project_id=boundary.project_id, boundary=boundary)
    )


def _build_boundary_group_id(project_id: str, geometry_hash: str | None, fallback_id: str) -> str:
    token = geometry_hash or fallback_id
    return f"{project_id}:group:{token}"


def _boundary_geometry_from_json(raw_value: str | None) -> dict[str, Any] | None:
    return canonicalize_boundary_geometry(_decode_json_text(raw_value))


def find_matching_source_boundary_candidate(
    *,
    source_boundary: ProjectBoundary | None,
    boundary_candidates: list[ProjectBoundaryCandidate],
) -> ProjectBoundaryCandidate | None:
    if source_boundary is None:
        return None

    for candidate in boundary_candidates:
        if candidate.boundary_type != source_boundary.boundary_type:
            continue
        if candidate.source != source_boundary.source:
            continue
        if candidate.source_detail != source_boundary.source_detail:
            continue
        if not boundary_geometry_matches(
            _boundary_geometry_from_json(candidate.geometry_gcj02_json),
            _boundary_geometry_from_json(source_boundary.geometry_gcj02_json),
        ):
            continue
        return candidate
    return None


def ensure_source_boundary_candidate(
    session: Session,
    *,
    project_id: str,
    source_boundary: ProjectBoundary | None,
) -> ProjectBoundaryCandidate | None:
    if source_boundary is None:
        return None

    existing = find_matching_source_boundary_candidate(
        source_boundary=source_boundary,
        boundary_candidates=list_project_boundary_candidates(session, project_id),
    )
    if existing is not None:
        return existing

    candidate = upsert_boundary_candidate(
        session,
        _build_boundary_record_from_source(project_id=project_id, boundary=source_boundary),
    )
    if candidate.review_status is None:
        candidate.review_status = CANDIDATE_REVIEW_PENDING
    session.flush()
    return candidate


def _build_virtual_source_boundary_candidate(
    *,
    project_id: str,
    source_boundary: ProjectBoundary | None,
) -> ProjectBoundaryCandidate | None:
    if source_boundary is None:
        return None

    candidate_id = build_source_boundary_candidate_id(source_boundary)
    if candidate_id is None:
        return None

    candidate = ProjectBoundaryCandidate.from_boundary_record(
        _build_boundary_record_from_source(project_id=project_id, boundary=source_boundary),
        candidate_id=candidate_id,
    )
    candidate.review_status = CANDIDATE_REVIEW_PENDING
    return candidate


def _sort_boundary_candidates(
    boundary_candidates: list[ProjectBoundaryCandidate],
) -> list[ProjectBoundaryCandidate]:
    boundary_candidates.sort(
        key=lambda candidate: (
            _review_priority(candidate.review_status),
            candidate.query or "",
            candidate.source or "",
            candidate.candidate_id,
        )
    )
    return boundary_candidates


def load_point_candidate_records(path: Path | None) -> list[dict[str, Any]]:
    return _load_json_object_records(path, label="point candidate")


def load_boundary_candidate_records(path: Path | None) -> list[dict[str, Any]]:
    return _load_json_object_records(path, label="boundary candidate")


def upsert_point_candidate(
    session: Session,
    record: dict[str, Any],
) -> ProjectPointCandidate:
    candidate_id = record.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id:
        candidate_id = build_point_candidate_id(record)

    existing = session.get(ProjectPointCandidate, candidate_id)
    next_candidate = ProjectPointCandidate.from_candidate_record(record, candidate_id=candidate_id)
    if existing is None:
        existing = next_candidate
        if existing.review_status is None:
            existing.review_status = CANDIDATE_REVIEW_PENDING
        session.add(existing)
        return existing

    for field_name in (
        "project_id",
        "query",
        "query_source",
        "source_api",
        "amap_id",
        "title",
        "category_text",
        "address",
        "district_text",
        "longitude_gcj02",
        "latitude_gcj02",
        "longitude_wgs84",
        "latitude_wgs84",
        "drift_distance_meters",
        "classification",
        "is_sales_center",
        "is_auxiliary_poi",
        "is_residential_candidate",
        "query_matches_title",
        "source_run_id",
        "source_artifact_path",
        "raw_item_json",
    ):
        setattr(existing, field_name, getattr(next_candidate, field_name))
    if existing.review_status is None:
        existing.review_status = CANDIDATE_REVIEW_PENDING
    return existing


def upsert_boundary_candidate(
    session: Session,
    record: dict[str, Any],
) -> ProjectBoundaryCandidate:
    candidate_id = record.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id:
        candidate_id = build_boundary_candidate_id(record)

    existing = session.get(ProjectBoundaryCandidate, candidate_id)
    next_candidate = ProjectBoundaryCandidate.from_boundary_record(
        record,
        candidate_id=candidate_id,
    )
    if existing is None:
        existing = next_candidate
        if existing.review_status is None:
            existing.review_status = CANDIDATE_REVIEW_PENDING
        session.add(existing)
        return existing

    for field_name in (
        "project_id",
        "display_name",
        "query",
        "boundary_type",
        "source",
        "source_detail",
        "confidence",
        "captured_at",
        "source_artifact_path",
        "notes_json",
        "geometry_gcj02_json",
        "geometry_wgs84_json",
        "geometry_bd09ll_json",
        "geometry_bd_mercator_json",
    ):
        setattr(existing, field_name, getattr(next_candidate, field_name))
    if existing.review_status is None:
        existing.review_status = CANDIDATE_REVIEW_PENDING
    return existing


def _apply_runtime_override_to_project(
    project: Project,
    point_override: ProjectPointOverride | None,
) -> Project:
    if point_override is None:
        return project

    for field_name in POINT_OVERRIDE_FIELDS:
        value = getattr(point_override, field_name)
        if value is None:
            continue
        setattr(project, field_name, value)
    return project


def _normalize_text_override(raw_value: Any) -> str | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, str):
        value = raw_value.strip()
        return value or None
    value = str(raw_value).strip()
    return value or None


def _normalize_note_sort_order(raw_value: Any) -> int | None:
    return _normalize_int_override(raw_value, field_name="sort_order")


def _normalize_int_override(raw_value: Any, *, field_name: str) -> int | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, bool):
        raise ValueError(f"{field_name} must be a valid integer")
    if isinstance(raw_value, int):
        return raw_value
    if isinstance(raw_value, float):
        if not math.isfinite(raw_value):
            raise ValueError(f"{field_name} must be a valid integer")
        return int(raw_value)

    value = str(raw_value).strip()
    if not value:
        return None
    try:
        parsed = int(value)
    except ValueError as error:
        raise ValueError(f"{field_name} must be a valid integer") from error
    return parsed


def _normalize_metro_hub_code_override(raw_value: Any) -> str | None:
    normalized = _normalize_text_override(raw_value)
    if normalized is None:
        return None
    lowered = normalized.lower()
    if lowered not in {"tj", "tjx", "tjb"}:
        raise ValueError("metro_commute_hub_code must be one of tj, tjx, or tjb")
    return lowered


def _coerce_gcj02_coordinate(
    raw_value: Any,
    *,
    field_name: str,
    minimum: float,
    maximum: float,
) -> float:
    if raw_value is None or isinstance(raw_value, bool):
        raise ValueError(f"{field_name} must be a valid numeric GCJ-02 coordinate")

    try:
        value = float(raw_value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{field_name} must be a valid numeric GCJ-02 coordinate") from error

    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be a valid numeric GCJ-02 coordinate")
    if value < minimum or value > maximum:
        raise ValueError(
            f"{field_name} must be within [{minimum}, {maximum}] for GCJ-02 input"
        )
    return value


def _derive_finish_year(finish_date: str | None) -> int | None:
    if finish_date is None:
        return None

    matched = re.search(r"(20\d{2})", finish_date)
    if not matched:
        return None
    return int(matched.group(1))


def _upsert_manual_override(
    session: Session,
    *,
    project_id: str,
    field_name: str,
    field_value: Any,
    note: str = "local-project-editor",
) -> ManualOverride:
    override_id = f"{project_id}:{field_name}"
    override = session.get(ManualOverride, override_id)
    if override is None:
        override = ManualOverride(
            override_id=override_id,
            project_id=project_id,
            field_name=field_name,
            field_value="null",
            note=note,
        )
        session.add(override)
    override.field_value = json.dumps(field_value, ensure_ascii=False)
    override.note = note
    return override


def _delete_manual_override(
    session: Session,
    *,
    project_id: str,
    field_name: str,
) -> None:
    override = session.get(ManualOverride, f"{project_id}:{field_name}")
    if override is not None:
        session.delete(override)


def _apply_legacy_best_hub_override(
    base_targets: list[dict[str, Any]],
    *,
    commute_hub_code: str | None,
    commute_minutes: int | None,
) -> list[dict[str, Any]]:
    if commute_hub_code is None or commute_minutes is None:
        return base_targets

    next_targets: list[dict[str, Any]] = []
    replaced = False
    for target in base_targets:
        target_code = normalize_target_code(target.get("target_code")) or LEGACY_TRANSIT_TARGET_CODE_BY_LABEL.get(
            target.get("target_label")
        )
        if target_code != commute_hub_code:
            next_targets.append(target)
            continue

        next_targets.append(
            {
                "target_code": commute_hub_code,
                "target_label": LEGACY_TRANSIT_TARGET_LABEL_BY_CODE.get(
                    commute_hub_code,
                    target.get("target_label") or commute_hub_code,
                ),
                "commute_minutes": commute_minutes,
            }
        )
        replaced = True

    if replaced:
        return next_targets

    return [
        *base_targets,
        {
            "target_code": commute_hub_code,
            "target_label": LEGACY_TRANSIT_TARGET_LABEL_BY_CODE.get(
                commute_hub_code,
                commute_hub_code,
            ),
            "commute_minutes": commute_minutes,
        },
    ]


def save_project_field_overrides(
    session: Session,
    *,
    project_id: str,
    source_project: Any,
    field_overrides: dict[str, Any],
) -> None:
    normalized_overrides: dict[str, Any] = {}
    normalized_target_overrides: list[dict[str, Any]] | None = None

    for field_name, raw_value in field_overrides.items():
        if field_name not in EDITABLE_PROJECT_FIELDS:
            raise ValueError(f"unsupported editable field: {field_name}")
        if field_name == "metro_commute_targets":
            normalized_target_overrides = normalize_metro_commute_targets(raw_value, strict=True)
            continue
        if field_name in NUMERIC_EDITABLE_PROJECT_FIELDS:
            normalized_overrides[field_name] = _normalize_int_override(
                raw_value,
                field_name=field_name,
            )
            continue
        if field_name == "metro_commute_hub_code":
            normalized_overrides[field_name] = _normalize_metro_hub_code_override(raw_value)
            continue
        normalized_overrides[field_name] = _normalize_text_override(raw_value)

    if "finish_date" in normalized_overrides:
        normalized_overrides["finish_year"] = _derive_finish_year(normalized_overrides["finish_date"])

    for field_name, normalized_value in normalized_overrides.items():
        if field_name in {"metro_commute_hub_code", "metro_commute_minutes"}:
            continue
        source_value = getattr(source_project, field_name, None)
        if normalized_value is None or normalized_value == source_value:
            _delete_manual_override(session, project_id=project_id, field_name=field_name)
            continue
        _upsert_manual_override(
            session,
            project_id=project_id,
            field_name=field_name,
            field_value=normalized_value,
        )

    source_targets = resolve_metro_commute_targets(source_project)
    effective_targets = source_targets
    if normalized_target_overrides is not None:
        effective_targets = normalized_target_overrides
    elif (
        "metro_commute_hub_code" in normalized_overrides
        or "metro_commute_minutes" in normalized_overrides
    ):
        effective_targets = _apply_legacy_best_hub_override(
            source_targets,
            commute_hub_code=normalized_overrides.get(
                "metro_commute_hub_code",
                _normalize_metro_hub_code_override(
                    getattr(source_project, "metro_commute_hub_code", None)
                ),
            ),
            commute_minutes=normalized_overrides.get(
                "metro_commute_minutes",
                _normalize_int_override(
                    getattr(source_project, "metro_commute_minutes", None),
                    field_name="metro_commute_minutes",
                ),
            ),
        )

    source_station_name = getattr(source_project, "metro_station_name", None)
    source_walking_distance = getattr(source_project, "metro_walking_distance_meters", None)
    effective_station_name = normalized_overrides.get("metro_station_name", source_station_name)
    effective_walking_distance = normalized_overrides.get(
        "metro_walking_distance_meters",
        source_walking_distance,
    )
    source_metro_fields = build_metro_commute_compatibility_fields(
        station_name=source_station_name,
        walking_distance_meters=source_walking_distance,
        targets=source_targets,
    )
    effective_metro_fields = build_metro_commute_compatibility_fields(
        station_name=effective_station_name,
        walking_distance_meters=effective_walking_distance,
        targets=effective_targets,
    )
    for field_name, effective_value in effective_metro_fields.items():
        source_value = source_metro_fields.get(field_name)
        if effective_value is None or effective_value == source_value:
            _delete_manual_override(session, project_id=project_id, field_name=field_name)
            continue
        _upsert_manual_override(
            session,
            project_id=project_id,
            field_name=field_name,
            field_value=effective_value,
        )


def rebuild_effective_project(session: Session, project_id: str) -> Project:
    session.flush()

    development = session.get(Development, project_id)
    if development is None:
        raise ValueError(f"development not found for project_id={project_id}")

    permits = _list_normalized_rows_if_table_present(
        session,
        Permit,
        select(Permit).where(Permit.project_id == project_id).order_by(Permit.sort_order.asc()),
    )
    source_values = _list_normalized_rows_if_table_present(
        session,
        SourceValue,
        select(SourceValue).where(SourceValue.project_id == project_id),
    )
    manual_overrides = _list_normalized_rows_if_table_present(
        session,
        ManualOverride,
        select(ManualOverride).where(ManualOverride.project_id == project_id),
    )
    current_project = session.get(Project, project_id)
    runtime_override = _get_row_if_table_present(session, ProjectPointOverride, project_id)
    raw_payload = _decode_json_text(current_project.raw_payload_json) if current_project else None

    projected = build_project_from_normalized(
        development=development,
        permits=permits,
        source_values=source_values,
        overrides=manual_overrides,
        raw_payload=raw_payload,
    )
    projected.edit_revision = int(current_project.edit_revision or 0) if current_project else 0
    _apply_runtime_override_to_project(projected, runtime_override)
    session.merge(projected)
    session.flush()

    refreshed = session.get(Project, project_id)
    if refreshed is None:
        raise ValueError(f"effective project rebuild failed for project_id={project_id}")
    return refreshed


def _has_table(session: Session, model: type[Any]) -> bool:
    bind = session.get_bind()
    return inspect(bind).has_table(model.__tablename__)


def _list_normalized_rows_if_table_present(
    session: Session,
    model: type[Any],
    statement,
) -> list[Any]:
    if not _has_table(session, model):
        return []
    return list(session.scalars(statement).all())


def _get_row_if_table_present(session: Session, model: type[Any], identifier: Any) -> Any | None:
    if not _has_table(session, model):
        return None
    return session.get(model, identifier)


def create_local_project(
    session: Session,
    *,
    longitude_gcj02: Any,
    latitude_gcj02: Any,
    district: Any = None,
) -> Project:
    normalized_longitude_gcj02 = _coerce_gcj02_coordinate(
        longitude_gcj02,
        field_name="longitude_gcj02",
        minimum=-180.0,
        maximum=180.0,
    )
    normalized_latitude_gcj02 = _coerce_gcj02_coordinate(
        latitude_gcj02,
        field_name="latitude_gcj02",
        minimum=-90.0,
        maximum=90.0,
    )
    normalized_district = _normalize_text_override(district)
    longitude_wgs84, latitude_wgs84 = gcj02_to_wgs84(
        normalized_longitude_gcj02,
        normalized_latitude_gcj02,
    )

    project_id = f"local-project:{uuid4().hex[:16]}"
    development = Development(
        project_id=project_id,
        display_name=LOCAL_PROJECT_CREATE_DISPLAY_NAME,
        district=normalized_district,
        longitude=float(longitude_wgs84),
        latitude=float(latitude_wgs84),
        longitude_wgs84=float(longitude_wgs84),
        latitude_wgs84=float(latitude_wgs84),
        longitude_gcj02=float(normalized_longitude_gcj02),
        latitude_gcj02=float(normalized_latitude_gcj02),
        coordinate_system="wgs84",
        coordinate_status=LOCAL_PROJECT_CREATE_STATUS,
        coordinate_source=LOCAL_PROJECT_CREATE_SOURCE,
        match_confidence="local_manual_create",
        match_basis=LOCAL_PROJECT_CREATE_MATCH_BASIS,
        source_main=LOCAL_PROJECT_CREATE_SOURCE_MAIN,
    )
    session.add(development)
    session.flush()
    return rebuild_effective_project(session, project_id)


def _review_priority(review_status: str | None) -> int:
    review_priority = {
        CANDIDATE_REVIEW_ACCEPTED: 0,
        CANDIDATE_REVIEW_PENDING: 1,
        None: 1,
        CANDIDATE_REVIEW_REJECTED: 2,
    }
    return review_priority.get(review_status, 3)


def list_project_point_candidates(session: Session, project_id: str) -> list[ProjectPointCandidate]:
    candidates = list(
        session.scalars(
            select(ProjectPointCandidate).where(ProjectPointCandidate.project_id == project_id)
        ).all()
    )
    candidates.sort(
        key=lambda candidate: (
            _review_priority(candidate.review_status),
            0 if candidate.is_residential_candidate else 1,
            1 if candidate.is_auxiliary_poi else 0,
            candidate.drift_distance_meters
            if candidate.drift_distance_meters is not None
            else float("inf"),
            candidate.title or "",
            candidate.candidate_id,
        )
    )
    return candidates


def list_project_boundary_candidates(
    session: Session,
    project_id: str,
) -> list[ProjectBoundaryCandidate]:
    candidates = list(
        session.scalars(
            select(ProjectBoundaryCandidate).where(ProjectBoundaryCandidate.project_id == project_id)
        ).all()
    )
    return _sort_boundary_candidates(candidates)


def group_boundary_candidates(
    *,
    project_id: str,
    boundary_candidates: list[ProjectBoundaryCandidate],
    source_boundary_candidate_id: str | None,
    selected_boundary_group_id: str | None,
    effective_boundary: ProjectBoundary | ProjectBoundaryOverride | None,
) -> list[ProjectBoundaryCandidateGroup]:
    grouped_candidates: dict[str, dict[str, Any]] = {}
    effective_hash = (
        build_boundary_geometry_hash(_boundary_geometry_from_json(effective_boundary.geometry_gcj02_json))
        if effective_boundary is not None
        else None
    )

    for candidate in boundary_candidates:
        geometry_hash = build_boundary_geometry_hash(
            _boundary_geometry_from_json(candidate.geometry_gcj02_json)
        )
        group_id = _build_boundary_group_id(project_id, geometry_hash, candidate.candidate_id)
        group_state = grouped_candidates.setdefault(
            group_id,
            {
                "group_id": group_id,
                "geometry_hash": geometry_hash,
                "members": [],
                "source_candidate_id": None,
            },
        )
        group_state["members"].append(candidate)
        if candidate.candidate_id == source_boundary_candidate_id:
            group_state["source_candidate_id"] = candidate.candidate_id

    groups: list[ProjectBoundaryCandidateGroup] = []
    for state in grouped_candidates.values():
        members = sorted(
            state["members"],
            key=lambda candidate: (
                _review_priority(candidate.review_status),
                candidate.query or "",
                candidate.source or "",
                candidate.candidate_id,
            ),
        )
        if not members:
            continue
        groups.append(
            ProjectBoundaryCandidateGroup(
                group_id=state["group_id"],
                geometry_hash=state["geometry_hash"],
                representative=members[0],
                members=members,
                selected=state["group_id"] == selected_boundary_group_id,
                effective=bool(effective_hash and effective_hash == state["geometry_hash"]),
                source_backed=state["source_candidate_id"] is not None,
                source_candidate_id=state["source_candidate_id"],
            )
        )

    groups.sort(
        key=lambda group: (
            0 if group.selected else 1,
            0 if group.effective else 1,
            0 if group.source_backed else 1,
            _review_priority(group.representative.review_status),
            group.representative.query or "",
            group.representative.candidate_id,
        )
    )
    return groups


def _find_boundary_group_by_candidate_id(
    candidate_groups: list[ProjectBoundaryCandidateGroup],
    candidate_id: str | None,
) -> ProjectBoundaryCandidateGroup | None:
    if not candidate_id:
        return None
    for group in candidate_groups:
        if any(member.candidate_id == candidate_id for member in group.members):
            return group
    return None


def _is_source_boundary_effective(
    *,
    source_boundary: ProjectBoundary | None,
    boundary_candidates: list[ProjectBoundaryCandidate],
) -> bool:
    source_candidate = find_matching_source_boundary_candidate(
        source_boundary=source_boundary,
        boundary_candidates=boundary_candidates,
    )
    if source_boundary is None:
        return False
    return source_candidate is None or source_candidate.review_status != CANDIDATE_REVIEW_REJECTED


def resolve_effective_boundary(
    *,
    source_boundary: ProjectBoundary | None,
    boundary_override: ProjectBoundaryOverride | None,
    boundary_candidates: list[ProjectBoundaryCandidate],
) -> ProjectBoundary | ProjectBoundaryOverride | None:
    if boundary_override is not None:
        if boundary_override.source_type == BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR:
            return None
        return boundary_override
    if _is_source_boundary_effective(
        source_boundary=source_boundary,
        boundary_candidates=boundary_candidates,
    ):
        return source_boundary
    return None


def _resolve_selected_boundary_candidate_id(
    *,
    source_boundary: ProjectBoundary | None,
    boundary_override: ProjectBoundaryOverride | None,
    boundary_candidates: list[ProjectBoundaryCandidate],
) -> str | None:
    if boundary_override is not None:
        if boundary_override.source_type in (
            BOUNDARY_OVERRIDE_SOURCE_MANUAL_DRAFT,
            BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR,
        ):
            return None
        if boundary_override.source_candidate_id:
            return boundary_override.source_candidate_id

    if _is_source_boundary_effective(
        source_boundary=source_boundary,
        boundary_candidates=boundary_candidates,
    ):
        source_candidate = find_matching_source_boundary_candidate(
            source_boundary=source_boundary,
            boundary_candidates=boundary_candidates,
        )
        if source_candidate is not None:
            return source_candidate.candidate_id
        return build_source_boundary_candidate_id(source_boundary)

    accepted_candidate = next(
        (
            candidate
            for candidate in boundary_candidates
            if candidate.review_status == CANDIDATE_REVIEW_ACCEPTED
        ),
        None,
    )
    return accepted_candidate.candidate_id if accepted_candidate is not None else None


def _resolve_selected_boundary_group_id(
    *,
    candidate_groups: list[ProjectBoundaryCandidateGroup],
    selected_boundary_candidate_id: str | None,
) -> str | None:
    group = _find_boundary_group_by_candidate_id(
        candidate_groups,
        selected_boundary_candidate_id,
    )
    return group.group_id if group is not None else None


def get_project_edit_bundle(
    session: Session,
    project_id: str,
) -> ProjectEditBundle | None:
    project = session.scalars(
        select(Project)
        .options(
            selectinload(Project.boundary),
            selectinload(Project.buildings)
            .selectinload(ProjectBuilding.floorplan_summaries)
            .selectinload(ProjectBuildingFloorplan.floorplan),
        )
        .where(Project.project_id == project_id)
    ).one_or_none()
    if project is None:
        return None

    source_project = session.get(Development, project_id)
    if source_project is None:
        return None
    permits = _list_normalized_rows_if_table_present(
        session,
        Permit,
        select(Permit).where(Permit.project_id == project_id).order_by(Permit.sort_order.asc()),
    )
    source_values = _list_normalized_rows_if_table_present(
        session,
        SourceValue,
        select(SourceValue).where(SourceValue.project_id == project_id),
    )
    source_effective_project = build_project_from_normalized(
        development=source_project,
        permits=permits,
        source_values=source_values,
        overrides=[],
    )

    source_boundary = project.boundary
    persisted_boundary_candidates = list_project_boundary_candidates(session, project_id)
    source_boundary_candidate = find_matching_source_boundary_candidate(
        source_boundary=source_boundary,
        boundary_candidates=persisted_boundary_candidates,
    )
    boundary_candidates = persisted_boundary_candidates
    if source_boundary_candidate is None:
        virtual_source_boundary_candidate = _build_virtual_source_boundary_candidate(
            project_id=project_id,
            source_boundary=source_boundary,
        )
        if virtual_source_boundary_candidate is not None:
            source_boundary_candidate = virtual_source_boundary_candidate
            boundary_candidates = _sort_boundary_candidates(
                [virtual_source_boundary_candidate, *persisted_boundary_candidates]
            )
    boundary_override = session.get(ProjectBoundaryOverride, project_id)
    effective_boundary = resolve_effective_boundary(
        source_boundary=source_boundary,
        boundary_override=boundary_override,
        boundary_candidates=boundary_candidates,
    )
    selected_boundary_candidate_id = _resolve_selected_boundary_candidate_id(
        source_boundary=source_boundary,
        boundary_override=boundary_override,
        boundary_candidates=boundary_candidates,
    )
    boundary_candidate_groups = group_boundary_candidates(
        project_id=project_id,
        boundary_candidates=boundary_candidates,
        source_boundary_candidate_id=(
            source_boundary_candidate.candidate_id if source_boundary_candidate is not None else None
        ),
        selected_boundary_group_id=None,
        effective_boundary=effective_boundary,
    )
    selected_boundary_group_id = _resolve_selected_boundary_group_id(
        candidate_groups=boundary_candidate_groups,
        selected_boundary_candidate_id=selected_boundary_candidate_id,
    )
    boundary_candidate_groups = group_boundary_candidates(
        project_id=project_id,
        boundary_candidates=boundary_candidates,
        source_boundary_candidate_id=(
            source_boundary_candidate.candidate_id if source_boundary_candidate is not None else None
        ),
        selected_boundary_group_id=selected_boundary_group_id,
        effective_boundary=effective_boundary,
    )

    return ProjectEditBundle(
        project=project,
        source_project=source_project,
        source_effective_project=source_effective_project,
        source_boundary=source_boundary,
        effective_boundary=effective_boundary,
        boundary_override=boundary_override,
        boundary_candidates=boundary_candidates,
        boundary_candidate_groups=boundary_candidate_groups,
        boundary_draft=(
            boundary_override
            if boundary_override is not None
            and boundary_override.source_type == BOUNDARY_OVERRIDE_SOURCE_MANUAL_DRAFT
            else None
        ),
        selected_boundary_group_id=selected_boundary_group_id,
        selected_boundary_candidate_id=selected_boundary_candidate_id,
    )


def _reset_accepted_point_candidates(session: Session, project_id: str) -> None:
    now = _utc_now_iso()
    for candidate in list_project_point_candidates(session, project_id):
        if candidate.review_status != CANDIDATE_REVIEW_ACCEPTED:
            continue
        candidate.review_status = CANDIDATE_REVIEW_PENDING
        candidate.last_reviewed_at = now


def save_manual_point_override(
    session: Session,
    *,
    project_id: str,
    longitude_gcj02: float,
    latitude_gcj02: float,
    note: str | None = None,
) -> ProjectPointOverride:
    _reset_accepted_point_candidates(session, project_id)

    longitude_wgs84, latitude_wgs84 = gcj02_to_wgs84(longitude_gcj02, latitude_gcj02)
    point_override = session.get(ProjectPointOverride, project_id)
    if point_override is None:
        point_override = ProjectPointOverride(project_id=project_id)
        session.add(point_override)

    point_override.source_type = OVERRIDE_SOURCE_MANUAL_DRAG
    point_override.source_candidate_id = None
    point_override.longitude_gcj02 = float(longitude_gcj02)
    point_override.latitude_gcj02 = float(latitude_gcj02)
    point_override.longitude_wgs84 = float(longitude_wgs84)
    point_override.latitude_wgs84 = float(latitude_wgs84)
    point_override.longitude = float(longitude_wgs84)
    point_override.latitude = float(latitude_wgs84)
    point_override.coordinate_system = "wgs84"
    point_override.coordinate_status = "runtime_manual_override"
    point_override.coordinate_source = "local_project_editor_manual_drag"
    point_override.note = note
    point_override.updated_at = _utc_now_iso()
    return point_override


def accept_point_candidate(
    session: Session,
    *,
    project_id: str,
    candidate_id: str,
) -> ProjectPointCandidate:
    candidate = session.get(ProjectPointCandidate, candidate_id)
    if candidate is None or candidate.project_id != project_id:
        raise LookupError("project point candidate not found")

    now = _utc_now_iso()
    existing_candidates = list_project_point_candidates(session, project_id)
    for existing_candidate in existing_candidates:
        if existing_candidate.candidate_id == candidate_id:
            continue
        if existing_candidate.review_status == CANDIDATE_REVIEW_ACCEPTED:
            existing_candidate.review_status = CANDIDATE_REVIEW_PENDING
            existing_candidate.last_reviewed_at = now

    candidate.review_status = CANDIDATE_REVIEW_ACCEPTED
    candidate.last_reviewed_at = now

    point_override = session.get(ProjectPointOverride, project_id)
    if point_override is None:
        point_override = ProjectPointOverride(project_id=project_id)
        session.add(point_override)

    point_override.source_type = OVERRIDE_SOURCE_CANDIDATE_ACCEPT
    point_override.source_candidate_id = candidate.candidate_id
    point_override.longitude_gcj02 = candidate.longitude_gcj02
    point_override.latitude_gcj02 = candidate.latitude_gcj02
    point_override.longitude_wgs84 = candidate.longitude_wgs84
    point_override.latitude_wgs84 = candidate.latitude_wgs84
    point_override.longitude = candidate.longitude_wgs84
    point_override.latitude = candidate.latitude_wgs84
    point_override.coordinate_system = "wgs84"
    point_override.coordinate_status = "runtime_candidate_accept"
    point_override.coordinate_source = "local_project_editor_candidate_accept"
    point_override.note = candidate.title
    point_override.updated_at = now
    return candidate


def reject_point_candidate(
    session: Session,
    *,
    project_id: str,
    candidate_id: str,
) -> ProjectPointCandidate:
    candidate = session.get(ProjectPointCandidate, candidate_id)
    if candidate is None or candidate.project_id != project_id:
        raise LookupError("project point candidate not found")

    candidate.review_status = CANDIDATE_REVIEW_REJECTED
    candidate.last_reviewed_at = _utc_now_iso()

    point_override = session.get(ProjectPointOverride, project_id)
    if (
        point_override is not None
        and point_override.source_type == OVERRIDE_SOURCE_CANDIDATE_ACCEPT
        and point_override.source_candidate_id == candidate_id
    ):
        session.delete(point_override)
    return candidate


def clear_point_override(session: Session, *, project_id: str) -> bool:
    point_override = session.get(ProjectPointOverride, project_id)
    if point_override is None:
        return False

    if (
        point_override.source_type == OVERRIDE_SOURCE_CANDIDATE_ACCEPT
        and point_override.source_candidate_id
    ):
        candidate = session.get(ProjectPointCandidate, point_override.source_candidate_id)
        if candidate is not None and candidate.project_id == project_id:
            candidate.review_status = CANDIDATE_REVIEW_PENDING
            candidate.last_reviewed_at = _utc_now_iso()

    session.delete(point_override)
    return True


def reset_accepted_boundary_candidates(session: Session, project_id: str) -> None:
    now = _utc_now_iso()
    for candidate in list_project_boundary_candidates(session, project_id):
        if candidate.review_status != CANDIDATE_REVIEW_ACCEPTED:
            continue
        candidate.review_status = CANDIDATE_REVIEW_PENDING
        candidate.last_reviewed_at = now


def save_boundary_override_from_candidate(
    session: Session,
    *,
    project_id: str,
    candidate_id: str,
    reset_accepted: bool = True,
) -> ProjectBoundaryCandidate:
    candidate = session.get(ProjectBoundaryCandidate, candidate_id)
    if candidate is None or candidate.project_id != project_id:
        raise LookupError("project boundary candidate not found")

    now = _utc_now_iso()
    if reset_accepted:
        reset_accepted_boundary_candidates(session, project_id)
    candidate.review_status = CANDIDATE_REVIEW_ACCEPTED
    candidate.last_reviewed_at = now

    boundary_override = session.get(ProjectBoundaryOverride, project_id)
    if boundary_override is None:
        boundary_override = ProjectBoundaryOverride(project_id=project_id)
        session.add(boundary_override)

    boundary_override.source_type = BOUNDARY_OVERRIDE_SOURCE_CANDIDATE_SELECT
    boundary_override.source_candidate_id = candidate.candidate_id
    for field_name in BOUNDARY_OVERRIDE_FIELDS:
        setattr(boundary_override, field_name, getattr(candidate, field_name))
    boundary_override.note = candidate.query or candidate.display_name
    boundary_override.updated_at = now
    return candidate


def select_source_boundary_candidate(
    session: Session,
    *,
    project_id: str,
    candidate_id: str,
    reset_accepted: bool = True,
) -> ProjectBoundaryCandidate:
    candidate = session.get(ProjectBoundaryCandidate, candidate_id)
    if candidate is None or candidate.project_id != project_id:
        raise LookupError("project boundary candidate not found")

    now = _utc_now_iso()
    if reset_accepted:
        reset_accepted_boundary_candidates(session, project_id)
    candidate.review_status = CANDIDATE_REVIEW_ACCEPTED
    candidate.last_reviewed_at = now
    clear_boundary_override(session, project_id=project_id)
    return candidate


def reject_boundary_candidate(
    session: Session,
    *,
    project_id: str,
    candidate_id: str,
) -> ProjectBoundaryCandidate:
    candidate = session.get(ProjectBoundaryCandidate, candidate_id)
    if candidate is None or candidate.project_id != project_id:
        raise LookupError("project boundary candidate not found")

    candidate.review_status = CANDIDATE_REVIEW_REJECTED
    candidate.last_reviewed_at = _utc_now_iso()

    boundary_override = session.get(ProjectBoundaryOverride, project_id)
    if (
        boundary_override is not None
        and boundary_override.source_type == BOUNDARY_OVERRIDE_SOURCE_CANDIDATE_SELECT
        and boundary_override.source_candidate_id == candidate_id
    ):
        session.delete(boundary_override)
    return candidate


def clear_boundary_override(session: Session, *, project_id: str) -> bool:
    boundary_override = session.get(ProjectBoundaryOverride, project_id)
    if boundary_override is None:
        return False
    session.delete(boundary_override)
    return True


def set_boundary_group_review_status(
    group: ProjectBoundaryCandidateGroup,
    *,
    review_status: str,
    reviewed_at: str,
) -> None:
    for member in group.members:
        member.review_status = review_status
        member.last_reviewed_at = reviewed_at


def save_manual_boundary_override(
    session: Session,
    *,
    project_id: str,
    boundary_draft: dict[str, Any],
) -> ProjectBoundaryOverride:
    geometry_gcj02 = canonicalize_boundary_geometry(boundary_draft)
    if geometry_gcj02 is None:
        raise ValueError("boundary draft is invalid")

    reset_accepted_boundary_candidates(session, project_id)

    boundary_override = session.get(ProjectBoundaryOverride, project_id)
    if boundary_override is None:
        boundary_override = ProjectBoundaryOverride(project_id=project_id)
        session.add(boundary_override)

    now = _utc_now_iso()
    boundary_override.source_type = BOUNDARY_OVERRIDE_SOURCE_MANUAL_DRAFT
    boundary_override.source_candidate_id = None
    boundary_override.display_name = None
    boundary_override.query = None
    boundary_override.boundary_type = "project_polygon"
    boundary_override.source = "local_project_editor"
    boundary_override.source_detail = "manual_boundary_draft"
    boundary_override.confidence = "manual"
    boundary_override.captured_at = now
    boundary_override.source_artifact_path = None
    boundary_override.notes_json = json.dumps(["manual-boundary-draft"], ensure_ascii=False)
    boundary_override.geometry_gcj02_json = json.dumps(geometry_gcj02, ensure_ascii=False)
    boundary_override.geometry_wgs84_json = None
    boundary_override.geometry_bd09ll_json = None
    boundary_override.geometry_bd_mercator_json = None
    boundary_override.note = "manual boundary draft"
    boundary_override.updated_at = now
    return boundary_override


def save_manual_boundary_clear_override(
    session: Session,
    *,
    project_id: str,
) -> ProjectBoundaryOverride:
    reset_accepted_boundary_candidates(session, project_id)

    boundary_override = session.get(ProjectBoundaryOverride, project_id)
    if boundary_override is None:
        boundary_override = ProjectBoundaryOverride(project_id=project_id)
        session.add(boundary_override)

    now = _utc_now_iso()
    boundary_override.source_type = BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR
    boundary_override.source_candidate_id = None
    boundary_override.display_name = None
    boundary_override.query = None
    boundary_override.boundary_type = None
    boundary_override.source = "local_project_editor"
    boundary_override.source_detail = BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR
    boundary_override.confidence = "manual"
    boundary_override.captured_at = now
    boundary_override.source_artifact_path = None
    boundary_override.notes_json = json.dumps(["manual-boundary-clear"], ensure_ascii=False)
    boundary_override.geometry_gcj02_json = None
    boundary_override.geometry_wgs84_json = None
    boundary_override.geometry_bd09ll_json = None
    boundary_override.geometry_bd_mercator_json = None
    boundary_override.note = "manual boundary cleared"
    boundary_override.updated_at = now
    return boundary_override
