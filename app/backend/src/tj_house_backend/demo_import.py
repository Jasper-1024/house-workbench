from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import dataclass
from http.client import IncompleteRead
from pathlib import Path, PurePosixPath
from shutil import copy2
from typing import Any
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from sqlalchemy import delete, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .building_sales_editing import refresh_project_building_sales_projection
from .config import REPO_ROOT
from .database import initialize_database
from .floorplan_editing import seed_project_floorplans_from_source
from .metro_commute import (
    build_metro_commute_compatibility_fields,
    normalize_metro_commute_targets,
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
    ProjectBuildingRoom,
    ProjectBuildingSalesRun,
    ProjectPointCandidate,
    ProjectPointOverride,
    ProjectFloorplan,
    ProjectFloorplanImage,
    ProjectFloorplanMobileSupplement,
    ProjectFloorplanMetric,
    ProjectFloorplanPhoto,
    SourceValue,
)
from .project_editing import (
    build_boundary_candidate_id,
    build_point_candidate_id,
    load_boundary_candidate_records,
    load_point_candidate_records,
    rebuild_effective_project,
    upsert_boundary_candidate,
    upsert_point_candidate,
)
from .projection import (
    build_development_from_record,
    build_manual_overrides_from_record,
    build_permits_from_record,
    build_project_from_normalized,
    build_source_values_from_record,
)


@dataclass(frozen=True)
class DemoImportSummary:
    input_path: Path
    database_path: Path
    imported_project_count: int
    applied_point_override_count: int
    stored_project_count: int
    stored_development_count: int
    stored_permit_count: int
    stored_project_boundary_count: int
    stored_project_boundary_candidate_count: int
    stored_source_value_count: int
    stored_manual_override_count: int
    stored_point_candidate_count: int
    stored_project_building_count: int
    stored_project_building_sales_run_count: int
    stored_project_building_room_count: int
    stored_project_building_floorplan_count: int
    stored_project_floorplan_metric_count: int
    stored_runtime_point_override_count: int
    stored_runtime_boundary_override_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_path": str(self.input_path),
            "database_path": str(self.database_path),
            "imported_project_count": self.imported_project_count,
            "applied_point_override_count": self.applied_point_override_count,
            "stored_project_count": self.stored_project_count,
            "stored_development_count": self.stored_development_count,
            "stored_permit_count": self.stored_permit_count,
            "stored_project_boundary_count": self.stored_project_boundary_count,
            "stored_project_boundary_candidate_count": self.stored_project_boundary_candidate_count,
            "stored_source_value_count": self.stored_source_value_count,
            "stored_manual_override_count": self.stored_manual_override_count,
            "stored_point_candidate_count": self.stored_point_candidate_count,
            "stored_project_building_count": self.stored_project_building_count,
            "stored_project_building_sales_run_count": self.stored_project_building_sales_run_count,
            "stored_project_building_room_count": self.stored_project_building_room_count,
            "stored_project_building_floorplan_count": self.stored_project_building_floorplan_count,
            "stored_project_floorplan_metric_count": self.stored_project_floorplan_metric_count,
            "stored_runtime_point_override_count": self.stored_runtime_point_override_count,
            "stored_runtime_boundary_override_count": self.stored_runtime_boundary_override_count,
        }


@dataclass(frozen=True)
class ProjectSupplementImportSummary:
    database_path: Path
    imported_project_ids: tuple[str, ...]
    building_sales_project_count: int
    floorplan_enrichment_project_count: int
    transit_summary_project_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "database_path": str(self.database_path),
            "imported_project_ids": list(self.imported_project_ids),
            "building_sales_project_count": self.building_sales_project_count,
            "floorplan_enrichment_project_count": self.floorplan_enrichment_project_count,
            "transit_summary_project_count": self.transit_summary_project_count,
        }


@dataclass(frozen=True)
class _MediaSyncEntry:
    relative_path: PurePosixPath
    source_path: Path | None = None
    source_url: str | None = None


IMAGE_CONTENT_TYPE_SUFFIXES: dict[str, str] = {
    "image/avif": ".avif",
    "image/gif": ".gif",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/pjpeg": ".jpg",
    "image/png": ".png",
    "image/svg+xml": ".svg",
    "image/webp": ".webp",
}

TRANSIT_SUMMARY_SOURCE_NAME = "amap_transit_summary"
TRANSIT_SUMMARY_FIELD_NAMES = (
    "metro_station_name",
    "metro_walking_distance_meters",
    "metro_commute_targets_json",
    "metro_commute_tianjin_minutes",
    "metro_commute_tianjinxi_minutes",
    "metro_commute_tianjinbei_minutes",
    "metro_commute_hub_code",
    "metro_commute_minutes",
    "metro_commute_summary_text",
)
TRANSIT_HUB_FIELD_SPECS = (
    {
        "code": "tj",
        "label": "天津",
        "field_name": "metro_commute_tianjin_minutes",
        "aliases": ("metro_commute_tianjin_minutes", "tianjin_minutes"),
    },
    {
        "code": "tjx",
        "label": "天津西",
        "field_name": "metro_commute_tianjinxi_minutes",
        "aliases": ("metro_commute_tianjinxi_minutes", "tianjinxi_minutes"),
    },
    {
        "code": "tjb",
        "label": "天津北",
        "field_name": "metro_commute_tianjinbei_minutes",
        "aliases": ("metro_commute_tianjinbei_minutes", "tianjinbei_minutes"),
    },
)
def load_demo_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"demo input does not exist: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("demo input must contain a JSON list")
    if not payload:
        raise ValueError("demo input is empty")

    records: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("demo input must contain only JSON objects")
        records.append(item)
    return records


def load_boundary_records(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("boundary input must contain a JSON list")

    records: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("boundary input must contain only JSON objects")
        records.append(item)
    return records


def load_point_override_records(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("point override input must contain a JSON list")

    records: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("point override input must contain only JSON objects")
        if item.get("status") != "accepted":
            continue
        records.append(item)
    return records


def load_building_sales_records(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("building sales input must contain a JSON list")

    records: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("building sales input must contain only JSON objects")
        records.append(item)
    return records


def load_floorplan_enrichment_records(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("floorplan enrichment input must contain a JSON list")

    records: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("floorplan enrichment input must contain only JSON objects")
        records.append(item)
    return records


def load_transit_summary_records(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("transit summary input must contain a JSON list")

    records: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("transit summary input must contain only JSON objects")
        records.append(item)
    return records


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


def _normalize_hub_code(value: Any) -> str | None:
    normalized = _normalize_string(value)
    if normalized is None:
        return None
    lowered = normalized.lower()
    if lowered not in {"tj", "tjx", "tjb"}:
        return None
    return lowered


def _estimate_walking_minutes(walking_distance_meters: int | None) -> int | None:
    if walking_distance_meters is None or walking_distance_meters < 0:
        return None
    if walking_distance_meters == 0:
        return 0
    return max(1, math.ceil(walking_distance_meters / 80))


def _build_transit_summary_text(
    *,
    station_name: str | None,
    walking_distance_meters: int | None,
    commute_minutes_by_code: dict[str, int],
) -> str | None:
    if station_name is None:
        return None
    walking_minutes = _estimate_walking_minutes(walking_distance_meters)
    if walking_minutes is None:
        return None

    hub_segments = []
    for spec in TRANSIT_HUB_FIELD_SPECS:
        commute_minutes = commute_minutes_by_code.get(spec["code"])
        if commute_minutes is None:
            continue
        hub_segments.append(f"{spec['label']} {commute_minutes + walking_minutes}min")
    if not hub_segments:
        return None
    return f"{station_name} {walking_distance_meters}m/" + " ".join(hub_segments)


def _build_transit_summary_fields(record: dict[str, Any]) -> dict[str, Any]:
    station_name = _normalize_string(
        record.get("metro_station_name")
        or record.get("station_name")
        or record.get("nearest_metro_station_name")
    )
    walking_distance_meters = _normalize_int(
        record.get("metro_walking_distance_meters")
        or record.get("walking_distance_meters")
        or record.get("nearest_metro_distance_meters")
    )
    structured_targets = normalize_metro_commute_targets(
        record.get("metro_commute_targets") or record.get("metro_commute_targets_json")
    )
    commute_minutes_by_code: dict[str, int] = {}
    for spec in TRANSIT_HUB_FIELD_SPECS:
        commute_minutes_for_hub = None
        for alias in spec["aliases"]:
            commute_minutes_for_hub = _normalize_int(record.get(alias))
            if commute_minutes_for_hub is not None:
                break
        if commute_minutes_for_hub is None:
            continue
        commute_minutes_by_code[spec["code"]] = commute_minutes_for_hub

    commute_hub_code = _normalize_hub_code(
        record.get("metro_commute_hub_code")
        or record.get("hub_code")
        or record.get("commute_hub_code")
    )
    commute_minutes = _normalize_int(
        record.get("metro_commute_minutes")
        or record.get("commute_minutes")
        or record.get("rail_hub_commute_minutes")
    )
    if (
        commute_hub_code is not None
        and commute_minutes is not None
        and commute_hub_code not in commute_minutes_by_code
    ):
        commute_minutes_by_code[commute_hub_code] = commute_minutes

    if commute_minutes_by_code:
        best_hub_code = None
        best_commute_minutes = None
        for spec in TRANSIT_HUB_FIELD_SPECS:
            candidate_minutes = commute_minutes_by_code.get(spec["code"])
            if candidate_minutes is None:
                continue
            if best_commute_minutes is None or candidate_minutes < best_commute_minutes:
                best_hub_code = spec["code"]
                best_commute_minutes = candidate_minutes
        commute_hub_code = best_hub_code
        commute_minutes = best_commute_minutes

    normalized_targets = structured_targets
    if not normalized_targets:
        normalized_targets = [
            {
                "target_code": spec["code"],
                "target_label": spec["label"],
                "commute_minutes": commute_minutes_by_code[spec["code"]],
            }
            for spec in TRANSIT_HUB_FIELD_SPECS
            if spec["code"] in commute_minutes_by_code
        ]
    compatibility_fields = build_metro_commute_compatibility_fields(
        station_name=station_name,
        walking_distance_meters=walking_distance_meters,
        targets=normalized_targets,
    )
    fallback_summary_text = _normalize_string(
        record.get("metro_commute_summary_text") or record.get("summary_text")
    )
    summary_text = compatibility_fields["metro_commute_summary_text"] or fallback_summary_text

    fields: dict[str, Any] = {}
    if station_name is not None:
        fields["metro_station_name"] = station_name
    if walking_distance_meters is not None:
        fields["metro_walking_distance_meters"] = walking_distance_meters
    fields.update(compatibility_fields)
    if fields.get("metro_commute_hub_code") is None and commute_hub_code is not None:
        fields["metro_commute_hub_code"] = commute_hub_code
    if fields.get("metro_commute_minutes") is None and commute_minutes is not None:
        fields["metro_commute_minutes"] = commute_minutes
    if summary_text is not None:
        fields["metro_commute_summary_text"] = summary_text
    return fields


def _merge_transit_summary_into_record(
    record: dict[str, Any],
    transit_summary_record: dict[str, Any] | None,
) -> dict[str, Any]:
    if transit_summary_record is None:
        return copy.deepcopy(record)

    merged = copy.deepcopy(record)
    merged.update(_build_transit_summary_fields(transit_summary_record))
    merged["metro_commute_targets"] = normalize_metro_commute_targets(
        merged.get("metro_commute_targets_json")
    )
    return merged


def _replace_transit_summary_source_values(session: Session, project_id: str) -> None:
    session.execute(
        delete(SourceValue).where(
            SourceValue.project_id == project_id,
            SourceValue.source_name == TRANSIT_SUMMARY_SOURCE_NAME,
            SourceValue.field_name.in_(TRANSIT_SUMMARY_FIELD_NAMES),
        )
    )


def _upsert_transit_summary_for_project(
    session: Session,
    *,
    project_id: str,
    transit_summary_record: dict[str, Any],
) -> None:
    _replace_transit_summary_source_values(session, project_id)
    for source_value in _build_transit_summary_source_values(project_id, transit_summary_record):
        session.add(source_value)
    rebuild_effective_project(session, project_id)


def _build_transit_summary_source_values(
    project_id: str,
    transit_summary_record: dict[str, Any] | None,
) -> list[SourceValue]:
    if transit_summary_record is None:
        return []

    source_values: list[SourceValue] = []
    for field_name, value in _build_transit_summary_fields(transit_summary_record).items():
        source_values.append(
            SourceValue(
                source_value_id=f"{project_id}:{field_name}:{TRANSIT_SUMMARY_SOURCE_NAME}",
                project_id=project_id,
                field_name=field_name,
                source_name=TRANSIT_SUMMARY_SOURCE_NAME,
                field_value=_serialize_json_text(value) or "null",
                is_selected=True,
            )
        )
    return source_values


def _serialize_json_text(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _build_hash_id(prefix: str, *parts: Any) -> str:
    fingerprint = "|".join("" if part is None else str(part) for part in parts)
    digest = hashlib.sha1(fingerprint.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}:{digest}"


def _build_building_id(project_id: str, record: dict[str, Any]) -> str:
    explicit = _normalize_string(record.get("building_id"))
    if explicit is not None:
        return explicit
    return _build_hash_id(
        f"{project_id}:building",
        project_id,
        _normalize_string(record.get("dongid")),
        _normalize_string(record.get("building_name")),
    )


def _build_sales_run_id(project_id: str, record: dict[str, Any]) -> str:
    explicit = _normalize_string(record.get("sales_run_id"))
    if explicit is not None:
        return explicit
    return _build_hash_id(
        f"{project_id}:sales-run",
        project_id,
        _normalize_string(record.get("source_name")),
        _normalize_string(record.get("capture_time")),
        _normalize_string(record.get("source_artifact_path")),
    )


def _build_building_room_id(
    sales_run_id: str,
    building_id: str,
    record: dict[str, Any],
    index: int,
) -> str:
    explicit = _normalize_string(record.get("building_room_id"))
    if explicit is not None:
        return explicit
    return _build_hash_id(
        f"{sales_run_id}:room",
        sales_run_id,
        building_id,
        _normalize_string(record.get("room_label")),
        _normalize_string(record.get("room_detail_url")),
        _normalize_string(record.get("room_no")),
        _normalize_string(record.get("floor_no")),
        _normalize_string(record.get("unit_no")),
        _normalize_float(record.get("building_area_sqm")),
        index,
    )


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


def _build_metric_id(
    floorplan_id: str,
    record: dict[str, Any],
    index: int,
) -> str:
    explicit = _normalize_string(record.get("metric_id"))
    if explicit is not None:
        return explicit
    return _build_hash_id(
        f"{floorplan_id}:metric",
        floorplan_id,
        _normalize_string(record.get("group_key")),
        _normalize_string(record.get("metric_key")),
        _normalize_string(record.get("label")),
        index,
    )


def _build_floorplan_image_id(
    floorplan_id: str,
    record: dict[str, Any],
    index: int,
) -> str:
    explicit = _normalize_string(record.get("image_id"))
    if explicit is not None:
        return explicit
    return _build_hash_id(
        f"{floorplan_id}:image",
        floorplan_id,
        _normalize_string(record.get("kind")),
        _normalize_string(record.get("label")),
        _normalize_string(record.get("media_relative_path")),
        _normalize_string(record.get("source_image_url")),
        index,
    )


def _normalize_status_code(
    *,
    status_code: Any,
    sale_status: Any,
    status_color: Any,
) -> str:
    normalized = (_normalize_string(status_code) or _normalize_string(sale_status) or "").lower()
    if normalized in {"unsold", "available", "在售", "待售", "未售"}:
        return "unsold"
    if normalized in {"sold", "售完", "已售"}:
        return "sold"
    if normalized in {"pending", "locked", "锁定", "已锁定", "认购", "待定"}:
        return "pending"

    color = (_normalize_string(status_color) or "").lower()
    if color in {"#33cc00", "#00cc33", "rgb(51,204,0)"}:
        return "unsold"
    if color in {"#ff0000", "rgb(255,0,0)"}:
        return "sold"
    if color in {"#ffcc99", "rgb(255,204,153)"}:
        return "pending"
    return "unknown"


def _floor_sort_key(value: str) -> tuple[int, str]:
    normalized = _normalize_string(value) or ""
    try:
        return (0, f"{int(normalized):09d}")
    except ValueError:
        return (1, normalized)


def _replace_floorplan_metrics(
    session: Session,
    *,
    floorplan_id: str,
    metric_records: list[dict[str, Any]],
) -> None:
    session.execute(
        delete(ProjectFloorplanMetric).where(ProjectFloorplanMetric.floorplan_id == floorplan_id)
    )
    for index, metric_record in enumerate(metric_records):
        session.add(
            ProjectFloorplanMetric(
                metric_id=_build_metric_id(floorplan_id, metric_record, index),
                floorplan_id=floorplan_id,
                group_key=_normalize_string(metric_record.get("group_key")),
                metric_key=_normalize_string(metric_record.get("metric_key")),
                label=_normalize_string(metric_record.get("label")),
                value_text=_normalize_string(metric_record.get("value_text")),
                extra_json=_serialize_json_text(metric_record.get("extra")),
                sort_order=_normalize_int(metric_record.get("sort_order")) or index,
                source_artifact_path=_normalize_string(metric_record.get("source_artifact_path")),
            )
        )


def _upsert_floorplan_images(
    session: Session,
    *,
    floorplan_id: str,
    image_records: list[dict[str, Any]],
) -> None:
    existing_images = list(
        session.scalars(
            select(ProjectFloorplanImage).where(ProjectFloorplanImage.floorplan_id == floorplan_id)
        ).all()
    )
    desired_ids: set[str] = set()
    for index, image_record in enumerate(image_records):
        image_id = _build_floorplan_image_id(floorplan_id, image_record, index)
        current = next((image for image in existing_images if image.image_id == image_id), None)
        if current is None:
            incoming_relative_path = _normalize_string(image_record.get("media_relative_path"))
            if incoming_relative_path is not None:
                current = next(
                    (
                        image
                        for image in existing_images
                        if _normalize_string(image.media_relative_path) == incoming_relative_path
                    ),
                    None,
                )
        if current is None:
            incoming_kind = _normalize_string(image_record.get("kind"))
            incoming_sort_order = _normalize_int(image_record.get("sort_order")) or index
            current = next(
                (
                    image
                    for image in existing_images
                    if _normalize_string(image.kind) == incoming_kind
                    and int(image.sort_order or 0) == incoming_sort_order
                ),
                None,
            )
        desired_ids.add(current.image_id if current is not None else image_id)
        if current is None:
            current = ProjectFloorplanImage(image_id=image_id, floorplan_id=floorplan_id)
            session.add(current)
            existing_images.append(current)

        current.kind = _normalize_string(image_record.get("kind")) or current.kind
        current.label = _normalize_string(image_record.get("label"))
        current.sort_order = _normalize_int(image_record.get("sort_order")) or index
        current.media_file_name = _normalize_string(image_record.get("media_file_name"))
        current.media_relative_path = _normalize_string(image_record.get("media_relative_path"))
        current.media_url = _normalize_string(image_record.get("media_url"))
        current.source_image_url = _normalize_string(image_record.get("source_image_url"))
        current.thumbnail_url = _normalize_string(image_record.get("thumbnail_url"))
        current.source_artifact_path = _normalize_string(image_record.get("source_artifact_path"))

    incoming_source_urls = {
        _normalize_source_image_url(image_record.get("source_image_url"))
        for image_record in image_records
        if isinstance(image_record, dict)
    }
    incoming_source_urls.discard(None)

    for existing_image in existing_images:
        if existing_image.image_id in desired_ids:
            continue
        if _is_local_edit_media_path(existing_image.media_relative_path):
            continue
        if _normalize_source_image_url(existing_image.source_image_url) not in incoming_source_urls:
            continue
        session.delete(existing_image)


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


def _apply_point_override(
    record: dict[str, Any],
    point_override: dict[str, Any] | None,
) -> tuple[dict[str, Any], bool]:
    if point_override is None:
        return record, False

    updated_record = copy.deepcopy(record)
    for field_name in (
        "longitude",
        "latitude",
        "longitude_wgs84",
        "latitude_wgs84",
        "longitude_gcj02",
        "latitude_gcj02",
        "coordinate_system",
        "coordinate_status",
        "coordinate_source",
    ):
        if point_override.get(field_name) is None:
            continue
        updated_record[field_name] = point_override[field_name]

    if updated_record.get("coordinate_system") is None:
        updated_record["coordinate_system"] = "wgs84"
    if updated_record.get("coordinate_status") is None:
        updated_record["coordinate_status"] = "accepted_override"
    if updated_record.get("coordinate_source") is None:
        updated_record["coordinate_source"] = "amap_web_service_override"
    return updated_record, True


def _replace_related_rows(session: Session, project_id: str) -> None:
    session.execute(delete(Permit).where(Permit.project_id == project_id))
    session.execute(delete(ProjectBoundary).where(ProjectBoundary.project_id == project_id))
    session.execute(delete(SourceValue).where(SourceValue.project_id == project_id))
    session.execute(delete(ManualOverride).where(ManualOverride.project_id == project_id))


def _prune_projects_not_in_scope(session: Session, project_ids: set[str]) -> None:
    session.execute(
        delete(ProjectBoundaryOverride).where(~ProjectBoundaryOverride.project_id.in_(project_ids))
    )
    session.execute(
        delete(ProjectBoundaryCandidate).where(~ProjectBoundaryCandidate.project_id.in_(project_ids))
    )
    session.execute(
        delete(ProjectPointOverride).where(~ProjectPointOverride.project_id.in_(project_ids))
    )
    session.execute(
        delete(ProjectPointCandidate).where(~ProjectPointCandidate.project_id.in_(project_ids))
    )
    session.execute(delete(Permit).where(~Permit.project_id.in_(project_ids)))
    session.execute(delete(ProjectBoundary).where(~ProjectBoundary.project_id.in_(project_ids)))
    session.execute(delete(SourceValue).where(~SourceValue.project_id.in_(project_ids)))
    session.execute(delete(ManualOverride).where(~ManualOverride.project_id.in_(project_ids)))
    session.execute(delete(Project).where(~Project.project_id.in_(project_ids)))
    session.execute(delete(Development).where(~Development.project_id.in_(project_ids)))


def _refresh_point_candidates_for_project(
    session: Session,
    project_id: str,
    candidate_records: list[dict[str, Any]],
) -> None:
    candidate_ids: set[str] = set()
    for candidate_record in candidate_records:
        candidate_id = candidate_record.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id:
            candidate_id = build_point_candidate_id(candidate_record)
        candidate_ids.add(candidate_id)

    if candidate_ids:
        session.execute(
            delete(ProjectPointCandidate).where(
                ProjectPointCandidate.project_id == project_id,
                ~ProjectPointCandidate.candidate_id.in_(candidate_ids),
            )
        )
        return

    session.execute(delete(ProjectPointCandidate).where(ProjectPointCandidate.project_id == project_id))


def _refresh_boundary_candidates_for_project(
    session: Session,
    project_id: str,
    candidate_records: list[dict[str, Any]],
) -> None:
    candidate_ids: set[str] = set()
    for candidate_record in candidate_records:
        candidate_id = candidate_record.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id:
            candidate_id = build_boundary_candidate_id(candidate_record)
        candidate_ids.add(candidate_id)

    if candidate_ids:
        session.execute(
            delete(ProjectBoundaryCandidate).where(
                ProjectBoundaryCandidate.project_id == project_id,
                ~ProjectBoundaryCandidate.candidate_id.in_(candidate_ids),
            )
        )
        return

    session.execute(
        delete(ProjectBoundaryCandidate).where(ProjectBoundaryCandidate.project_id == project_id)
    )


def _upsert_project_building(
    session: Session,
    *,
    project_id: str,
    building_record: dict[str, Any],
) -> ProjectBuilding:
    building_id = _build_building_id(project_id, building_record)
    building = session.get(ProjectBuilding, building_id)
    if building is None:
        building = next(
            (
                candidate
                for candidate in session.new
                if isinstance(candidate, ProjectBuilding)
                and candidate.building_id == building_id
            ),
            None,
        )
    if building is None:
        building = ProjectBuilding(building_id=building_id, project_id=project_id)
        session.add(building)

    incoming_building_name = _normalize_string(building_record.get("building_name"))
    incoming_dongid = _normalize_string(building_record.get("dongid"))
    incoming_source_type = _normalize_string(building_record.get("source_type"))
    incoming_sort_order = _normalize_int(building_record.get("sort_order"))
    incoming_point_longitude_gcj02 = _normalize_float(
        building_record.get("point_longitude_gcj02")
    )
    incoming_point_latitude_gcj02 = _normalize_float(
        building_record.get("point_latitude_gcj02")
    )
    incoming_point_source = _normalize_string(building_record.get("point_source"))
    incoming_sales_status_url = _normalize_string(
        building_record.get("sales_status_url") or building_record.get("page_url")
    )
    incoming_sale_state = _normalize_string(building_record.get("sale_state"))
    incoming_status_note = _normalize_string(building_record.get("status_note"))
    incoming_source_note = _normalize_string(building_record.get("source_note"))
    incoming_edit_revision = _normalize_int(building_record.get("edit_revision"))

    if incoming_building_name is not None or building.building_name is None:
        building.building_name = incoming_building_name
    if incoming_dongid is not None or building.dongid is None:
        building.dongid = incoming_dongid
    if incoming_source_type is not None or building.source_type is None:
        building.source_type = incoming_source_type
    if incoming_sort_order is not None:
        building.sort_order = incoming_sort_order
    elif building.sort_order is None:
        building.sort_order = 0
    if incoming_point_longitude_gcj02 is not None or building.point_longitude_gcj02 is None:
        building.point_longitude_gcj02 = incoming_point_longitude_gcj02
    if incoming_point_latitude_gcj02 is not None or building.point_latitude_gcj02 is None:
        building.point_latitude_gcj02 = incoming_point_latitude_gcj02
    if incoming_point_source is not None or building.point_source is None:
        building.point_source = incoming_point_source
    if incoming_sales_status_url is not None or building.sales_status_url is None:
        building.sales_status_url = incoming_sales_status_url
    if incoming_sale_state is not None or building.sale_state is None:
        building.sale_state = incoming_sale_state
    if incoming_status_note is not None or building.status_note is None:
        building.status_note = incoming_status_note
    if incoming_source_note is not None or building.source_note is None:
        building.source_note = incoming_source_note
    if incoming_edit_revision is not None:
        building.edit_revision = incoming_edit_revision
    elif building.edit_revision is None:
        building.edit_revision = 0
    return building


def _next_project_floorplan_sort_order(session: Session, project_id: str) -> int:
    current_max = session.scalar(
        select(func.max(ProjectFloorplan.sort_order)).where(ProjectFloorplan.project_id == project_id)
    )
    return int(current_max or -1) + 1


def _build_imported_floorplan_id(
    project_id: str,
    floorplan_record: dict[str, Any],
    index: int,
) -> str:
    explicit = _normalize_string(floorplan_record.get("floorplan_id"))
    if explicit is not None:
        return explicit

    source_hxid = _normalize_string(
        floorplan_record.get("source_hxid") or floorplan_record.get("hxid")
    )
    if source_hxid is not None:
        return _build_hash_id(
            f"{project_id}:floorplan",
            project_id,
            "mobile-floorplan",
            source_hxid,
        )

    return _build_hash_id(
        f"{project_id}:floorplan",
        project_id,
        "mobile-floorplan",
        _normalize_string(floorplan_record.get("layout_name")),
        _normalize_string(floorplan_record.get("room_text")),
        _normalize_string(floorplan_record.get("layout_area_text")),
        _normalize_float(floorplan_record.get("layout_area_sqm")),
        index,
    )


def _create_floorplan_from_enrichment_record(
    session: Session,
    *,
    project_id: str,
    floorplan_record: dict[str, Any],
    index: int,
) -> ProjectFloorplan:
    building_distribution = _string_list(floorplan_record.get("building_distribution"))
    sort_order = _normalize_int(floorplan_record.get("sort_order"))
    floorplan = ProjectFloorplan(
        floorplan_id=_build_imported_floorplan_id(project_id, floorplan_record, index),
        project_id=project_id,
        source_type="imported",
        sort_order=(
            sort_order if sort_order is not None else _next_project_floorplan_sort_order(session, project_id)
        ),
        layout_name=_normalize_string(floorplan_record.get("layout_name"))
        or _normalize_string(floorplan_record.get("room_text")),
        room_text=_normalize_string(floorplan_record.get("room_text")),
        layout_area_text=_normalize_string(floorplan_record.get("layout_area_text")),
        entry_area_text=_normalize_string(floorplan_record.get("entry_area_text")),
        total_area_text=_normalize_string(floorplan_record.get("total_area_text")),
        source_hxid=_normalize_string(
            floorplan_record.get("source_hxid") or floorplan_record.get("hxid")
        ),
        orientation_text=_normalize_string(floorplan_record.get("orientation_text")),
        mobile_detail_url=_normalize_string(
            floorplan_record.get("mobile_detail_url") or floorplan_record.get("detail_url")
        ),
        mobile_detail_source_artifact_path=_normalize_string(
            floorplan_record.get("mobile_detail_source_artifact_path")
            or floorplan_record.get("source_artifact_path")
        ),
        layout_area_sqm=_normalize_float(
            floorplan_record.get("layout_area_sqm") or floorplan_record.get("building_area_sqm")
        ),
        layout_tags_json=_serialize_json_text(_string_list(floorplan_record.get("layout_tags"))),
        sale_status=_normalize_string(floorplan_record.get("sale_status")),
        building_distribution_text=_normalize_string(
            floorplan_record.get("building_distribution_text")
        ),
        building_distribution_json=_serialize_json_text(building_distribution),
        price_reference_text=_normalize_string(floorplan_record.get("price_reference_text")),
    )
    session.add(floorplan)
    session.flush()
    return floorplan


def _upsert_floorplan_mobile_supplement(
    session: Session,
    *,
    project_id: str,
    floorplan: ProjectFloorplan,
    floorplan_record: dict[str, Any],
) -> ProjectFloorplanMobileSupplement:
    supplement = session.get(ProjectFloorplanMobileSupplement, floorplan.floorplan_id)
    if supplement is None:
        supplement = ProjectFloorplanMobileSupplement(
            floorplan_id=floorplan.floorplan_id,
            project_id=project_id,
        )
        session.add(supplement)

    building_distribution = _string_list(floorplan_record.get("building_distribution"))
    metric_records = [
        metric_record
        for metric_record in floorplan_record.get("metrics", [])
        if isinstance(metric_record, dict)
    ]
    image_records = [
        image_record
        for image_record in floorplan_record.get("image_items", [])
        if isinstance(image_record, dict)
    ]
    houseprice_targets = [
        target
        for target in floorplan_record.get("houseprice_targets", [])
        if isinstance(target, dict)
    ]

    supplement.project_id = project_id
    supplement.source_hxid = _normalize_string(
        floorplan_record.get("source_hxid") or floorplan_record.get("hxid")
    )
    supplement.layout_name = _normalize_string(floorplan_record.get("layout_name"))
    supplement.room_text = _normalize_string(floorplan_record.get("room_text"))
    supplement.layout_area_text = _normalize_string(floorplan_record.get("layout_area_text"))
    supplement.layout_area_sqm = _normalize_float(
        floorplan_record.get("layout_area_sqm") or floorplan_record.get("building_area_sqm")
    )
    supplement.orientation_text = _normalize_string(floorplan_record.get("orientation_text"))
    supplement.sale_status = _normalize_string(floorplan_record.get("sale_status"))
    supplement.entry_area_text = _normalize_string(floorplan_record.get("entry_area_text"))
    supplement.total_area_text = _normalize_string(floorplan_record.get("total_area_text"))
    supplement.mobile_detail_url = _normalize_string(
        floorplan_record.get("mobile_detail_url") or floorplan_record.get("detail_url")
    )
    supplement.mobile_detail_source_artifact_path = _normalize_string(
        floorplan_record.get("mobile_detail_source_artifact_path")
        or floorplan_record.get("source_artifact_path")
    )
    supplement.building_distribution_text = _normalize_string(
        floorplan_record.get("building_distribution_text")
    )
    supplement.building_distribution_json = _serialize_json_text(building_distribution)
    supplement.layout_tags_json = _serialize_json_text(
        _string_list(floorplan_record.get("layout_tags"))
    )
    supplement.price_reference_text = _normalize_string(
        floorplan_record.get("price_reference_text")
    )
    supplement.price_reference_kind = _normalize_string(
        floorplan_record.get("price_reference_kind")
    )
    supplement.one_price_url = _normalize_string(floorplan_record.get("one_price_url"))
    supplement.houseprice_url = _normalize_string(floorplan_record.get("houseprice_url"))
    supplement.houseprice_urls_json = _serialize_json_text(
        _string_list(floorplan_record.get("houseprice_urls"))
    )
    supplement.houseprice_targets_json = _serialize_json_text(houseprice_targets)
    supplement.metrics_json = _serialize_json_text(metric_records)
    supplement.image_items_json = _serialize_json_text(image_records)
    return supplement


def _import_floorplan_enrichment_for_project(
    session: Session,
    *,
    project_id: str,
    project_record: dict[str, Any],
) -> None:
    floorplan_records = project_record.get("floorplans")
    if not isinstance(floorplan_records, list):
        return

    for floorplan_index, floorplan_record in enumerate(floorplan_records):
        if not isinstance(floorplan_record, dict):
            continue
        source_hxid = _normalize_string(
            floorplan_record.get("source_hxid") or floorplan_record.get("hxid")
        )
        layout_area_sqm = _normalize_float(
            floorplan_record.get("layout_area_sqm") or floorplan_record.get("building_area_sqm")
        )
        floorplan, match_method = _find_matching_floorplan(
            session,
            project_id=project_id,
            source_hxid=source_hxid,
            area_sqm=layout_area_sqm,
        )
        if floorplan is None:
            floorplan = _create_floorplan_from_enrichment_record(
                session,
                project_id=project_id,
                floorplan_record=floorplan_record,
                index=floorplan_index,
            )
            match_method = "created"
        if source_hxid is not None and floorplan.source_hxid is None:
            floorplan.source_hxid = source_hxid
        _upsert_floorplan_mobile_supplement(
            session,
            project_id=project_id,
            floorplan=floorplan,
            floorplan_record=floorplan_record,
        )


def import_project_supplements(
    *,
    engine: Engine,
    session_factory: sessionmaker[Session],
    database_path: Path,
    building_sales_json_path: Path | None = None,
    floorplan_enrichment_json_path: Path | None = None,
    transit_summary_json_path: Path | None = None,
    media_root: Path | None = None,
) -> ProjectSupplementImportSummary:
    building_sales_records = load_building_sales_records(building_sales_json_path)
    floorplan_enrichment_records = load_floorplan_enrichment_records(
        floorplan_enrichment_json_path
    )
    transit_summary_records = load_transit_summary_records(transit_summary_json_path)
    _ensure_floorplan_enrichment_media_targets(floorplan_enrichment_records)
    initialize_database(engine, database_path)
    protected_media_relative_paths = _collect_protected_floorplan_media_relative_paths(
        session_factory,
        {
            project_id
            for project_id in [
                *[
                    _normalize_string(record.get("project_id"))
                    for record in building_sales_records
                    if isinstance(record, dict)
                ],
                *[
                    _normalize_string(record.get("project_id"))
                    for record in floorplan_enrichment_records
                    if isinstance(record, dict)
                ],
                *[
                    _normalize_string(record.get("project_id"))
                    for record in transit_summary_records
                    if isinstance(record, dict)
                ],
            ]
            if project_id is not None
        },
    )
    _sync_demo_media_files(
        [],
        media_root,
        floorplan_enrichment_records=floorplan_enrichment_records,
        protected_media_relative_paths=protected_media_relative_paths,
    )

    project_ids = {
        _normalize_string(record.get("project_id"))
        for record in [
            *building_sales_records,
            *floorplan_enrichment_records,
            *transit_summary_records,
        ]
    }
    project_ids.discard(None)
    normalized_project_ids = tuple(sorted(project_ids))

    with session_factory.begin() as session:
        missing_project_ids = [
            project_id
            for project_id in normalized_project_ids
            if session.get(Project, project_id) is None
        ]
        if missing_project_ids:
            raise ValueError(
                "supplement import requires existing base projects in SQLite: "
                + ", ".join(missing_project_ids)
            )

        for project_id in normalized_project_ids:
            seed_project_floorplans_from_source(
                session,
                project_id=project_id,
                refresh_existing_imported=False,
            )
        session.flush()

        for enrichment_record in floorplan_enrichment_records:
            project_id = _normalize_string(enrichment_record.get("project_id"))
            if project_id is None:
                continue
            _import_floorplan_enrichment_for_project(
                session,
                project_id=project_id,
                project_record=enrichment_record,
            )

        for building_sales_record in building_sales_records:
            project_id = _normalize_string(building_sales_record.get("project_id"))
            if project_id is None:
                continue
            _import_building_sales_for_project(
                session,
                project_id=project_id,
                project_record=building_sales_record,
            )

        for project_id in normalized_project_ids:
            _rebuild_project_building_floorplan_summaries(
                session,
                project_id=project_id,
            )

        for transit_summary_record in transit_summary_records:
            project_id = _normalize_string(transit_summary_record.get("project_id"))
            if project_id is None:
                continue
            _upsert_transit_summary_for_project(
                session,
                project_id=project_id,
                transit_summary_record=transit_summary_record,
            )

    return ProjectSupplementImportSummary(
        database_path=database_path,
        imported_project_ids=normalized_project_ids,
        building_sales_project_count=len(building_sales_records),
        floorplan_enrichment_project_count=len(floorplan_enrichment_records),
        transit_summary_project_count=len(transit_summary_records),
    )


def _import_building_sales_for_project(
    session: Session,
    *,
    project_id: str,
    project_record: dict[str, Any],
) -> None:
    for building_record in project_record.get("buildings", []):
        if not isinstance(building_record, dict):
            continue
        _upsert_project_building(
            session,
            project_id=project_id,
            building_record=building_record,
        )

    sales_runs = project_record.get("sales_runs")
    if not isinstance(sales_runs, list):
        return

    for sales_run_record in sales_runs:
        if not isinstance(sales_run_record, dict):
            continue
        sales_run_id = _build_sales_run_id(project_id, sales_run_record)
        sales_run = session.get(ProjectBuildingSalesRun, sales_run_id)
        if sales_run is None:
            sales_run = ProjectBuildingSalesRun(sales_run_id=sales_run_id, project_id=project_id)
            session.add(sales_run)

        sales_run.source_name = _normalize_string(sales_run_record.get("source_name"))
        sales_run.capture_time = _normalize_string(sales_run_record.get("capture_time"))
        sales_run.source_artifact_path = _normalize_string(
            sales_run_record.get("source_artifact_path")
        )
        sales_run.status = _normalize_string(sales_run_record.get("status"))
        sales_run.note = _normalize_string(sales_run_record.get("note"))

        current_room_ids: set[str] = set()
        building_count = 0
        room_count = 0
        for building_index, building_record in enumerate(sales_run_record.get("buildings", [])):
            if not isinstance(building_record, dict):
                continue
            building_count = max(building_count, building_index + 1)
            building = _upsert_project_building(
                session,
                project_id=project_id,
                building_record=building_record,
            )
            room_records = building_record.get("rooms")
            if not isinstance(room_records, list):
                continue

            for room_index, room_record in enumerate(room_records):
                if not isinstance(room_record, dict):
                    continue
                building_room_id = _build_building_room_id(
                    sales_run_id,
                    building.building_id,
                    room_record,
                    room_index,
                )
                current_room_ids.add(building_room_id)
                room = session.get(ProjectBuildingRoom, building_room_id)
                if room is None:
                    room = ProjectBuildingRoom(
                        building_room_id=building_room_id,
                        sales_run_id=sales_run_id,
                        project_id=project_id,
                        building_id=building.building_id,
                    )
                    session.add(room)

                room.building_name = _normalize_string(
                    room_record.get("building_name") or building.building_name
                )
                room.dongid = _normalize_string(room_record.get("dongid") or building.dongid)
                room.unit_no = _normalize_string(room_record.get("unit_no"))
                room.floor_no = _normalize_string(room_record.get("floor_no"))
                room.room_no = _normalize_string(room_record.get("room_no"))
                room.room_label = _normalize_string(room_record.get("room_label"))
                room.status_color = _normalize_string(room_record.get("status_color"))
                room.status_code = _normalize_status_code(
                    status_code=room_record.get("status_code"),
                    sale_status=room_record.get("sale_status"),
                    status_color=room_record.get("status_color"),
                )
                room.building_area_text = _normalize_string(room_record.get("building_area_text"))
                room.building_area_sqm = _normalize_float(room_record.get("building_area_sqm"))
                room.source_hxid = _normalize_string(
                    room_record.get("source_hxid") or room_record.get("hxid")
                )
                room.room_detail_url = _normalize_string(room_record.get("room_detail_url"))
                room.source_html_path = _normalize_string(room_record.get("source_html_path"))
                room_count += 1

        if current_room_ids:
            session.execute(
                delete(ProjectBuildingRoom).where(
                    ProjectBuildingRoom.sales_run_id == sales_run_id,
                    ~ProjectBuildingRoom.building_room_id.in_(current_room_ids),
                )
            )
        else:
            session.execute(
                delete(ProjectBuildingRoom).where(ProjectBuildingRoom.sales_run_id == sales_run_id)
            )

        sales_run.building_count = _normalize_int(sales_run_record.get("building_count")) or building_count
        sales_run.room_count = _normalize_int(sales_run_record.get("room_count")) or room_count


def _rebuild_project_building_floorplan_summaries(
    session: Session,
    *,
    project_id: str,
) -> None:
    refresh_project_building_sales_projection(session, project_id=project_id)


def _normalize_media_relative_path(value: Any) -> PurePosixPath | None:
    if not isinstance(value, str):
        return None

    normalized = value.strip().replace("\\", "/")
    if not normalized:
        return None

    path = PurePosixPath(normalized)
    if path.is_absolute():
        return None
    if any(part in {"", ".", ".."} for part in path.parts):
        return None
    return path


def _resolve_source_artifact_path(value: Any) -> Path | None:
    if not isinstance(value, str):
        return None

    normalized = value.strip()
    if not normalized or "://" in normalized:
        return None

    candidate = Path(normalized).expanduser()
    if not candidate.is_absolute():
        candidate = REPO_ROOT / candidate
    return candidate.resolve()


def _normalize_source_image_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None

    normalized = value.strip()
    if not normalized:
        return None

    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return normalized


def _normalize_image_suffix(value: str | None) -> str | None:
    text = str(value or "").strip().lower()
    if not text:
        return None
    if not text.startswith("."):
        text = f".{text}"
    if text in {".jpeg", ".jpe"}:
        return ".jpg"
    if text in set(IMAGE_CONTENT_TYPE_SUFFIXES.values()):
        return text
    return None


def _preferred_image_suffix_for_content_type(content_type: str | None) -> str | None:
    normalized = str(content_type or "").strip().lower()
    if ";" in normalized:
        normalized = normalized.split(";", 1)[0].strip()
    return IMAGE_CONTENT_TYPE_SUFFIXES.get(normalized)


def _canonicalize_media_relative_path_suffix(
    relative_path: PurePosixPath,
    *,
    preferred_suffix: str | None,
) -> PurePosixPath:
    normalized_suffix = _normalize_image_suffix(preferred_suffix)
    if normalized_suffix is None:
        return relative_path
    current_suffix = _normalize_image_suffix(relative_path.suffix)
    if current_suffix == normalized_suffix:
        return relative_path
    return relative_path.with_suffix(normalized_suffix)


def _build_local_media_url(relative_path: PurePosixPath) -> str:
    return f"/media/{quote(relative_path.as_posix(), safe='/')}"


def _is_local_edit_media_path(media_relative_path: str | None) -> bool:
    return str(media_relative_path or "").startswith("local-edits/")


def _sanitize_media_slug(value: Any, *, fallback: str) -> str:
    text = (_normalize_string(value) or fallback).lower()
    normalized = "".join(character if character.isalnum() else "-" for character in text)
    normalized = "-".join(part for part in normalized.split("-") if part)
    return normalized or fallback


def _infer_image_suffix_from_url(*values: Any) -> str | None:
    for value in values:
        normalized = _normalize_source_image_url(value)
        if normalized is None:
            continue
        parsed = urlparse(normalized)
        suffix = _normalize_image_suffix(Path(parsed.path).suffix)
        if suffix is not None:
            return suffix
    return None


def _ensure_floorplan_enrichment_media_targets(records: list[dict[str, Any]]) -> None:
    for record in records:
        project_id = _sanitize_media_slug(record.get("project_id"), fallback="project")
        floorplan_records = record.get("floorplans")
        if not isinstance(floorplan_records, list):
            continue

        for floorplan_index, floorplan_record in enumerate(floorplan_records):
            if not isinstance(floorplan_record, dict):
                continue
            floorplan_key = _sanitize_media_slug(
                floorplan_record.get("source_hxid") or floorplan_record.get("hxid"),
                fallback=f"floorplan-{floorplan_index + 1}",
            )
            image_records = floorplan_record.get("image_items")
            if not isinstance(image_records, list):
                continue

            for image_index, image_record in enumerate(image_records):
                if not isinstance(image_record, dict):
                    continue

                relative_path = _normalize_media_relative_path(image_record.get("media_relative_path"))
                if relative_path is None:
                    suffix = _infer_image_suffix_from_url(
                        image_record.get("source_image_url"),
                        image_record.get("thumbnail_url"),
                    ) or ".png"
                    image_key = _sanitize_media_slug(
                        image_record.get("kind"),
                        fallback=f"image-{image_index + 1}",
                    )
                    sort_order = _normalize_int(image_record.get("sort_order"))
                    file_name = (
                        f"{floorplan_key}-{image_key}-{sort_order:02d}{suffix}"
                        if sort_order is not None
                        else f"{floorplan_key}-{image_key}{suffix}"
                    )
                    relative_path = PurePosixPath("fang-mobile") / "floorplans" / project_id / file_name
                    image_record["media_relative_path"] = relative_path.as_posix()

                if not _normalize_string(image_record.get("media_file_name")):
                    image_record["media_file_name"] = relative_path.name
                if not _normalize_string(image_record.get("media_url")):
                    image_record["media_url"] = _build_local_media_url(relative_path)


def _rewrite_media_reference_path(
    item: dict[str, Any],
    *,
    relative_key: str,
    file_name_key: str,
    media_url_key: str | None,
    old_relative_path: PurePosixPath,
    new_relative_path: PurePosixPath,
) -> bool:
    current_relative_path = _normalize_media_relative_path(item.get(relative_key))
    if current_relative_path != old_relative_path:
        return False

    item[relative_key] = new_relative_path.as_posix()
    item[file_name_key] = new_relative_path.name
    if media_url_key is not None:
        item[media_url_key] = _build_local_media_url(new_relative_path)
    return True


def _rewrite_media_paths_in_records(
    records: list[dict[str, Any]],
    *,
    old_relative_path: PurePosixPath,
    new_relative_path: PurePosixPath,
) -> None:
    for record in records:
        media = record.get("media")
        if isinstance(media, dict):
            for photo_item in media.get("photos") or []:
                if isinstance(photo_item, dict):
                    _rewrite_media_reference_path(
                        photo_item,
                        relative_key="media_relative_path",
                        file_name_key="media_file_name",
                        media_url_key="media_url",
                        old_relative_path=old_relative_path,
                        new_relative_path=new_relative_path,
                    )

            for floorplan_item in media.get("floorplans") or []:
                if not isinstance(floorplan_item, dict):
                    continue
                _rewrite_media_reference_path(
                    floorplan_item,
                    relative_key="media_relative_path",
                    file_name_key="media_file_name",
                    media_url_key="media_url",
                    old_relative_path=old_relative_path,
                    new_relative_path=new_relative_path,
                )
                _rewrite_media_reference_path(
                    floorplan_item,
                    relative_key="detail_media_relative_path",
                    file_name_key="detail_media_file_name",
                    media_url_key="detail_media_url",
                    old_relative_path=old_relative_path,
                    new_relative_path=new_relative_path,
                )
                for child_key in ("image_items", "photos"):
                    for child_item in floorplan_item.get(child_key) or []:
                        if not isinstance(child_item, dict):
                            continue
                        _rewrite_media_reference_path(
                            child_item,
                            relative_key="media_relative_path",
                            file_name_key="media_file_name",
                            media_url_key="media_url",
                            old_relative_path=old_relative_path,
                            new_relative_path=new_relative_path,
                        )

        floorplans = record.get("floorplans")
        if not isinstance(floorplans, list):
            continue
        for floorplan_item in floorplans:
            if not isinstance(floorplan_item, dict):
                continue
            for image_item in floorplan_item.get("image_items") or []:
                if not isinstance(image_item, dict):
                    continue
                _rewrite_media_reference_path(
                    image_item,
                    relative_key="media_relative_path",
                    file_name_key="media_file_name",
                    media_url_key="media_url",
                    old_relative_path=old_relative_path,
                    new_relative_path=new_relative_path,
                )


def _iter_media_sync_entries(record: dict[str, Any]) -> list[_MediaSyncEntry]:
    media = record.get("media")
    if not isinstance(media, dict):
        return []

    entries_by_path: dict[PurePosixPath, _MediaSyncEntry] = {}

    def push_entry(
        media_relative_path: Any,
        source_artifact_path: Any,
        source_image_url: Any = None,
    ) -> None:
        relative_path = _normalize_media_relative_path(media_relative_path)
        if relative_path is None:
            return

        source_path = _resolve_source_artifact_path(source_artifact_path)
        if source_path is not None and not source_path.is_file():
            source_path = None
        source_url = _normalize_source_image_url(source_image_url)
        if source_path is None and source_url is None:
            return

        existing = entries_by_path.get(relative_path)
        entries_by_path[relative_path] = _MediaSyncEntry(
            relative_path=relative_path,
            source_path=(existing.source_path if existing is not None else None) or source_path,
            source_url=(existing.source_url if existing is not None else None) or source_url,
        )

    for photo_item in media.get("photos") or []:
        if not isinstance(photo_item, dict):
            continue
        push_entry(
            photo_item.get("media_relative_path"),
            photo_item.get("source_artifact_path"),
            photo_item.get("source_image_url"),
        )

    for floorplan_item in media.get("floorplans") or []:
        if not isinstance(floorplan_item, dict):
            continue
        push_entry(
            floorplan_item.get("media_relative_path"),
            floorplan_item.get("source_artifact_path"),
            floorplan_item.get("source_image_url"),
        )
        push_entry(
            floorplan_item.get("detail_media_relative_path"),
            floorplan_item.get("detail_source_artifact_path"),
            floorplan_item.get("detail_image_url"),
        )

        for child_key in ("image_items", "photos"):
            child_items = floorplan_item.get(child_key) or []
            if not isinstance(child_items, list):
                continue
            for child_item in child_items:
                if not isinstance(child_item, dict):
                    continue
                push_entry(
                    child_item.get("media_relative_path"),
                    child_item.get("source_artifact_path"),
                    child_item.get("source_image_url"),
                )

    return list(entries_by_path.values())


def _iter_floorplan_enrichment_media_sync_entries(
    record: dict[str, Any],
) -> list[_MediaSyncEntry]:
    entries_by_path: dict[PurePosixPath, _MediaSyncEntry] = {}

    def push_entry(
        media_relative_path: Any,
        source_artifact_path: Any,
        source_image_url: Any = None,
    ) -> None:
        relative_path = _normalize_media_relative_path(media_relative_path)
        if relative_path is None:
            return

        source_path = _resolve_source_artifact_path(source_artifact_path)
        if source_path is not None and not source_path.is_file():
            source_path = None
        source_url = _normalize_source_image_url(source_image_url)
        if source_path is None and source_url is None:
            return

        existing = entries_by_path.get(relative_path)
        entries_by_path[relative_path] = _MediaSyncEntry(
            relative_path=relative_path,
            source_path=(existing.source_path if existing is not None else None) or source_path,
            source_url=(existing.source_url if existing is not None else None) or source_url,
        )

    floorplan_records = record.get("floorplans")
    if not isinstance(floorplan_records, list):
        return []

    for floorplan_record in floorplan_records:
        if not isinstance(floorplan_record, dict):
            continue
        for image_record in floorplan_record.get("image_items", []):
            if not isinstance(image_record, dict):
                continue
            push_entry(
                image_record.get("media_relative_path"),
                image_record.get("source_artifact_path"),
                image_record.get("source_image_url"),
            )

    return list(entries_by_path.values())


def _collect_protected_floorplan_media_relative_paths(
    session_factory: sessionmaker[Session],
    project_ids: set[str],
) -> set[PurePosixPath]:
    normalized_project_ids = tuple(
        sorted(project_id for project_id in project_ids if _normalize_string(project_id))
    )
    if not normalized_project_ids:
        return set()

    with session_factory() as session:
        project_floorplan_ids = list(
            session.scalars(
                select(ProjectFloorplan.floorplan_id).where(
                    ProjectFloorplan.project_id.in_(normalized_project_ids),
                )
            ).all()
        )
        if not project_floorplan_ids:
            return set()

        protected_paths: set[PurePosixPath] = set()
        for media_relative_path in session.scalars(
            select(ProjectFloorplanPhoto.media_relative_path).where(
                ProjectFloorplanPhoto.floorplan_id.in_(project_floorplan_ids)
            )
        ).all():
            normalized_path = _normalize_media_relative_path(media_relative_path)
            if normalized_path is not None:
                protected_paths.add(normalized_path)

    return protected_paths


def _copy_media_source_file(source_path: Path | None, target_path: Path) -> Path | None:
    if source_path is None or not source_path.is_file():
        return None

    source_suffix = _normalize_image_suffix(source_path.suffix)
    target_suffix = _normalize_image_suffix(target_path.suffix)
    if source_suffix is None:
        return None
    if target_suffix is not None and target_suffix != source_suffix:
        return None

    resolved_target_path = (
        target_path.with_suffix(source_suffix) if target_suffix is None else target_path
    )
    resolved_target_path.parent.mkdir(parents=True, exist_ok=True)
    copy2(source_path, resolved_target_path)
    return resolved_target_path


def _download_media_source_file(source_url: str | None, target_path: Path) -> Path | None:
    if source_url is None:
        return None

    request = Request(source_url, headers={"User-Agent": "house-workbench-backend/0.1"})
    try:
        with urlopen(request, timeout=30) as response:
            content_type = response.headers.get_content_type()
            if not isinstance(content_type, str) or not content_type.startswith("image/"):
                return None
            content = response.read()
    except (IncompleteRead, OSError):
        return None

    if not content:
        return None

    preferred_suffix = _preferred_image_suffix_for_content_type(content_type)
    actual_target_name = _canonicalize_media_relative_path_suffix(
        PurePosixPath(target_path.name),
        preferred_suffix=preferred_suffix,
    )
    resolved_target_path = target_path.with_name(actual_target_name.name)
    resolved_target_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_target_path.write_bytes(content)
    return resolved_target_path


def _sync_demo_media_files(
    records: list[dict[str, Any]],
    media_root: Path | None,
    *,
    floorplan_enrichment_records: list[dict[str, Any]] | None = None,
    protected_media_relative_paths: set[PurePosixPath] | None = None,
) -> None:
    if media_root is None:
        return

    resolved_media_root = media_root.resolve()
    resolved_media_root.mkdir(parents=True, exist_ok=True)
    protected_paths = protected_media_relative_paths or set()

    for record in records:
        for entry in _iter_media_sync_entries(record):
            if entry.relative_path in protected_paths:
                continue
            target_path = (resolved_media_root / Path(*entry.relative_path.parts)).resolve()
            try:
                target_path.relative_to(resolved_media_root)
            except ValueError:
                continue

            actual_path = _copy_media_source_file(entry.source_path, target_path)
            if actual_path is None:
                actual_path = _download_media_source_file(entry.source_url, target_path)
            if actual_path is None:
                continue

            if actual_path != target_path:
                if target_path.is_file():
                    target_path.unlink()
                new_relative_path = PurePosixPath(
                    actual_path.relative_to(resolved_media_root).as_posix()
                )
                _rewrite_media_paths_in_records(
                    records,
                    old_relative_path=entry.relative_path,
                    new_relative_path=new_relative_path,
                )
                _rewrite_media_paths_in_records(
                    floorplan_enrichment_records or [],
                    old_relative_path=entry.relative_path,
                    new_relative_path=new_relative_path,
                )

    for record in floorplan_enrichment_records or []:
        for entry in _iter_floorplan_enrichment_media_sync_entries(record):
            if entry.relative_path in protected_paths:
                continue
            target_path = (resolved_media_root / Path(*entry.relative_path.parts)).resolve()
            try:
                target_path.relative_to(resolved_media_root)
            except ValueError:
                continue

            actual_path = _copy_media_source_file(entry.source_path, target_path)
            if actual_path is None:
                actual_path = _download_media_source_file(entry.source_url, target_path)
            if actual_path is None:
                continue

            if actual_path != target_path:
                if target_path.is_file():
                    target_path.unlink()
                new_relative_path = PurePosixPath(
                    actual_path.relative_to(resolved_media_root).as_posix()
                )
                _rewrite_media_paths_in_records(
                    records,
                    old_relative_path=entry.relative_path,
                    new_relative_path=new_relative_path,
                )
                _rewrite_media_paths_in_records(
                    floorplan_enrichment_records or [],
                    old_relative_path=entry.relative_path,
                    new_relative_path=new_relative_path,
                )


def import_demo_dataset(
    *,
    engine: Engine,
    session_factory: sessionmaker[Session],
    demo_json_path: Path,
    boundary_json_path: Path | None,
    database_path: Path,
    boundary_alias_json_path: Path | None = None,
    point_override_json_path: Path | None = None,
    point_candidate_json_path: Path | None = None,
    building_sales_json_path: Path | None = None,
    floorplan_enrichment_json_path: Path | None = None,
    transit_summary_json_path: Path | None = None,
    media_root: Path | None = None,
) -> DemoImportSummary:
    records = load_demo_records(demo_json_path)
    boundary_records = load_boundary_records(boundary_json_path)
    building_sales_records = load_building_sales_records(building_sales_json_path)
    floorplan_enrichment_records = load_floorplan_enrichment_records(
        floorplan_enrichment_json_path
    )
    transit_summary_records = load_transit_summary_records(transit_summary_json_path)
    _ensure_floorplan_enrichment_media_targets(floorplan_enrichment_records)
    boundary_candidate_records = [
        *[
            {**record, "candidate_scope": "source_boundary"}
            for record in load_boundary_candidate_records(boundary_json_path)
        ],
        *[
            {**record, "candidate_scope": "alias_boundary"}
            for record in load_boundary_candidate_records(boundary_alias_json_path)
        ],
    ]
    point_override_records = load_point_override_records(point_override_json_path)
    point_candidate_records = load_point_candidate_records(point_candidate_json_path)
    should_refresh_boundary_candidates = (
        (boundary_json_path is not None and boundary_json_path.exists())
        or (boundary_alias_json_path is not None and boundary_alias_json_path.exists())
    )
    should_refresh_point_candidates = (
        point_candidate_json_path is not None and point_candidate_json_path.exists()
    )
    boundary_by_project_id = {
        boundary_record["project_id"]: boundary_record
        for boundary_record in boundary_records
        if isinstance(boundary_record.get("project_id"), str)
    }
    point_override_by_project_id = {
        point_override["project_id"]: point_override
        for point_override in point_override_records
        if isinstance(point_override.get("project_id"), str)
    }
    point_candidates_by_project_id: dict[str, list[dict[str, Any]]] = {}
    for candidate_record in point_candidate_records:
        project_id = candidate_record.get("project_id")
        if not isinstance(project_id, str):
            continue
        point_candidates_by_project_id.setdefault(project_id, []).append(candidate_record)
    boundary_candidates_by_project_id: dict[str, list[dict[str, Any]]] = {}
    for candidate_record in boundary_candidate_records:
        project_id = candidate_record.get("project_id")
        if not isinstance(project_id, str):
            continue
        boundary_candidates_by_project_id.setdefault(project_id, []).append(candidate_record)
    transit_summary_by_project_id = {
        record["project_id"]: record
        for record in transit_summary_records
        if isinstance(record.get("project_id"), str)
    }
    initialize_database(engine, database_path)
    protected_media_relative_paths = _collect_protected_floorplan_media_relative_paths(
        session_factory,
        {
            project_id
            for project_id in [
                *[
                    _normalize_string(record.get("project_id"))
                    for record in records
                    if isinstance(record, dict)
                ],
                *[
                    _normalize_string(record.get("project_id"))
                    for record in floorplan_enrichment_records
                    if isinstance(record, dict)
                ],
            ]
            if project_id is not None
        },
    )
    _sync_demo_media_files(
        records,
        media_root,
        floorplan_enrichment_records=floorplan_enrichment_records,
        protected_media_relative_paths=protected_media_relative_paths,
    )
    applied_point_override_count = 0
    project_ids = {
        record["project_id"]
        for record in records
        if isinstance(record.get("project_id"), str)
    }

    with session_factory.begin() as session:
        _prune_projects_not_in_scope(session, project_ids)
        for record in records:
            effective_record, override_applied = _apply_point_override(
                record,
                point_override_by_project_id.get(record.get("project_id")),
            )
            if override_applied:
                applied_point_override_count += 1
            development = build_development_from_record(effective_record)
            _replace_related_rows(session, development.project_id)
            session.merge(development)

            permits = build_permits_from_record(effective_record)
            source_values = build_source_values_from_record(effective_record)
            transit_source_values = _build_transit_summary_source_values(
                development.project_id,
                transit_summary_by_project_id.get(record.get("project_id")),
            )
            source_values.extend(transit_source_values)
            overrides = build_manual_overrides_from_record(effective_record)
            for permit in permits:
                session.add(permit)
            boundary_record = boundary_by_project_id.get(development.project_id)
            if boundary_record is not None:
                session.add(ProjectBoundary.from_boundary_record(boundary_record))
            project_boundary_candidates = boundary_candidates_by_project_id.get(
                development.project_id,
                [],
            )
            if should_refresh_boundary_candidates:
                _refresh_boundary_candidates_for_project(
                    session,
                    development.project_id,
                    project_boundary_candidates,
                )
            for boundary_candidate_record in project_boundary_candidates:
                upsert_boundary_candidate(session, boundary_candidate_record)
            for source_value in source_values:
                session.add(source_value)
            for override in overrides:
                session.add(override)
            project_point_candidates = point_candidates_by_project_id.get(development.project_id, [])
            if should_refresh_point_candidates:
                _refresh_point_candidates_for_project(
                    session,
                    development.project_id,
                    project_point_candidates,
                )
            for point_candidate_record in project_point_candidates:
                upsert_point_candidate(session, point_candidate_record)

            projected_project = build_project_from_normalized(
                development=development,
                permits=permits,
                source_values=source_values,
                overrides=overrides,
                raw_payload=_merge_transit_summary_into_record(
                    effective_record,
                    transit_summary_by_project_id.get(record.get("project_id")),
                ),
            )
            session.merge(projected_project)
            session.flush()
            rebuild_effective_project(session, development.project_id)

        seed_project_floorplans_from_source(session, refresh_existing_imported=True)
        session.flush()
        for enrichment_record in floorplan_enrichment_records:
            project_id = _normalize_string(enrichment_record.get("project_id"))
            if project_id is None:
                continue
            _import_floorplan_enrichment_for_project(
                session,
                project_id=project_id,
                project_record=enrichment_record,
            )
        for building_sales_record in building_sales_records:
            project_id = _normalize_string(building_sales_record.get("project_id"))
            if project_id is None:
                continue
            _import_building_sales_for_project(
                session,
                project_id=project_id,
                project_record=building_sales_record,
            )
            _rebuild_project_building_floorplan_summaries(
                session,
                project_id=project_id,
            )

    with session_factory() as session:
        stored_project_count = session.scalar(select(func.count()).select_from(Project)) or 0
        stored_development_count = session.scalar(select(func.count()).select_from(Development)) or 0
        stored_permit_count = session.scalar(select(func.count()).select_from(Permit)) or 0
        stored_project_boundary_count = (
            session.scalar(select(func.count()).select_from(ProjectBoundary)) or 0
        )
        stored_project_boundary_candidate_count = (
            session.scalar(select(func.count()).select_from(ProjectBoundaryCandidate)) or 0
        )
        stored_source_value_count = session.scalar(select(func.count()).select_from(SourceValue)) or 0
        stored_manual_override_count = (
            session.scalar(select(func.count()).select_from(ManualOverride)) or 0
        )
        stored_point_candidate_count = (
            session.scalar(select(func.count()).select_from(ProjectPointCandidate)) or 0
        )
        stored_project_building_count = (
            session.scalar(select(func.count()).select_from(ProjectBuilding)) or 0
        )
        stored_project_building_sales_run_count = (
            session.scalar(select(func.count()).select_from(ProjectBuildingSalesRun)) or 0
        )
        stored_project_building_room_count = (
            session.scalar(select(func.count()).select_from(ProjectBuildingRoom)) or 0
        )
        stored_project_building_floorplan_count = (
            session.scalar(select(func.count()).select_from(ProjectBuildingFloorplan)) or 0
        )
        stored_project_floorplan_metric_count = (
            session.scalar(select(func.count()).select_from(ProjectFloorplanMetric)) or 0
        )
        stored_runtime_point_override_count = (
            session.scalar(select(func.count()).select_from(ProjectPointOverride)) or 0
        )
        stored_runtime_boundary_override_count = (
            session.scalar(select(func.count()).select_from(ProjectBoundaryOverride)) or 0
        )

    return DemoImportSummary(
        input_path=demo_json_path,
        database_path=database_path,
        imported_project_count=len(records),
        applied_point_override_count=applied_point_override_count,
        stored_project_count=int(stored_project_count),
        stored_development_count=int(stored_development_count),
        stored_permit_count=int(stored_permit_count),
        stored_project_boundary_count=int(stored_project_boundary_count),
        stored_project_boundary_candidate_count=int(stored_project_boundary_candidate_count),
        stored_source_value_count=int(stored_source_value_count),
        stored_manual_override_count=int(stored_manual_override_count),
        stored_point_candidate_count=int(stored_point_candidate_count),
        stored_project_building_count=int(stored_project_building_count),
        stored_project_building_sales_run_count=int(stored_project_building_sales_run_count),
        stored_project_building_room_count=int(stored_project_building_room_count),
        stored_project_building_floorplan_count=int(stored_project_building_floorplan_count),
        stored_project_floorplan_metric_count=int(stored_project_floorplan_metric_count),
        stored_runtime_point_override_count=int(stored_runtime_point_override_count),
        stored_runtime_boundary_override_count=int(stored_runtime_boundary_override_count),
    )
