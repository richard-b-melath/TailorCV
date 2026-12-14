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

CoverLetterStatusArg = Literal["draft", "ready"]


def register_cover_letter_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="list_cover_letters",
        title="List Cover Letters",
        description=(
            "List saved cover letters with stable IDs, titles, languages, "
            "target companies/positions, statuses, project_id, and timestamps."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_cover_letters(
        limit: int = 50,
        offset: int = 0,
        project_id: str | None = None,
        status: CoverLetterStatusArg | None = None,
    ) -> dict[str, Any]:
        try:
            rows = await client.list_cover_letters(project_id=project_id, status=status)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

        summaries = [
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "language": item.get("language"),
                "company": item.get("company"),
                "recipient": item.get("recipient"),
                "position": item.get("position"),
                "date": item.get("date"),
                "subject": item.get("subject"),
                "status": item.get("status"),
                "linked_resume_id": item.get("linked_resume_id"),
                "project_id": item.get("project_id"),
                "signature_asset_id": item.get("signature_asset_id"),
                "created_at": item.get("created_at"),
                "updated_at": item.get("updated_at"),
            }
            for item in rows
        ]
        return paginate_items(
            summaries,
            limit=limit,
            offset=offset,
            max_limit=client.config.max_page_limit,
        )

    @mcp.tool(
        name="get_cover_letter",
        title="Get Cover Letter",
        description=(
            "Retrieve a complete cover letter by stable cover_letter_id including "
            "recipient, subject, greeting, introduction, body, closing, formatting, "
            "sender info, linked_resume_id, project_id, and signature refs."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_cover_letter(cover_letter_id: str) -> dict[str, Any]:
        try:
            return await client.get_cover_letter(cover_letter_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="create_cover_letter",
        title="Create Cover Letter",
        description=(
            "Create a German (de-DE) or English (en-GB/en-US) cover letter in Cover Letter Studio, "
            "optionally prefilling sender identity from Career Vault, linking a resume or Application Project, "
            "and applying custom typography/margin formatting."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_cover_letter(
        title: str,
        language: str = "de-DE",
        company: str = "",
        recipient: str = "",
        position: str = "",
        date: str = "",
        subject: str = "",
        greeting: str = "",
        introduction: str = "",
        body: str = "",
        closing: str = "",
        signature_name: str = "",
        signature_place: str = "",
        signature_asset_id: str | None = None,
        linked_resume_id: str | None = None,
        project_id: str | None = None,
        formatting: dict[str, Any] | None = None,
        sender_name: str = "",
        sender_email: str = "",
        sender_phone: str = "",
        sender_address: str = "",
        status: CoverLetterStatusArg = "draft",
        prefill_from_vault: bool = True,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "title": title,
            "language": language,
            "company": company,
            "recipient": recipient,
            "position": position,
            "date": date,
            "subject": subject,
            "greeting": greeting,
            "introduction": introduction,
            "body": body,
            "closing": closing,
            "signature_name": signature_name,
            "signature_place": signature_place,
            "signature_asset_id": signature_asset_id,
            "linked_resume_id": linked_resume_id,
            "project_id": project_id,
            "sender_name": sender_name,
            "sender_email": sender_email,
            "sender_phone": sender_phone,
            "sender_address": sender_address,
            "status": status,
            "prefill_from_vault": prefill_from_vault,
        }
        if formatting is not None:
            payload["formatting"] = formatting
        try:
            return await client.create_cover_letter(payload)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_cover_letter",
        title="Update Cover Letter",
        description=(
            "Partially update cover letter text, language, formatting (font_family, font_size_pt, "
            "line_height, accent_color, text_color, margins, alignment), linked_resume_id, "
            "project_id, signature_asset_id, or status."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_cover_letter(
        cover_letter_id: str,
        title: str | None = None,
        language: str | None = None,
        company: str | None = None,
        recipient: str | None = None,
        position: str | None = None,
        date: str | None = None,
        subject: str | None = None,
        greeting: str | None = None,
        introduction: str | None = None,
        body: str | None = None,
        closing: str | None = None,
        signature_name: str | None = None,
        signature_place: str | None = None,
        signature_asset_id: str | None = None,
        linked_resume_id: str | None = None,
        project_id: str | None = None,
        formatting: dict[str, Any] | None = None,
        sender_name: str | None = None,
        sender_email: str | None = None,
        sender_phone: str | None = None,
        sender_address: str | None = None,
        status: CoverLetterStatusArg | None = None,
    ) -> dict[str, Any]:
        patch: dict[str, Any] = {
            k: v
            for k, v in {
                "title": title,
                "language": language,
                "company": company,
                "recipient": recipient,
                "position": position,
                "date": date,
                "subject": subject,
                "greeting": greeting,
                "introduction": introduction,
                "body": body,
                "closing": closing,
                "signature_name": signature_name,
                "signature_place": signature_place,
                "signature_asset_id": signature_asset_id,
                "linked_resume_id": linked_resume_id,
                "project_id": project_id,
                "sender_name": sender_name,
                "sender_email": sender_email,
                "sender_phone": sender_phone,
                "sender_address": sender_address,
                "status": status,
            }.items()
            if v is not None
        }
        try:
            if formatting is not None:
                existing = await client.get_cover_letter(cover_letter_id)
                merged_fmt = dict(existing.get("formatting") or {})
                merged_fmt.update(formatting)
                patch["formatting"] = merged_fmt
            if not patch:
                raise ToolError("Provide at least one cover letter field to update.")
            return await client.update_cover_letter(cover_letter_id, patch)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="delete_cover_letter",
        title="Delete Cover Letter",
        description=(
            "Permanently delete a cover letter by cover_letter_id. "
            "Requires explicit user confirmation (confirm_delete=True)."
        ),
        annotations=DELETE_TOOL_ANNOTATIONS,
    )
    async def delete_cover_letter(
        cover_letter_id: str, confirm_delete: bool = False
    ) -> dict[str, Any]:
        if not confirm_delete:
            raise ToolError(
                f"Deletion of cover letter '{cover_letter_id}' aborted: "
                "set confirm_delete=True only after explicit user confirmation."
            )
        try:
            return await client.delete_cover_letter(cover_letter_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="preview_cover_letter",
        title="Preview Rendered Cover Letter",
        description="Render a cover letter to DIN-5008-aligned HTML for inspection and export readiness.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def preview_cover_letter(
        cover_letter_id: str, include_html: bool = True
    ) -> dict[str, Any]:
        try:
            rendered = await client.preview_cover_letter(cover_letter_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        if include_html:
            return rendered
        return {
            "id": rendered.get("id"),
            "language": rendered.get("language"),
            "html_length": len(rendered.get("full_html") or ""),
        }
