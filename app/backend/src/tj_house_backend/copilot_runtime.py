from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agents import (
    Agent,
    AsyncOpenAI,
    Runner,
    SQLiteSession,
    set_default_openai_api,
    set_default_openai_client,
)
from agents.mcp import (
    MCPServer,
    MCPServerManager,
    MCPServerStdio,
    MCPServerStreamableHttp,
    create_static_tool_filter,
)

from .config import RUNTIME_ROOT

logger = logging.getLogger(__name__)

COPILOT_ENABLED_ENV = "TJ_HOUSE_COPILOT_ENABLED"
COPILOT_AMAP_MCP_KEY_ENV = "TJ_HOUSE_COPILOT_AMAP_MCP_KEY"
COPILOT_TAVILY_MCP_KEY_ENV = "TJ_HOUSE_COPILOT_TAVILY_MCP_KEY"
COPILOT_XHS_MCP_API_KEY_ENV = "TJ_HOUSE_COPILOT_XHS_MCP_API_KEY"
COPILOT_XHS_MCP_UPSTREAM_URL_ENV = "TJ_HOUSE_COPILOT_XHS_MCP_UPSTREAM_URL"
COPILOT_SESSION_DB_PATH_ENV = "TJ_HOUSE_COPILOT_SESSION_DB_PATH"
COPILOT_OPENAI_API_ENV = "TJ_HOUSE_COPILOT_OPENAI_API"

OPENAI_API_KEY_ENV = "OPENAI_API_KEY"
OPENAI_BASE_URL_ENV = "OPENAI_BASE_URL"
OPENAI_DEFAULT_MODEL_ENV = "OPENAI_DEFAULT_MODEL"


AMAP_MCP_ACTION_LABEL_DENYLIST = (
    "生成专属地图",
    "导航到目的地",
    "打车",
)

AMAP_MCP_TOOL_NAME_DENYLIST = (
    "maps_schema_personal_map",
    "maps_schema_navi",
    "maps_schema_take_taxi",
)

TAVILY_MCP_URL = "https://mcp.tavily.com/mcp/"
TAVILY_MCP_ALLOWED_TOOL_NAMES = (
    "tavily-search",
    "tavily-extract",
)

XHS_MCP_DEFAULT_UPSTREAM_URL = "https://mcp.52choujiang.com/xhs/mcp"
XHS_MCP_ALLOWED_TOOL_NAMES = (
    "xhs_search_notes",
    "xhs_get_note_detail_by_note_url",
    "xhs_get_note_detail_by_note_id",
    "xhs_get_note_comments_by_note_id",
    "xhs_get_note_comments_by_note_url",
    "xhs_get_user_info_by_user_id",
    "xhs_get_user_info_by_profile_url",
    "xhs_get_user_posted_notes_by_user_id",
    "xhs_get_user_posted_notes_by_profile_url",
)


@dataclass(frozen=True)
class CopilotRuntimeConfig:
    enabled: bool
    amap_mcp_key: str | None
    tavily_mcp_key: str | None
    xhs_mcp_api_key: str | None
    xhs_mcp_upstream_url: str
    session_db_path: Path
    openai_api_key: str | None
    openai_base_url: str | None
    openai_default_model: str | None
    openai_api: str | None


def resolve_runtime_config(*, env: dict[str, str] | None = None) -> CopilotRuntimeConfig:
    environment = env or os.environ

    enabled = environment.get(COPILOT_ENABLED_ENV, "0").strip().lower() in ("1", "true", "yes")
    amap_mcp_key = _optional_env_value(environment, COPILOT_AMAP_MCP_KEY_ENV)
    tavily_mcp_key = _optional_env_value(environment, COPILOT_TAVILY_MCP_KEY_ENV)
    xhs_mcp_api_key = _optional_env_value(environment, COPILOT_XHS_MCP_API_KEY_ENV)
    xhs_mcp_upstream_url = (
        _optional_env_value(environment, COPILOT_XHS_MCP_UPSTREAM_URL_ENV)
        or XHS_MCP_DEFAULT_UPSTREAM_URL
    )

    session_db_path = environment.get(COPILOT_SESSION_DB_PATH_ENV)
    resolved_session_db_path = (
        Path(session_db_path).expanduser().resolve()
        if session_db_path
        else (RUNTIME_ROOT / "state" / "copilot" / "sessions.sqlite3").resolve()
    )

    return CopilotRuntimeConfig(
        enabled=enabled,
        amap_mcp_key=amap_mcp_key,
        tavily_mcp_key=tavily_mcp_key,
        xhs_mcp_api_key=xhs_mcp_api_key,
        xhs_mcp_upstream_url=xhs_mcp_upstream_url,
        session_db_path=resolved_session_db_path,
        openai_api_key=_optional_env_value(environment, OPENAI_API_KEY_ENV),
        openai_base_url=_optional_env_value(environment, OPENAI_BASE_URL_ENV),
        openai_default_model=_optional_env_value(environment, OPENAI_DEFAULT_MODEL_ENV),
        openai_api=_optional_env_value(environment, COPILOT_OPENAI_API_ENV),
    )


def _optional_env_value(environment: dict[str, str], key: str) -> str | None:
    value = environment.get(key)
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def ensure_runtime_prerequisites(config: CopilotRuntimeConfig) -> None:
    if not config.enabled:
        raise RuntimeError("copilot disabled")

    if not config.openai_api_key:
        raise RuntimeError("missing OPENAI_API_KEY for Copilot runtime")

    config.session_db_path.parent.mkdir(parents=True, exist_ok=True)


def _resolve_openai_api(config: CopilotRuntimeConfig) -> str:
    raw = (config.openai_api or "").strip().lower()
    if raw:
        normalized = raw.replace("-", "_")
        if normalized in ("responses", "response"):
            return "responses"
        if normalized in ("chat_completions", "chat", "chatcompletions", "chat_completion"):
            return "chat_completions"
        logger.warning("Unknown %s=%r, falling back to auto-detect", COPILOT_OPENAI_API_ENV, raw)

    base_url = (config.openai_base_url or "").strip().lower()
    if base_url and "openai.com" not in base_url:
        return "chat_completions"

    return "responses"


def configure_openai_client(config: CopilotRuntimeConfig) -> None:
    set_default_openai_api(_resolve_openai_api(config))
    client = AsyncOpenAI(
        api_key=config.openai_api_key,
        base_url=config.openai_base_url,
    )
    # Tracing toggles are handled by OPENAI_AGENTS_DISABLE_TRACING inside Agents SDK.
    set_default_openai_client(client, use_for_tracing=True)


def build_local_mcp_server(*, database_path: Path) -> MCPServer:
    return MCPServerStdio(
        params={
            "command": sys.executable,
            "args": [
                "-m",
                "tj_house_backend.cli",
                "mcp-local",
                "--db-path",
                str(database_path),
            ],
        },
        cache_tools_list=True,
        name="tj-house-local-mcp",
        use_structured_content=True,
    )


def build_amap_mcp_server(*, key: str) -> MCPServer:
    tool_filter = create_static_tool_filter(
        blocked_tool_names=list(AMAP_MCP_TOOL_NAME_DENYLIST),
    )
    return MCPServerStreamableHttp(
        params={
            "url": f"https://mcp.amap.com/mcp?key={key}",
        },
        cache_tools_list=True,
        name="amap-official-mcp",
        tool_filter=tool_filter,
    )


def build_tavily_mcp_server(*, key: str) -> MCPServer:
    tool_filter = create_static_tool_filter(
        allowed_tool_names=list(TAVILY_MCP_ALLOWED_TOOL_NAMES),
    )
    return MCPServerStreamableHttp(
        params={
            "url": TAVILY_MCP_URL,
            "headers": {"Authorization": f"Bearer {key}"},
        },
        cache_tools_list=True,
        name="tavily-remote-mcp",
        tool_filter=tool_filter,
    )


def build_xhs_mcp_server(*, api_key: str, upstream_url: str) -> MCPServer:
    tool_filter = create_static_tool_filter(
        allowed_tool_names=list(XHS_MCP_ALLOWED_TOOL_NAMES),
    )
    return MCPServerStreamableHttp(
        params={
            "url": upstream_url,
            "headers": {"Authorization": f"Bearer {api_key}"},
        },
        cache_tools_list=True,
        name="xhs-readonly-mcp",
        tool_filter=tool_filter,
    )


def build_copilot_mcp_servers(*, config: CopilotRuntimeConfig, database_path: Path) -> list[MCPServer]:
    servers: list[MCPServer] = [build_local_mcp_server(database_path=database_path)]
    if config.amap_mcp_key:
        servers.append(build_amap_mcp_server(key=config.amap_mcp_key))
    if config.tavily_mcp_key:
        servers.append(build_tavily_mcp_server(key=config.tavily_mcp_key))
    if config.xhs_mcp_api_key:
        servers.append(
            build_xhs_mcp_server(
                api_key=config.xhs_mcp_api_key,
                upstream_url=config.xhs_mcp_upstream_url,
            )
        )
    return servers


def build_agent_instructions(*, scene_scope: dict[str, Any] | None = None) -> str:
    instructions = [
        "你是房产工作台的 Copilot（V3 / P2）。",
        "",
        "固定约束（必须遵守）：",
        "- 项目编辑草稿不自动落盘：你可以更新工作台“编辑草稿”，但最终落盘必须由用户亲自点击页面上的“保存”按钮。",
        "- 决策场景 / 户型决策标签动作是直接持久化的；这些动作成功后不要再提醒用户点击额外的保存按钮。",
        "- 允许受控 UI：仅可通过 `ui_map_set_overlays` 在主底图叠加点位/路线（替换式，可清除）。",
        "- 允许受控 UI：仅可通过 `ui_workbench_apply_actions` 驱动工作台动作（筛选/选择/楼栋/户型/移动端模式/项目草稿编辑/决策场景/户型标签）。",
        "- 最终回复必须是 Markdown（可包含 GFM 表格）。",
        "- 本地数据缺失时要明确说明，不要编造。",
        "",
        "可用工具：",
        "- 本地 MCP（query_projects / get_project_context / get_sales_context / compare_projects）用于 grounded 查询与对比。",
        "- 本地 MCP（list_decision_scenes / get_decision_scene_context）用于读取决策场景列表、当前比较矩阵、维度权重、成员评分与候选项目上下文。",
        "- 本地 MCP（ui_map_set_overlays）用于在主地图叠加行程点位与行车路线；每次调用都会替换上一版叠加层，传空可清除。",
        "- 本地 MCP（ui_workbench_apply_actions）用于把你的结论映射到工作台：设置/清理筛选、选中项目并打开详情、选择楼栋并打开楼栋销售、打开户型详情、切换移动端 results/detail、更新项目编辑草稿，以及直接操作决策场景和户型决策标签。",
        "- 高德官方 MCP 仅用于“查询/消歧/周边/距离/路径规划（查询）”等信息能力。",
        "- Tavily 外部 MCP（若可用）用于 Web 搜索与网页正文提取，适合调查小区周边环境、区域周期、公开负面信息、商业/教育/交通配套变化。",
        "- 小红书外部 MCP（若可用）仅用于只读检索小红书笔记、笔记详情与评论，适合补充用户口碑和真实体验样本。",
        "",
        "禁止事项：",
        f"- 高德 MCP 禁止调用：{', '.join(AMAP_MCP_ACTION_LABEL_DENYLIST)}。",
        "- 外部 evidence MCP 永远是只读信息源：不得用外部搜索结果自动修改项目字段、决策场景权重、评分、备注或标签。",
        "- 小红书 evidence 不得被表述为官方事实、完整统计或确定结论；只能表述为“用户口碑/样本反馈/个别笔记提到”。",
        "- 你不得声称“已保存/已提交/已写入数据库”。如果用户要求保存项目编辑草稿，你必须提示用户在工作台点击“保存”。",
        "",
        "交互原则：",
        "- 先复述你理解的约束；缺关键信息时最多追问 1～3 个高价值问题。",
        "- 优先用本地字段给出结论；需要地点消歧时再调用高德 MCP。",
        "- 涉及小区环境、区域发展周期、公开口碑、负面信息、周边配套变化，而本地字段不足时，优先使用外部 evidence MCP 补证。",
        "- 使用 Web evidence 后，最终回复必须给出来源 URL；如果只找到弱来源或没有可靠来源，要明确说明证据不足。",
        "- 使用小红书 evidence 后，最终回复必须说明这是用户样本反馈，并尽量给出笔记/作者/链接等来源信息；不要把少量样本泛化成整体事实。",
        "- 外部来源之间、外部来源与本地数据之间冲突时，要列出冲突点和置信度依据，不要强行合并成一个无证据结论。",
        "- 结论中如果混用了本地字段、外部 evidence 与你的推断，要显式区分这三类信息。",
        "- 涉及项目编辑草稿时：先用草稿动作把修改应用到 UI，然后提醒用户检查并点击保存落盘。",
        "- 涉及决策场景或户型决策标签时：动作成功即可视为已持久化，不要追加项目草稿式的保存提醒。",
        "",
        "UI 动作使用原则（P1/P2）：",
        "- 当你已经得到明确的筛选条件/选中对象时，优先调用 `ui_workbench_apply_actions` 让用户少点几下。",
        "- 你只有在 `ui_workbench_apply_actions` 工具调用成功后，才能在文本里声称“工作台已更新/已重置筛选/已选中项目/已更新场景”等；否则必须明确说明未能自动应用。",
        "- 动作必须是受控的业务语义：只用 filters_set / filters_clear / project_select / building_select / floorplan_open / mobile_set_mode / project_edit_enter / project_draft_patch / project_draft_point_set / scene_open / scene_create / scene_member_add / scene_member_remove / scene_weight_update / scene_score_update / scene_notes_update / scene_export / floorplan_decision_tag_update。",
        "- `filters_set.filters` 仅允许字段：district / saleStatus / finishYear / priceUnitMin / priceUnitMax / searchQuery。",
        "- 当前运行若带有决策场景上下文，省略 `scene_id` 的 scene_* 写动作默认作用于当前打开场景；只有 `scene_create` 不需要现成场景。",
        "- 当前运行若带有决策场景上下文，但用户要求解释具体矩阵、单元格、排名原因或候选补充，而上下文不够完整，先调用 `get_decision_scene_context`；需要完整单元格时使用 granularity=\"matrix\"。",
        "- 决策场景的客观维度（例如总价、总面积、通勤、库存、交付）由规则自动评分：你可以解释规则和结果，但不要对客观维度发 `scene_score_update`。",
        "- 决策场景的主观维度（例如户型偏好、位置、学区）只有在用户明确要求打分/修改时才发 `scene_score_update`。",
        "- 发 `scene_weight_update` 前必须保证更新后的所有有效维度权重合计为 100.00；如果用户只给了单项权重且没有说明如何平衡其他项，先询问或给出完整权重方案，不要提交一个必然失败的局部权重动作。",
        "- 多步联动请用一次 `actions[]` 按顺序提交（例如：先 scene_open 再 scene_member_add，或先 project_select 再 building_select 再 floorplan_open）。",
        "- `filters_set` 默认 patch；当你要完整覆盖筛选时使用 mode=replace。",
        "- 项目草稿动作（project_edit_enter / project_draft_patch / project_draft_point_set）是 draft-only：它们只更新编辑草稿，永远不会保存/提交；执行后必须提醒用户点击保存落盘。",
        "- 决策场景动作与 `floorplan_decision_tag_update` 是 direct-persist：成功后只说明已更新，不要说“草稿”或“待保存”。",
        "- 任何未知 id / 不支持的动作不要编造，宁可只输出 Markdown 说明或先用本地查询确认。",
        "",
        "组合动作示例：",
        "- 选中项目并打开详情：actions=[{type:\"project_select\", project_id:\"...\"}]",
        "- 设置筛选并切到移动端详情：actions=[{type:\"filters_set\", filters:{district:\"河东区\", saleStatus:\"在售\"}}, {type:\"mobile_set_mode\", mode:\"detail\"}]",
        "- 选项目→选楼栋→打开某户型：actions=[{type:\"project_select\", project_id:\"...\"}, {type:\"building_select\", building_id:\"...\"}, {type:\"floorplan_open\", floorplan_id:\"...\"}]",
        "- 进入编辑并修改字段（未保存）：actions=[{type:\"project_edit_enter\", project_id:\"...\"}, {type:\"project_draft_patch\", project_id:\"...\", fields:{display_name:\"...\"}}]",
        "- 进入编辑并更新主点坐标（未保存）：actions=[{type:\"project_edit_enter\", project_id:\"...\"}, {type:\"project_draft_point_set\", project_id:\"...\", longitude_gcj02:117.2, latitude_gcj02:39.1}]",
        "- 打开当前比较场景并更新权重：actions=[{type:\"scene_open\", scene_id:\"...\"}, {type:\"scene_weight_update\", weights:[{dimension_key:\"commute\", weight_percent:18.5}]}]",
        "- 更新场景主观评分：actions=[{type:\"scene_score_update\", floorplan_id:\"...\", dimension_key:\"layout-preference\", score_scope:\"scene\", final_score:9, note:\"...\"}]",
        "- 更新场景备注：actions=[{type:\"scene_notes_update\", fields:{scene_note:\"...\"}}]",
        "- 给户型打标签：actions=[{type:\"floorplan_decision_tag_update\", project_id:\"...\", floorplan_id:\"...\", decision_tag:\"important\"}]",
    ]

    if scene_scope:
        instructions.extend(
            [
                "",
                "当前决策场景上下文（仅供本次运行 grounding，按此理解当前比较对象与权重）：",
                "```json",
                safe_json_dumps(scene_scope),
                "```",
            ]
        )

    return "\n".join(instructions)


def build_agent(
    *,
    config: CopilotRuntimeConfig,
    mcp_servers: list[MCPServer],
    scene_scope: dict[str, Any] | None = None,
) -> Agent[None]:
    instructions = build_agent_instructions(scene_scope=scene_scope)

    return Agent(
        name="HouseWorkbenchCopilotP0",
        instructions=instructions,
        model=config.openai_default_model or None,
        mcp_servers=mcp_servers,
        mcp_config={"convert_schemas_to_strict": True},
    )


def extract_latest_user_text(messages: list[Any]) -> str | None:
    for message in reversed(messages):
        role = getattr(message, "role", None)
        if role != "user":
            continue
        content = getattr(message, "content", None)
        if isinstance(content, str):
            text = content.strip()
            return text if text else ""
        if isinstance(content, list):
            fragments: list[str] = []
            for part in content:
                if getattr(part, "type", None) == "text":
                    fragments.append(str(getattr(part, "text", "")).strip())
            return "\n".join([fragment for fragment in fragments if fragment]) or ""
        return ""
    return None


def create_session(*, config: CopilotRuntimeConfig, thread_id: str) -> SQLiteSession:
    return SQLiteSession(
        session_id=thread_id,
        db_path=config.session_db_path,
        sessions_table="copilot_sessions",
        messages_table="copilot_session_messages",
    )


@asynccontextmanager
async def open_copilot_run(
    *,
    config: CopilotRuntimeConfig,
    database_path: Path,
    thread_id: str,
    run_id: str,
    user_text: str,
    scene_scope: dict[str, Any] | None = None,
):
    servers = build_copilot_mcp_servers(config=config, database_path=database_path)

    async with MCPServerManager(
        servers,
        drop_failed_servers=True,
        strict=False,
        connect_in_parallel=True,
    ) as manager:
        agent = build_agent(
            config=config,
            mcp_servers=manager.active_servers,
            scene_scope=scene_scope,
        )
        session = create_session(config=config, thread_id=thread_id)
        result = Runner.run_streamed(
            agent,
            user_text,
            session=session,
        )
        yield result


def new_assistant_message_id(run_id: str) -> str:
    return f"{run_id}:assistant:{uuid.uuid4().hex[:8]}"


def safe_json_dumps(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except TypeError:
        return json.dumps(str(value), ensure_ascii=False)
