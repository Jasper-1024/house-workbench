from __future__ import annotations

from typing import Union

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..api_context import BackendApiContext, build_edit_conflict_response
from ..edit_concurrency import (
    EditConflictError,
    acquire_edit_lease,
    read_edit_lease_status,
    read_request_user,
    release_edit_lease,
    renew_edit_lease,
)
from ..schemas import (
    EditLeaseAcquireRequest,
    EditLeaseReleaseRequest,
    EditLeaseRenewRequest,
    EditLeaseStatusResponse,
)


def create_edit_lease_router(context: BackendApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/edit-lease", response_model=EditLeaseStatusResponse)
    async def read_edit_lease() -> EditLeaseStatusResponse:
        with context.session_factory.begin() as session:
            return read_edit_lease_status(session, settings=context.settings)

    @router.post("/edit-lease/acquire", response_model=EditLeaseStatusResponse)
    async def acquire_global_edit_lease(
        request: EditLeaseAcquireRequest,
        http_request: Request,
    ) -> Union[EditLeaseStatusResponse, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                return acquire_edit_lease(
                    session,
                    settings=context.settings,
                    holder_user=read_request_user(http_request.headers),
                    client_id=request.client_id,
                    editing_project_id=request.editing_project_id,
                )
            except EditConflictError as error:
                return build_edit_conflict_response(error)

    @router.post("/edit-lease/renew", response_model=EditLeaseStatusResponse)
    async def renew_global_edit_lease(
        request: EditLeaseRenewRequest,
        http_request: Request,
    ) -> Union[EditLeaseStatusResponse, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                return renew_edit_lease(
                    session,
                    settings=context.settings,
                    holder_user=read_request_user(http_request.headers),
                    client_id=request.client_id,
                    lease_token=request.lease_token,
                    editing_project_id=request.editing_project_id,
                )
            except EditConflictError as error:
                return build_edit_conflict_response(error)

    @router.post("/edit-lease/release", response_model=EditLeaseStatusResponse)
    async def release_global_edit_lease(
        request: EditLeaseReleaseRequest,
        http_request: Request,
    ) -> EditLeaseStatusResponse:
        with context.session_factory.begin() as session:
            return release_edit_lease(
                session,
                settings=context.settings,
                holder_user=read_request_user(http_request.headers),
                client_id=request.client_id,
                lease_token=request.lease_token,
            )

    return router
