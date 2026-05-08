from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import httpx

from tj_house_backend.config import BackendSettings
from tj_house_backend.main import create_app


def _request(app, method: str, url: str, **kwargs) -> httpx.Response:
    async def _do() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            follow_redirects=True,
        ) as client:
            return await client.request(method, url, **kwargs)

    return asyncio.run(_do())


def _create_copilot_sessions_db(path: Path) -> None:
    connection = sqlite3.connect(path)
    cursor = connection.cursor()
    cursor.execute(
        """
        create table copilot_sessions (
          session_id text primary key,
          created_at timestamp default current_timestamp,
          updated_at timestamp default current_timestamp
        )
        """
    )
    cursor.execute(
        """
        create table copilot_session_messages (
          id integer primary key autoincrement,
          session_id text not null,
          message_data text not null,
          created_at timestamp default current_timestamp
        )
        """
    )

    cursor.execute(
        "insert into copilot_sessions(session_id, created_at, updated_at) values (?, ?, ?)",
        ("session-1", "2026-04-17 00:00:00", "2026-04-17 01:00:00"),
    )
    cursor.execute(
        "insert into copilot_sessions(session_id, created_at, updated_at) values (?, ?, ?)",
        ("session-2", "2026-04-17 00:00:10", "2026-04-17 02:00:00"),
    )

    # session-1: user + assistant + tool items
    cursor.execute(
        "insert into copilot_session_messages(session_id, message_data, created_at) values (?, ?, ?)",
        (
            "session-1",
            json.dumps({"role": "user", "content": "你好\n第二行"}, ensure_ascii=False),
            "2026-04-17 00:00:20",
        ),
    )
    cursor.execute(
        "insert into copilot_session_messages(session_id, message_data, created_at) values (?, ?, ?)",
        (
            "session-1",
            json.dumps(
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [
                        {"type": "output_text", "text": "收到，我来设置筛选条件。"},
                        {"type": "output_text", "text": "（示例）"},
                    ],
                },
                ensure_ascii=False,
            ),
            "2026-04-17 00:00:30",
        ),
    )
    cursor.execute(
        "insert into copilot_session_messages(session_id, message_data, created_at) values (?, ?, ?)",
        (
            "session-1",
            json.dumps(
                {"type": "function_call", "name": "ui_workbench_apply_actions", "arguments": "{}"},
                ensure_ascii=False,
            ),
            "2026-04-17 00:00:31",
        ),
    )

    # session-2: ensure list ordering + title/preview best-effort
    cursor.execute(
        "insert into copilot_session_messages(session_id, message_data, created_at) values (?, ?, ?)",
        (
            "session-2",
            json.dumps({"role": "user", "content": "帮我看看河东区在售项目"}, ensure_ascii=False),
            "2026-04-17 00:00:40",
        ),
    )
    cursor.execute(
        "insert into copilot_session_messages(session_id, message_data, created_at) values (?, ?, ?)",
        (
            "session-2",
            json.dumps(
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "好的，我会先筛选在售项目。"}],
                },
                ensure_ascii=False,
            ),
            "2026-04-17 00:00:41",
        ),
    )

    connection.commit()
    connection.close()


def _create_test_app(tmp_path: Path) -> object:
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
        boundary_json_path=tmp_path / "boundary.json",
        boundary_alias_json_path=tmp_path / "boundary-alias.json",
    )
    settings.demo_json_path.write_text("[]", encoding="utf-8")
    return create_app(settings)


def test_list_get_delete_copilot_sessions(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "sessions.sqlite3"
    _create_copilot_sessions_db(db_path)

    monkeypatch.setenv("TJ_HOUSE_COPILOT_ENABLED", "1")
    monkeypatch.setenv("TJ_HOUSE_COPILOT_SESSION_DB_PATH", str(db_path))

    app = _create_test_app(tmp_path)

    list_response = _request(app, "GET", "/copilot/sessions")
    assert list_response.status_code == 200
    payload = list_response.json()
    assert payload["total"] == 2
    assert [item["thread_id"] for item in payload["items"]] == ["session-2", "session-1"]
    assert payload["items"][0]["title"] == "帮我看看河东区在售项目"
    assert payload["items"][0]["preview"] == "好的，我会先筛选在售项目。"

    get_response = _request(app, "GET", "/copilot/sessions/session-1")
    assert get_response.status_code == 200
    detail = get_response.json()
    assert detail["thread_id"] == "session-1"
    assert [message["role"] for message in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][0]["content"] == "你好\n第二行"
    assert "收到，我来设置筛选条件。" in detail["messages"][1]["content"]

    delete_response = _request(app, "DELETE", "/copilot/sessions/session-1")
    assert delete_response.status_code == 204

    missing_after_delete = _request(app, "GET", "/copilot/sessions/session-1")
    assert missing_after_delete.status_code == 404

    list_after_delete = _request(app, "GET", "/copilot/sessions")
    assert list_after_delete.status_code == 200
    payload_after_delete = list_after_delete.json()
    assert payload_after_delete["total"] == 1
    assert [item["thread_id"] for item in payload_after_delete["items"]] == ["session-2"]

