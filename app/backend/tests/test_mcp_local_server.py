from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tj_house_backend.config import BackendSettings
from tj_house_backend.database import create_engine_from_settings, create_session_factory
from tj_house_backend.decision_scenes import add_scene_members, create_scene
from tj_house_backend.demo_import import import_demo_dataset
from tj_house_backend.mcp_local_server import _call_local_tool, build_local_mcp_tools
from tj_house_backend.mcp_schema import validate_json_schema
from tj_house_backend.models import ProjectFloorplan


def _write_demo_file(path: Path) -> None:
    path.write_text(
        """
[
  {
    "project_id": "demo-1",
    "display_name": "演示项目",
    "district": "河东区",
    "sale_status": "在售",
    "longitude_gcj02": 117.2064,
    "latitude_gcj02": 39.1011,
    "official_developer_names": [],
    "official_project_names": [],
    "official_permit_numbers": [],
    "official_usage_types": []
  }
]
""".strip(),
        encoding="utf-8",
    )


def test_query_projects_invalid_page_limit_returns_machine_readable_error() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="query_projects",
        arguments={"page": {"limit": 200, "offset": 0}},
        tools=tools,
        session_factory=None,
    )

    assert result.isError is True
    assert isinstance(result.structuredContent, dict)
    assert result.structuredContent["error"]["code"] == "INVALID_ARGUMENT"


def test_mcp_tool_list_includes_decision_scene_read_tools() -> None:
    tools = build_local_mcp_tools()
    tool_names = {tool.name for tool in tools}

    assert "list_decision_scenes" in tool_names
    assert "get_decision_scene_context" in tool_names
    assert "ui_workbench_apply_actions" in tool_names


def test_mcp_local_cli_help_does_not_eagerly_import_main_app(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["TJ_HOUSE_BACKEND_DB_PATH"] = str(
        tmp_path / "missing-runtime-root" / "sqlite" / "visualization.db"
    )

    result = subprocess.run(
        [sys.executable, "-m", "tj_house_backend.cli", "mcp-local", "--help"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )

    assert result.returncode == 0
    assert "usage: cli.py mcp-local" in result.stdout
    assert "--db-path DB_PATH" in result.stdout


def test_query_projects_accepts_reference_point_and_returns_distance(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=None,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    tools = build_local_mcp_tools()
    result = _call_local_tool(
        tool_name="query_projects",
        arguments={
            "geo": {"reference_point": {"lon_gcj02": 117.2, "lat_gcj02": 39.1, "label": "ref"}},
            "page": {"limit": 10, "offset": 0},
        },
        tools=tools,
        session_factory=session_factory,
    )

    assert result.isError is False
    payload = result.structuredContent
    assert isinstance(payload, dict)
    assert payload["total"] == 1
    assert payload["items"][0]["project_id"] == "demo-1"
    assert isinstance(payload["items"][0]["distance_meters"], int)

    output_issues = validate_json_schema(
        instance=payload,
        schema=next(tool.outputSchema for tool in tools if tool.name == "query_projects"),
    )
    assert output_issues == []


def test_ui_map_set_overlays_requires_points() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_map_set_overlays",
        arguments={},
        tools=tools,
        session_factory=None,
    )

    assert result.isError is True
    assert isinstance(result.structuredContent, dict)
    assert result.structuredContent["error"]["code"] == "INVALID_ARGUMENT"


def test_ui_map_set_overlays_returns_structured_payload() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_map_set_overlays",
        arguments={
            "points": [
                {"lng": 117.2, "lat": 39.1, "label": "起点"},
                {"lng": 117.25, "lat": 39.12},
                {"lng": 117.3, "lat": 39.15, "label": "终点"},
            ],
            "route": {
                "mode": "driving",
                "origin": {"lng": 117.2, "lat": 39.1, "label": "起点"},
                "destination": {"lng": 117.3, "lat": 39.15, "label": "终点"},
                "waypoints": [{"lng": 117.25, "lat": 39.12}],
            },
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is False
    payload = result.structuredContent
    assert isinstance(payload, dict)
    assert payload["action"] == "ui_map_set_overlays"
    assert payload["points"][0]["label"] == "起点"
    assert payload["points"][1]["label"] is None
    assert payload["route"]["mode"] == "driving"

    output_issues = validate_json_schema(
        instance=payload,
        schema=next(tool.outputSchema for tool in tools if tool.name == "ui_map_set_overlays"),
    )
    assert output_issues == []


def test_ui_map_set_overlays_normalizes_missing_route_fields_and_labels() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_map_set_overlays",
        arguments={
            "points": [
                {"lng": 117.2, "lat": 39.1},
                {"lng": 117.25, "lat": 39.12},
                {"lng": 117.3, "lat": 39.15},
            ],
            "route": {
                "mode": "driving",
                "origin": {"lng": 117.2, "lat": 39.1},
                "destination": {"lng": 117.3, "lat": 39.15},
                "waypoints": [{"lng": 117.25, "lat": 39.12}],
            },
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is False
    payload = result.structuredContent
    assert isinstance(payload, dict)
    assert payload["points"][0]["label"] is None
    assert payload["route"]["origin"]["label"] is None
    assert payload["route"]["waypoints"][0]["label"] is None


def test_ui_map_set_overlays_accepts_route_only_and_synthesizes_points() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_map_set_overlays",
        arguments={
            "route": {
                "mode": "driving",
                "origin": {"lng": 117.2, "lat": 39.1, "label": "起点"},
                "destination": {"lng": 117.3, "lat": 39.15, "label": "终点"},
            },
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is False
    payload = result.structuredContent
    assert isinstance(payload, dict)
    assert [point["label"] for point in payload["points"]] == ["起点", "终点"]
    assert payload["route"]["waypoints"] == []


def test_ui_workbench_apply_actions_requires_actions() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_workbench_apply_actions",
        arguments={},
        tools=tools,
        session_factory=None,
    )

    assert result.isError is True
    assert isinstance(result.structuredContent, dict)
    assert result.structuredContent["error"]["code"] == "INVALID_ARGUMENT"


def _seed_decision_scene_context(tmp_path: Path):
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=None,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    with session_factory.begin() as session:
        floorplan = ProjectFloorplan(
            floorplan_id="demo-1:floorplan:97",
            project_id="demo-1",
            sort_order=0,
            layout_name="建面 97 平",
            layout_structure="3室2厅2卫",
            layout_area_sqm=97.0,
            total_area_text="96.8㎡",
            price_total_effective_text="268万元/套",
            price_total_effective_min_wan=268.0,
        )
        session.add(floorplan)
        session.flush()
        scene = create_scene(session, name="首套通勤比较")
        add_scene_members(
            session,
            scene_id=scene.scene_id,
            floorplan_ids=[floorplan.floorplan_id],
        )
        scene_id = scene.scene_id

    return session_factory, scene_id


def test_decision_scene_mcp_tools_return_list_and_matrix_context(tmp_path: Path) -> None:
    session_factory, scene_id = _seed_decision_scene_context(tmp_path)
    tools = build_local_mcp_tools()

    list_result = _call_local_tool(
        tool_name="list_decision_scenes",
        arguments={},
        tools=tools,
        session_factory=session_factory,
    )

    assert list_result.isError is False
    list_payload = list_result.structuredContent
    assert isinstance(list_payload, dict)
    assert list_payload["total"] == 1
    assert list_payload["items"][0]["scene_id"] == scene_id

    matrix_result = _call_local_tool(
        tool_name="get_decision_scene_context",
        arguments={
            "scene_id": scene_id,
            "candidate_project_ids": ["demo-1"],
            "granularity": "matrix",
        },
        tools=tools,
        session_factory=session_factory,
    )

    assert matrix_result.isError is False
    matrix_payload = matrix_result.structuredContent
    assert isinstance(matrix_payload, dict)
    assert matrix_payload["scene_id"] == scene_id
    assert matrix_payload["members"][0]["floorplan_id"] == "demo-1:floorplan:97"
    assert matrix_payload["members"][0]["scores"]
    assert matrix_payload["candidate_projects"][0]["project_id"] == "demo-1"
    assert any(
        score["dimension_key"] == "total-price"
        and score["raw_value_text"] == "268万元/套"
        and score["final_score_source"] == "rule"
        for score in matrix_payload["members"][0]["scores"]
    )

    output_issues = validate_json_schema(
        instance=matrix_payload,
        schema=next(
            tool.outputSchema for tool in tools if tool.name == "get_decision_scene_context"
        ),
    )
    assert output_issues == []


def test_decision_scene_context_summary_omits_matrix_scores(tmp_path: Path) -> None:
    session_factory, scene_id = _seed_decision_scene_context(tmp_path)
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="get_decision_scene_context",
        arguments={"scene_id": scene_id},
        tools=tools,
        session_factory=session_factory,
    )

    assert result.isError is False
    payload = result.structuredContent
    assert isinstance(payload, dict)
    assert payload["members"][0]["scores"] == []


def test_decision_scene_context_unknown_scene_returns_not_found(tmp_path: Path) -> None:
    session_factory, _scene_id = _seed_decision_scene_context(tmp_path)
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="get_decision_scene_context",
        arguments={"scene_id": "missing-scene"},
        tools=tools,
        session_factory=session_factory,
    )

    assert result.isError is True
    assert isinstance(result.structuredContent, dict)
    assert result.structuredContent["error"]["code"] == "NOT_FOUND"


def test_ui_workbench_apply_actions_returns_structured_payload() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_workbench_apply_actions",
        arguments={
            "actions": [
                {
                    "type": "filters_set",
                    "filters": {"district": "河东区", "saleStatus": "在售"},
                },
                {"type": "project_select", "project_id": "demo-1"},
                {"type": "building_select", "building_id": "building-1"},
                {"type": "floorplan_open", "floorplan_id": "132247"},
                {"type": "mobile_set_mode", "mode": "detail"},
                {"type": "filters_clear"},
            ]
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is False
    payload = result.structuredContent
    assert isinstance(payload, dict)
    assert payload["action"] == "ui_workbench_apply_actions"
    assert payload["actions"][0]["type"] == "filters_set"
    assert payload["actions"][0]["mode"] == "patch"
    assert payload["actions"][0]["filters"]["district"] == "河东区"
    assert payload["actions"][2]["type"] == "building_select"
    assert payload["actions"][2]["project_id"] is None
    assert payload["actions"][4]["mode"] == "detail"

    output_issues = validate_json_schema(
        instance=payload,
        schema=next(
            tool.outputSchema
            for tool in tools
            if tool.name == "ui_workbench_apply_actions"
        ),
    )
    assert output_issues == []


def test_ui_workbench_apply_actions_accepts_draft_actions_returns_structured_payload() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_workbench_apply_actions",
        arguments={
            "actions": [
                {"type": "project_edit_enter", "project_id": "demo-1"},
                {
                    "type": "project_draft_patch",
                    "project_id": "demo-1",
                    "fields": {
                        "display_name": "新项目名",
                        "metro_commute_minutes": 31,
                        "district": None,
                    },
                },
                {
                    "type": "project_draft_point_set",
                    "project_id": "demo-1",
                    "longitude_gcj02": 117.2,
                    "latitude_gcj02": 39.1,
                },
            ]
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is False
    payload = result.structuredContent
    assert isinstance(payload, dict)
    assert payload["action"] == "ui_workbench_apply_actions"
    assert payload["actions"][0] == {"type": "project_edit_enter", "project_id": "demo-1"}
    assert payload["actions"][1]["type"] == "project_draft_patch"
    assert payload["actions"][1]["project_id"] == "demo-1"
    assert payload["actions"][1]["fields"]["display_name"] == "新项目名"
    assert payload["actions"][1]["fields"]["metro_commute_minutes"] == "31"
    assert payload["actions"][1]["fields"]["district"] == ""
    assert payload["actions"][2]["type"] == "project_draft_point_set"
    assert payload["actions"][2]["project_id"] == "demo-1"
    assert payload["actions"][2]["longitude_gcj02"] == 117.2
    assert payload["actions"][2]["latitude_gcj02"] == 39.1

    output_issues = validate_json_schema(
        instance=payload,
        schema=next(
            tool.outputSchema
            for tool in tools
            if tool.name == "ui_workbench_apply_actions"
        ),
    )
    assert output_issues == []


def test_ui_workbench_apply_actions_rejects_unknown_draft_patch_fields() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_workbench_apply_actions",
        arguments={
            "actions": [
                {
                    "type": "project_draft_patch",
                    "project_id": "demo-1",
                    "fields": {
                        "display_name": "新项目名",
                        "unknown_field": "nope",
                    },
                }
            ]
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is True
    assert isinstance(result.structuredContent, dict)
    assert result.structuredContent["error"]["code"] == "INVALID_ARGUMENT"


def test_ui_workbench_apply_actions_rejects_invalid_draft_point() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_workbench_apply_actions",
        arguments={
            "actions": [
                {
                    "type": "project_draft_point_set",
                    "project_id": "demo-1",
                    "longitude_gcj02": 999,
                    "latitude_gcj02": 39.1,
                }
            ]
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is True
    assert isinstance(result.structuredContent, dict)
    assert result.structuredContent["error"]["code"] == "INVALID_ARGUMENT"


def test_ui_workbench_apply_actions_accepts_scene_actions_returns_structured_payload() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_workbench_apply_actions",
        arguments={
            "actions": [
                {"type": "scene_open", "scene_id": "decision-scene:demo-1"},
                {"type": "scene_create", "name": "首套通勤比较"},
                {
                    "type": "scene_member_add",
                    "floorplan_ids": ["project-2:floorplan:89", "project-1:floorplan:99"],
                },
                {
                    "type": "scene_weight_update",
                    "weights": [
                        {"dimension_key": "commute", "weight_percent": 18.5},
                        {"dimension_key": "layout-preference", "weight_percent": 12},
                    ],
                },
                {
                    "type": "scene_score_update",
                    "floorplan_id": "project-2:floorplan:89",
                    "dimension_key": "layout-preference",
                    "score_scope": "scene",
                    "final_score": 9,
                    "note": "更顺手",
                },
                {
                    "type": "scene_notes_update",
                    "fields": {"scene_note": "项目二 89 平暂时领先。"},
                },
                {"type": "scene_export"},
                {
                    "type": "floorplan_decision_tag_update",
                    "project_id": "project-2",
                    "floorplan_id": "project-2:floorplan:89",
                    "decision_tag": "important",
                },
            ]
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is False
    payload = result.structuredContent
    assert isinstance(payload, dict)
    assert payload["action"] == "ui_workbench_apply_actions"
    assert payload["actions"][0] == {
        "type": "scene_open",
        "scene_id": "decision-scene:demo-1",
    }
    assert payload["actions"][1] == {
        "type": "scene_create",
        "name": "首套通勤比较",
    }
    assert payload["actions"][2]["type"] == "scene_member_add"
    assert payload["actions"][2]["scene_id"] is None
    assert payload["actions"][2]["floorplan_ids"] == [
        "project-2:floorplan:89",
        "project-1:floorplan:99",
    ]
    assert payload["actions"][3]["type"] == "scene_weight_update"
    assert payload["actions"][3]["weights"][0] == {
        "dimension_key": "commute",
        "weight_percent": 18.5,
    }
    assert payload["actions"][4] == {
        "type": "scene_score_update",
        "scene_id": None,
        "floorplan_id": "project-2:floorplan:89",
        "dimension_key": "layout-preference",
        "score_scope": "scene",
        "final_score": 9,
        "note": "更顺手",
    }
    assert payload["actions"][5] == {
        "type": "scene_notes_update",
        "scene_id": None,
        "fields": {"scene_note": "项目二 89 平暂时领先。"},
    }
    assert payload["actions"][6] == {"type": "scene_export", "scene_id": None}
    assert payload["actions"][7] == {
        "type": "floorplan_decision_tag_update",
        "project_id": "project-2",
        "floorplan_id": "project-2:floorplan:89",
        "decision_tag": "important",
    }

    output_issues = validate_json_schema(
        instance=payload,
        schema=next(
            tool.outputSchema
            for tool in tools
            if tool.name == "ui_workbench_apply_actions"
        ),
    )
    assert output_issues == []


def test_ui_workbench_apply_actions_rejects_unknown_scene_note_fields() -> None:
    tools = build_local_mcp_tools()

    result = _call_local_tool(
        tool_name="ui_workbench_apply_actions",
        arguments={
            "actions": [
                {
                    "type": "scene_notes_update",
                    "fields": {"unsupported_note": "nope"},
                }
            ]
        },
        tools=tools,
        session_factory=None,
    )

    assert result.isError is True
    assert isinstance(result.structuredContent, dict)
    assert result.structuredContent["error"]["code"] == "INVALID_ARGUMENT"
