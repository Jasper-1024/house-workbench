from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from .models import Development, Project, ProjectBoundary, ProjectBoundaryOverride, ProjectBuilding
from .project_editing import (
    CANDIDATE_REVIEW_ACCEPTED,
    CANDIDATE_REVIEW_REJECTED,
    MANUAL_BUILDING_POINT_SOURCE,
    MANUAL_BUILDING_SOURCE_TYPE,
    ProjectEditBundle,
    clear_boundary_override,
    clear_point_override,
    ensure_source_boundary_candidate,
    get_project_edit_bundle,
    group_boundary_candidates,
    list_project_boundary_candidates,
    rebuild_effective_project,
    reset_accepted_boundary_candidates,
    resolve_effective_boundary,
    save_boundary_override_from_candidate,
    save_manual_boundary_clear_override,
    save_manual_boundary_override,
    save_manual_point_override,
    save_project_field_overrides,
    set_boundary_group_review_status,
    unique_ids,
)
from .project_note_editing import bump_project_edit_revision


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _points_match_gcj02(
    left_longitude: float | None,
    left_latitude: float | None,
    right_longitude: float | None,
    right_latitude: float | None,
    *,
    tolerance: float = 0.000001,
) -> bool:
    if (
        left_longitude is None
        or left_latitude is None
        or right_longitude is None
        or right_latitude is None
    ):
        return False
    return (
        abs(left_longitude - right_longitude) <= tolerance
        and abs(left_latitude - right_latitude) <= tolerance
    )


def _normalize_point_draft(point_draft: dict[str, Any] | None) -> tuple[float, float] | None:
    if not isinstance(point_draft, dict):
        return None

    raw_longitude = point_draft.get("longitude_gcj02")
    raw_latitude = point_draft.get("latitude_gcj02")
    if not isinstance(raw_longitude, (int, float)) or not isinstance(raw_latitude, (int, float)):
        return None
    return float(raw_longitude), float(raw_latitude)


def _normalize_building_name(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("building point draft has an invalid building_name")

    trimmed = value.strip()
    return trimmed or None


def _apply_point_edit_session(
    session: Session,
    *,
    project_id: str,
    source_project: Development,
    point_draft: dict[str, Any] | None,
) -> None:
    normalized_point = _normalize_point_draft(point_draft)
    if normalized_point is None:
        return

    if _points_match_gcj02(
        normalized_point[0],
        normalized_point[1],
        source_project.longitude_gcj02,
        source_project.latitude_gcj02,
    ):
        clear_point_override(session, project_id=project_id)
        return

    save_manual_point_override(
        session,
        project_id=project_id,
        longitude_gcj02=normalized_point[0],
        latitude_gcj02=normalized_point[1],
        note="unified-project-edit-mode",
    )


def _apply_building_point_edit_session(
    session: Session,
    *,
    project: Project,
    building_point_drafts: list[dict[str, Any]],
) -> None:
    if not building_point_drafts:
        return

    buildings = list(getattr(project, "buildings", []) or [])
    building_by_id = {building.building_id: building for building in buildings}
    seen_building_ids: set[str] = set()
    next_sort_order = (
        max((int(building.sort_order or 0) for building in buildings), default=-1) + 1
    )

    for draft in building_point_drafts:
        building_id = draft.get("building_id")
        if not isinstance(building_id, str) or not building_id:
            raise ValueError("building point draft is missing a valid building_id")
        if building_id in seen_building_ids:
            raise ValueError(f"duplicate building point draft for {building_id}")
        seen_building_ids.add(building_id)

        building = building_by_id.get(building_id)
        normalized_point = _normalize_point_draft(draft)
        if normalized_point is None:
            raise ValueError(f"building point draft is invalid for {building_id}")
        normalized_name = _normalize_building_name(draft.get("building_name"))
        is_new = bool(draft.get("is_new"))

        if building is None:
            if not is_new:
                raise LookupError(f"project building not found: {building_id}")
            if not normalized_name:
                raise ValueError(f"new building draft is missing a valid building_name: {building_id}")

            created_building = ProjectBuilding(
                building_id=f"{project.project_id}:manual-building:{uuid4().hex[:12]}",
                project_id=project.project_id,
                building_name=normalized_name,
                source_type=MANUAL_BUILDING_SOURCE_TYPE,
                sort_order=next_sort_order,
                point_longitude_gcj02=normalized_point[0],
                point_latitude_gcj02=normalized_point[1],
                point_source=MANUAL_BUILDING_POINT_SOURCE,
                edit_revision=1,
            )
            created_building.project = project
            next_sort_order += 1
            session.add(created_building)
            buildings.append(created_building)
            building_by_id[created_building.building_id] = created_building
            continue

        if normalized_name is None and is_new:
            raise ValueError(f"new building draft is missing a valid building_name: {building_id}")

        point_changed = not _points_match_gcj02(
            normalized_point[0],
            normalized_point[1],
            building.point_longitude_gcj02,
            building.point_latitude_gcj02,
        )
        name_changed = normalized_name is not None and normalized_name != building.building_name

        if not point_changed and not name_changed:
            continue

        if name_changed:
            building.building_name = normalized_name

        if point_changed:
            building.point_longitude_gcj02 = normalized_point[0]
            building.point_latitude_gcj02 = normalized_point[1]
            building.point_source = MANUAL_BUILDING_POINT_SOURCE

        if building.source_type is None and is_new:
            building.source_type = MANUAL_BUILDING_SOURCE_TYPE

        building.edit_revision = int(building.edit_revision or 0) + 1


def _apply_boundary_edit_session(
    session: Session,
    *,
    project_id: str,
    source_boundary: ProjectBoundary | None,
    boundary_draft: dict[str, Any] | None,
    clear_boundary_draft: bool,
    selected_boundary_group_id: str | None,
    deleted_boundary_group_ids: list[str],
    selected_boundary_candidate_id: str | None,
    deleted_boundary_candidate_ids: list[str],
) -> None:
    source_boundary_candidate = ensure_source_boundary_candidate(
        session,
        project_id=project_id,
        source_boundary=source_boundary,
    )
    boundary_candidates = list_project_boundary_candidates(session, project_id)
    current_effective_boundary = resolve_effective_boundary(
        source_boundary=source_boundary,
        boundary_override=session.get(ProjectBoundaryOverride, project_id),
        boundary_candidates=boundary_candidates,
    )
    candidate_groups = group_boundary_candidates(
        project_id=project_id,
        boundary_candidates=boundary_candidates,
        source_boundary_candidate_id=(
            source_boundary_candidate.candidate_id if source_boundary_candidate is not None else None
        ),
        selected_boundary_group_id=None,
        effective_boundary=current_effective_boundary,
    )

    candidate_group_by_id = {group.group_id: group for group in candidate_groups}
    candidate_to_group_id = {
        member.candidate_id: group.group_id
        for group in candidate_groups
        for member in group.members
    }

    deleted_group_ids = unique_ids(
        [
            group_id
            for group_id in deleted_boundary_group_ids
            if group_id in candidate_group_by_id
        ]
        + [
            candidate_to_group_id[candidate_id]
            for candidate_id in deleted_boundary_candidate_ids
            if candidate_id in candidate_to_group_id
        ]
    )
    selected_group_id = selected_boundary_group_id
    if selected_group_id is None and selected_boundary_candidate_id:
        selected_group_id = candidate_to_group_id.get(selected_boundary_candidate_id)

    if selected_group_id and selected_group_id in deleted_group_ids:
        raise ValueError("selected boundary group cannot also be deleted")

    now = _utc_now_iso()
    for group_id in deleted_group_ids:
        group = candidate_group_by_id[group_id]
        set_boundary_group_review_status(
            group,
            review_status=CANDIDATE_REVIEW_REJECTED,
            reviewed_at=now,
        )

    if boundary_draft is not None:
        save_manual_boundary_override(
            session,
            project_id=project_id,
            boundary_draft=boundary_draft,
        )
        return

    if clear_boundary_draft and not selected_group_id:
        save_manual_boundary_clear_override(
            session,
            project_id=project_id,
        )
        return

    if not selected_group_id:
        current_override = session.get(ProjectBoundaryOverride, project_id)
        if current_override is not None and current_override.source_candidate_id:
            current_group_id = candidate_to_group_id.get(current_override.source_candidate_id)
            if current_group_id in deleted_group_ids:
                clear_boundary_override(session, project_id=project_id)
        return

    selected_group = candidate_group_by_id.get(selected_group_id)
    if selected_group is None:
        raise LookupError("project boundary group not found")

    reset_accepted_boundary_candidates(session, project_id)
    set_boundary_group_review_status(
        selected_group,
        review_status=CANDIDATE_REVIEW_ACCEPTED,
        reviewed_at=now,
    )

    if selected_group.source_backed:
        clear_boundary_override(session, project_id=project_id)
        return

    save_boundary_override_from_candidate(
        session,
        project_id=project_id,
        candidate_id=selected_group.representative.candidate_id,
        reset_accepted=False,
    )


def save_project_edit_session(
    session: Session,
    *,
    project_id: str,
    field_overrides: dict[str, Any],
    point_draft: dict[str, Any] | None,
    building_point_drafts: list[dict[str, Any]],
    boundary_draft: dict[str, Any] | None,
    clear_boundary_draft: bool,
    selected_boundary_group_id: str | None,
    deleted_boundary_group_ids: list[str],
    selected_boundary_candidate_id: str | None,
    deleted_boundary_candidate_ids: list[str],
) -> ProjectEditBundle:
    bundle = get_project_edit_bundle(session, project_id)
    if bundle is None:
        raise LookupError("project not found")

    save_project_field_overrides(
        session,
        project_id=project_id,
        source_project=bundle.source_effective_project,
        field_overrides=field_overrides,
    )
    _apply_point_edit_session(
        session,
        project_id=project_id,
        source_project=bundle.source_project,
        point_draft=point_draft,
    )
    _apply_building_point_edit_session(
        session,
        project=bundle.project,
        building_point_drafts=building_point_drafts,
    )
    _apply_boundary_edit_session(
        session,
        project_id=project_id,
        source_boundary=bundle.source_boundary,
        boundary_draft=boundary_draft,
        clear_boundary_draft=clear_boundary_draft,
        selected_boundary_group_id=selected_boundary_group_id,
        deleted_boundary_group_ids=deleted_boundary_group_ids,
        selected_boundary_candidate_id=selected_boundary_candidate_id,
        deleted_boundary_candidate_ids=deleted_boundary_candidate_ids,
    )
    rebuild_effective_project(session, project_id)
    bump_project_edit_revision(session, project_id)

    refreshed = get_project_edit_bundle(session, project_id)
    if refreshed is None:
        raise LookupError("project not found")
    return refreshed
