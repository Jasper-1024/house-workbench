from __future__ import annotations

import mimetypes
from dataclasses import dataclass
from pathlib import PurePosixPath

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, selectinload, sessionmaker

from .config import BackendSettings
from .edit_concurrency import (
    EditConflictError,
    read_expected_revision,
    read_lease_token,
    read_request_user,
    require_edit_lease,
    require_floorplan_revision,
    require_project_revision,
)
from .models import (
    Project,
    ProjectFloorplan,
    ProjectFloorplanImage as ProjectFloorplanImageModel,
)


@dataclass(frozen=True)
class BackendApiContext:
    settings: BackendSettings
    engine: Engine
    session_factory: sessionmaker[Session]


def sniff_media_type_from_bytes(content: bytes) -> str | None:
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content[:6] in {b"GIF87a", b"GIF89a"}:
        return "image/gif"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"
    head = content[:512].lstrip()
    if head.startswith(b"<?xml") or head.startswith(b"<svg") or b"<svg" in head[:256]:
        return "image/svg+xml"
    return None


def media_headers(*, versioned: bool) -> dict[str, str]:
    if versioned:
        return {
            "Cache-Control": "public, max-age=31536000, immutable",
        }

    return {
        "Cache-Control": "no-cache, max-age=0, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0",
    }


def resolve_media_path(*, media_root, media_path: str):
    if not media_path or "\\" in media_path:
        return None
    relative_path = PurePosixPath(media_path)
    if relative_path.is_absolute():
        return None
    if any(part in {"", ".", ".."} for part in relative_path.parts):
        return None
    candidate = (media_root / relative_path.as_posix()).resolve()
    try:
        candidate.relative_to(media_root.resolve())
    except ValueError:
        return None
    return candidate


def guess_media_type(path, *, head_bytes: bytes) -> str:
    media_type = sniff_media_type_from_bytes(head_bytes)
    if media_type is None:
        media_type, _ = mimetypes.guess_type(path.name)
    return media_type or "application/octet-stream"


def build_edit_conflict_response(error: EditConflictError) -> JSONResponse:
    return JSONResponse(status_code=409, content=error.to_response_payload())


def require_edit_lease_only(
    session: Session,
    *,
    context: BackendApiContext,
    http_request: Request,
) -> None:
    require_edit_lease(
        session,
        settings=context.settings,
        holder_user=read_request_user(http_request.headers),
        lease_token=read_lease_token(http_request.headers),
    )


def require_project_write(
    session: Session,
    *,
    context: BackendApiContext,
    http_request: Request,
    project_id: str,
) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise LookupError("project not found")
    require_edit_lease(
        session,
        settings=context.settings,
        holder_user=read_request_user(http_request.headers),
        lease_token=read_lease_token(http_request.headers),
    )
    require_project_revision(project, read_expected_revision(http_request.headers))
    return project


def require_floorplan_write(
    session: Session,
    *,
    context: BackendApiContext,
    http_request: Request,
    project_id: str,
    floorplan_id: str,
) -> ProjectFloorplan:
    floorplan = session.get(ProjectFloorplan, floorplan_id)
    if floorplan is None or floorplan.project_id != project_id:
        raise LookupError("floorplan not found")
    require_edit_lease(
        session,
        settings=context.settings,
        holder_user=read_request_user(http_request.headers),
        lease_token=read_lease_token(http_request.headers),
    )
    require_floorplan_revision(floorplan, read_expected_revision(http_request.headers))
    return floorplan


def load_floorplan_with_relations(
    session: Session,
    *,
    floorplan_id: str,
) -> ProjectFloorplan | None:
    return session.scalar(
        select(ProjectFloorplan)
        .options(
            selectinload(ProjectFloorplan.images).selectinload(
                ProjectFloorplanImageModel.overlay_settings
            ),
            selectinload(ProjectFloorplan.metrics),
            selectinload(ProjectFloorplan.photos),
            selectinload(ProjectFloorplan.notes),
            selectinload(ProjectFloorplan.spots),
            selectinload(ProjectFloorplan.mobile_supplement),
        )
        .where(ProjectFloorplan.floorplan_id == floorplan_id)
    )
