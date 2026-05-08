from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Response

from ..api_context import BackendApiContext
from ..decision_scenes import (
    add_scene_members,
    copy_scene,
    create_scene,
    delete_scene,
    export_scene_markdown,
    list_scene_responses,
    read_scene_delete_summary_response,
    read_scene_detail_response,
    rename_scene,
    remove_scene_members,
    update_scene_notes,
    update_scene_score,
    update_scene_weights,
)
from ..schemas import (
    DecisionSceneCopyRequest,
    DecisionSceneCreateRequest,
    DecisionSceneDeleteSummaryResponse,
    DecisionSceneDetailResponse,
    DecisionSceneExportResponse,
    DecisionSceneListResponse,
    DecisionSceneMemberWriteRequest,
    DecisionSceneNotesUpdateRequest,
    DecisionSceneRenameRequest,
    DecisionSceneScoreUpdateRequest,
    DecisionSceneWeightUpdateRequest,
)


def create_decision_scenes_router(context: BackendApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/decision-scenes", response_model=DecisionSceneListResponse)
    async def read_decision_scenes() -> DecisionSceneListResponse:
        with context.session_factory() as session:
            return list_scene_responses(session)

    @router.post("/decision-scenes", response_model=DecisionSceneDetailResponse, status_code=201)
    async def create_decision_scene(
        request: DecisionSceneCreateRequest,
    ) -> DecisionSceneDetailResponse:
        with context.session_factory.begin() as session:
            scene = create_scene(session, name=request.name)
            return read_scene_detail_response(session, scene_id=scene.scene_id)  # type: ignore[return-value]

    @router.get("/decision-scenes/{scene_id}", response_model=DecisionSceneDetailResponse)
    async def read_decision_scene(
        scene_id: str,
        candidate_project_ids: list[str] | None = Query(default=None),
    ) -> DecisionSceneDetailResponse:
        with context.session_factory() as session:
            response = read_scene_detail_response(
                session,
                scene_id=scene_id,
                candidate_project_ids=candidate_project_ids or [],
            )
            if response is None:
                raise HTTPException(status_code=404, detail="scene not found")
            return response

    @router.get(
        "/decision-scenes/{scene_id}/delete-summary",
        response_model=DecisionSceneDeleteSummaryResponse,
    )
    async def read_decision_scene_delete_summary(
        scene_id: str,
    ) -> DecisionSceneDeleteSummaryResponse:
        with context.session_factory() as session:
            response = read_scene_delete_summary_response(session, scene_id=scene_id)
            if response is None:
                raise HTTPException(status_code=404, detail="scene not found")
            return response

    @router.put("/decision-scenes/{scene_id}", response_model=DecisionSceneDetailResponse)
    async def rename_decision_scene(
        scene_id: str,
        request: DecisionSceneRenameRequest,
    ) -> DecisionSceneDetailResponse:
        with context.session_factory.begin() as session:
            try:
                scene = rename_scene(session, scene_id=scene_id, name=request.name)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            return read_scene_detail_response(session, scene_id=scene.scene_id)  # type: ignore[return-value]

    @router.post("/decision-scenes/{scene_id}/copy", response_model=DecisionSceneDetailResponse)
    async def copy_decision_scene(
        scene_id: str,
        request: DecisionSceneCopyRequest,
    ) -> DecisionSceneDetailResponse:
        with context.session_factory.begin() as session:
            try:
                scene = copy_scene(session, scene_id=scene_id, name=request.name)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            return read_scene_detail_response(session, scene_id=scene.scene_id)  # type: ignore[return-value]

    @router.delete("/decision-scenes/{scene_id}", status_code=204, response_model=None)
    async def delete_decision_scene(scene_id: str) -> Response:
        with context.session_factory.begin() as session:
            try:
                delete_scene(session, scene_id=scene_id)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
        return Response(status_code=204)

    @router.post("/decision-scenes/{scene_id}/members", response_model=DecisionSceneDetailResponse)
    async def add_decision_scene_members(
        scene_id: str,
        request: DecisionSceneMemberWriteRequest,
    ) -> DecisionSceneDetailResponse:
        with context.session_factory.begin() as session:
            try:
                scene = add_scene_members(session, scene_id=scene_id, floorplan_ids=request.floorplan_ids)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            return read_scene_detail_response(session, scene_id=scene.scene_id)  # type: ignore[return-value]

    @router.post(
        "/decision-scenes/{scene_id}/members/remove",
        response_model=DecisionSceneDetailResponse,
    )
    async def remove_decision_scene_members(
        scene_id: str,
        request: DecisionSceneMemberWriteRequest,
    ) -> DecisionSceneDetailResponse:
        with context.session_factory.begin() as session:
            try:
                scene = remove_scene_members(
                    session,
                    scene_id=scene_id,
                    floorplan_ids=request.floorplan_ids,
                )
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            return read_scene_detail_response(session, scene_id=scene.scene_id)  # type: ignore[return-value]

    @router.put("/decision-scenes/{scene_id}/weights", response_model=DecisionSceneDetailResponse)
    async def update_decision_scene_weights(
        scene_id: str,
        request: DecisionSceneWeightUpdateRequest,
    ) -> DecisionSceneDetailResponse:
        with context.session_factory.begin() as session:
            try:
                scene = update_scene_weights(
                    session,
                    scene_id=scene_id,
                    weights=[item.model_dump() for item in request.weights],
                )
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            return read_scene_detail_response(session, scene_id=scene.scene_id)  # type: ignore[return-value]

    @router.put("/decision-scenes/{scene_id}/scores", response_model=DecisionSceneDetailResponse)
    async def update_decision_scene_score(
        scene_id: str,
        request: DecisionSceneScoreUpdateRequest,
    ) -> DecisionSceneDetailResponse:
        with context.session_factory.begin() as session:
            try:
                scene = update_scene_score(
                    session,
                    scene_id=scene_id,
                    floorplan_id=request.floorplan_id,
                    dimension_id=request.dimension_id,
                    dimension_key=request.dimension_key,
                    score_scope=request.score_scope,
                    final_score=request.final_score,
                    note=request.note,
                )
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            return read_scene_detail_response(session, scene_id=scene.scene_id)  # type: ignore[return-value]

    @router.put("/decision-scenes/{scene_id}/notes", response_model=DecisionSceneDetailResponse)
    async def update_decision_scene_note_fields(
        scene_id: str,
        request: DecisionSceneNotesUpdateRequest,
    ) -> DecisionSceneDetailResponse:
        with context.session_factory.begin() as session:
            try:
                scene = update_scene_notes(session, scene_id=scene_id, fields=request.fields)
            except LookupError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            return read_scene_detail_response(session, scene_id=scene.scene_id)  # type: ignore[return-value]

    @router.get("/decision-scenes/{scene_id}/export", response_model=DecisionSceneExportResponse)
    async def export_decision_scene(scene_id: str) -> DecisionSceneExportResponse:
        with context.session_factory() as session:
            response = export_scene_markdown(session, scene_id=scene_id)
            if response is None:
                raise HTTPException(status_code=404, detail="scene not found")
            return response

    return router
