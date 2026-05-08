from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any, AsyncIterator

import openai
from ag_ui.core import RunAgentInput
from ag_ui.core.events import (
    CustomEvent,
    ReasoningEndEvent,
    ReasoningMessageContentEvent,
    ReasoningMessageEndEvent,
    ReasoningMessageStartEvent,
    ReasoningStartEvent,
    RunErrorEvent,
    RunFinishedEvent,
    RunStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
)
from ag_ui.encoder import EventEncoder
from agents import RawResponsesStreamEvent
from agents.items import MCPListToolsItem, ReasoningItem, ToolCallItem, ToolCallOutputItem
from agents.stream_events import RunItemStreamEvent
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..api_context import BackendApiContext
from ..copilot_runtime import (
    configure_openai_client,
    ensure_runtime_prerequisites,
    extract_latest_user_text,
    new_assistant_message_id,
    open_copilot_run,
    resolve_runtime_config,
    safe_json_dumps,
)

logger = logging.getLogger(__name__)

_last_overlay_version_ms = 0
_last_overlay_version_seq = 0
_last_action_version_ms = 0
_last_action_version_seq = 0


def _normalize_scene_scope(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None

    scene_id = value.get("scene_id")
    scene_name = value.get("name")
    if not isinstance(scene_id, str) or not scene_id.strip():
        return None
    if not isinstance(scene_name, str) or not scene_name.strip():
        return None

    normalized_scope: dict[str, Any] = {
        "scene_id": scene_id.strip(),
        "name": scene_name.strip(),
    }

    member_count = value.get("member_count")
    if isinstance(member_count, int):
        normalized_scope["member_count"] = member_count

    notes = value.get("notes")
    if isinstance(notes, dict):
        normalized_notes = {
            key: item
            for key, item in notes.items()
            if key in {"scene_note", "my_note", "partner_note", "shared_conclusion"}
            and (item is None or isinstance(item, str))
        }
        if normalized_notes:
            normalized_scope["notes"] = normalized_notes

    def _normalize_items(items: Any, allowed_keys: set[str], limit: int) -> list[dict[str, Any]]:
        if not isinstance(items, list):
            return []
        normalized_items: list[dict[str, Any]] = []
        for item in items[:limit]:
            if not isinstance(item, dict):
                continue
            normalized_item = {
                key: item[key]
                for key in allowed_keys
                if key in item
                and (
                    item[key] is None
                    or isinstance(item[key], (str, int, float))
                )
            }
            if normalized_item:
                normalized_items.append(normalized_item)
        return normalized_items

    dimensions = _normalize_items(
        value.get("dimensions"),
        {
            "dimension_id",
            "dimension_key",
            "label",
            "dimension_kind",
            "score_scope",
            "sort_order",
            "weight_percent",
        },
        16,
    )
    if dimensions:
        normalized_scope["dimensions"] = dimensions

    ranking = _normalize_items(
        value.get("ranking"),
        {
            "rank",
            "floorplan_id",
            "project_id",
            "project_display_name",
            "floorplan_display_name",
            "layout_structure",
            "weighted_total",
        },
        8,
    )
    if ranking:
        normalized_scope["ranking"] = ranking

    members = _normalize_items(
        value.get("members"),
        {
            "floorplan_id",
            "project_id",
            "project_display_name",
            "floorplan_display_name",
            "layout_structure",
            "layout_area_sqm",
            "price_total_effective_text",
            "decision_tag",
            "metro_commute_minutes",
            "weighted_total",
            "rank",
        },
        24,
    )
    if members:
        source_members = value.get("members") if isinstance(value.get("members"), list) else []
        score_allowed_keys = {
            "dimension_id",
            "dimension_key",
            "label",
            "dimension_kind",
            "score_scope",
            "weight_percent",
            "raw_value",
            "raw_value_text",
            "scoring_rule_text",
            "suggested_score",
            "final_score",
            "final_score_source",
            "note",
        }
        for normalized_member, source_member in zip(members, source_members, strict=False):
            if not isinstance(source_member, dict):
                continue
            scores = _normalize_items(source_member.get("scores"), score_allowed_keys, 16)
            if scores:
                normalized_member["scores"] = scores

    candidate_project_ids = _normalize_items(
        [{"project_id": item} for item in value.get("candidate_project_ids", [])]
        if isinstance(value.get("candidate_project_ids"), list)
        else [],
        {"project_id"},
        200,
    )
    if candidate_project_ids:
        normalized_scope["candidate_project_ids"] = [
            item["project_id"]
            for item in candidate_project_ids
            if isinstance(item.get("project_id"), str) and item["project_id"].strip()
        ]

    candidate_projects = _normalize_items(
        value.get("candidate_projects"),
        {
            "project_id",
            "display_name",
            "district",
            "metro_commute_minutes",
            "finish_date",
            "finish_year",
            "price_total_text",
            "longitude_gcj02",
            "latitude_gcj02",
        },
        40,
    )
    if candidate_projects:
        normalized_scope["candidate_projects"] = candidate_projects

    if members:
        normalized_scope["members"] = members

    return normalized_scope


def _extract_scene_scope(run_input: RunAgentInput) -> dict[str, Any] | None:
    forwarded_props = getattr(run_input, "forwarded_props", None)
    if forwarded_props is None:
        forwarded_props = getattr(run_input, "forwardedProps", None)
    if not isinstance(forwarded_props, dict):
        return None

    direct_scope = _normalize_scene_scope(forwarded_props.get("scene_scope"))
    if direct_scope is not None:
        return direct_scope

    return _normalize_scene_scope(forwarded_props.get("sceneScope"))


def _format_upstream_provider_label(base_url: str | None) -> str:
    if not base_url:
        return "OpenAI"
    normalized = base_url.strip()
    lowered = normalized.lower()
    if "poe.com" in lowered:
        return "Poe"
    if "openai.com" in lowered:
        return "OpenAI"
    return normalized


def _next_overlay_version() -> int:
    global _last_overlay_version_ms, _last_overlay_version_seq

    now_ms = int(time.time() * 1000)
    if now_ms == _last_overlay_version_ms:
        _last_overlay_version_seq = min(_last_overlay_version_seq + 1, 999)
    else:
        _last_overlay_version_ms = now_ms
        _last_overlay_version_seq = 0

    return now_ms * 1000 + _last_overlay_version_seq


def _next_action_version() -> int:
    global _last_action_version_ms, _last_action_version_seq

    now_ms = int(time.time() * 1000)
    if now_ms == _last_action_version_ms:
        _last_action_version_seq = min(_last_action_version_seq + 1, 999)
    else:
        _last_action_version_ms = now_ms
        _last_action_version_seq = 0

    return now_ms * 1000 + _last_action_version_seq

LOCAL_TOOL_DISPLAY_NAMES = {
    "query_projects": "楼盘查询",
    "get_project_context": "项目详情",
    "get_sales_context": "销售数据",
    "compare_projects": "项目对比",
    "ui_map_set_overlays": "地图叠加",
    "ui_workbench_apply_actions": "工作台动作",
}


def _extract_text_fields(value: object) -> list[str]:
    parts: list[str] = []

    if not value:
        return parts

    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []

    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                text = str(item.get("text") or "").strip()
            else:
                text = str(getattr(item, "text", "") or "").strip()
            if text:
                parts.append(text)
        return parts

    text = str(value).strip()
    return [text] if text else []


def _extract_reasoning_text(item: ReasoningItem) -> str:
    raw_item = item.raw_item
    chunks = [
        *_extract_text_fields(getattr(raw_item, "content", None)),
        *_extract_text_fields(getattr(raw_item, "summary", None)),
    ]

    unique_chunks: list[str] = []
    for chunk in chunks:
        if chunk not in unique_chunks:
            unique_chunks.append(chunk)

    return "\n\n".join(unique_chunks)


def _get_raw_field(raw_item: object, *field_names: str) -> object | None:
    for field_name in field_names:
        if isinstance(raw_item, dict):
            value = raw_item.get(field_name)
        else:
            value = getattr(raw_item, field_name, None)
        if value is not None:
            return value
    return None


def _extract_tool_name(item: ToolCallItem | MCPListToolsItem | ToolCallOutputItem) -> str | None:
    raw_item = item.raw_item
    for field_name in ("name", "tool_name"):
        value = _get_raw_field(raw_item, field_name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _extract_server_label(item: ToolCallItem | MCPListToolsItem | ToolCallOutputItem) -> str | None:
    value = _get_raw_field(item.raw_item, "server_label")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _format_tool_display_name(tool_name: str | None, server_label: str | None = None) -> str:
    if tool_name:
        if tool_name in LOCAL_TOOL_DISPLAY_NAMES:
            return LOCAL_TOOL_DISPLAY_NAMES[tool_name]
        if tool_name.startswith("maps_"):
            return f"高德 · {tool_name}"
        if server_label and server_label not in {"tj-house-local-mcp", "local", "default"}:
            return f"{server_label} · {tool_name}"
        return tool_name

    if server_label:
        if server_label.startswith("amap") or "map" in server_label.lower():
            return f"{server_label} 连接"
        return f"{server_label} 工具"

    return "工具"


def _build_status_payload(
    *,
    phase: str,
    label: str,
    state: str = "running",
    tool_name: str | None = None,
) -> dict[str, str]:
    payload: dict[str, str] = {
        "phase": phase,
        "label": label,
        "state": state,
    }
    if tool_name:
        payload["tool_name"] = tool_name
    return payload


def _tool_running_payload(item: ToolCallItem) -> dict[str, str]:
    tool_name = _extract_tool_name(item)
    display_name = _format_tool_display_name(tool_name, _extract_server_label(item))
    return _build_status_payload(
        phase="tool",
        label=f"{display_name} · 执行中",
        state="running",
        tool_name=tool_name or display_name,
    )


def _list_tools_payload(item: MCPListToolsItem) -> dict[str, str]:
    server_label = _extract_server_label(item)
    display_name = _format_tool_display_name(None, server_label)
    error = _get_raw_field(item.raw_item, "error")
    has_error = isinstance(error, str) and bool(error.strip())
    return _build_status_payload(
        phase="tool",
        label=f"{display_name} · {'失败' if has_error else '成功'}",
        state="error" if has_error else "success",
        tool_name=display_name,
    )


def _looks_like_error(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return False
    if isinstance(value, dict):
        if value.get("is_error") is True:
            return True
        status = value.get("status")
        if isinstance(status, str) and status.lower() in {"error", "failed", "failure", "incomplete"}:
            return True
        error = value.get("error")
        if isinstance(error, str) and error.strip():
            return True
        outcome = value.get("outcome")
        if isinstance(outcome, dict):
            outcome_type = outcome.get("type")
            if isinstance(outcome_type, str) and outcome_type.lower() in {
                "error",
                "failed",
                "failure",
            }:
                return True
        return any(_looks_like_error(item) for item in value.values())
    if isinstance(value, list):
        return any(_looks_like_error(item) for item in value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return False
        lowered = stripped.lower()
        if lowered.startswith(("error:", "failed:", "failure:", "tool error:")):
            return True
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                return _looks_like_error(json.loads(stripped))
            except Exception:
                return False
    return False


def _extract_structured_tool_payload(value: Any) -> dict[str, Any] | None:
    if isinstance(value, dict):
        return value

    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped[0] not in "[{":
            return None
        try:
            parsed = json.loads(stripped)
        except Exception:
            return None
        return parsed if isinstance(parsed, dict) else None

    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        try:
            parsed = model_dump()
        except Exception:
            return None
        return parsed if isinstance(parsed, dict) else None

    return None


def _summarize_workbench_actions(output: Any) -> str | None:
    payload = _extract_structured_tool_payload(output)
    if not isinstance(payload, dict):
        return None

    actions = payload.get("actions")
    if not isinstance(actions, list):
        return None

    parts: list[str] = []
    for action in actions:
        if not isinstance(action, dict):
            continue

        action_type = str(action.get("type") or "").strip()
        if not action_type:
            continue

        if action_type == "filters_clear":
            parts.append("filters_clear")
            continue

        if action_type == "filters_set":
            filters = action.get("filters") if isinstance(action.get("filters"), dict) else {}
            mode = str(action.get("mode") or "patch").strip() or "patch"

            kv_parts: list[str] = []
            for key in (
                "district",
                "saleStatus",
                "finishYear",
                "priceUnitMin",
                "priceUnitMax",
                "searchQuery",
            ):
                if key not in filters:
                    continue
                value = filters.get(key)
                if value is None:
                    continue
                value_text = str(value).strip()
                if key in {"district", "saleStatus", "finishYear"} and value_text.lower() == "all":
                    continue
                if not value_text:
                    continue
                kv_parts.append(f"{key}={value_text}")

            mode_suffix = "" if mode == "patch" else f", mode={mode}"
            if kv_parts:
                parts.append(f"filters_set({', '.join(kv_parts)}{mode_suffix})")
            else:
                parts.append(f"filters_set(mode={mode})")
            continue

        if action_type == "project_select":
            project_id = str(action.get("project_id") or "").strip()
            parts.append(f"project_select({project_id})" if project_id else "project_select")
            continue

        if action_type == "building_select":
            building_id = str(action.get("building_id") or "").strip()
            parts.append(f"building_select({building_id})" if building_id else "building_select")
            continue

        if action_type == "floorplan_open":
            floorplan_id = str(action.get("floorplan_id") or "").strip()
            parts.append(f"floorplan_open({floorplan_id})" if floorplan_id else "floorplan_open")
            continue

        if action_type == "mobile_set_mode":
            mode = str(action.get("mode") or "").strip()
            parts.append(f"mobile_set_mode({mode})" if mode else "mobile_set_mode")
            continue

        if action_type == "scene_open":
            scene_id = str(action.get("scene_id") or "").strip()
            parts.append(f"scene_open({scene_id})" if scene_id else "scene_open")
            continue

        if action_type == "scene_create":
            scene_name = str(action.get("name") or "").strip()
            parts.append(f"scene_create({scene_name})" if scene_name else "scene_create")
            continue

        if action_type in {"scene_member_add", "scene_member_remove"}:
            floorplan_ids = action.get("floorplan_ids")
            count = len(floorplan_ids) if isinstance(floorplan_ids, list) else 0
            parts.append(f"{action_type}({count})")
            continue

        if action_type == "scene_weight_update":
            weights = action.get("weights")
            count = len(weights) if isinstance(weights, list) else 0
            parts.append(f"scene_weight_update({count})")
            continue

        if action_type == "scene_score_update":
            dimension_key = str(action.get("dimension_key") or "").strip()
            floorplan_id = str(action.get("floorplan_id") or "").strip()
            detail = ",".join([part for part in [floorplan_id, dimension_key] if part])
            parts.append(f"scene_score_update({detail})" if detail else "scene_score_update")
            continue

        if action_type == "scene_notes_update":
            fields = action.get("fields") if isinstance(action.get("fields"), dict) else {}
            keys = ",".join(sorted(str(key) for key in fields.keys()))
            parts.append(f"scene_notes_update({keys})" if keys else "scene_notes_update")
            continue

        if action_type == "scene_export":
            scene_id = str(action.get("scene_id") or "").strip()
            parts.append(f"scene_export({scene_id})" if scene_id else "scene_export")
            continue

        if action_type == "floorplan_decision_tag_update":
            floorplan_id = str(action.get("floorplan_id") or "").strip()
            decision_tag = str(action.get("decision_tag") or "").strip()
            if floorplan_id and decision_tag:
                parts.append(f"floorplan_decision_tag_update({floorplan_id},{decision_tag})")
            elif floorplan_id:
                parts.append(f"floorplan_decision_tag_update({floorplan_id})")
            else:
                parts.append("floorplan_decision_tag_update")
            continue

        parts.append(action_type)

    if not parts:
        return None

    return " → ".join(parts)


def _tool_completion_payload(
    item: ToolCallOutputItem,
    *,
    fallback_display_name: str | None = None,
    tool_name_override: str | None = None,
) -> dict[str, str]:
    raw_status = _get_raw_field(item.raw_item, "status")
    raw_error = _get_raw_field(item.raw_item, "error")
    tool_name = tool_name_override or _extract_tool_name(item)
    display_name = fallback_display_name or _format_tool_display_name(
        tool_name, _extract_server_label(item)
    )
    is_error = (
        (isinstance(raw_status, str) and raw_status.lower() in {"failed", "incomplete"})
        or (isinstance(raw_error, str) and bool(raw_error.strip()))
        or _looks_like_error(item.output)
    )

    structured_output = _extract_structured_tool_payload(item.output)
    summary = None
    if not is_error and tool_name == "ui_workbench_apply_actions":
        summary = _summarize_workbench_actions(structured_output)

    return _build_status_payload(
        phase="tool_output",
        label=f"{display_name} · {'失败' if is_error else '成功'}"
        + (f" · {summary}" if summary else ""),
        state="error" if is_error else "success",
        tool_name=tool_name or display_name,
    )


def _tool_failure_payload(display_name: str) -> dict[str, str]:
    return _build_status_payload(
        phase="tool_output",
        label=f"{display_name} · 失败",
        state="error",
        tool_name=display_name,
    )


def create_copilot_router(context: BackendApiContext) -> APIRouter:
    router = APIRouter()

    @router.post("/copilot/runs")
    async def run_copilot(http_request: Request) -> StreamingResponse:
        try:
            raw_payload = await http_request.json()
        except Exception as error:
            raise HTTPException(status_code=400, detail="invalid JSON payload") from error

        try:
            run_input = RunAgentInput.model_validate(raw_payload)
        except Exception as error:
            raise HTTPException(status_code=400, detail="invalid AG-UI RunAgentInput") from error

        config = resolve_runtime_config()
        try:
            ensure_runtime_prerequisites(config)
        except RuntimeError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

        configure_openai_client(config)

        user_text = extract_latest_user_text(run_input.messages)
        if user_text is None:
            raise HTTPException(status_code=400, detail="missing user message")

        thread_id = run_input.thread_id
        run_id = run_input.run_id
        parent_run_id = run_input.parent_run_id
        scene_scope = _extract_scene_scope(run_input)

        logger.info(
            "copilot run started thread_id=%s run_id=%s parent_run_id=%s",
            thread_id,
            run_id,
            parent_run_id,
        )

        encoder = EventEncoder()

        async def event_stream() -> AsyncIterator[str]:
            assistant_message_id = new_assistant_message_id(run_id)
            started_text = False
            buffered_text = ""
            reasoning_counter = 0
            active_tool_calls: dict[str, dict[str, str | None]] = {}

            yield encoder.encode(
                RunStartedEvent(
                    thread_id=thread_id,
                    run_id=run_id,
                    parent_run_id=parent_run_id,
                )
            )
            yield encoder.encode(
                CustomEvent(
                    name="copilot_status",
                    value=_build_status_payload(phase="run", label="思考中"),
                )
            )

            try:
                async with open_copilot_run(
                    config=config,
                    database_path=context.settings.database_path,
                    thread_id=thread_id,
                    run_id=run_id,
                    scene_scope=scene_scope,
                    user_text=user_text,
                ) as streaming_result:
                    async for event in streaming_result.stream_events():
                        if isinstance(event, RunItemStreamEvent):
                            if event.name == "reasoning_item_created" and isinstance(
                                event.item, ReasoningItem
                            ):
                                reasoning_text = _extract_reasoning_text(event.item)
                                if reasoning_text:
                                    reasoning_counter += 1
                                    reasoning_message_id = (
                                        f"{run_id}:reasoning:{reasoning_counter}:{uuid.uuid4().hex[:8]}"
                                    )
                                    yield encoder.encode(
                                        CustomEvent(
                                            name="copilot_status",
                                            value=_build_status_payload(
                                                phase="reasoning",
                                                label="思考中",
                                            ),
                                        )
                                    )
                                    yield encoder.encode(
                                        ReasoningStartEvent(message_id=reasoning_message_id)
                                    )
                                    yield encoder.encode(
                                        ReasoningMessageStartEvent(
                                            message_id=reasoning_message_id,
                                            role="reasoning",
                                        )
                                    )
                                    yield encoder.encode(
                                        ReasoningMessageContentEvent(
                                            message_id=reasoning_message_id,
                                            delta=reasoning_text,
                                        )
                                    )
                                    yield encoder.encode(
                                        ReasoningMessageEndEvent(message_id=reasoning_message_id)
                                    )
                                    yield encoder.encode(
                                        ReasoningEndEvent(message_id=reasoning_message_id)
                                    )
                                continue

                            if event.name == "mcp_list_tools" and isinstance(
                                event.item, MCPListToolsItem
                            ):
                                yield encoder.encode(
                                    CustomEvent(
                                        name="copilot_status",
                                        value=_list_tools_payload(event.item),
                                    )
                                )
                                continue

                            if event.name == "tool_called" and isinstance(event.item, ToolCallItem):
                                call_id = None
                                if isinstance(event.item.raw_item, dict):
                                    call_id = event.item.raw_item.get("call_id")
                                else:
                                    call_id = getattr(event.item.raw_item, "call_id", None)
                                tool_name = _extract_tool_name(event.item)
                                display_name = _format_tool_display_name(
                                    tool_name,
                                    _extract_server_label(event.item),
                                )
                                if isinstance(call_id, str) and call_id.strip():
                                    active_tool_calls[call_id] = {
                                        "display_name": display_name,
                                        "tool_name": tool_name,
                                    }
                                yield encoder.encode(
                                    CustomEvent(
                                        name="copilot_status",
                                        value=_tool_running_payload(event.item),
                                    )
                                )
                                continue

                            if event.name == "tool_output" and isinstance(
                                event.item, ToolCallOutputItem
                            ):
                                fallback_display_name = None
                                tool_name_override = None
                                call_id = None
                                if isinstance(event.item.raw_item, dict):
                                    call_id = event.item.raw_item.get("call_id")
                                else:
                                    call_id = getattr(event.item.raw_item, "call_id", None)
                                if isinstance(call_id, str) and call_id.strip():
                                    tool_context = active_tool_calls.pop(call_id, None)
                                    if tool_context:
                                        fallback_display_name = tool_context.get("display_name")
                                        tool_name_override = tool_context.get("tool_name")

                                structured_output = _extract_structured_tool_payload(event.item.output)

                                if not tool_name_override and isinstance(structured_output, dict):
                                    output_action = structured_output.get("action")
                                    if isinstance(output_action, str) and output_action.strip():
                                        tool_name_override = output_action.strip()
                                completion_payload = _tool_completion_payload(
                                    event.item,
                                    fallback_display_name=fallback_display_name,
                                    tool_name_override=tool_name_override,
                                )
                                yield encoder.encode(
                                    CustomEvent(
                                        name="copilot_status",
                                        value=completion_payload,
                                    )
                                )

                                tool_name = tool_name_override or _extract_tool_name(event.item)
                                if (
                                    tool_name == "ui_map_set_overlays"
                                    and completion_payload.get("state") == "success"
                                    and isinstance(structured_output, dict)
                                ):
                                    map_payload = dict(structured_output)
                                    map_payload["overlay_version"] = _next_overlay_version()
                                    yield encoder.encode(
                                        CustomEvent(
                                            name="copilot_map_action",
                                            value=map_payload,
                                        )
                                    )
                                if (
                                    tool_name == "ui_workbench_apply_actions"
                                    and completion_payload.get("state") == "success"
                                    and isinstance(structured_output, dict)
                                ):
                                    action_payload = dict(structured_output)
                                    action_payload["action_version"] = _next_action_version()
                                    yield encoder.encode(
                                        CustomEvent(
                                            name="copilot_ui_action",
                                            value=action_payload,
                                        )
                                    )
                                continue

                        if (
                            isinstance(event, RawResponsesStreamEvent)
                            and getattr(event.data, "type", None) == "response.output_text.delta"
                        ):
                            delta = getattr(event.data, "delta", "") or ""
                            if not delta:
                                continue
                            if not started_text:
                                started_text = True
                                yield encoder.encode(
                                    CustomEvent(
                                        name="copilot_status",
                                        value=_build_status_payload(
                                            phase="answer",
                                            label="正在生成回答",
                                        ),
                                    )
                                )
                                yield encoder.encode(
                                    TextMessageStartEvent(
                                        message_id=assistant_message_id,
                                        role="assistant",
                                    )
                                )
                            buffered_text += delta
                            yield encoder.encode(
                                TextMessageContentEvent(
                                    message_id=assistant_message_id,
                                    delta=delta,
                                )
                            )

                    final_output = streaming_result.final_output
                if not started_text:
                    if final_output is None:
                        final_text = "（本次没有生成输出）"
                    elif isinstance(final_output, str):
                        final_text = final_output
                    else:
                        final_text = safe_json_dumps(final_output)
                    yield encoder.encode(
                        TextMessageStartEvent(
                            message_id=assistant_message_id,
                            role="assistant",
                        )
                    )
                    yield encoder.encode(
                        TextMessageContentEvent(
                            message_id=assistant_message_id,
                            delta=final_text or "（本次没有生成输出）",
                        )
                    )
                yield encoder.encode(TextMessageEndEvent(message_id=assistant_message_id))

                yield encoder.encode(
                    RunFinishedEvent(
                        thread_id=thread_id,
                        run_id=run_id,
                        result={
                            "final_output": buffered_text
                            if buffered_text
                            else (
                                final_output
                                if isinstance(final_output, str)
                                else safe_json_dumps(final_output)
                                if final_output is not None
                                else ""
                            )
                        },
                    )
                )
            except Exception as error:
                provider_label = _format_upstream_provider_label(config.openai_base_url)
                error_message = str(error) or "copilot run failed"
                error_code = type(error).__name__

                upstream_log_payload: dict[str, Any] | None = None
                if isinstance(error, openai.APIConnectionError):
                    error_message = f"上游模型服务连接失败（{provider_label}）：{error.message}"
                    error_code = "UPSTREAM_CONNECTION_ERROR"
                    upstream_log_payload = {
                        "kind": "connection_error",
                        "provider": provider_label,
                        "base_url": config.openai_base_url,
                        "model": config.openai_default_model,
                        "request": {
                            "method": getattr(error.request, "method", None),
                            "url": str(getattr(error.request, "url", "")),
                        },
                        "message": error.message,
                    }
                elif isinstance(error, openai.APIStatusError):
                    request_id = getattr(error, "request_id", None)
                    status_code = getattr(error, "status_code", None)
                    request_id_suffix = f", request_id={request_id}" if request_id else ""
                    error_message = (
                        f"上游模型服务异常（{provider_label} HTTP {status_code}{request_id_suffix}）：{error.message}"
                    )
                    error_code = f"UPSTREAM_HTTP_{status_code}"
                    upstream_log_payload = {
                        "kind": "status_error",
                        "provider": provider_label,
                        "base_url": config.openai_base_url,
                        "model": config.openai_default_model,
                        "status_code": status_code,
                        "request_id": request_id,
                        "request": {
                            "method": getattr(error.request, "method", None),
                            "url": str(getattr(error.request, "url", "")),
                        },
                        "message": error.message,
                        "body": error.body,
                    }
                elif isinstance(error, openai.APIError):
                    error_message = f"上游模型服务异常（{provider_label}）：{error.message}"
                    error_code = "UPSTREAM_STREAM_ERROR"
                    upstream_log_payload = {
                        "kind": "api_error",
                        "provider": provider_label,
                        "base_url": config.openai_base_url,
                        "model": config.openai_default_model,
                        "request": {
                            "method": getattr(error.request, "method", None),
                            "url": str(getattr(error.request, "url", "")),
                        },
                        "message": error.message,
                        "body": error.body,
                    }

                if upstream_log_payload:
                    logger.error(
                        "copilot upstream error details thread_id=%s run_id=%s payload=%s",
                        thread_id,
                        run_id,
                        safe_json_dumps(upstream_log_payload),
                    )

                logger.exception(
                    "copilot run failed thread_id=%s run_id=%s",
                    thread_id,
                    run_id,
                )
                for tool_context in active_tool_calls.values():
                    display_name = (
                        tool_context.get("display_name")
                        if isinstance(tool_context, dict)
                        else str(tool_context)
                    )
                    if not display_name:
                        continue
                    yield encoder.encode(
                        CustomEvent(
                            name="copilot_status",
                            value=_tool_failure_payload(display_name),
                        )
                    )
                yield encoder.encode(
                    CustomEvent(
                        name="copilot_status",
                        value=_build_status_payload(
                            phase="error",
                            label=f"{provider_label} · {error_message}",
                            state="error",
                        ),
                    )
                )
                yield encoder.encode(
                    RunErrorEvent(
                        message=error_message,
                        code=error_code,
                    )
                )
            finally:
                logger.info("copilot run finished thread_id=%s run_id=%s", thread_id, run_id)

        return StreamingResponse(
            event_stream(),
            media_type=encoder.get_content_type(),
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    return router
