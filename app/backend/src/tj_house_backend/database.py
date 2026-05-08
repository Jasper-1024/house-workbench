from __future__ import annotations

from pathlib import Path

from sqlalchemy import and_, case, delete, distinct, func, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, selectinload, sessionmaker
from sqlalchemy import create_engine

from .config import BackendSettings
from .models import (
    Base,
    DecisionScene,
    DecisionSceneDimension,
    DecisionSceneMember,
    DecisionSceneMemberScore,
    Development,
    FloorplanDecisionBaseScore,
    GlobalEditLease,
    Project,
    ProjectBoundary,
    ProjectBoundaryCandidate,
    ProjectBoundaryOverride,
    ProjectBuilding,
    ProjectBuildingFloorplan,
    ProjectBuildingRoom,
    ProjectBuildingRoomStatusOverride,
    ProjectBuildingSalesRun,
    ProjectFloorplan,
    ProjectFloorplanImage,
    ProjectFloorplanImageOverlay,
    ProjectFloorplanMobileSupplement,
    ProjectFloorplanMetric,
    ProjectFloorplanNote,
    ProjectFloorplanPhoto,
    ProjectFloorplanSpot,
    ProjectNote,
    ProjectPointCandidate,
    ProjectPointOverride,
)
from .project_editing import (
    BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR,
    build_boundary_candidate_id,
    build_point_candidate_id,
    find_matching_source_boundary_candidate,
    load_boundary_candidate_records,
    load_point_candidate_records,
    upsert_boundary_candidate,
    upsert_point_candidate,
)


PROJECT_OPTIONAL_COLUMNS = {
    "raw_payload_json": "TEXT",
    "edit_revision": "INTEGER NOT NULL DEFAULT 0",
    "metro_station_name": "TEXT",
    "metro_walking_distance_meters": "INTEGER",
    "metro_commute_targets_json": "TEXT",
    "metro_commute_tianjin_minutes": "INTEGER",
    "metro_commute_tianjinxi_minutes": "INTEGER",
    "metro_commute_tianjinbei_minutes": "INTEGER",
    "metro_commute_hub_code": "TEXT",
    "metro_commute_minutes": "INTEGER",
    "metro_commute_summary_text": "TEXT",
}
DEVELOPMENT_OPTIONAL_COLUMNS = {
    "metro_station_name": "TEXT",
    "metro_walking_distance_meters": "INTEGER",
    "metro_commute_targets_json": "TEXT",
    "metro_commute_tianjin_minutes": "INTEGER",
    "metro_commute_tianjinxi_minutes": "INTEGER",
    "metro_commute_tianjinbei_minutes": "INTEGER",
    "metro_commute_hub_code": "TEXT",
    "metro_commute_minutes": "INTEGER",
    "metro_commute_summary_text": "TEXT",
}
PROJECT_FLOORPLAN_OPTIONAL_COLUMNS = {
    "decision_tag_code": "TEXT",
    "edit_revision": "INTEGER NOT NULL DEFAULT 0",
    "entry_area_text": "TEXT",
    "total_area_text": "TEXT",
    "source_hxid": "TEXT",
    "orientation_text": "TEXT",
    "mobile_detail_url": "TEXT",
    "mobile_detail_source_artifact_path": "TEXT",
}
PROJECT_FLOORPLAN_PHOTO_OPTIONAL_COLUMNS = {
    "spot_id": "TEXT",
}
PROJECT_FLOORPLAN_NOTE_OPTIONAL_COLUMNS = {
    "spot_id": "TEXT",
}
PROJECT_BUILDING_OPTIONAL_COLUMNS = {
    "sales_status_url": "TEXT",
}
EDITING_TABLES = (
    DecisionScene.__table__,
    DecisionSceneMember.__table__,
    DecisionSceneDimension.__table__,
    FloorplanDecisionBaseScore.__table__,
    DecisionSceneMemberScore.__table__,
    GlobalEditLease.__table__,
    ProjectBoundary.__table__,
    ProjectBoundaryCandidate.__table__,
    ProjectBoundaryOverride.__table__,
    ProjectBuilding.__table__,
    ProjectBuildingSalesRun.__table__,
    ProjectBuildingRoom.__table__,
    ProjectBuildingRoomStatusOverride.__table__,
    ProjectBuildingFloorplan.__table__,
    ProjectFloorplan.__table__,
    ProjectFloorplanImage.__table__,
    ProjectFloorplanImageOverlay.__table__,
    ProjectFloorplanMobileSupplement.__table__,
    ProjectFloorplanMetric.__table__,
    ProjectFloorplanPhoto.__table__,
    ProjectFloorplanSpot.__table__,
    ProjectFloorplanNote.__table__,
    ProjectNote.__table__,
    ProjectPointCandidate.__table__,
    ProjectPointOverride.__table__,
)


def create_engine_from_settings(settings: BackendSettings) -> Engine:
    return create_engine(settings.database_url, future=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def initialize_database(engine: Engine, database_path) -> None:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    _upgrade_optional_columns_if_needed(
        engine,
        Project.__tablename__,
        PROJECT_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        Development.__tablename__,
        DEVELOPMENT_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        ProjectFloorplan.__tablename__,
        PROJECT_FLOORPLAN_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        ProjectFloorplanPhoto.__tablename__,
        PROJECT_FLOORPLAN_PHOTO_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        ProjectFloorplanNote.__tablename__,
        PROJECT_FLOORPLAN_NOTE_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        ProjectBuilding.__tablename__,
        PROJECT_BUILDING_OPTIONAL_COLUMNS,
    )


def initialize_runtime_editing_support(
    engine: Engine,
    *,
    boundary_json_path: Path | None = None,
    boundary_alias_json_path: Path | None = None,
    point_candidate_json_path: Path | None = None,
) -> None:
    Base.metadata.create_all(engine, tables=list(EDITING_TABLES))
    _upgrade_optional_columns_if_needed(
        engine,
        Project.__tablename__,
        PROJECT_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        Development.__tablename__,
        DEVELOPMENT_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        ProjectFloorplan.__tablename__,
        PROJECT_FLOORPLAN_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        ProjectFloorplanPhoto.__tablename__,
        PROJECT_FLOORPLAN_PHOTO_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        ProjectFloorplanNote.__tablename__,
        PROJECT_FLOORPLAN_NOTE_OPTIONAL_COLUMNS,
    )
    _upgrade_optional_columns_if_needed(
        engine,
        ProjectBuilding.__tablename__,
        PROJECT_BUILDING_OPTIONAL_COLUMNS,
    )
    _seed_boundary_candidates_from_companion(
        engine,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_alias_json_path,
    )
    _seed_point_candidates_from_companion(
        engine,
        point_candidate_json_path=point_candidate_json_path,
    )


def _upgrade_optional_columns_if_needed(
    engine: Engine,
    table_name: str,
    optional_columns: dict[str, str],
) -> None:
    inspector = inspect(engine)
    if not inspector.has_table(table_name):
        return

    existing_columns = {
        column["name"]
        for column in inspector.get_columns(table_name)
    }
    missing_columns = [
        (column_name, column_type)
        for column_name, column_type in optional_columns.items()
        if column_name not in existing_columns
    ]
    if not missing_columns:
        return

    with engine.begin() as connection:
        for column_name, column_type in missing_columns:
            connection.exec_driver_sql(
                f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"
            )


def _seed_point_candidates_from_companion(
    engine: Engine,
    *,
    point_candidate_json_path: Path | None,
) -> None:
    if point_candidate_json_path is None or not point_candidate_json_path.exists():
        return

    inspector = inspect(engine)
    if not inspector.has_table(Development.__tablename__):
        return
    if not inspector.has_table(ProjectPointCandidate.__tablename__):
        return

    candidate_records = load_point_candidate_records(point_candidate_json_path)

    with Session(engine) as session:
        known_project_ids = set(session.scalars(select(Development.project_id)).all())
        if not known_project_ids:
            return

        changed = False
        seen_candidate_ids: set[str] = set()
        current_candidate_ids: set[str] = set()
        for record in candidate_records:
            project_id = record.get("project_id")
            if project_id not in known_project_ids:
                continue
            candidate_id = record.get("candidate_id")
            if not isinstance(candidate_id, str) or not candidate_id:
                candidate_id = build_point_candidate_id(record)
            if candidate_id in seen_candidate_ids:
                continue
            seen_candidate_ids.add(candidate_id)
            current_candidate_ids.add(candidate_id)
            upsert_point_candidate(session, record)
            changed = True

        delete_statement = delete(ProjectPointCandidate).where(
            ProjectPointCandidate.project_id.in_(known_project_ids)
        )
        if current_candidate_ids:
            delete_statement = delete_statement.where(
                ~ProjectPointCandidate.candidate_id.in_(current_candidate_ids)
            )
        deleted_result = session.execute(delete_statement)
        changed = changed or bool(deleted_result.rowcount)

        if changed:
            session.commit()


def _seed_boundary_candidates_from_companion(
    engine: Engine,
    *,
    boundary_json_path: Path | None,
    boundary_alias_json_path: Path | None,
) -> None:
    source_records = [
        *[
            {**record, "candidate_scope": "source_boundary"}
            for record in load_boundary_candidate_records(boundary_json_path)
        ],
    ]
    alias_records = [
        *[
            {**record, "candidate_scope": "alias_boundary"}
            for record in load_boundary_candidate_records(boundary_alias_json_path)
        ],
    ]
    candidate_records = [*source_records, *alias_records]
    if (
        (boundary_json_path is None or not boundary_json_path.exists())
        and (boundary_alias_json_path is None or not boundary_alias_json_path.exists())
    ):
        return

    inspector = inspect(engine)
    if not inspector.has_table(Project.__tablename__):
        return
    if not inspector.has_table(ProjectBoundaryCandidate.__tablename__):
        return

    with Session(engine) as session:
        known_project_ids = set(session.scalars(select(Project.project_id)).all())
        if not known_project_ids:
            return

        active_scopes: set[str] = set()
        if boundary_json_path is not None and boundary_json_path.exists():
            active_scopes.add("source_boundary")
        if boundary_alias_json_path is not None and boundary_alias_json_path.exists():
            active_scopes.add("alias_boundary")

        changed = False
        seen_candidate_ids: set[str] = set()
        current_candidate_ids: set[str] = set()
        for record in candidate_records:
            project_id = record.get("project_id")
            if project_id not in known_project_ids:
                continue
            candidate_id = record.get("candidate_id")
            if not isinstance(candidate_id, str) or not candidate_id:
                candidate_id = build_boundary_candidate_id(record)
            if candidate_id in seen_candidate_ids:
                continue
            seen_candidate_ids.add(candidate_id)
            current_candidate_ids.add(candidate_id)
            upsert_boundary_candidate(session, record)
            changed = True

        if active_scopes:
            stale_candidate_ids = [
                candidate.candidate_id
                for candidate in session.scalars(
                    select(ProjectBoundaryCandidate).where(
                        ProjectBoundaryCandidate.project_id.in_(known_project_ids)
                    )
                ).all()
                if _infer_boundary_candidate_scope(candidate) in active_scopes
                and candidate.candidate_id not in current_candidate_ids
            ]
            if stale_candidate_ids:
                deleted_result = session.execute(
                    delete(ProjectBoundaryCandidate).where(
                        ProjectBoundaryCandidate.candidate_id.in_(stale_candidate_ids)
                    )
                )
                changed = changed or bool(deleted_result.rowcount)

        if changed:
            session.commit()


def _infer_boundary_candidate_scope(
    candidate: ProjectBoundaryCandidate,
) -> str | None:
    base_record = {
        "boundary_type": candidate.boundary_type,
        "project_id": candidate.project_id,
        "source": candidate.source,
        "source_detail": candidate.source_detail,
    }
    for candidate_scope in ("source_boundary", "alias_boundary"):
        candidate_id = build_boundary_candidate_id(
            {
                **base_record,
                "candidate_scope": candidate_scope,
            }
        )
        if candidate_id == candidate.candidate_id:
            return candidate_scope

    return None


def _attach_effective_boundary(project: Project, *, override: ProjectBoundaryOverride | None) -> Project:
    effective_boundary = override or project.boundary

    if (
        override is not None
        and override.source_type == BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR
    ):
        effective_boundary = None

    if override is None:
        source_candidate = getattr(project, "_runtime_source_boundary_candidate", None)
        if (
            source_candidate is not None
            and source_candidate.review_status == "rejected"
        ):
            effective_boundary = None

    setattr(project, "effective_boundary", effective_boundary)
    return project


def _attach_effective_boundaries(session: Session, projects: list[Project]) -> list[Project]:
    if not projects:
        return projects

    project_ids = [project.project_id for project in projects]
    overrides = {
        item.project_id: item
        for item in session.scalars(
            select(ProjectBoundaryOverride).where(ProjectBoundaryOverride.project_id.in_(project_ids))
        ).all()
    }
    source_candidates = list(
        session.scalars(
            select(ProjectBoundaryCandidate).where(ProjectBoundaryCandidate.project_id.in_(project_ids))
        ).all()
    )

    for project in projects:
        setattr(
            project,
            "_runtime_source_boundary_candidate",
            find_matching_source_boundary_candidate(
                source_boundary=project.boundary,
                boundary_candidates=[
                    candidate
                    for candidate in source_candidates
                    if candidate.project_id == project.project_id
                ],
            ),
        )
        _attach_effective_boundary(project, override=overrides.get(project.project_id))
    return projects


def check_database_readiness(engine: Engine) -> tuple[bool, str]:
    try:
        inspector = inspect(engine)
        if not inspector.has_table(Project.__tablename__):
            return False, "project table is missing"

        with Session(engine) as session:
            session.execute(select(Project.project_id).limit(1)).first()
        return True, "database is ready"
    except Exception as error:  # pragma: no cover - exercised via response assertions
        return False, f"database readiness check failed: {error}"


def list_projects(session: Session) -> list[Project]:
    statement = (
        select(Project)
        .options(
            selectinload(Project.boundary),
            selectinload(Project.buildings)
            .selectinload(ProjectBuilding.floorplan_summaries)
            .selectinload(ProjectBuildingFloorplan.floorplan),
            selectinload(Project.buildings)
            .selectinload(ProjectBuilding.room_snapshots)
            .selectinload(ProjectBuildingRoom.sales_run),
            selectinload(Project.buildings).selectinload(ProjectBuilding.room_status_overrides),
            selectinload(Project.notes),
            selectinload(Project.floorplans).selectinload(ProjectFloorplan.images),
            selectinload(Project.floorplans).selectinload(ProjectFloorplan.metrics),
            selectinload(Project.floorplans).selectinload(ProjectFloorplan.photos),
            selectinload(Project.floorplans).selectinload(ProjectFloorplan.notes),
            selectinload(Project.floorplans).selectinload(ProjectFloorplan.spots),
            selectinload(Project.floorplans).selectinload(ProjectFloorplan.mobile_supplement),
            selectinload(Project.floorplans)
            .selectinload(ProjectFloorplan.images)
            .selectinload(ProjectFloorplanImage.overlay_settings),
        )
        .order_by(Project.display_name.asc(), Project.project_id.asc())
    )
    projects = list(session.scalars(statement).all())
    return _attach_effective_boundaries(session, projects)


def _finalize_project_sales_summary_counts(
    *,
    available: int | None,
    pending: int | None,
    sold: int | None,
    unknown: int | None,
) -> dict[str, int | None]:
    available_count = int(available or 0)
    pending_count = int(pending or 0)
    sold_count = int(sold or 0)
    unknown_count = int(unknown or 0)
    total_count = available_count + pending_count + sold_count + unknown_count
    if total_count <= 0:
        return {
            "sales_available_room_count": None,
            "sales_pending_room_count": None,
            "sales_sold_room_count": None,
            "sales_unknown_room_count": None,
            "sales_total_room_count": None,
            "sales_sold_rate_percent": None,
        }

    return {
        "sales_available_room_count": available_count,
        "sales_pending_room_count": pending_count,
        "sales_sold_room_count": sold_count,
        "sales_unknown_room_count": unknown_count,
        "sales_total_room_count": total_count,
        "sales_sold_rate_percent": round((sold_count / total_count) * 100),
    }


def load_project_sales_summary_by_project_id(
    session: Session,
) -> dict[str, dict[str, int | None]]:
    summary_by_project_id: dict[str, dict[str, int]] = {}

    summary_rows = session.execute(
        select(
            ProjectBuildingFloorplan.project_id,
            func.sum(ProjectBuildingFloorplan.available_room_count),
            func.sum(ProjectBuildingFloorplan.pending_room_count),
            func.sum(ProjectBuildingFloorplan.sold_room_count),
            func.sum(ProjectBuildingFloorplan.unknown_room_count),
        ).group_by(ProjectBuildingFloorplan.project_id)
    ).all()
    for project_id, available, pending, sold, unknown in summary_rows:
        summary_by_project_id[str(project_id)] = {
            "available": int(available or 0),
            "pending": int(pending or 0),
            "sold": int(sold or 0),
            "unknown": int(unknown or 0),
        }

    latest_runs = (
        select(
            ProjectBuildingRoom.project_id.label("project_id"),
            ProjectBuildingRoom.building_id.label("building_id"),
            ProjectBuildingRoom.sales_run_id.label("sales_run_id"),
            func.row_number()
            .over(
                partition_by=ProjectBuildingRoom.building_id,
                order_by=(
                    ProjectBuildingSalesRun.capture_time.desc(),
                    ProjectBuildingRoom.sales_run_id.desc(),
                ),
            )
            .label("run_rank"),
        )
        .join(
            ProjectBuildingSalesRun,
            ProjectBuildingSalesRun.sales_run_id == ProjectBuildingRoom.sales_run_id,
        )
        .where(ProjectBuildingSalesRun.status.in_(("success", "partial")))
        .group_by(
            ProjectBuildingRoom.project_id,
            ProjectBuildingRoom.building_id,
            ProjectBuildingRoom.sales_run_id,
            ProjectBuildingSalesRun.capture_time,
        )
        .subquery()
    )
    buildings_with_summaries = select(distinct(ProjectBuildingFloorplan.building_id))
    room_override_match = and_(
        ProjectBuildingRoomStatusOverride.project_id == ProjectBuildingRoom.project_id,
        ProjectBuildingRoomStatusOverride.building_id == ProjectBuildingRoom.building_id,
        func.coalesce(ProjectBuildingRoomStatusOverride.unit_no, "")
        == func.coalesce(ProjectBuildingRoom.unit_no, ""),
        func.coalesce(ProjectBuildingRoomStatusOverride.floor_no, "")
        == func.coalesce(ProjectBuildingRoom.floor_no, ""),
        func.coalesce(ProjectBuildingRoomStatusOverride.room_no, "")
        == func.coalesce(ProjectBuildingRoom.room_no, ""),
        func.coalesce(ProjectBuildingRoomStatusOverride.room_label, "")
        == func.coalesce(ProjectBuildingRoom.room_label, ""),
    )
    effective_status_code = func.lower(
        func.coalesce(
            ProjectBuildingRoomStatusOverride.status_code,
            ProjectBuildingRoom.status_code,
            "",
        )
    )
    effective_status_color = func.lower(
        func.coalesce(
            ProjectBuildingRoomStatusOverride.status_color,
            ProjectBuildingRoom.status_color,
            "",
        )
    )
    available_case = case(
        (
            effective_status_code.in_(("unsold", "available", "在售", "待售", "未售", "可售")),
            1,
        ),
        (
            effective_status_color.in_(("#33cc00", "#00cc33", "rgb(51,204,0)")),
            1,
        ),
        else_=0,
    )
    sold_case = case(
        (
            effective_status_code.in_(("sold", "售完", "已售")),
            1,
        ),
        (
            effective_status_color.in_(("#ff0000", "rgb(255,0,0)")),
            1,
        ),
        else_=0,
    )
    pending_case = case(
        (
            effective_status_code.in_(
                ("pending", "locked", "锁定", "已锁定", "认购", "待定")
            ),
            1,
        ),
        (
            effective_status_color.in_(("#ffcc99", "#ff9900", "rgb(255,204,153)")),
            1,
        ),
        else_=0,
    )
    unknown_case = case(
        (((available_case + sold_case + pending_case) == 0), 1),
        else_=0,
    )
    fallback_rows = session.execute(
        select(
            latest_runs.c.project_id,
            func.sum(available_case),
            func.sum(pending_case),
            func.sum(sold_case),
            func.sum(unknown_case),
        )
        .join(
            ProjectBuildingRoom,
            and_(
                ProjectBuildingRoom.building_id == latest_runs.c.building_id,
                ProjectBuildingRoom.sales_run_id == latest_runs.c.sales_run_id,
            ),
        )
        .outerjoin(ProjectBuildingRoomStatusOverride, room_override_match)
        .where(latest_runs.c.run_rank == 1)
        .where(ProjectBuildingRoom.building_id.not_in(buildings_with_summaries))
        .group_by(latest_runs.c.project_id)
    ).all()
    for project_id, available, pending, sold, unknown in fallback_rows:
        bucket = summary_by_project_id.setdefault(
            str(project_id),
            {
                "available": 0,
                "pending": 0,
                "sold": 0,
                "unknown": 0,
            },
        )
        bucket["available"] += int(available or 0)
        bucket["pending"] += int(pending or 0)
        bucket["sold"] += int(sold or 0)
        bucket["unknown"] += int(unknown or 0)

    return {
        project_id: _finalize_project_sales_summary_counts(
            available=counts["available"],
            pending=counts["pending"],
            sold=counts["sold"],
            unknown=counts["unknown"],
        )
        for project_id, counts in summary_by_project_id.items()
    }


def list_projects_for_listing(
    session: Session,
) -> tuple[list[Project], dict[str, dict[str, int | None]]]:
    statement = (
        select(Project)
        .options(selectinload(Project.boundary))
        .order_by(Project.display_name.asc(), Project.project_id.asc())
    )
    projects = list(session.scalars(statement).all())
    _attach_effective_boundaries(session, projects)
    sales_summary_by_project_id = load_project_sales_summary_by_project_id(session)
    return projects, sales_summary_by_project_id


def get_project_by_id(
    session: Session,
    project_id: str,
    *,
    include_rooms: bool = True,
    include_notes: bool = True,
    include_media: bool = True,
) -> Project | None:
    options = [
        selectinload(Project.boundary),
        selectinload(Project.buildings)
        .selectinload(ProjectBuilding.floorplan_summaries)
        .selectinload(ProjectBuildingFloorplan.floorplan),
    ]
    if include_rooms:
        options.extend(
            [
                selectinload(Project.buildings)
                .selectinload(ProjectBuilding.room_snapshots)
                .selectinload(ProjectBuildingRoom.sales_run),
                selectinload(Project.buildings).selectinload(ProjectBuilding.room_status_overrides),
            ]
        )
    if include_notes:
        options.append(selectinload(Project.notes))
    if include_media:
        options.extend(
            [
                selectinload(Project.floorplans).selectinload(ProjectFloorplan.images),
                selectinload(Project.floorplans).selectinload(ProjectFloorplan.metrics),
                selectinload(Project.floorplans).selectinload(ProjectFloorplan.photos),
                selectinload(Project.floorplans).selectinload(ProjectFloorplan.notes),
                selectinload(Project.floorplans).selectinload(ProjectFloorplan.spots),
                selectinload(Project.floorplans).selectinload(ProjectFloorplan.mobile_supplement),
                selectinload(Project.floorplans)
                .selectinload(ProjectFloorplan.images)
                .selectinload(ProjectFloorplanImage.overlay_settings),
            ]
        )

    statement = select(Project).options(*options).where(Project.project_id == project_id)
    project = session.scalars(statement).one_or_none()
    if project is None:
        return None
    _attach_effective_boundaries(session, [project])
    return project
