from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from ..api_context import BackendApiContext
from ..copilot_runtime import resolve_runtime_config


def _truncate_text(value: str, *, max_length: int) -> str:
    text = value.strip()
    if len(text) <= max_length:
        return text
    return f"{text[: max(0, max_length - 1)].rstrip()}…"


def _extract_user_text(item: dict[str, Any]) -> str | None:
    if item.get("role") != "user":
        return None
    content = item.get("content")
    if isinstance(content, str):
        text = content.strip()
        return text or ""
    return None


def _extract_assistant_text(item: dict[str, Any]) -> str | None:
    role = item.get("role")
    if role != "assistant":
        return None

    content = item.get("content")
    if isinstance(content, str):
        text = content.strip()
        return text or ""
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if not isinstance(part, dict):
                continue
            part_type = str(part.get("type") or "").strip()
            if part_type in {"output_text", "text"}:
                fragment = str(part.get("text") or "").strip()
                if fragment:
                    parts.append(fragment)
        text = "\n".join(parts).strip()
        return text or ""
    return None


def _parse_message_data(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except Exception:
        return None
    return value if isinstance(value, dict) else None


def _resolve_session_db_path() -> Path:
    config = resolve_runtime_config()
    if not config.enabled:
        raise HTTPException(status_code=404, detail="copilot disabled")
    return config.session_db_path


def _connect_sessions_db(db_path: Path, *, read_only: bool) -> sqlite3.Connection | None:
    if not db_path.exists():
        return None

    if read_only:
        uri = f"file:{db_path.as_posix()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True)
    else:
        connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def _build_session_summary(connection: sqlite3.Connection, *, session_id: str) -> tuple[str | None, str | None]:
    title = None
    preview = None

    cursor = connection.cursor()
    for row in cursor.execute(
        "select message_data from copilot_session_messages where session_id = ? order by id asc",
        (session_id,),
    ).fetchmany(60):
        item = _parse_message_data(row["message_data"])
        if not item:
            continue
        text = _extract_user_text(item)
        if text is None:
            continue
        title = _truncate_text(text.splitlines()[0] if text else "（空）", max_length=48)
        break

    for row in cursor.execute(
        "select message_data from copilot_session_messages where session_id = ? order by id desc",
        (session_id,),
    ).fetchmany(60):
        item = _parse_message_data(row["message_data"])
        if not item:
            continue
        text = _extract_assistant_text(item)
        if text is None:
            continue
        preview = _truncate_text(text.replace("\n", " ").strip() or "（空）", max_length=120)
        break

    if preview is None:
        for row in cursor.execute(
            "select message_data from copilot_session_messages where session_id = ? order by id desc",
            (session_id,),
        ).fetchmany(60):
            item = _parse_message_data(row["message_data"])
            if not item:
                continue
            text = _extract_user_text(item)
            if text is None:
                continue
            preview = _truncate_text(text.replace("\n", " ").strip() or "（空）", max_length=120)
            break

    return title, preview


def _read_transcript_messages(connection: sqlite3.Connection, *, session_id: str, limit: int) -> list[dict[str, Any]]:
    cursor = connection.cursor()
    rows = cursor.execute(
        "select id, message_data from copilot_session_messages where session_id = ? order by id asc",
        (session_id,),
    ).fetchmany(limit)

    transcript: list[dict[str, Any]] = []
    for row in rows:
        item = _parse_message_data(row["message_data"])
        if not item:
            continue

        user_text = _extract_user_text(item)
        if user_text is not None:
            transcript.append(
                {
                    "id": f"session:{session_id}:message:{row['id']}",
                    "role": "user",
                    "content": user_text,
                }
            )
            continue

        assistant_text = _extract_assistant_text(item)
        if assistant_text is not None:
            transcript.append(
                {
                    "id": f"session:{session_id}:message:{row['id']}",
                    "role": "assistant",
                    "content": assistant_text,
                }
            )
            continue

    return transcript


def create_copilot_sessions_router(context: BackendApiContext) -> APIRouter:
    router = APIRouter()

    @router.get("/copilot/sessions")
    async def list_copilot_sessions(
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ) -> JSONResponse:
        db_path = _resolve_session_db_path()
        connection = _connect_sessions_db(db_path, read_only=True)
        if connection is None:
            return JSONResponse(content={"total": 0, "items": []})

        with connection:
            cursor = connection.cursor()
            total = cursor.execute("select count(*) as count from copilot_sessions").fetchone()[
                "count"
            ]
            rows = cursor.execute(
                "select session_id, created_at, updated_at from copilot_sessions order by updated_at desc limit ? offset ?",
                (limit, offset),
            ).fetchall()

            items: list[dict[str, Any]] = []
            for row in rows:
                session_id = str(row["session_id"])
                title, preview = _build_session_summary(connection, session_id=session_id)
                items.append(
                    {
                        "thread_id": session_id,
                        "created_at": row["created_at"],
                        "updated_at": row["updated_at"],
                        "title": title,
                        "preview": preview,
                    }
                )

        return JSONResponse(content={"total": int(total or 0), "items": items})

    @router.get("/copilot/sessions/{thread_id}")
    async def get_copilot_session(
        thread_id: str,
        message_limit: int = Query(500, ge=1, le=2000),
    ) -> JSONResponse:
        db_path = _resolve_session_db_path()
        connection = _connect_sessions_db(db_path, read_only=True)
        if connection is None:
            raise HTTPException(status_code=404, detail="copilot session not found")

        with connection:
            cursor = connection.cursor()
            session_row = cursor.execute(
                "select session_id, created_at, updated_at from copilot_sessions where session_id = ?",
                (thread_id,),
            ).fetchone()
            if session_row is None:
                raise HTTPException(status_code=404, detail="copilot session not found")

            title, preview = _build_session_summary(connection, session_id=thread_id)
            messages = _read_transcript_messages(
                connection, session_id=thread_id, limit=message_limit
            )

        return JSONResponse(
            content={
                "thread_id": thread_id,
                "created_at": session_row["created_at"],
                "updated_at": session_row["updated_at"],
                "title": title,
                "preview": preview,
                "messages": messages,
            }
        )

    @router.delete("/copilot/sessions/{thread_id}", status_code=204)
    async def delete_copilot_session(thread_id: str) -> None:
        db_path = _resolve_session_db_path()
        connection = _connect_sessions_db(db_path, read_only=False)
        if connection is None:
            raise HTTPException(status_code=404, detail="copilot session not found")

        with connection:
            cursor = connection.cursor()
            exists = cursor.execute(
                "select 1 from copilot_sessions where session_id = ?",
                (thread_id,),
            ).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="copilot session not found")
            cursor.execute(
                "delete from copilot_session_messages where session_id = ?",
                (thread_id,),
            )
            cursor.execute(
                "delete from copilot_sessions where session_id = ?",
                (thread_id,),
            )

    return router
