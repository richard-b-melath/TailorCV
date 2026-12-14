from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ResourceError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools.system import build_status_payload


def register_profile_resources(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.resource(
        "tailorcv://system/status",
        name="system_status",
        title="TailorCV System Status",
        description="Current connection status, backend health, app version, and resume schema version.",
        mime_type="application/json",
    )
    async def system_status_resource() -> str:
        try:
            payload = build_status_payload(await client.fetch_status())
            return json.dumps(payload, indent=2, ensure_ascii=False)
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc

    @mcp.resource(
        "tailorcv://career-vault",
        name="career_vault",
        title="TailorCV Career Vault",
        description="All 11 verified Career Vault sections in structured JSON.",
        mime_type="application/json",
    )
    async def career_vault_resource() -> str:
        try:
            payload = await client.get_career_vault()
            return json.dumps(payload, indent=2, ensure_ascii=False)
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc
