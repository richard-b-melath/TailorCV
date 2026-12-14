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

ApplicationProjectStatusArg = Literal["active", "archived"]


def register_application_project_tools(
    mcp: FastMCP, client: TailorCVBackendClient
) -> None:
    @mcp.tool(
        name="list_application_projects",
        title="List Application Projects",
        description=(
            "List separate job Application Projects (company, target role, folder_slug, status, "
            "linked resume/cover letter/export counts). Distinct from Career Vault portfolio projects."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_application_projects(
        include_archived: bool = True,
        status: ApplicationProjectStatusArg | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        try:
            items = await client.list_projects(
                include_archived=include_archived, status=status
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        return paginate_items(
            items, limit=limit, offset=offset, max_limit=client.config.max_page_limit
        )

    @mcp.tool(
        name="get_application_project",
        title="Get Application Project",
        description="Retrieve complete metadata, stored job information, notes, and counts for one Application Project.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_application_project(project_id: str) -> dict[str, Any]:
        try:
            return await client.get_project(project_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="create_application_project",
        title="Create Application Project",
        description=(
            "Create a separate Application Project for a specific job application (e.g. 'BMW Werkstudent Data Analyst') "
            "with optional company, role_title, job_url, stored job_description, notes, tags, and safe folder_slug."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_application_project(
        name: str,
        company: str = "",
        role_title: str = "",
        job_url: str = "",
        job_description: str = "",
        notes: str = "",
        tags: list[str] | None = None,
        folder_slug: str | None = None,
        status: ApplicationProjectStatusArg = "active",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": name,
            "company": company,
            "role_title": role_title,
            "job_url": job_url,
            "job_description": job_description,
            "notes": notes,
            "tags": tags if tags is not None else [],
            "status": status,
        }
        if folder_slug is not None:
            payload["folder_slug"] = folder_slug
        try:
            return await client.create_project(payload)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_application_project",
        title="Update Application Project",
        description="Partially update stored metadata, notes, job description, folder_slug, tags, or status of an Application Project.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_application_project(
        project_id: str,
        name: str | None = None,
        folder_slug: str | None = None,
        company: str | None = None,
        role_title: str | None = None,
        job_url: str | None = None,
        job_description: str | None = None,
        notes: str | None = None,
        tags: list[str] | None = None,
        status: ApplicationProjectStatusArg | None = None,
    ) -> dict[str, Any]:
        patch = {
            k: v
            for k, v in {
                "name": name,
                "folder_slug": folder_slug,
                "company": company,
                "role_title": role_title,
                "job_url": job_url,
                "job_description": job_description,
                "notes": notes,
                "tags": tags,
                "status": status,
            }.items()
            if v is not None
        }
        if not patch:
            raise ToolError("Provide at least one Application Project field to update.")
        try:
            return await client.update_project(project_id, patch)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="rename_application_project",
        title="Rename Application Project",
        description="Rename an Application Project and optionally update its filesystem export folder_slug.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def rename_application_project(
        project_id: str,
        name: str,
        update_folder_slug: bool = True,
    ) -> dict[str, Any]:
        try:
            return await client.rename_project(
                project_id, name, update_folder_slug=update_folder_slug
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="archive_application_project",
        title="Archive Application Project",
        description="Mark an Application Project as archived without deleting any linked resumes or exports.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def archive_application_project(project_id: str) -> dict[str, Any]:
        try:
            return await client.archive_project(project_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="delete_application_project",
        title="Delete Application Project",
        description=(
            "Delete an Application Project record (detaches linked resumes/cover letters safely without deleting Career Vault data). "
            "Requires explicit user confirmation (confirm_delete=True)."
        ),
        annotations=DELETE_TOOL_ANNOTATIONS,
    )
    async def delete_application_project(
        project_id: str, confirm_delete: bool = False
    ) -> dict[str, Any]:
        if not confirm_delete:
            raise ToolError(
                f"Deletion of Application Project '{project_id}' aborted: "
                "set confirm_delete=True only after explicit user confirmation."
            )
        try:
            return await client.delete_project(project_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="associate_resume_to_project",
        title="Associate Resume to Application Project",
        description="Link an existing resume document to an Application Project.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def associate_resume_to_project(
        project_id: str, resume_id: str
    ) -> dict[str, Any]:
        try:
            return await client.associate_resume_to_project(project_id, resume_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="detach_resume_from_project",
        title="Detach Resume from Application Project",
        description="Unlink a resume document from an Application Project without deleting the resume.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def detach_resume_from_project(
        project_id: str, resume_id: str
    ) -> dict[str, Any]:
        try:
            return await client.detach_resume_from_project(project_id, resume_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="associate_cover_letter_to_project",
        title="Associate Cover Letter to Application Project",
        description="Link an existing cover letter to an Application Project.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def associate_cover_letter_to_project(
        project_id: str, cover_letter_id: str
    ) -> dict[str, Any]:
        try:
            return await client.associate_cover_letter_to_project(
                project_id, cover_letter_id
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="detach_cover_letter_from_project",
        title="Detach Cover Letter from Application Project",
        description="Unlink a cover letter from an Application Project without deleting the cover letter.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def detach_cover_letter_from_project(
        project_id: str, cover_letter_id: str
    ) -> dict[str, Any]:
        try:
            return await client.detach_cover_letter_from_project(
                project_id, cover_letter_id
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="list_project_documents",
        title="List Application Project Documents",
        description="Retrieve an Application Project along with all associated resumes and cover letters.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_project_documents(project_id: str) -> dict[str, Any]:
        try:
            return await client.list_project_documents(project_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="list_project_exports",
        title="List Application Project Export History",
        description="Retrieve export history records scoped to a specific Application Project.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_project_exports(
        project_id: str, limit: int = 50, offset: int = 0
    ) -> dict[str, Any]:
        try:
            items = await client.list_project_exports(project_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        return paginate_items(
            items, limit=limit, offset=offset, max_limit=client.config.max_page_limit
        )
