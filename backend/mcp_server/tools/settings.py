from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import READ_ONLY_TOOL_ANNOTATIONS, WRITE_TOOL_ANNOTATIONS


def register_settings_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="get_export_location",
        title="Get Export Destination Settings",
        description="Retrieve active and default Download & Export Location settings along with writability status.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_export_location() -> dict[str, Any]:
        try:
            return await client.get_export_location()
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="set_export_location",
        title="Set Export Destination Folder",
        description="Set a custom persistent Download & Export Location directory after verifying writability.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def set_export_location(export_dir: str) -> dict[str, Any]:
        try:
            return await client.set_export_location(export_dir)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="reset_export_location",
        title="Reset Export Destination to Default",
        description="Reset Download & Export Location back to the default Documents/TailorCV/Exports directory.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def reset_export_location() -> dict[str, Any]:
        try:
            return await client.reset_export_location()
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="get_application_settings",
        title="Get Application Settings & Capabilities",
        description="Retrieve TailorCV export configuration, application version, capabilities, and OS environment.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_application_settings() -> dict[str, Any]:
        try:
            export_loc = await client.get_export_location()
            sys_info = await client.get_system_info()
            return {
                "app_name": sys_info.get("app_name"),
                "version": sys_info.get("version"),
                "environment": sys_info.get("environment"),
                "os_name": sys_info.get("os_name"),
                "capabilities": sys_info.get("capabilities"),
                "export_location": export_loc,
            }
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
