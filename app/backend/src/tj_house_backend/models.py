from __future__ import annotations

import json
from typing import Any, Optional

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .boundary_geometry import canonicalize_boundary_geometry


JSON_TEXT_FIELDS = {
    "official_developer_names",
    "official_project_names",
    "official_permit_numbers",
    "official_usage_types",
    "metro_commute_targets_json",
}

DEMO_PROJECT_FIELDS = (
    "project_id",
    "display_name",
    "development_name",
    "marketing_name",
    "district",
    "address",
    "longitude",
    "latitude",
    "longitude_wgs84",
    "latitude_wgs84",
    "longitude_gcj02",
    "latitude_gcj02",
    "coordinate_system",
    "coordinate_status",
    "coordinate_source",
    "source_baidu_longitude",
    "source_baidu_latitude",
    "official_latest_issue_date",
    "official_permit_count",
    "official_sale_area_total",
    "official_developer_names",
    "official_project_names",
    "official_permit_numbers",
    "official_usage_types",
    "official_sample_bjh",
    "sale_status",
    "property_type_text",
    "house_type_text",
    "metro_station_name",
    "metro_walking_distance_meters",
    "metro_commute_targets_json",
    "metro_commute_tianjin_minutes",
    "metro_commute_tianjinxi_minutes",
    "metro_commute_tianjinbei_minutes",
    "metro_commute_hub_code",
    "metro_commute_minutes",
    "metro_commute_summary_text",
    "area_min_sqm",
    "area_max_sqm",
    "area_range_text",
    "price_unit_yuan_per_sqm",
    "price_unit_text",
    "price_total_min_wan",
    "price_total_max_wan",
    "price_total_text",
    "finish_date",
    "finish_year",
    "match_confidence",
    "match_basis",
    "source_main",
    "source_aux",
    "fang_url",
    "fang_alias",
)

DEVELOPMENT_FIELDS = (
    "project_id",
    "display_name",
    "development_name",
    "marketing_name",
    "district",
    "address",
    "longitude",
    "latitude",
    "longitude_wgs84",
    "latitude_wgs84",
    "longitude_gcj02",
    "latitude_gcj02",
    "coordinate_system",
    "coordinate_status",
    "coordinate_source",
    "source_baidu_longitude",
    "source_baidu_latitude",
    "official_sale_area_total",
    "official_sample_bjh",
    "sale_status",
    "property_type_text",
    "house_type_text",
    "metro_station_name",
    "metro_walking_distance_meters",
    "metro_commute_targets_json",
    "metro_commute_tianjin_minutes",
    "metro_commute_tianjinxi_minutes",
    "metro_commute_tianjinbei_minutes",
    "metro_commute_hub_code",
    "metro_commute_minutes",
    "metro_commute_summary_text",
    "area_min_sqm",
    "area_max_sqm",
    "area_range_text",
    "price_unit_yuan_per_sqm",
    "price_unit_text",
    "price_total_min_wan",
    "price_total_max_wan",
    "price_total_text",
    "finish_date",
    "finish_year",
    "match_confidence",
    "match_basis",
    "source_main",
    "source_aux",
    "fang_url",
    "fang_alias",
)

PROJECT_FIELD_SET = set(DEMO_PROJECT_FIELDS)


def _serialize_json_text(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _serialize_boundary_geometry_json(value: Any) -> str | None:
    return _serialize_json_text(canonicalize_boundary_geometry(value))


class Base(DeclarativeBase):
    pass


class Development(Base):
    __tablename__ = "development"

    project_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    development_name: Mapped[Optional[str]] = mapped_column(Text)
    marketing_name: Mapped[Optional[str]] = mapped_column(Text)
    district: Mapped[Optional[str]] = mapped_column(String(32))
    address: Mapped[Optional[str]] = mapped_column(Text)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude_wgs84: Mapped[Optional[float]] = mapped_column(Float)
    latitude_wgs84: Mapped[Optional[float]] = mapped_column(Float)
    longitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    latitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    coordinate_system: Mapped[Optional[str]] = mapped_column(String(32))
    coordinate_status: Mapped[Optional[str]] = mapped_column(String(32))
    coordinate_source: Mapped[Optional[str]] = mapped_column(Text)
    source_baidu_longitude: Mapped[Optional[float]] = mapped_column(Float)
    source_baidu_latitude: Mapped[Optional[float]] = mapped_column(Float)
    official_sale_area_total: Mapped[Optional[float]] = mapped_column(Float)
    official_sample_bjh: Mapped[Optional[str]] = mapped_column(Text)
    sale_status: Mapped[Optional[str]] = mapped_column(String(32))
    property_type_text: Mapped[Optional[str]] = mapped_column(Text)
    house_type_text: Mapped[Optional[str]] = mapped_column(Text)
    metro_station_name: Mapped[Optional[str]] = mapped_column(Text)
    metro_walking_distance_meters: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_targets_json: Mapped[Optional[str]] = mapped_column(Text)
    metro_commute_tianjin_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_tianjinxi_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_tianjinbei_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_hub_code: Mapped[Optional[str]] = mapped_column(String(16))
    metro_commute_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_summary_text: Mapped[Optional[str]] = mapped_column(Text)
    area_min_sqm: Mapped[Optional[float]] = mapped_column(Float)
    area_max_sqm: Mapped[Optional[float]] = mapped_column(Float)
    area_range_text: Mapped[Optional[str]] = mapped_column(Text)
    price_unit_yuan_per_sqm: Mapped[Optional[float]] = mapped_column(Float)
    price_unit_text: Mapped[Optional[str]] = mapped_column(Text)
    price_total_min_wan: Mapped[Optional[float]] = mapped_column(Float)
    price_total_max_wan: Mapped[Optional[float]] = mapped_column(Float)
    price_total_text: Mapped[Optional[str]] = mapped_column(Text)
    finish_date: Mapped[Optional[str]] = mapped_column(String(32))
    finish_year: Mapped[Optional[int]] = mapped_column(Integer)
    match_confidence: Mapped[Optional[str]] = mapped_column(String(64))
    match_basis: Mapped[Optional[str]] = mapped_column(Text)
    source_main: Mapped[Optional[str]] = mapped_column(String(64))
    source_aux: Mapped[Optional[str]] = mapped_column(String(64))
    fang_url: Mapped[Optional[str]] = mapped_column(Text)
    fang_alias: Mapped[Optional[str]] = mapped_column(Text)

    @classmethod
    def from_demo_record(cls, record: dict[str, Any]) -> "Development":
        project_id = record.get("project_id")
        display_name = record.get("display_name")
        if not project_id or not isinstance(project_id, str):
            raise ValueError("demo project record is missing a valid project_id")
        if not display_name or not isinstance(display_name, str):
            raise ValueError(f"demo project {project_id} is missing a valid display_name")

        payload: dict[str, Any] = {}
        for field_name in DEVELOPMENT_FIELDS:
            value = record.get(field_name)
            if field_name in JSON_TEXT_FIELDS:
                payload[field_name] = _serialize_json_text(value)
            else:
                payload[field_name] = value

        return cls(**payload)


class Permit(Base):
    __tablename__ = "permit"

    permit_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("development.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    permit_number: Mapped[Optional[str]] = mapped_column(String(64))
    project_name: Mapped[Optional[str]] = mapped_column(Text)
    developer_name: Mapped[Optional[str]] = mapped_column(Text)
    usage_type: Mapped[Optional[str]] = mapped_column(Text)
    issue_date: Mapped[Optional[str]] = mapped_column(String(32))
    sample_bjh: Mapped[Optional[str]] = mapped_column(Text)
    source_name: Mapped[Optional[str]] = mapped_column(String(64))


class SourceValue(Base):
    __tablename__ = "source_value"

    source_value_id: Mapped[str] = mapped_column(String(192), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("development.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    field_value: Mapped[str] = mapped_column(Text, nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ManualOverride(Base):
    __tablename__ = "manual_override"

    override_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("development.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    field_value: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text)


class ProjectPointCandidate(Base):
    __tablename__ = "project_point_candidate"

    candidate_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("development.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    query: Mapped[Optional[str]] = mapped_column(Text)
    query_source: Mapped[Optional[str]] = mapped_column(String(32))
    source_api: Mapped[Optional[str]] = mapped_column(String(64))
    amap_id: Mapped[Optional[str]] = mapped_column(String(64))
    title: Mapped[Optional[str]] = mapped_column(Text)
    category_text: Mapped[Optional[str]] = mapped_column(Text)
    address: Mapped[Optional[str]] = mapped_column(Text)
    district_text: Mapped[Optional[str]] = mapped_column(Text)
    longitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    latitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    longitude_wgs84: Mapped[Optional[float]] = mapped_column(Float)
    latitude_wgs84: Mapped[Optional[float]] = mapped_column(Float)
    drift_distance_meters: Mapped[Optional[float]] = mapped_column(Float)
    classification: Mapped[Optional[str]] = mapped_column(String(64))
    is_sales_center: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_auxiliary_poi: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_residential_candidate: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    query_matches_title: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_run_id: Mapped[Optional[str]] = mapped_column(String(32))
    source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    raw_item_json: Mapped[Optional[str]] = mapped_column(Text)
    review_status: Mapped[Optional[str]] = mapped_column(String(32))
    review_note: Mapped[Optional[str]] = mapped_column(Text)
    last_reviewed_at: Mapped[Optional[str]] = mapped_column(String(32))

    @classmethod
    def from_candidate_record(
        cls,
        record: dict[str, Any],
        *,
        candidate_id: str,
    ) -> "ProjectPointCandidate":
        project_id = record.get("project_id")
        if not project_id or not isinstance(project_id, str):
            raise ValueError("project point candidate is missing a valid project_id")

        return cls(
            candidate_id=candidate_id,
            project_id=project_id,
            query=record.get("query") if isinstance(record.get("query"), str) else None,
            query_source=record.get("query_source")
            if isinstance(record.get("query_source"), str)
            else None,
            source_api=record.get("source_api") if isinstance(record.get("source_api"), str) else None,
            amap_id=record.get("amap_id") if isinstance(record.get("amap_id"), str) else None,
            title=record.get("title") if isinstance(record.get("title"), str) else None,
            category_text=record.get("category_text")
            if isinstance(record.get("category_text"), str)
            else None,
            address=record.get("address") if isinstance(record.get("address"), str) else None,
            district_text=record.get("district_text")
            if isinstance(record.get("district_text"), str)
            else None,
            longitude_gcj02=float(record["longitude_gcj02"])
            if isinstance(record.get("longitude_gcj02"), (int, float))
            else None,
            latitude_gcj02=float(record["latitude_gcj02"])
            if isinstance(record.get("latitude_gcj02"), (int, float))
            else None,
            longitude_wgs84=float(record["longitude_wgs84"])
            if isinstance(record.get("longitude_wgs84"), (int, float))
            else None,
            latitude_wgs84=float(record["latitude_wgs84"])
            if isinstance(record.get("latitude_wgs84"), (int, float))
            else None,
            drift_distance_meters=float(record["drift_distance_meters"])
            if isinstance(record.get("drift_distance_meters"), (int, float))
            else None,
            classification=record.get("classification")
            if isinstance(record.get("classification"), str)
            else None,
            is_sales_center=bool(record.get("is_sales_center")),
            is_auxiliary_poi=bool(record.get("is_auxiliary_poi")),
            is_residential_candidate=bool(record.get("is_residential_candidate")),
            query_matches_title=bool(record.get("query_matches_title")),
            source_run_id=record.get("source_run_id")
            if isinstance(record.get("source_run_id"), str)
            else None,
            source_artifact_path=record.get("source_artifact_path")
            if isinstance(record.get("source_artifact_path"), str)
            else None,
            raw_item_json=_serialize_json_text(record.get("raw_item")),
        )


class ProjectPointOverride(Base):
    __tablename__ = "project_point_override"

    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("development.project_id", ondelete="CASCADE"),
        primary_key=True,
    )
    source_type: Mapped[Optional[str]] = mapped_column(String(32))
    source_candidate_id: Mapped[Optional[str]] = mapped_column(String(160))
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude_wgs84: Mapped[Optional[float]] = mapped_column(Float)
    latitude_wgs84: Mapped[Optional[float]] = mapped_column(Float)
    longitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    latitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    coordinate_system: Mapped[Optional[str]] = mapped_column(String(32))
    coordinate_status: Mapped[Optional[str]] = mapped_column(String(32))
    coordinate_source: Mapped[Optional[str]] = mapped_column(Text)
    note: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))


class ProjectBoundaryCandidate(Base):
    __tablename__ = "project_boundary_candidate"

    candidate_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    display_name: Mapped[Optional[str]] = mapped_column(Text)
    query: Mapped[Optional[str]] = mapped_column(Text)
    boundary_type: Mapped[Optional[str]] = mapped_column(String(32))
    source: Mapped[Optional[str]] = mapped_column(String(64))
    source_detail: Mapped[Optional[str]] = mapped_column(String(64))
    confidence: Mapped[Optional[str]] = mapped_column(String(32))
    captured_at: Mapped[Optional[str]] = mapped_column(String(32))
    source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    notes_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_gcj02_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_wgs84_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_bd09ll_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_bd_mercator_json: Mapped[Optional[str]] = mapped_column(Text)
    review_status: Mapped[Optional[str]] = mapped_column(String(32))
    review_note: Mapped[Optional[str]] = mapped_column(Text)
    last_reviewed_at: Mapped[Optional[str]] = mapped_column(String(32))

    @classmethod
    def from_boundary_record(
        cls,
        record: dict[str, Any],
        *,
        candidate_id: str,
    ) -> "ProjectBoundaryCandidate":
        project_id = record.get("project_id")
        if not project_id or not isinstance(project_id, str):
            raise ValueError("project boundary candidate record is missing a valid project_id")

        return cls(
            candidate_id=candidate_id,
            project_id=project_id,
            display_name=record.get("display_name")
            if isinstance(record.get("display_name"), str)
            else None,
            query=record.get("query") if isinstance(record.get("query"), str) else None,
            boundary_type=record.get("boundary_type")
            if isinstance(record.get("boundary_type"), str)
            else None,
            source=record.get("source") if isinstance(record.get("source"), str) else None,
            source_detail=record.get("source_detail")
            if isinstance(record.get("source_detail"), str)
            else None,
            confidence=record.get("confidence")
            if isinstance(record.get("confidence"), str)
            else None,
            captured_at=record.get("captured_at")
            if isinstance(record.get("captured_at"), str)
            else None,
            source_artifact_path=record.get("source_artifact_path")
            if isinstance(record.get("source_artifact_path"), str)
            else None,
            notes_json=_serialize_json_text(record.get("notes")),
            geometry_gcj02_json=_serialize_boundary_geometry_json(record.get("geometry_gcj02")),
            geometry_wgs84_json=_serialize_boundary_geometry_json(record.get("geometry_wgs84")),
            geometry_bd09ll_json=_serialize_boundary_geometry_json(record.get("geometry_bd09ll")),
            geometry_bd_mercator_json=_serialize_boundary_geometry_json(
                record.get("geometry_bd_mercator")
            ),
        )


class ProjectBoundaryOverride(Base):
    __tablename__ = "project_boundary_override"

    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        primary_key=True,
    )
    source_type: Mapped[Optional[str]] = mapped_column(String(32))
    source_candidate_id: Mapped[Optional[str]] = mapped_column(String(160))
    display_name: Mapped[Optional[str]] = mapped_column(Text)
    query: Mapped[Optional[str]] = mapped_column(Text)
    boundary_type: Mapped[Optional[str]] = mapped_column(String(32))
    source: Mapped[Optional[str]] = mapped_column(String(64))
    source_detail: Mapped[Optional[str]] = mapped_column(String(64))
    confidence: Mapped[Optional[str]] = mapped_column(String(32))
    captured_at: Mapped[Optional[str]] = mapped_column(String(32))
    source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    notes_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_gcj02_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_wgs84_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_bd09ll_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_bd_mercator_json: Mapped[Optional[str]] = mapped_column(Text)
    note: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))


class GlobalEditLease(Base):
    __tablename__ = "global_edit_lease"

    lease_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    lease_token: Mapped[Optional[str]] = mapped_column(String(128))
    holder_user: Mapped[Optional[str]] = mapped_column(Text)
    holder_client_id: Mapped[Optional[str]] = mapped_column(String(128))
    editing_project_id: Mapped[Optional[str]] = mapped_column(String(64))
    acquired_at: Mapped[Optional[str]] = mapped_column(String(32))
    expires_at: Mapped[Optional[str]] = mapped_column(String(32))


class Project(Base):
    __tablename__ = "project"

    project_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    development_name: Mapped[Optional[str]] = mapped_column(Text)
    marketing_name: Mapped[Optional[str]] = mapped_column(Text)
    district: Mapped[Optional[str]] = mapped_column(String(32))
    address: Mapped[Optional[str]] = mapped_column(Text)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude_wgs84: Mapped[Optional[float]] = mapped_column(Float)
    latitude_wgs84: Mapped[Optional[float]] = mapped_column(Float)
    longitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    latitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    coordinate_system: Mapped[Optional[str]] = mapped_column(String(32))
    coordinate_status: Mapped[Optional[str]] = mapped_column(String(32))
    coordinate_source: Mapped[Optional[str]] = mapped_column(Text)
    source_baidu_longitude: Mapped[Optional[float]] = mapped_column(Float)
    source_baidu_latitude: Mapped[Optional[float]] = mapped_column(Float)
    official_latest_issue_date: Mapped[Optional[str]] = mapped_column(String(32))
    official_permit_count: Mapped[Optional[int]] = mapped_column(Integer)
    official_sale_area_total: Mapped[Optional[float]] = mapped_column(Float)
    official_developer_names: Mapped[Optional[str]] = mapped_column(Text)
    official_project_names: Mapped[Optional[str]] = mapped_column(Text)
    official_permit_numbers: Mapped[Optional[str]] = mapped_column(Text)
    official_usage_types: Mapped[Optional[str]] = mapped_column(Text)
    official_sample_bjh: Mapped[Optional[str]] = mapped_column(Text)
    sale_status: Mapped[Optional[str]] = mapped_column(String(32))
    property_type_text: Mapped[Optional[str]] = mapped_column(Text)
    house_type_text: Mapped[Optional[str]] = mapped_column(Text)
    metro_station_name: Mapped[Optional[str]] = mapped_column(Text)
    metro_walking_distance_meters: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_targets_json: Mapped[Optional[str]] = mapped_column(Text)
    metro_commute_tianjin_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_tianjinxi_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_tianjinbei_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_hub_code: Mapped[Optional[str]] = mapped_column(String(16))
    metro_commute_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    metro_commute_summary_text: Mapped[Optional[str]] = mapped_column(Text)
    area_min_sqm: Mapped[Optional[float]] = mapped_column(Float)
    area_max_sqm: Mapped[Optional[float]] = mapped_column(Float)
    area_range_text: Mapped[Optional[str]] = mapped_column(Text)
    price_unit_yuan_per_sqm: Mapped[Optional[float]] = mapped_column(Float)
    price_unit_text: Mapped[Optional[str]] = mapped_column(Text)
    price_total_min_wan: Mapped[Optional[float]] = mapped_column(Float)
    price_total_max_wan: Mapped[Optional[float]] = mapped_column(Float)
    price_total_text: Mapped[Optional[str]] = mapped_column(Text)
    finish_date: Mapped[Optional[str]] = mapped_column(String(32))
    finish_year: Mapped[Optional[int]] = mapped_column(Integer)
    match_confidence: Mapped[Optional[str]] = mapped_column(String(64))
    match_basis: Mapped[Optional[str]] = mapped_column(Text)
    source_main: Mapped[Optional[str]] = mapped_column(String(64))
    source_aux: Mapped[Optional[str]] = mapped_column(String(64))
    fang_url: Mapped[Optional[str]] = mapped_column(Text)
    fang_alias: Mapped[Optional[str]] = mapped_column(Text)
    raw_payload_json: Mapped[Optional[str]] = mapped_column(Text)
    edit_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    boundary: Mapped[Optional["ProjectBoundary"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        uselist=False,
    )
    buildings: Mapped[list["ProjectBuilding"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    building_sales_runs: Mapped[list["ProjectBuildingSalesRun"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    building_room_status_overrides: Mapped[list["ProjectBuildingRoomStatusOverride"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    floorplans: Mapped[list["ProjectFloorplan"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    notes: Mapped[list["ProjectNote"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )

    @classmethod
    def from_payload(
        cls,
        payload: dict[str, Any],
        *,
        raw_payload: dict[str, Any] | None = None,
    ) -> "Project":
        project_id = payload.get("project_id")
        display_name = payload.get("display_name")
        if not project_id or not isinstance(project_id, str):
            raise ValueError("project payload is missing a valid project_id")
        if not display_name or not isinstance(display_name, str):
            raise ValueError(f"project payload {project_id} is missing a valid display_name")

        serialized_payload: dict[str, Any] = {}
        for field_name in DEMO_PROJECT_FIELDS:
            value = payload.get(field_name)
            if field_name in JSON_TEXT_FIELDS:
                serialized_payload[field_name] = _serialize_json_text(value)
            else:
                serialized_payload[field_name] = value
        serialized_payload["raw_payload_json"] = _serialize_json_text(raw_payload)

        return cls(**serialized_payload)

    @classmethod
    def from_demo_record(cls, record: dict[str, Any]) -> "Project":
        return cls.from_payload(record, raw_payload=record)


class ProjectBoundary(Base):
    __tablename__ = "project_boundary"

    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        primary_key=True,
    )
    boundary_type: Mapped[Optional[str]] = mapped_column(String(32))
    source: Mapped[Optional[str]] = mapped_column(String(64))
    source_detail: Mapped[Optional[str]] = mapped_column(String(64))
    confidence: Mapped[Optional[str]] = mapped_column(String(32))
    captured_at: Mapped[Optional[str]] = mapped_column(String(32))
    source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    notes_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_gcj02_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_wgs84_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_bd09ll_json: Mapped[Optional[str]] = mapped_column(Text)
    geometry_bd_mercator_json: Mapped[Optional[str]] = mapped_column(Text)
    project: Mapped[Project] = relationship(back_populates="boundary")

    @classmethod
    def from_boundary_record(cls, record: dict[str, Any]) -> "ProjectBoundary":
        project_id = record.get("project_id")
        if not project_id or not isinstance(project_id, str):
            raise ValueError("project boundary record is missing a valid project_id")

        return cls(
            project_id=project_id,
            boundary_type=record.get("boundary_type")
            if isinstance(record.get("boundary_type"), str)
            else None,
            source=record.get("source") if isinstance(record.get("source"), str) else None,
            source_detail=record.get("source_detail")
            if isinstance(record.get("source_detail"), str)
            else None,
            confidence=record.get("confidence")
            if isinstance(record.get("confidence"), str)
            else None,
            captured_at=record.get("captured_at")
            if isinstance(record.get("captured_at"), str)
            else None,
            source_artifact_path=record.get("source_artifact_path")
            if isinstance(record.get("source_artifact_path"), str)
            else None,
            notes_json=_serialize_json_text(record.get("notes")),
            geometry_gcj02_json=_serialize_boundary_geometry_json(record.get("geometry_gcj02")),
            geometry_wgs84_json=_serialize_boundary_geometry_json(record.get("geometry_wgs84")),
            geometry_bd09ll_json=_serialize_boundary_geometry_json(record.get("geometry_bd09ll")),
            geometry_bd_mercator_json=_serialize_boundary_geometry_json(
                record.get("geometry_bd_mercator")
            ),
        )


class ProjectNote(Base):
    __tablename__ = "project_note"

    note_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[Optional[str]] = mapped_column(String(32))
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))
    project: Mapped[Project] = relationship(back_populates="notes")


class DecisionScene(Base):
    __tablename__ = "decision_scene"

    scene_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    my_note: Mapped[Optional[str]] = mapped_column(Text)
    partner_note: Mapped[Optional[str]] = mapped_column(Text)
    shared_conclusion: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[Optional[str]] = mapped_column(String(32))
    updated_at: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    members: Mapped[list["DecisionSceneMember"]] = relationship(
        back_populates="scene",
        cascade="all, delete-orphan",
    )
    dimensions: Mapped[list["DecisionSceneDimension"]] = relationship(
        back_populates="scene",
        cascade="all, delete-orphan",
    )
    member_scores: Mapped[list["DecisionSceneMemberScore"]] = relationship(
        back_populates="scene",
        cascade="all, delete-orphan",
    )


class DecisionSceneMember(Base):
    __tablename__ = "decision_scene_member"

    scene_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("decision_scene.scene_id", ondelete="CASCADE"),
        primary_key=True,
    )
    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        primary_key=True,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[Optional[str]] = mapped_column(String(32))
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))
    scene: Mapped[DecisionScene] = relationship(back_populates="members")
    floorplan: Mapped["ProjectFloorplan"] = relationship()


class DecisionSceneDimension(Base):
    __tablename__ = "decision_scene_dimension"

    dimension_id: Mapped[str] = mapped_column(String(192), primary_key=True)
    scene_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("decision_scene.scene_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    dimension_key: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    dimension_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    score_scope: Mapped[str] = mapped_column(String(32), nullable=False)
    weight_percent: Mapped[Optional[float]] = mapped_column(Float)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    scene: Mapped[DecisionScene] = relationship(back_populates="dimensions")


class FloorplanDecisionBaseScore(Base):
    __tablename__ = "floorplan_decision_base_score"

    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        primary_key=True,
    )
    dimension_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    final_score: Mapped[Optional[int]] = mapped_column(Integer)
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))
    floorplan: Mapped["ProjectFloorplan"] = relationship()


class DecisionSceneMemberScore(Base):
    __tablename__ = "decision_scene_member_score"

    scene_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("decision_scene.scene_id", ondelete="CASCADE"),
        primary_key=True,
    )
    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        primary_key=True,
    )
    dimension_id: Mapped[str] = mapped_column(
        String(192),
        ForeignKey("decision_scene_dimension.dimension_id", ondelete="CASCADE"),
        primary_key=True,
    )
    final_score: Mapped[Optional[int]] = mapped_column(Integer)
    note: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))
    scene: Mapped[DecisionScene] = relationship(back_populates="member_scores")
    floorplan: Mapped["ProjectFloorplan"] = relationship()
    dimension: Mapped[DecisionSceneDimension] = relationship()


class ProjectFloorplan(Base):
    __tablename__ = "project_floorplan"

    floorplan_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_type: Mapped[Optional[str]] = mapped_column(String(32))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    layout_name: Mapped[Optional[str]] = mapped_column(Text)
    layout_structure: Mapped[Optional[str]] = mapped_column(Text)
    room_text: Mapped[Optional[str]] = mapped_column(Text)
    layout_area_text: Mapped[Optional[str]] = mapped_column(Text)
    entry_area_text: Mapped[Optional[str]] = mapped_column(Text)
    total_area_text: Mapped[Optional[str]] = mapped_column(Text)
    source_hxid: Mapped[Optional[str]] = mapped_column(String(64))
    orientation_text: Mapped[Optional[str]] = mapped_column(Text)
    mobile_detail_url: Mapped[Optional[str]] = mapped_column(Text)
    mobile_detail_source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    layout_area_sqm: Mapped[Optional[float]] = mapped_column(Float)
    layout_tags_json: Mapped[Optional[str]] = mapped_column(Text)
    decision_tag_code: Mapped[Optional[str]] = mapped_column(String(32))
    sale_status: Mapped[Optional[str]] = mapped_column(String(32))
    building_distribution_text: Mapped[Optional[str]] = mapped_column(Text)
    building_distribution_json: Mapped[Optional[str]] = mapped_column(Text)
    price_reference_text: Mapped[Optional[str]] = mapped_column(Text)
    price_reference_kind: Mapped[Optional[str]] = mapped_column(Text)
    price_total_text: Mapped[Optional[str]] = mapped_column(Text)
    price_total_min_wan: Mapped[Optional[float]] = mapped_column(Float)
    price_total_max_wan: Mapped[Optional[float]] = mapped_column(Float)
    price_unit_text: Mapped[Optional[str]] = mapped_column(Text)
    price_total_effective_text: Mapped[Optional[str]] = mapped_column(Text)
    price_total_effective_min_wan: Mapped[Optional[float]] = mapped_column(Float)
    price_total_effective_max_wan: Mapped[Optional[float]] = mapped_column(Float)
    price_total_effective_source: Mapped[Optional[str]] = mapped_column(Text)
    edit_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    project: Mapped[Project] = relationship(back_populates="floorplans")
    images: Mapped[list["ProjectFloorplanImage"]] = relationship(
        back_populates="floorplan",
        cascade="all, delete-orphan",
    )
    photos: Mapped[list["ProjectFloorplanPhoto"]] = relationship(
        back_populates="floorplan",
        cascade="all, delete-orphan",
    )
    spots: Mapped[list["ProjectFloorplanSpot"]] = relationship(
        back_populates="floorplan",
        cascade="all, delete-orphan",
    )
    notes: Mapped[list["ProjectFloorplanNote"]] = relationship(
        back_populates="floorplan",
        cascade="all, delete-orphan",
    )
    mobile_supplement: Mapped[Optional["ProjectFloorplanMobileSupplement"]] = relationship(
        back_populates="floorplan",
        cascade="all, delete-orphan",
        uselist=False,
    )
    metrics: Mapped[list["ProjectFloorplanMetric"]] = relationship(
        back_populates="floorplan",
        cascade="all, delete-orphan",
    )
    building_summaries: Mapped[list["ProjectBuildingFloorplan"]] = relationship(
        back_populates="floorplan",
    )


class ProjectFloorplanImage(Base):
    __tablename__ = "project_floorplan_image"

    image_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    kind: Mapped[Optional[str]] = mapped_column(String(32))
    label: Mapped[Optional[str]] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    media_file_name: Mapped[Optional[str]] = mapped_column(Text)
    media_relative_path: Mapped[Optional[str]] = mapped_column(Text)
    media_url: Mapped[Optional[str]] = mapped_column(Text)
    source_image_url: Mapped[Optional[str]] = mapped_column(Text)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(Text)
    source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    floorplan: Mapped[ProjectFloorplan] = relationship(back_populates="images")
    overlay_settings: Mapped[Optional["ProjectFloorplanImageOverlay"]] = relationship(
        back_populates="image",
        cascade="all, delete-orphan",
        uselist=False,
    )


class ProjectFloorplanPhoto(Base):
    __tablename__ = "project_floorplan_photo"

    photo_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    spot_id: Mapped[Optional[str]] = mapped_column(String(160), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    title: Mapped[Optional[str]] = mapped_column(Text)
    media_file_name: Mapped[Optional[str]] = mapped_column(Text)
    media_relative_path: Mapped[Optional[str]] = mapped_column(Text)
    media_url: Mapped[Optional[str]] = mapped_column(Text)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(Text)
    floorplan: Mapped[ProjectFloorplan] = relationship(back_populates="photos")


class ProjectFloorplanSpot(Base):
    __tablename__ = "project_floorplan_spot"

    spot_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    title: Mapped[Optional[str]] = mapped_column(Text)
    x_norm: Mapped[Optional[float]] = mapped_column(Float)
    y_norm: Mapped[Optional[float]] = mapped_column(Float)
    angle_degrees: Mapped[Optional[float]] = mapped_column(Float)
    floorplan: Mapped[ProjectFloorplan] = relationship(back_populates="spots")


class ProjectFloorplanImageOverlay(Base):
    __tablename__ = "project_floorplan_image_overlay"

    image_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan_image.image_id", ondelete="CASCADE"),
        primary_key=True,
    )
    offset_x_norm: Mapped[Optional[float]] = mapped_column(Float)
    offset_y_norm: Mapped[Optional[float]] = mapped_column(Float)
    scale: Mapped[Optional[float]] = mapped_column(Float)
    flip_x: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    image: Mapped[ProjectFloorplanImage] = relationship(back_populates="overlay_settings")


class ProjectFloorplanNote(Base):
    __tablename__ = "project_floorplan_note"

    note_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    spot_id: Mapped[Optional[str]] = mapped_column(String(160), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[Optional[str]] = mapped_column(String(32))
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))
    floorplan: Mapped[ProjectFloorplan] = relationship(back_populates="notes")


class ProjectFloorplanMobileSupplement(Base):
    __tablename__ = "project_floorplan_mobile_supplement"

    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        primary_key=True,
    )
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_hxid: Mapped[Optional[str]] = mapped_column(String(64))
    layout_name: Mapped[Optional[str]] = mapped_column(Text)
    room_text: Mapped[Optional[str]] = mapped_column(Text)
    layout_area_text: Mapped[Optional[str]] = mapped_column(Text)
    layout_area_sqm: Mapped[Optional[float]] = mapped_column(Float)
    orientation_text: Mapped[Optional[str]] = mapped_column(Text)
    sale_status: Mapped[Optional[str]] = mapped_column(String(32))
    entry_area_text: Mapped[Optional[str]] = mapped_column(Text)
    total_area_text: Mapped[Optional[str]] = mapped_column(Text)
    mobile_detail_url: Mapped[Optional[str]] = mapped_column(Text)
    mobile_detail_source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    building_distribution_text: Mapped[Optional[str]] = mapped_column(Text)
    building_distribution_json: Mapped[Optional[str]] = mapped_column(Text)
    layout_tags_json: Mapped[Optional[str]] = mapped_column(Text)
    price_reference_text: Mapped[Optional[str]] = mapped_column(Text)
    price_reference_kind: Mapped[Optional[str]] = mapped_column(Text)
    one_price_url: Mapped[Optional[str]] = mapped_column(Text)
    houseprice_url: Mapped[Optional[str]] = mapped_column(Text)
    houseprice_urls_json: Mapped[Optional[str]] = mapped_column(Text)
    houseprice_targets_json: Mapped[Optional[str]] = mapped_column(Text)
    metrics_json: Mapped[Optional[str]] = mapped_column(Text)
    image_items_json: Mapped[Optional[str]] = mapped_column(Text)
    floorplan: Mapped[ProjectFloorplan] = relationship(back_populates="mobile_supplement")


class ProjectBuilding(Base):
    __tablename__ = "project_building"

    building_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    building_name: Mapped[Optional[str]] = mapped_column(Text)
    dongid: Mapped[Optional[str]] = mapped_column(String(64))
    source_type: Mapped[Optional[str]] = mapped_column(String(32))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    point_longitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    point_latitude_gcj02: Mapped[Optional[float]] = mapped_column(Float)
    point_source: Mapped[Optional[str]] = mapped_column(Text)
    sales_status_url: Mapped[Optional[str]] = mapped_column(Text)
    sale_state: Mapped[Optional[str]] = mapped_column(String(32))
    status_note: Mapped[Optional[str]] = mapped_column(Text)
    source_note: Mapped[Optional[str]] = mapped_column(Text)
    edit_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    project: Mapped[Project] = relationship(back_populates="buildings")
    room_snapshots: Mapped[list["ProjectBuildingRoom"]] = relationship(
        back_populates="building",
        cascade="all, delete-orphan",
    )
    room_status_overrides: Mapped[list["ProjectBuildingRoomStatusOverride"]] = relationship(
        back_populates="building",
        cascade="all, delete-orphan",
    )
    floorplan_summaries: Mapped[list["ProjectBuildingFloorplan"]] = relationship(
        back_populates="building",
        cascade="all, delete-orphan",
    )


class ProjectBuildingSalesRun(Base):
    __tablename__ = "project_building_sales_run"

    sales_run_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_name: Mapped[Optional[str]] = mapped_column(String(64))
    capture_time: Mapped[Optional[str]] = mapped_column(String(32))
    building_count: Mapped[Optional[int]] = mapped_column(Integer)
    room_count: Mapped[Optional[int]] = mapped_column(Integer)
    source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[Optional[str]] = mapped_column(String(32))
    note: Mapped[Optional[str]] = mapped_column(Text)
    project: Mapped[Project] = relationship(back_populates="building_sales_runs")
    rooms: Mapped[list["ProjectBuildingRoom"]] = relationship(
        back_populates="sales_run",
        cascade="all, delete-orphan",
    )
    floorplan_summaries: Mapped[list["ProjectBuildingFloorplan"]] = relationship(
        back_populates="sales_run"
    )


class ProjectBuildingRoom(Base):
    __tablename__ = "project_building_room"

    building_room_id: Mapped[str] = mapped_column(String(192), primary_key=True)
    sales_run_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_building_sales_run.sales_run_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    building_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_building.building_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    building_name: Mapped[Optional[str]] = mapped_column(Text)
    dongid: Mapped[Optional[str]] = mapped_column(String(64))
    unit_no: Mapped[Optional[str]] = mapped_column(Text)
    floor_no: Mapped[Optional[str]] = mapped_column(Text)
    room_no: Mapped[Optional[str]] = mapped_column(Text)
    room_label: Mapped[Optional[str]] = mapped_column(Text)
    status_code: Mapped[Optional[str]] = mapped_column(String(32))
    status_color: Mapped[Optional[str]] = mapped_column(String(32))
    building_area_text: Mapped[Optional[str]] = mapped_column(Text)
    building_area_sqm: Mapped[Optional[float]] = mapped_column(Float)
    source_hxid: Mapped[Optional[str]] = mapped_column(String(64))
    room_detail_url: Mapped[Optional[str]] = mapped_column(Text)
    source_html_path: Mapped[Optional[str]] = mapped_column(Text)
    building: Mapped[ProjectBuilding] = relationship(back_populates="room_snapshots")
    sales_run: Mapped[ProjectBuildingSalesRun] = relationship(back_populates="rooms")


class ProjectBuildingRoomStatusOverride(Base):
    __tablename__ = "project_building_room_status_override"

    room_status_override_id: Mapped[str] = mapped_column(String(192), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    building_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_building.building_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    unit_no: Mapped[Optional[str]] = mapped_column(Text)
    floor_no: Mapped[Optional[str]] = mapped_column(Text)
    room_no: Mapped[Optional[str]] = mapped_column(Text)
    room_label: Mapped[Optional[str]] = mapped_column(Text)
    status_code: Mapped[str] = mapped_column(String(32), nullable=False)
    status_color: Mapped[Optional[str]] = mapped_column(String(32))
    source_building_room_id: Mapped[Optional[str]] = mapped_column(String(192))
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))
    project: Mapped[Project] = relationship(back_populates="building_room_status_overrides")
    building: Mapped[ProjectBuilding] = relationship(back_populates="room_status_overrides")


class ProjectBuildingFloorplan(Base):
    __tablename__ = "project_building_floorplan"

    building_floorplan_id: Mapped[str] = mapped_column(String(192), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("project.project_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    building_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_building.building_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    floorplan_id: Mapped[Optional[str]] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="SET NULL"),
        index=True,
    )
    sales_run_id: Mapped[Optional[str]] = mapped_column(
        String(160),
        ForeignKey("project_building_sales_run.sales_run_id", ondelete="SET NULL"),
        index=True,
    )
    source_hxid: Mapped[Optional[str]] = mapped_column(String(64))
    match_method: Mapped[Optional[str]] = mapped_column(String(32))
    available_room_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sold_room_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pending_room_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unknown_room_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_floors_json: Mapped[Optional[str]] = mapped_column(Text)
    price_text: Mapped[Optional[str]] = mapped_column(Text)
    price_source: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[Optional[str]] = mapped_column(String(32))
    building: Mapped[ProjectBuilding] = relationship(back_populates="floorplan_summaries")
    floorplan: Mapped[Optional[ProjectFloorplan]] = relationship(
        back_populates="building_summaries"
    )
    sales_run: Mapped[Optional[ProjectBuildingSalesRun]] = relationship(
        back_populates="floorplan_summaries"
    )


class ProjectFloorplanMetric(Base):
    __tablename__ = "project_floorplan_metric"

    metric_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    floorplan_id: Mapped[str] = mapped_column(
        String(160),
        ForeignKey("project_floorplan.floorplan_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    group_key: Mapped[Optional[str]] = mapped_column(String(64))
    metric_key: Mapped[Optional[str]] = mapped_column(String(64))
    label: Mapped[Optional[str]] = mapped_column(Text)
    value_text: Mapped[Optional[str]] = mapped_column(Text)
    extra_json: Mapped[Optional[str]] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    floorplan: Mapped[ProjectFloorplan] = relationship(back_populates="metrics")
