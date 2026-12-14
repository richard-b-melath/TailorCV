from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ResourceError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools.assets import sanitize_asset_metadata


def register_template_and_library_resources(
    mcp: FastMCP, client: TailorCVBackendClient
) -> None:
    @mcp.resource(
        "tailorcv://templates",
        name="templates",
        title="TailorCV Resume Templates",
        description="Classic, Modern, Minimal, and Professional template configurations.",
        mime_type="application/json",
    )
    async def templates_resource() -> str:
        try:
            templates = await client.list_templates()
            return json.dumps(
                {"items": templates, "total": len(templates)},
                indent=2,
                ensure_ascii=False,
            )
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc

    @mcp.resource(
        "tailorcv://assets",
        name="assets",
        title="TailorCV Asset Library Metadata",
        description="Metadata and document references for uploaded assets (no filesystem access).",
        mime_type="application/json",
    )
    async def assets_resource() -> str:
        try:
            resp = await client.list_assets()
            raw_items = resp.get("items", []) if isinstance(resp, dict) else []
            sanitized = [sanitize_asset_metadata(item) for item in raw_items]
            return json.dumps(
                {"items": sanitized, "total": len(sanitized)},
                indent=2,
                ensure_ascii=False,
            )
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc

    @mcp.resource(
        "tailorcv://cover-letters",
        name="cover_letters",
        title="TailorCV Cover Letters",
        description="Saved German and English cover letters from Cover Letter Studio.",
        mime_type="application/json",
    )
    async def cover_letters_resource() -> str:
        try:
            letters = await client.list_cover_letters()
            return json.dumps(
                {"items": letters, "total": len(letters)},
                indent=2,
                ensure_ascii=False,
            )
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc

    @mcp.resource(
        "tailorcv://projects",
        name="application_projects",
        title="TailorCV Application Projects",
        description="List of separate job Application Projects with folder slugs and linked document counts.",
        mime_type="application/json",
    )
    async def projects_resource() -> str:
        try:
            projects = await client.list_projects()
            return json.dumps(
                {"items": projects, "total": len(projects)},
                indent=2,
                ensure_ascii=False,
            )
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc

    @mcp.resource(
        "tailorcv://projects/{project_id}",
        name="application_project_detail",
        title="TailorCV Application Project Details",
        description="Application Project metadata, linked resumes and cover letters, and export history.",
        mime_type="application/json",
    )
    async def project_detail_resource(project_id: str) -> str:
        try:
            docs = await client.list_project_documents(project_id)
            exports = await client.list_project_exports(project_id)
            return json.dumps(
                {**docs, "exports": exports},
                indent=2,
                ensure_ascii=False,
            )
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc

    @mcp.resource(
        "tailorcv://exports",
        name="export_history",
        title="TailorCV Export History",
        description="Log of locally generated PDF and DOCX exports with saved paths.",
        mime_type="application/json",
    )
    async def exports_resource() -> str:
        try:
            items = await client.list_export_history()
            return json.dumps(
                {"items": items, "total": len(items)},
                indent=2,
                ensure_ascii=False,
            )
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc
