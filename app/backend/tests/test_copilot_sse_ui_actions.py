from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from agents import Agent
from agents.items import ToolCallOutputItem
from agents.stream_events import RunItemStreamEvent

from tj_house_backend.config import BackendSettings
from tj_house_backend.copilot_runtime import build_agent_instructions
from tj_house_backend.main import create_app


class FakeStreamingResult:
    def __init__(self, events: list[object], *, final_output: str = "") -> None:
        self._events = list(events)
        self.final_output = final_output

    async def stream_events(self):
        for event in self._events:
            yield event


def _run_sse(app, payload: dict[str, object]) -> httpx.Response:
    async def _request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            follow_redirects=True,
        ) as client:
            return await client.post("/copilot/runs", json=payload)

    return asyncio.run(_request())


def _decode_sse_events(response: httpx.Response) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for line in response.text.splitlines():
        if not line.startswith("data: "):
            continue
        raw = line[len("data: ") :].strip()
        if not raw:
            continue
        events.append(json.loads(raw))
    return events


def _run_payload(*, thread_id: str = "thread-1", run_id: str = "run-1") -> dict[str, object]:
    return {
        "threadId": thread_id,
        "runId": run_id,
        "parentRunId": None,
        "state": {},
        "messages": [
            {
                "id": "u1",
                "role": "user",
                "content": "hi",
            }
        ],
        "tools": [],
        "context": [],
        "forwardedProps": {},
    }


def test_copilot_runtime_instructions_include_scene_actions_and_project_draft_guardrails() -> None:
    instructions = build_agent_instructions(
        scene_scope={
            "scene_id": "decision-scene:demo-1",
            "name": "首套通勤比较",
            "dimensions": [{"dimension_key": "commute", "weight_percent": 18.5}],
            "members": [{"floorplan_id": "project-2:floorplan:89"}],
            "notes": {"scene_note": "项目二暂时领先。"},
        }
    )

    assert "scene_weight_update" in instructions
    assert "get_decision_scene_context" in instructions
    assert "客观维度" in instructions
    assert "100.00" in instructions
    assert "floorplan_decision_tag_update" in instructions
    assert "决策场景 / 户型决策标签动作是直接持久化的" in instructions
    assert "项目草稿动作（project_edit_enter / project_draft_patch / project_draft_point_set）是 draft-only" in instructions
    assert "当前决策场景上下文" in instructions
    assert "首套通勤比较" in instructions


def test_copilot_run_forwards_scene_scope_to_runtime(tmp_path: Path, monkeypatch) -> None:
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
        boundary_json_path=tmp_path / "boundary.json",
        boundary_alias_json_path=tmp_path / "boundary-alias.json",
    )
    settings.demo_json_path.write_text("[]", encoding="utf-8")
    app = create_app(settings)

    monkeypatch.setenv("TJ_HOUSE_COPILOT_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("TJ_HOUSE_COPILOT_SESSION_DB_PATH", str(tmp_path / "copilot.sqlite3"))

    captured_kwargs = {}

    @asynccontextmanager
    async def fake_open_copilot_run(**kwargs):
        captured_kwargs.update(kwargs)
        yield FakeStreamingResult([], final_output="ok")

    monkeypatch.setattr("tj_house_backend.routers.copilot.open_copilot_run", fake_open_copilot_run)

    payload = _run_payload()
    payload["forwardedProps"] = {
        "scene_scope": {
            "scene_id": "decision-scene:demo-1",
            "name": "首套通勤比较",
            "member_count": 2,
            "notes": {"scene_note": "项目二 89 平暂时领先。"},
            "dimensions": [{"dimension_key": "commute", "weight_percent": 18.5}],
            "ranking": [{"rank": 1, "floorplan_id": "project-2:floorplan:89"}],
            "candidate_project_ids": ["project-2", "project-3"],
            "candidate_projects": [
                {
                    "project_id": "project-2",
                    "display_name": "项目二",
                    "metro_commute_minutes": 28,
                }
            ],
            "members": [
                {
                    "floorplan_id": "project-2:floorplan:89",
                    "scores": [
                        {
                            "dimension_key": "commute",
                            "label": "通勤",
                            "final_score": 8,
                            "final_score_source": "rule",
                        }
                    ],
                }
            ],
        }
    }

    response = _run_sse(app, payload)

    assert response.status_code == 200
    assert captured_kwargs["scene_scope"] == {
        "scene_id": "decision-scene:demo-1",
        "name": "首套通勤比较",
        "member_count": 2,
        "notes": {"scene_note": "项目二 89 平暂时领先。"},
        "dimensions": [{"dimension_key": "commute", "weight_percent": 18.5}],
        "ranking": [{"rank": 1, "floorplan_id": "project-2:floorplan:89"}],
        "candidate_project_ids": ["project-2", "project-3"],
        "candidate_projects": [
            {
                "project_id": "project-2",
                "display_name": "项目二",
                "metro_commute_minutes": 28,
            }
        ],
        "members": [
            {
                "floorplan_id": "project-2:floorplan:89",
                "scores": [
                    {
                        "dimension_key": "commute",
                        "label": "通勤",
                        "final_score": 8,
                        "final_score_source": "rule",
                    }
                ],
            }
        ],
    }


def test_copilot_stream_emits_ui_action_event_on_ui_workbench_apply_actions_success(
    tmp_path: Path,
    monkeypatch,
) -> None:
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
        boundary_json_path=tmp_path / "boundary.json",
        boundary_alias_json_path=tmp_path / "boundary-alias.json",
    )
    settings.demo_json_path.write_text("[]", encoding="utf-8")
    app = create_app(settings)

    monkeypatch.setenv("TJ_HOUSE_COPILOT_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("TJ_HOUSE_COPILOT_SESSION_DB_PATH", str(tmp_path / "copilot.sqlite3"))

    agent = Agent(name="test-agent")
    tool_output = ToolCallOutputItem(
        agent=agent,
        raw_item={
            "type": "function_call_output",
            "call_id": "call-1",
            "name": "ui_workbench_apply_actions",
            "server_label": "tj-house-local-mcp",
            "status": "completed",
        },
        output={
            "action": "ui_workbench_apply_actions",
            "actions": [
                {
                    "type": "filters_set",
                    "mode": "patch",
                    "filters": {"district": "河东区"},
                },
                {"type": "project_edit_enter", "project_id": "demo-1"},
                {
                    "type": "project_draft_patch",
                    "project_id": "demo-1",
                    "fields": {"display_name": "新项目名"},
                },
                {
                    "type": "project_draft_point_set",
                    "project_id": "demo-1",
                    "longitude_gcj02": 117.2,
                    "latitude_gcj02": 39.1,
                }
            ],
        },
    )

    @asynccontextmanager
    async def fake_open_copilot_run(**kwargs):
        yield FakeStreamingResult(
            [
                RunItemStreamEvent(name="tool_output", item=tool_output),
            ],
            final_output="ok",
        )

    monkeypatch.setattr("tj_house_backend.routers.copilot.open_copilot_run", fake_open_copilot_run)

    response = _run_sse(app, _run_payload())
    assert response.status_code == 200
    events = _decode_sse_events(response)

    custom_events = [
        event
        for event in events
        if event.get("type") == "CUSTOM" and event.get("name") == "copilot_ui_action"
    ]
    assert len(custom_events) == 1
    payload = custom_events[0]["value"]

    assert payload["action"] == "ui_workbench_apply_actions"
    assert payload["actions"] == [
        {"type": "filters_set", "mode": "patch", "filters": {"district": "河东区"}},
        {"type": "project_edit_enter", "project_id": "demo-1"},
        {
            "type": "project_draft_patch",
            "project_id": "demo-1",
            "fields": {"display_name": "新项目名"},
        },
        {
            "type": "project_draft_point_set",
            "project_id": "demo-1",
            "longitude_gcj02": 117.2,
            "latitude_gcj02": 39.1,
        },
    ]
    assert isinstance(payload.get("action_version"), int)


def test_copilot_stream_emits_ui_action_event_when_structured_output_is_json_string(
    tmp_path: Path,
    monkeypatch,
) -> None:
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
        boundary_json_path=tmp_path / "boundary.json",
        boundary_alias_json_path=tmp_path / "boundary-alias.json",
    )
    settings.demo_json_path.write_text("[]", encoding="utf-8")
    app = create_app(settings)

    monkeypatch.setenv("TJ_HOUSE_COPILOT_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("TJ_HOUSE_COPILOT_SESSION_DB_PATH", str(tmp_path / "copilot.sqlite3"))

    agent = Agent(name="test-agent")
    tool_output = ToolCallOutputItem(
        agent=agent,
        raw_item={
            "type": "function_call_output",
            "call_id": "call-1",
            "name": "ui_workbench_apply_actions",
            "server_label": "tj-house-local-mcp",
            "status": "completed",
        },
        output=json.dumps(
            {
                "action": "ui_workbench_apply_actions",
                "actions": [
                    {
                        "type": "filters_set",
                        "mode": "patch",
                        "filters": {"district": "河东区", "saleStatus": "在售"},
                    }
                ],
            }
        ),
    )

    @asynccontextmanager
    async def fake_open_copilot_run(**kwargs):
        yield FakeStreamingResult(
            [
                RunItemStreamEvent(name="tool_output", item=tool_output),
            ],
            final_output="ok",
        )

    monkeypatch.setattr("tj_house_backend.routers.copilot.open_copilot_run", fake_open_copilot_run)

    response = _run_sse(app, _run_payload())
    assert response.status_code == 200
    events = _decode_sse_events(response)

    custom_events = [
        event
        for event in events
        if event.get("type") == "CUSTOM" and event.get("name") == "copilot_ui_action"
    ]
    assert len(custom_events) == 1
    payload = custom_events[0]["value"]
    assert payload["action"] == "ui_workbench_apply_actions"
    assert payload["actions"] == [
        {
            "type": "filters_set",
            "mode": "patch",
            "filters": {"district": "河东区", "saleStatus": "在售"},
        }
    ]
    assert isinstance(payload.get("action_version"), int)


def test_copilot_stream_does_not_emit_ui_action_event_on_failed_tool_output(
    tmp_path: Path,
    monkeypatch,
) -> None:
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
        boundary_json_path=tmp_path / "boundary.json",
        boundary_alias_json_path=tmp_path / "boundary-alias.json",
    )
    settings.demo_json_path.write_text("[]", encoding="utf-8")
    app = create_app(settings)

    monkeypatch.setenv("TJ_HOUSE_COPILOT_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("TJ_HOUSE_COPILOT_SESSION_DB_PATH", str(tmp_path / "copilot.sqlite3"))

    agent = Agent(name="test-agent")
    tool_output = ToolCallOutputItem(
        agent=agent,
        raw_item={
            "type": "function_call_output",
            "call_id": "call-1",
            "name": "ui_workbench_apply_actions",
            "server_label": "tj-house-local-mcp",
            "status": "failed",
            "error": "tool failed",
        },
        output={
            "action": "ui_workbench_apply_actions",
            "actions": [{"type": "filters_clear"}],
        },
    )

    @asynccontextmanager
    async def fake_open_copilot_run(**kwargs):
        yield FakeStreamingResult(
            [
                RunItemStreamEvent(name="tool_output", item=tool_output),
            ],
            final_output="ok",
        )

    monkeypatch.setattr("tj_house_backend.routers.copilot.open_copilot_run", fake_open_copilot_run)

    response = _run_sse(app, _run_payload())
    assert response.status_code == 200
    events = _decode_sse_events(response)

    assert (
        len(
            [
                event
                for event in events
                if event.get("type") == "CUSTOM" and event.get("name") == "copilot_ui_action"
            ]
        )
        == 0
    )
