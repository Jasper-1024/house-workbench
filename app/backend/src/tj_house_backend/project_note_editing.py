from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Project, ProjectNote


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _normalize_text_override(raw_value: Any) -> str | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, str):
        value = raw_value.strip()
        return value or None
    value = str(raw_value).strip()
    return value or None


def _normalize_int_override(raw_value: Any, *, field_name: str) -> int | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, bool):
        raise ValueError(f"{field_name} must be a valid integer")
    if isinstance(raw_value, int):
        return raw_value
    if isinstance(raw_value, float):
        if not math.isfinite(raw_value):
            raise ValueError(f"{field_name} must be a valid integer")
        return int(raw_value)

    value = str(raw_value).strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError as error:
        raise ValueError(f"{field_name} must be a valid integer") from error


def _normalize_note_sort_order(raw_value: Any) -> int | None:
    return _normalize_int_override(raw_value, field_name="sort_order")


def _get_project_or_raise(session: Session, project_id: str) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise LookupError("project not found")
    return project


def bump_project_edit_revision(session: Session, project_id: str) -> int:
    project = session.get(Project, project_id)
    if project is None:
        raise LookupError("project not found")
    project.edit_revision = int(project.edit_revision or 0) + 1
    session.flush()
    return project.edit_revision


def _next_project_note_sort_order(session: Session, project_id: str) -> int:
    max_sort_order = session.scalar(
        select(func.max(ProjectNote.sort_order)).where(ProjectNote.project_id == project_id)
    )
    return int(max_sort_order or 0) + 1


def add_project_note(
    session: Session,
    *,
    project_id: str,
    body: str,
    sort_order: int | None = None,
) -> ProjectNote:
    project = _get_project_or_raise(session, project_id)
    note_body = _normalize_text_override(body)
    if note_body is None:
        raise ValueError("note body is required")
    timestamp = _utc_now_iso()
    note = ProjectNote(
        note_id=f"{project.project_id}:note:{uuid4().hex[:16]}",
        project_id=project.project_id,
        sort_order=(
            sort_order
            if sort_order is not None
            else _next_project_note_sort_order(session, project.project_id)
        ),
        body=note_body,
        created_at=timestamp,
        updated_at=timestamp,
    )
    session.add(note)
    session.flush()
    return note


def update_project_note(
    session: Session,
    *,
    project_id: str,
    note_id: str,
    body: str,
    sort_order: int | None = None,
    bump_revision: bool = True,
) -> ProjectNote:
    project = _get_project_or_raise(session, project_id)
    note = session.get(ProjectNote, note_id)
    if note is None or note.project_id != project.project_id:
        raise LookupError("project note not found")
    note_body = _normalize_text_override(body)
    if note_body is None:
        raise ValueError("note body is required")
    note.body = note_body
    if sort_order is not None:
        note.sort_order = _normalize_note_sort_order(sort_order) or 0
    note.updated_at = _utc_now_iso()
    if bump_revision:
        bump_project_edit_revision(session, project_id)
    session.flush()
    return note


def delete_project_note(
    session: Session,
    *,
    project_id: str,
    note_id: str,
    bump_revision: bool = True,
) -> None:
    project = _get_project_or_raise(session, project_id)
    note = session.get(ProjectNote, note_id)
    if note is None or note.project_id != project.project_id:
        raise LookupError("project note not found")
    session.delete(note)
    if bump_revision:
        bump_project_edit_revision(session, project_id)
    session.flush()
