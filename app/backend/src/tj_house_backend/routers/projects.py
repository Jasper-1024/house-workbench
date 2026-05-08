from __future__ import annotations

from typing import Union

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from ..api_context import (
    BackendApiContext,
    build_edit_conflict_response,
    require_edit_lease_only,
    require_project_write,
)
from ..edit_concurrency import EditConflictError
from ..project_edit_session_service import save_project_edit_session
from ..project_note_editing import add_project_note, delete_project_note, update_project_note
from ..project_read_models import (
    read_project_detail_response,
    read_project_edit_context_response,
    read_project_list_response,
)
from ..project_editing import create_local_project
from ..project_serialization import serialize_project_edit_context
from ..schemas import (
    ProjectCreateRequest,
    ProjectCreateResponse,
    ProjectDetailResponse,
    ProjectEditContextResponse,
    ProjectEditSessionRequest,
    ProjectListResponse,
    ProjectNoteWriteRequest,
)


def create_projects_router(context: BackendApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/projects", response_model=ProjectListResponse)
    async def read_projects() -> ProjectListResponse:
        with context.session_factory() as session:
            return read_project_list_response(session)

    @router.post("/projects", response_model=ProjectCreateResponse, status_code=201)
    async def create_project(
        request: ProjectCreateRequest,
        http_request: Request,
    ) -> Union[ProjectCreateResponse, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_edit_lease_only(
                    session,
                    context=context,
                    http_request=http_request,
                )
                project = create_local_project(
                    session,
                    longitude_gcj02=request.longitude_gcj02,
                    latitude_gcj02=request.latitude_gcj02,
                    district=request.district,
                )
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        return ProjectCreateResponse(project_id=project.project_id)

    @router.get("/projects/{project_id}", response_model=ProjectDetailResponse)
    async def read_project(project_id: str) -> ProjectDetailResponse:
        with context.session_factory() as session:
            response = read_project_detail_response(session, project_id=project_id)
            if response is None:
                raise HTTPException(status_code=404, detail="project not found")
            return response

    @router.post("/projects/{project_id}/notes", response_model=ProjectDetailResponse)
    async def create_project_note_route(
        project_id: str,
        request: ProjectNoteWriteRequest,
    ) -> ProjectDetailResponse:
        with context.session_factory.begin() as session:
            try:
                add_project_note(
                    session,
                    project_id=project_id,
                    body=request.body,
                    sort_order=request.sort_order,
                )
                response = read_project_detail_response(session, project_id=project_id)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="project not found")
        return response

    @router.put("/projects/{project_id}/notes/{note_id}", response_model=ProjectDetailResponse)
    async def update_project_note_route(
        project_id: str,
        note_id: str,
        request: ProjectNoteWriteRequest,
        http_request: Request,
    ) -> Union[ProjectDetailResponse, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_project_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                )
                update_project_note(
                    session,
                    project_id=project_id,
                    note_id=note_id,
                    body=request.body,
                    sort_order=request.sort_order,
                )
                response = read_project_detail_response(session, project_id=project_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="project not found")
        return response

    @router.delete("/projects/{project_id}/notes/{note_id}", response_model=ProjectDetailResponse)
    async def delete_project_note_route(
        project_id: str,
        note_id: str,
        http_request: Request,
    ) -> Union[ProjectDetailResponse, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_project_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                )
                delete_project_note(
                    session,
                    project_id=project_id,
                    note_id=note_id,
                )
                response = read_project_detail_response(session, project_id=project_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="project not found")
        return response

    @router.get("/projects/{project_id}/edit-context", response_model=ProjectEditContextResponse)
    async def read_project_edit_context(project_id: str) -> ProjectEditContextResponse:
        with context.session_factory() as session:
            response = read_project_edit_context_response(session, project_id=project_id)
            if response is None:
                raise HTTPException(status_code=404, detail="project not found")
            return response

    @router.put("/projects/{project_id}/edit-session", response_model=ProjectEditContextResponse)
    async def update_project_edit_session(
        project_id: str,
        request: ProjectEditSessionRequest,
        http_request: Request,
    ) -> Union[ProjectEditContextResponse, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_project_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                )
                bundle = save_project_edit_session(
                    session,
                    project_id=project_id,
                    field_overrides=request.field_overrides,
                    point_draft=(
                        request.point_draft.model_dump() if request.point_draft is not None else None
                    ),
                    building_point_drafts=[
                        item.model_dump() for item in request.building_point_drafts
                    ],
                    boundary_draft=(
                        request.boundary_draft.model_dump()
                        if request.boundary_draft is not None
                        else None
                    ),
                    clear_boundary_draft=request.clear_boundary_draft,
                    selected_boundary_group_id=request.selected_boundary_group_id,
                    deleted_boundary_group_ids=request.deleted_boundary_group_ids,
                    selected_boundary_candidate_id=request.selected_boundary_candidate_id,
                    deleted_boundary_candidate_ids=request.deleted_boundary_candidate_ids,
                )
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        return serialize_project_edit_context(bundle=bundle)

    return router
