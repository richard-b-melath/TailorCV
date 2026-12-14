from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ResourceError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools.resumes import fetch_full_resume_payload


def register_resume_resources(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.resource(
        "tailorcv://resumes",
        name="resumes_index",
        title="TailorCV Resumes List",
        description="Index of saved resumes with stable IDs, titles, template, and versions.",
        mime_type="application/json",
    )
    async def resumes_list_resource() -> str:
        try:
            items = await client.list_resumes()
            return json.dumps({"items": items, "total": len(items)}, indent=2, ensure_ascii=False)
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc

    @mcp.resource(
        "tailorcv://resumes/{resume_id}",
        name="resume_document",
        title="TailorCV Resume Document",
        description="Complete structured ResumeDocument JSON and template configuration for a resume.",
        mime_type="application/json",
    )
    async def resume_detail_resource(resume_id: str) -> str:
        try:
            payload = await fetch_full_resume_payload(client, resume_id)
            return json.dumps(payload, indent=2, ensure_ascii=False)
        except TailorCVClientError as exc:
            raise ResourceError(str(exc)) from exc
