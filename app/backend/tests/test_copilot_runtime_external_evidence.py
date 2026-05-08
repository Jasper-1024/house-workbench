from __future__ import annotations

from tj_house_backend.copilot_runtime import (
    TAVILY_MCP_ALLOWED_TOOL_NAMES,
    TAVILY_MCP_URL,
    XHS_MCP_ALLOWED_TOOL_NAMES,
    XHS_MCP_DEFAULT_UPSTREAM_URL,
    build_agent_instructions,
    build_copilot_mcp_servers,
    build_tavily_mcp_server,
    build_xhs_mcp_server,
    resolve_runtime_config,
)


def test_resolve_runtime_config_reads_external_evidence_env(tmp_path) -> None:
    config = resolve_runtime_config(
        env={
            "TJ_HOUSE_COPILOT_ENABLED": "1",
            "TJ_HOUSE_COPILOT_AMAP_MCP_KEY": " amap-key ",
            "TJ_HOUSE_COPILOT_TAVILY_MCP_KEY": " tavily-key ",
            "TJ_HOUSE_COPILOT_XHS_MCP_API_KEY": " xhs-key ",
            "TJ_HOUSE_COPILOT_XHS_MCP_UPSTREAM_URL": " https://example.test/xhs ",
            "TJ_HOUSE_COPILOT_SESSION_DB_PATH": str(tmp_path / "sessions.sqlite3"),
            "OPENAI_API_KEY": " openai-key ",
        }
    )

    assert config.enabled is True
    assert config.amap_mcp_key == "amap-key"
    assert config.tavily_mcp_key == "tavily-key"
    assert config.xhs_mcp_api_key == "xhs-key"
    assert config.xhs_mcp_upstream_url == "https://example.test/xhs"
    assert config.openai_api_key == "openai-key"


def test_resolve_runtime_config_defaults_xhs_upstream_url() -> None:
    config = resolve_runtime_config(env={})

    assert config.tavily_mcp_key is None
    assert config.xhs_mcp_api_key is None
    assert config.xhs_mcp_upstream_url == XHS_MCP_DEFAULT_UPSTREAM_URL


def test_build_copilot_mcp_servers_keeps_local_only_when_external_keys_missing(tmp_path) -> None:
    config = resolve_runtime_config(
        env={
            "TJ_HOUSE_COPILOT_ENABLED": "1",
            "OPENAI_API_KEY": "openai-key",
        }
    )

    servers = build_copilot_mcp_servers(config=config, database_path=tmp_path / "visualization.db")

    assert [server.name for server in servers] == ["tj-house-local-mcp"]


def test_build_copilot_mcp_servers_adds_configured_external_servers(tmp_path) -> None:
    config = resolve_runtime_config(
        env={
            "TJ_HOUSE_COPILOT_ENABLED": "1",
            "TJ_HOUSE_COPILOT_AMAP_MCP_KEY": "amap-key",
            "TJ_HOUSE_COPILOT_TAVILY_MCP_KEY": "tavily-key",
            "TJ_HOUSE_COPILOT_XHS_MCP_API_KEY": "xhs-key",
            "OPENAI_API_KEY": "openai-key",
        }
    )

    servers = build_copilot_mcp_servers(config=config, database_path=tmp_path / "visualization.db")

    assert [server.name for server in servers] == [
        "tj-house-local-mcp",
        "amap-official-mcp",
        "tavily-remote-mcp",
        "xhs-readonly-mcp",
    ]


def test_tavily_mcp_server_uses_auth_header_and_evidence_allowlist() -> None:
    server = build_tavily_mcp_server(key="tavily-key")

    assert server.name == "tavily-remote-mcp"
    assert server.params == {
        "url": TAVILY_MCP_URL,
        "headers": {"Authorization": "Bearer tavily-key"},
    }
    assert server.tool_filter == {
        "allowed_tool_names": list(TAVILY_MCP_ALLOWED_TOOL_NAMES),
    }


def test_xhs_mcp_server_uses_auth_header_and_readonly_allowlist() -> None:
    server = build_xhs_mcp_server(api_key="xhs-key", upstream_url="https://example.test/xhs")

    assert server.name == "xhs-readonly-mcp"
    assert server.params == {
        "url": "https://example.test/xhs",
        "headers": {"Authorization": "Bearer xhs-key"},
    }
    assert server.tool_filter == {
        "allowed_tool_names": list(XHS_MCP_ALLOWED_TOOL_NAMES),
    }


def test_agent_instructions_include_external_evidence_guardrails() -> None:
    instructions = build_agent_instructions()

    assert "Tavily 外部 MCP" in instructions
    assert "小红书外部 MCP" in instructions
    assert "来源 URL" in instructions
    assert "外部 evidence MCP 永远是只读信息源" in instructions
    assert "小红书 evidence 不得被表述为官方事实" in instructions
    assert "外部来源之间、外部来源与本地数据之间冲突" in instructions
