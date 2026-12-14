from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import (
    DELETE_TOOL_ANNOTATIONS,
    READ_ONLY_TOOL_ANNOTATIONS,
    WRITE_TOOL_ANNOTATIONS,
    paginate_items,
)

ResumeStatusArg = Literal["draft", "ready", "archived"]


async def fetch_full_resume_payload(
    client: TailorCVBackendClient, resume_id: str
) -> dict[str, Any]:
    """Retrieve complete structured ResumeDocument plus resolved TemplateConfig."""
    doc = await client.get_resume(resume_id)
    template_id = doc.get("template")
    template_config: dict[str, Any] | None = None
    if isinstance(template_id, str) and template_id.strip():
        try:
            template_config = await client.get_template(template_id)
        except TailorCVClientError:
            template_config = None
    return {
        **doc,
        "template_config": template_config,
    }


def register_resume_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="list_resumes",
        title="List Resumes",
        description=(
            "List saved resumes with stable IDs, titles, templates, languages, "
            "schema versions, document versions, project_id, and metadata."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_resumes(
        limit: int = 50,
        offset: int = 0,
        project_id: str | None = None,
        status: ResumeStatusArg | None = None,
    ) -> dict[str, Any]:
        try:
            rows = await client.list_resumes(project_id=project_id, status=status)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        return paginate_items(
            rows,
            limit=limit,
            offset=offset,
            max_limit=client.config.max_page_limit,
        )

    @mcp.tool(
        name="get_resume",
        title="Get Structured Resume",
        description=(
            "Retrieve a complete structured resume document by stable resume_id, "
            "preserving all section IDs, element IDs, element types, text/fields content, "
            "source references, typography, margins/padding, layout_config, page_config, "
            "asset references, project_id, and active template_config."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_resume(resume_id: str) -> dict[str, Any]:
        try:
            return await fetch_full_resume_payload(client, resume_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="create_resume",
        title="Create Structured Resume",
        description=(
            "Create a new structured ResumeDocument. Optionally seed verified Career Vault sections "
            "(seed_from_vault=True) and associate with an Application Project via project_id."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_resume(
        title: str,
        template: str = "classic",
        language: str = "de-DE",
        target_role: str = "",
        target_company: str = "",
        notes: str = "",
        tags: list[str] | None = None,
        project_id: str | None = None,
        seed_from_vault: bool = False,
        page_config: dict[str, Any] | None = None,
        template_options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "title": title,
            "template": template,
            "language": language,
            "target_role": target_role,
            "target_company": target_company,
            "notes": notes,
            "tags": tags if tags is not None else [],
            "seed_from_vault": seed_from_vault,
        }
        if project_id is not None:
            payload["project_id"] = project_id
        if page_config is not None:
            payload["page_config"] = page_config
        if template_options is not None:
            payload["template_options"] = template_options
        try:
            return await client.create_resume(payload)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_resume",
        title="Update Resume Metadata",
        description=(
            "Update resume title, template, language, target_role, target_company, status, notes, tags, "
            "or project_id association. Supports optimistic concurrency via expected_version."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_resume(
        resume_id: str,
        title: str | None = None,
        template: str | None = None,
        language: str | None = None,
        target_role: str | None = None,
        target_company: str | None = None,
        status: ResumeStatusArg | None = None,
        notes: str | None = None,
        tags: list[str] | None = None,
        project_id: str | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        patch = {
            k: v
            for k, v in {
                "title": title,
                "template": template,
                "language": language,
                "target_role": target_role,
                "target_company": target_company,
                "status": status,
                "notes": notes,
                "tags": tags,
                "project_id": project_id,
            }.items()
            if v is not None
        }
        if not patch:
            raise ToolError("Provide at least one resume metadata field to update.")
        try:
            return await client.update_resume(
                resume_id, patch, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="duplicate_resume",
        title="Duplicate Resume",
        description="Clone an existing resume into a new independent draft with fresh stable section and element IDs.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def duplicate_resume(
        resume_id: str,
        title: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if title is not None:
            payload["title"] = title
        if project_id is not None:
            payload["project_id"] = project_id
        try:
            return await client.duplicate_resume(resume_id, payload or None)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="archive_resume",
        title="Archive Resume",
        description="Set a resume status to 'archived' while preserving full version history and content.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def archive_resume(
        resume_id: str, expected_version: int | None = None
    ) -> dict[str, Any]:
        try:
            return await client.archive_resume(
                resume_id, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="delete_resume",
        title="Delete Resume",
        description=(
            "Permanently delete a resume and its version snapshots from SQLite (never deletes Career Vault data). "
            "Requires explicit user confirmation (confirm_delete=True)."
        ),
        annotations=DELETE_TOOL_ANNOTATIONS,
    )
    async def delete_resume(
        resume_id: str, confirm_delete: bool = False
    ) -> dict[str, Any]:
        if not confirm_delete:
            raise ToolError(
                f"Deletion of resume '{resume_id}' aborted: "
                "set confirm_delete=True only after explicit user confirmation."
            )
        try:
            return await client.delete_resume(resume_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
