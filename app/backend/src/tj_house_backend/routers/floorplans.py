from __future__ import annotations

from typing import Optional, Union

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select

from ..api_context import (
    BackendApiContext,
    build_edit_conflict_response,
    require_floorplan_write,
    require_project_write,
)
from ..edit_concurrency import EditConflictError
from ..decision_tags import build_project_decision_tag_counts
from ..floorplan_editing import (
    UNSET,
    add_floorplan_image,
    add_floorplan_note,
    add_floorplan_photo,
    create_floorplan,
    delete_local_media_file,
    delete_floorplan,
    delete_floorplan_image,
    delete_floorplan_note,
    delete_floorplan_photo,
    find_duplicate_floorplan_image,
    find_duplicate_floorplan_photo,
    save_uploaded_media,
    save_floorplan_edit_session,
    update_floorplan,
    update_floorplan_decision_tag,
    update_floorplan_note,
)
from ..floorplan_read_models import read_floorplan_response
from ..models import ProjectFloorplan
from ..project_note_editing import bump_project_edit_revision
from ..schemas import (
    ProjectDecisionTagCounts,
    ProjectFloorplanEditSessionRequest,
    ProjectFloorplanDecisionTagResponse,
    ProjectFloorplanDecisionTagWriteRequest,
    ProjectFloorplanMedia,
    ProjectFloorplanNoteWriteRequest,
    ProjectFloorplanWriteRequest,
)


def create_floorplans_router(context: BackendApiContext) -> APIRouter:
    router = APIRouter()

    @router.post("/projects/{project_id}/floorplans", response_model=ProjectFloorplanMedia)
    async def create_project_floorplan(
        project_id: str,
        request: ProjectFloorplanWriteRequest,
        http_request: Request,
    ) -> Union[ProjectFloorplanMedia, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_project_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                )
                floorplan = create_floorplan(session, project_id, request.model_dump())
                bump_project_edit_revision(session, project_id)
                response = read_floorplan_response(session, floorplan_id=floorplan.floorplan_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.put(
        "/projects/{project_id}/floorplans/{floorplan_id}",
        response_model=ProjectFloorplanMedia,
    )
    async def update_project_floorplan(
        project_id: str,
        floorplan_id: str,
        request: ProjectFloorplanWriteRequest,
        http_request: Request,
    ) -> Union[ProjectFloorplanMedia, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_floorplan_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                )
                floorplan = update_floorplan(
                    session,
                    project_id,
                    floorplan_id,
                    request.model_dump(exclude_unset=True),
                )
                response = read_floorplan_response(session, floorplan_id=floorplan.floorplan_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.put(
        "/projects/{project_id}/floorplans/{floorplan_id}/decision-tag",
        response_model=ProjectFloorplanDecisionTagResponse,
    )
    async def update_project_floorplan_decision_tag_route(
        project_id: str,
        floorplan_id: str,
        request: ProjectFloorplanDecisionTagWriteRequest,
    ) -> ProjectFloorplanDecisionTagResponse:
        with context.session_factory.begin() as session:
            try:
                floorplan = update_floorplan_decision_tag(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    decision_tag=request.decision_tag,
                )
                decision_tag_counts = build_project_decision_tag_counts(
                    session.scalars(
                        select(ProjectFloorplan.decision_tag_code).where(
                            ProjectFloorplan.project_id == project_id
                        )
                    ).all()
                )
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error

        return ProjectFloorplanDecisionTagResponse(
            project_id=project_id,
            floorplan_id=floorplan.floorplan_id,
            decision_tag=floorplan.decision_tag_code,
            decision_tag_counts=ProjectDecisionTagCounts(**decision_tag_counts),
        )

    @router.put(
        "/projects/{project_id}/floorplans/{floorplan_id}/edit-session",
        response_model=ProjectFloorplanMedia,
    )
    async def update_project_floorplan_edit_session(
        project_id: str,
        floorplan_id: str,
        request: ProjectFloorplanEditSessionRequest,
        http_request: Request,
    ) -> Union[ProjectFloorplanMedia, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_floorplan_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                )
                floorplan = save_floorplan_edit_session(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    payload=request.floorplan.model_dump(exclude_unset=True),
                    spots=[item.model_dump(exclude_unset=True) for item in request.spots],
                    photo_spot_updates=[
                        item.model_dump(exclude_unset=True)
                        for item in request.photo_spot_updates
                    ],
                    image_overlay_updates=[
                        item.model_dump(exclude_unset=True)
                        for item in request.image_overlay_updates
                    ],
                    note_updates=[
                        item.model_dump(exclude_unset=True) for item in request.note_updates
                    ],
                    deleted_image_ids=request.deleted_image_ids,
                    deleted_photo_ids=request.deleted_photo_ids,
                    deleted_note_ids=request.deleted_note_ids,
                )
                response = read_floorplan_response(session, floorplan_id=floorplan.floorplan_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.delete(
        "/projects/{project_id}/floorplans/{floorplan_id}",
        status_code=204,
        response_model=None,
    )
    async def delete_project_floorplan(
        project_id: str,
        floorplan_id: str,
        http_request: Request,
    ) -> Union[Response, JSONResponse]:
        deleted_media_relative_paths: list[str] = []
        with context.session_factory.begin() as session:
            try:
                require_project_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                )
                deleted_media_relative_paths = delete_floorplan(
                    session,
                    project_id,
                    floorplan_id,
                )
                bump_project_edit_revision(session, project_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
        for media_relative_path in deleted_media_relative_paths:
            delete_local_media_file(
                media_root=context.settings.media_root,
                media_relative_path=media_relative_path,
            )
        return Response(status_code=204)

    @router.post(
        "/projects/{project_id}/floorplans/{floorplan_id}/images",
        response_model=ProjectFloorplanMedia,
    )
    async def upload_project_floorplan_image(
        project_id: str,
        floorplan_id: str,
        kind: str = Form(...),
        label: Optional[str] = Form(None),
        file: UploadFile = File(...),
    ) -> ProjectFloorplanMedia:
        try:
            data = await file.read()
        finally:
            await file.close()
        if not data:
            raise HTTPException(status_code=400, detail="uploaded file is empty")

        with context.session_factory.begin() as session:
            try:
                duplicate_image = find_duplicate_floorplan_image(
                    session,
                    media_root=context.settings.media_root,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    kind=kind,
                    label=label,
                    data=data,
                )
                if duplicate_image is not None:
                    response = read_floorplan_response(session, floorplan_id=floorplan_id)
                    if response is None:
                        raise HTTPException(status_code=404, detail="floorplan not found")
                    return response
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        try:
            media_file_name, media_relative_path = save_uploaded_media(
                media_root=context.settings.media_root,
                project_id=project_id,
                floorplan_id=floorplan_id,
                category="images",
                original_filename=file.filename,
                content_type=file.content_type,
                data=data,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

        try:
            with context.session_factory.begin() as session:
                add_floorplan_image(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    kind=kind,
                    label=label,
                    media_file_name=media_file_name,
                    media_relative_path=media_relative_path,
                )
                response = read_floorplan_response(session, floorplan_id=floorplan_id)
        except LookupError as error:
            delete_local_media_file(
                media_root=context.settings.media_root,
                media_relative_path=media_relative_path,
            )
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            delete_local_media_file(
                media_root=context.settings.media_root,
                media_relative_path=media_relative_path,
            )
            raise HTTPException(status_code=400, detail=str(error)) from error
        except Exception:
            delete_local_media_file(
                media_root=context.settings.media_root,
                media_relative_path=media_relative_path,
            )
            raise
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.delete(
        "/projects/{project_id}/floorplans/{floorplan_id}/images/{image_id}",
        response_model=ProjectFloorplanMedia,
    )
    async def delete_project_floorplan_image(
        project_id: str,
        floorplan_id: str,
        image_id: str,
        http_request: Request,
    ) -> Union[ProjectFloorplanMedia, JSONResponse]:
        deleted_media_relative_path: str | None = None
        with context.session_factory.begin() as session:
            try:
                require_floorplan_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                )
                deleted_media_relative_path = delete_floorplan_image(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    image_id=image_id,
                )
                response = read_floorplan_response(session, floorplan_id=floorplan_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
        delete_local_media_file(
            media_root=context.settings.media_root,
            media_relative_path=deleted_media_relative_path,
        )
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.post(
        "/projects/{project_id}/floorplans/{floorplan_id}/photos",
        response_model=ProjectFloorplanMedia,
    )
    async def upload_project_floorplan_photo(
        project_id: str,
        floorplan_id: str,
        spot_id: Optional[str] = Form(None),
        title: Optional[str] = Form(None),
        file: UploadFile = File(...),
    ) -> ProjectFloorplanMedia:
        try:
            data = await file.read()
        finally:
            await file.close()
        if not data:
            raise HTTPException(status_code=400, detail="uploaded file is empty")

        with context.session_factory.begin() as session:
            try:
                duplicate_photo = find_duplicate_floorplan_photo(
                    session,
                    media_root=context.settings.media_root,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    title=title,
                    data=data,
                )
                if duplicate_photo is not None:
                    response = read_floorplan_response(session, floorplan_id=floorplan_id)
                    if response is None:
                        raise HTTPException(status_code=404, detail="floorplan not found")
                    return response
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        try:
            media_file_name, media_relative_path = save_uploaded_media(
                media_root=context.settings.media_root,
                project_id=project_id,
                floorplan_id=floorplan_id,
                category="photos",
                original_filename=file.filename,
                content_type=file.content_type,
                data=data,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

        try:
            with context.session_factory.begin() as session:
                add_floorplan_photo(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    spot_id=spot_id,
                    title=title,
                    media_file_name=media_file_name,
                    media_relative_path=media_relative_path,
                )
                response = read_floorplan_response(session, floorplan_id=floorplan_id)
        except LookupError as error:
            delete_local_media_file(
                media_root=context.settings.media_root,
                media_relative_path=media_relative_path,
            )
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            delete_local_media_file(
                media_root=context.settings.media_root,
                media_relative_path=media_relative_path,
            )
            raise HTTPException(status_code=400, detail=str(error)) from error
        except Exception:
            delete_local_media_file(
                media_root=context.settings.media_root,
                media_relative_path=media_relative_path,
            )
            raise
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.delete(
        "/projects/{project_id}/floorplans/{floorplan_id}/photos/{photo_id}",
        response_model=ProjectFloorplanMedia,
    )
    async def delete_project_floorplan_photo(
        project_id: str,
        floorplan_id: str,
        photo_id: str,
        http_request: Request,
    ) -> Union[ProjectFloorplanMedia, JSONResponse]:
        deleted_media_relative_path: str | None = None
        with context.session_factory.begin() as session:
            try:
                require_floorplan_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                )
                deleted_media_relative_path = delete_floorplan_photo(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    photo_id=photo_id,
                )
                response = read_floorplan_response(session, floorplan_id=floorplan_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
        delete_local_media_file(
            media_root=context.settings.media_root,
            media_relative_path=deleted_media_relative_path,
        )
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.post(
        "/projects/{project_id}/floorplans/{floorplan_id}/notes",
        response_model=ProjectFloorplanMedia,
    )
    async def create_project_floorplan_note(
        project_id: str,
        floorplan_id: str,
        request: ProjectFloorplanNoteWriteRequest,
    ) -> ProjectFloorplanMedia:
        with context.session_factory.begin() as session:
            try:
                add_floorplan_note(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    body=request.body,
                    spot_id=request.spot_id,
                    sort_order=request.sort_order,
                )
                response = read_floorplan_response(session, floorplan_id=floorplan_id)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.put(
        "/projects/{project_id}/floorplans/{floorplan_id}/notes/{note_id}",
        response_model=ProjectFloorplanMedia,
    )
    async def update_project_floorplan_note(
        project_id: str,
        floorplan_id: str,
        note_id: str,
        request: ProjectFloorplanNoteWriteRequest,
        http_request: Request,
    ) -> Union[ProjectFloorplanMedia, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_floorplan_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                )
                update_floorplan_note(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    note_id=note_id,
                    body=request.body,
                    spot_id=(
                        request.spot_id if "spot_id" in request.model_fields_set else UNSET
                    ),
                    sort_order=(
                        request.sort_order
                        if "sort_order" in request.model_fields_set
                        else UNSET
                    ),
                )
                response = read_floorplan_response(session, floorplan_id=floorplan_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    @router.delete(
        "/projects/{project_id}/floorplans/{floorplan_id}/notes/{note_id}",
        response_model=ProjectFloorplanMedia,
    )
    async def delete_project_floorplan_note(
        project_id: str,
        floorplan_id: str,
        note_id: str,
        http_request: Request,
    ) -> Union[ProjectFloorplanMedia, JSONResponse]:
        with context.session_factory.begin() as session:
            try:
                require_floorplan_write(
                    session,
                    context=context,
                    http_request=http_request,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                )
                delete_floorplan_note(
                    session,
                    project_id=project_id,
                    floorplan_id=floorplan_id,
                    note_id=note_id,
                )
                response = read_floorplan_response(session, floorplan_id=floorplan_id)
            except EditConflictError as error:
                return build_edit_conflict_response(error)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
        if response is None:
            raise HTTPException(status_code=404, detail="floorplan not found")
        return response

    return router
