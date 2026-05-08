from __future__ import annotations

from typing import Union

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from ..api_context import BackendApiContext, build_edit_conflict_response, require_project_write
from ..building_sales_editing import save_building_sales_edit_session
from ..edit_concurrency import EditConflictError
from ..project_note_editing import bump_project_edit_revision
from ..project_read_models import read_project_detail_response
from ..schemas import ProjectBuildingSalesEditSessionRequest, ProjectDetailResponse


def create_building_sales_router(context: BackendApiContext) -> APIRouter:
    router = APIRouter()

    @router.put(
        "/projects/{project_id}/building-sales/edit-session",
        response_model=ProjectDetailResponse,
    )
    async def update_project_building_sales_edit_session(
        project_id: str,
        request: ProjectBuildingSalesEditSessionRequest,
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
                save_building_sales_edit_session(
                    session,
                    project_id=project_id,
                    room_updates=[item.model_dump() for item in request.room_updates],
                )
                bump_project_edit_revision(session, project_id)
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

    return router
