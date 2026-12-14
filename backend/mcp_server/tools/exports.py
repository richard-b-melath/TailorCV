from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import (
    READ_ONLY_TOOL_ANNOTATIONS,
    WRITE_TOOL_ANNOTATIONS,
    paginate_items,
)


def register_export_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="export_resume_pdf",
        title="Export Resume to A4 PDF",
        description=(
            "Render a resume to A4 PDF via Playwright, write it to a timestamped export folder "
            "(inside the Application Project folder when associated or specified via project_id), "
            "record export history, and return exact saved_path and folder_path."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def export_resume_pdf(
        resume_id: str,
        template_override: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        try:
            return await client.export_resume_pdf(
                resume_id, template_override=template_override, project_id=project_id
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="export_resume_docx",
        title="Export Resume to DOCX",
        description=(
            "Render a resume to Word DOCX via python-docx, write it to a timestamped export folder "
            "(inside the Application Project folder when associated or specified via project_id), "
            "record export history, and return exact saved_path and folder_path."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def export_resume_docx(
        resume_id: str,
        template_override: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        try:
            return await client.export_resume_docx(
                resume_id, template_override=template_override, project_id=project_id
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="export_cover_letter_pdf",
        title="Export Cover Letter to A4 PDF",
        description="Render and save a Cover Letter as an A4 PDF in a timestamped export folder and return exact saved_path.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def export_cover_letter_pdf(
        cover_letter_id: str, project_id: str | None = None
    ) -> dict[str, Any]:
        try:
            return await client.export_cover_letter_pdf(
                cover_letter_id, project_id=project_id
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="export_cover_letter_docx",
        title="Export Cover Letter to DOCX",
        description="Render and save a Cover Letter as DOCX in a timestamped export folder and return exact saved_path.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def export_cover_letter_docx(
        cover_letter_id: str, project_id: str | None = None
    ) -> dict[str, Any]:
        try:
            return await client.export_cover_letter_docx(
                cover_letter_id, project_id=project_id
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="export_project_package",
        title="Export Complete Application Project Package",
        description=(
            "Export a complete Application Project package into ONE shared timestamped session directory "
            "(Exports/<Project_Folder>/<YYYY-MM-DD_HH-mm-ss>/CV.pdf, CV.docx, Cover_Letter.pdf, Cover_Letter.docx) "
            "and return all created ExportHistoryItem metadata with exact paths."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def export_project_package(
        project_id: str,
        resume_id: str | None = None,
        cover_letter_id: str | None = None,
        include_pdf: bool = True,
        include_docx: bool = True,
        template_override: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "include_pdf": include_pdf,
            "include_docx": include_docx,
        }
        if resume_id is not None:
            payload["resume_id"] = resume_id
        if cover_letter_id is not None:
            payload["cover_letter_id"] = cover_letter_id
        if template_override is not None:
            payload["template_override"] = template_override
        try:
            return await client.export_project_package(project_id, payload)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="list_export_history",
        title="List Document Export History",
        description="List locally exported PDF and DOCX files optionally filtered by document_id, document_type, or project_id.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_export_history(
        document_id: str | None = None,
        document_type: Literal["resume", "cover_letter"] | None = None,
        project_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        try:
            items = await client.list_export_history(
                document_id=document_id,
                document_type=document_type,
                project_id=project_id,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        return paginate_items(
            items, limit=limit, offset=offset, max_limit=client.config.max_page_limit
        )

    @mcp.tool(
        name="open_export_folder",
        title="Open Export Destination Folder",
        description=(
            "Open the configured TailorCV export directory (or a verified subfolder inside it, "
            "such as a timestamped project export folder) in the OS file explorer."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def open_export_folder(path: str | None = None) -> dict[str, Any]:
        try:
            return await client.open_export_folder(path=path)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
