from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import (
    READ_ONLY_TOOL_ANNOTATIONS,
    WRITE_TOOL_ANNOTATIONS,
    paginate_items,
)


def register_version_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="list_resume_versions",
        title="List Resume Version History",
        description=(
            "List immutable version snapshots for a resume including version_number, "
            "save_kind, label, origin ('ui' | 'mcp' | 'api'), and timestamps."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_resume_versions(
        resume_id: str, limit: int = 50, offset: int = 0
    ) -> dict[str, Any]:
        try:
            items = await client.list_resume_versions(resume_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        return paginate_items(
            items, limit=limit, offset=offset, max_limit=client.config.max_page_limit
        )

    @mcp.tool(
        name="get_resume_version",
        title="Get Resume Version Snapshot",
        description="Retrieve one immutable version snapshot including its complete structured document_json and origin.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_resume_version(resume_id: str, version_id: str) -> dict[str, Any]:
        try:
            return await client.get_resume_version(resume_id, version_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="create_resume_snapshot",
        title="Create Named Resume Version Snapshot",
        description=(
            "Record an immutable manual snapshot of a resume's current structured state with an optional label "
            "and origin='mcp' audit trail."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_resume_snapshot(resume_id: str, label: str = "") -> dict[str, Any]:
        try:
            return await client.create_resume_snapshot(resume_id, label=label)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="restore_resume_version",
        title="Restore Resume Version Snapshot",
        description=(
            "Restore a resume to an earlier immutable version snapshot (creates a new bumped version preserving history). "
            "Requires explicit user confirmation (confirm_restore=True)."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def restore_resume_version(
        resume_id: str,
        version_id: str,
        confirm_restore: bool = False,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        if not confirm_restore:
            raise ToolError(
                f"Restore of resume '{resume_id}' to version '{version_id}' aborted: "
                "set confirm_restore=True only after explicit user confirmation."
            )
        try:
            return await client.restore_resume_version(
                resume_id, version_id, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
