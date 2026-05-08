from __future__ import annotations

from sqlalchemy.orm import Session

from .database import get_project_by_id, list_projects_for_listing
from .project_editing import get_project_edit_bundle
from .project_serialization import (
    serialize_project_detail,
    serialize_project_edit_context,
    serialize_project_list,
)
from .schemas import ProjectDetailResponse, ProjectEditContextResponse, ProjectListResponse


def read_project_list_response(session: Session) -> ProjectListResponse:
    projects, sales_summary_by_project_id = list_projects_for_listing(session)
    return serialize_project_list(
        projects,
        sales_summary_by_project_id=sales_summary_by_project_id,
    )


def read_project_detail_response(
    session: Session,
    *,
    project_id: str,
) -> ProjectDetailResponse | None:
    project = get_project_by_id(session, project_id)
    if project is None:
        return None
    return serialize_project_detail(project)


def read_project_edit_context_response(
    session: Session,
    *,
    project_id: str,
) -> ProjectEditContextResponse | None:
    bundle = get_project_edit_bundle(session, project_id)
    if bundle is None:
        return None
    return serialize_project_edit_context(bundle=bundle)
