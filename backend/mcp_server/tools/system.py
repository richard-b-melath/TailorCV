from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import READ_ONLY_TOOL_ANNOTATIONS


def build_status_payload(
    raw: dict[str, Any],
    *,
    tool_count: int | None = None,
    has_write_tools: bool | None = None,
    server_name: str = "TailorCV",
    server_version: str | None = None,
) -> dict[str, Any]:
    """Build sanitized status payload without exposing IPC tokens or private disk paths."""
    runtime = raw.get("runtime", {})
    root_health = raw.get("root_health", {})
    api_health = raw.get("api_health", {})
    system_info = raw.get("system_info", {})
    schema_info = raw.get("schema_info", {})
    vault_summary = raw.get("vault_summary", {})
    db_info = api_health.get("database", {})

    read_only = (not has_write_tools) if has_write_tools is not None else False

    return {
        "connected": True,
        "read_only": read_only,
        "mcp_server_name": server_name,
        "mcp_server_version": server_version or system_info.get("version"),
        "registered_tool_count": tool_count,
        "backend_health": root_health.get("status", "unknown"),
        "database_connected": bool(db_info.get("connected")),
        "database_engine": db_info.get("engine", "sqlite"),
        "database_migration_revision": db_info.get("revision"),
        "workspace_available": bool(api_health.get("directories_ready")),
        "schema_version": schema_info.get("schema_version"),
        "app_name": system_info.get("app_name", "TailorCV"),
        "app_version": system_info.get("version"),
        "environment": system_info.get("environment"),
        "runtime_port": runtime.get("port"),
        "runtime_pid": runtime.get("pid"),
        "capabilities": system_info.get("capabilities", {}),
        "career_vault_summary": vault_summary,
    }


def register_system_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="tailorcv_status",
        title="TailorCV Status",
        description=(
            "Check TailorCV connection status, backend health, workspace availability, "
            "application version, read/write capabilities, and resume schema version."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def tailorcv_status() -> dict[str, Any]:
        try:
            raw = await client.fetch_status()
            tools = await mcp.list_tools()
            has_write = any(
                t.annotations is None or t.annotations.readOnlyHint is not True
                for t in tools
            )
            return build_status_payload(
                raw,
                tool_count=len(tools),
                has_write_tools=has_write,
                server_name=mcp.name,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
