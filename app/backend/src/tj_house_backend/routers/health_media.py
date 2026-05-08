from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from ..api_context import (
    BackendApiContext,
    guess_media_type,
    media_headers,
    resolve_media_path,
)
from ..database import check_database_readiness


def create_health_media_router(context: BackendApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/media/{media_path:path}")
    async def read_media_file(media_path: str, request: Request) -> Response:
        resolved_path = resolve_media_path(
            media_root=context.settings.media_root,
            media_path=media_path,
        )
        if resolved_path is None or not resolved_path.is_file():
            raise HTTPException(status_code=404, detail="media file not found")
        with resolved_path.open("rb") as handle:
            media_head = handle.read(512)
        versioned = bool(str(request.query_params.get("v", "")).strip())
        return FileResponse(
            path=resolved_path,
            media_type=guess_media_type(resolved_path, head_bytes=media_head),
            headers=media_headers(versioned=versioned),
        )

    @router.get("/health")
    async def health() -> JSONResponse:
        ready, detail = check_database_readiness(context.engine)
        return JSONResponse(
            content={
                "status": "ok" if ready else "degraded",
                "checks": {
                    "application": "ok",
                    "database": "ok" if ready else "not_ready",
                },
                "database_path": str(context.settings.database_path),
                "detail": detail,
            },
            status_code=200 if ready else 503,
        )

    return router
