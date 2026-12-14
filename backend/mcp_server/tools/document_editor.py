from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import (
    DELETE_TOOL_ANNOTATIONS,
    READ_ONLY_TOOL_ANNOTATIONS,
    WRITE_TOOL_ANNOTATIONS,
)

SectionTypeArg = Literal[
    "header",
    "summary",
    "experience",
    "education",
    "technical_skills",
    "soft_skills",
    "projects",
    "certifications",
    "languages",
    "achievements",
    "additional",
    "custom",
]

ElementTypeArg = Literal[
    "heading",
    "paragraph",
    "bullet_list",
    "experience_item",
    "education_item",
    "skill_group",
    "project_item",
    "certification_item",
    "language_item",
    "achievement_item",
    "key_value",
    "image",
    "divider",
    "spacer",
]


def register_document_editor_tools(
    mcp: FastMCP, client: TailorCVBackendClient
) -> None:
    @mcp.tool(
        name="get_resume_schema",
        title="Get Resume JSON Schema",
        description="Inspect the canonical ResumeDocument JSON Schema and active schema version.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_resume_schema() -> dict[str, Any]:
        try:
            return await client.get_resume_schema()
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="validate_and_migrate_resume",
        title="Validate and Migrate Resume JSON",
        description="Validate and optionally migrate a raw resume JSON payload to the current schema version.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def validate_and_migrate_resume(
        raw_document: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            return await client.validate_and_migrate_resume(raw_document)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="replace_resume_document",
        title="Replace Complete Resume Document",
        description=(
            "Atomically validate and replace a complete ResumeDocument JSON snapshot. "
            "Provide expected_version for optimistic concurrency protection against concurrent UI edits."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def replace_resume_document(
        resume_id: str,
        document: dict[str, Any],
        save_mode: Literal["manual", "autosave"] = "manual",
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        try:
            return await client.replace_resume_document(
                resume_id,
                document,
                save_mode=save_mode,
                expected_version=expected_version,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="add_resume_section",
        title="Add Resume Section",
        description="Add a new section with a stable generated ID at an optional order index.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def add_resume_section(
        resume_id: str,
        section_type: SectionTypeArg,
        title: str,
        position: int | None = None,
        visible: bool = True,
        source_ref: dict[str, Any] | None = None,
        spacing: dict[str, Any] | None = None,
        page_break: dict[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "section_type": section_type,
            "title": title,
            "visible": visible,
        }
        if position is not None:
            payload["position"] = position
        if source_ref is not None:
            payload["source_ref"] = source_ref
        if spacing is not None:
            payload["spacing"] = spacing
        if page_break is not None:
            payload["page_break"] = page_break
        try:
            return await client.add_section(
                resume_id, payload, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_resume_section",
        title="Update Resume Section",
        description="Rename, toggle visibility, or adjust spacing/page_break on a section by section_id.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_resume_section(
        resume_id: str,
        section_id: str,
        title: str | None = None,
        visible: bool | None = None,
        spacing: dict[str, Any] | None = None,
        page_break: dict[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        payload = {
            k: v
            for k, v in {
                "title": title,
                "visible": visible,
                "spacing": spacing,
                "page_break": page_break,
            }.items()
            if v is not None
        }
        if not payload:
            raise ToolError("Provide at least one section field to update.")
        try:
            return await client.update_section(
                resume_id, section_id, payload, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="reorder_resume_sections",
        title="Reorder Resume Sections",
        description="Reorder all sections in a resume by supplying the complete ordered list of section_ids.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def reorder_resume_sections(
        resume_id: str,
        section_ids: list[str],
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        try:
            return await client.reorder_sections(
                resume_id, section_ids, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="delete_resume_section",
        title="Delete Resume Section",
        description=(
            "Remove a section and its blocks from a resume document. "
            "Requires explicit confirmation (confirm_delete=True)."
        ),
        annotations=DELETE_TOOL_ANNOTATIONS,
    )
    async def delete_resume_section(
        resume_id: str,
        section_id: str,
        confirm_delete: bool = False,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        if not confirm_delete:
            raise ToolError(
                f"Deletion of section '{section_id}' aborted: set confirm_delete=True after user confirmation."
            )
        try:
            return await client.delete_section(
                resume_id, section_id, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="add_resume_block",
        title="Add Resume Content Block",
        description="Add a structured content element/block inside a resume section with a generated stable ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def add_resume_block(
        resume_id: str,
        section_id: str,
        element_type: ElementTypeArg,
        content: dict[str, Any] | None = None,
        position: int | None = None,
        visible: bool = True,
        source_ref: dict[str, Any] | None = None,
        asset_ref: dict[str, Any] | None = None,
        style: dict[str, Any] | None = None,
        page_break: dict[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "element_type": element_type,
            "content": content if content is not None else {},
            "visible": visible,
        }
        if position is not None:
            payload["position"] = position
        if source_ref is not None:
            payload["source_ref"] = source_ref
        if asset_ref is not None:
            payload["asset_ref"] = asset_ref
        if style is not None:
            payload["style"] = style
        if page_break is not None:
            payload["page_break"] = page_break
        try:
            return await client.add_content_block(
                resume_id, section_id, payload, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_resume_block",
        title="Update Resume Content Block",
        description=(
            "Edit a specific content block by stable element_id (content text/label/items/fields, "
            "element_type, visible, position, source_ref, asset_ref, or page_break)."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_resume_block(
        resume_id: str,
        section_id: str,
        element_id: str,
        element_type: ElementTypeArg | None = None,
        content: dict[str, Any] | None = None,
        position: int | None = None,
        visible: bool | None = None,
        source_ref: dict[str, Any] | None = None,
        asset_ref: dict[str, Any] | None = None,
        page_break: dict[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        payload = {
            k: v
            for k, v in {
                "element_type": element_type,
                "content": content,
                "position": position,
                "visible": visible,
                "source_ref": source_ref,
                "asset_ref": asset_ref,
                "page_break": page_break,
            }.items()
            if v is not None
        }
        if not payload:
            raise ToolError("Provide at least one content block field to update.")
        try:
            return await client.update_content_block(
                resume_id,
                section_id,
                element_id,
                payload,
                expected_version=expected_version,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="reorder_resume_blocks",
        title="Reorder Resume Content Blocks",
        description="Reorder content blocks inside a section using the complete ordered list of element_ids.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def reorder_resume_blocks(
        resume_id: str,
        section_id: str,
        element_ids: list[str],
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        try:
            return await client.reorder_content_blocks(
                resume_id,
                section_id,
                element_ids,
                expected_version=expected_version,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="duplicate_resume_block",
        title="Duplicate Resume Content Block",
        description="Duplicate an existing block right below itself inside the same section with a fresh element ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def duplicate_resume_block(
        resume_id: str,
        section_id: str,
        element_id: str,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        try:
            return await client.duplicate_content_block(
                resume_id,
                section_id,
                element_id,
                expected_version=expected_version,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="delete_resume_block",
        title="Delete Resume Content Block",
        description=(
            "Delete a content block from a resume section by stable element_id. "
            "Requires explicit confirmation (confirm_delete=True)."
        ),
        annotations=DELETE_TOOL_ANNOTATIONS,
    )
    async def delete_resume_block(
        resume_id: str,
        section_id: str,
        element_id: str,
        confirm_delete: bool = False,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        if not confirm_delete:
            raise ToolError(
                f"Deletion of block '{element_id}' aborted: set confirm_delete=True after user confirmation."
            )
        try:
            return await client.delete_content_block(
                resume_id,
                section_id,
                element_id,
                expected_version=expected_version,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="preview_resume",
        title="Preview Rendered Resume Metrics",
        description=(
            "Render a resume through the authoritative Playwright/A4 HTML engine and inspect "
            "dimensions, margins, unit counts, template_id, and optionally full HTML."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def preview_resume(
        resume_id: str,
        template_override: str | None = None,
        include_html: bool = False,
    ) -> dict[str, Any]:
        try:
            rendered = await client.preview_resume(
                resume_id, template_override=template_override
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        if include_html:
            return rendered
        return {
            "resume_id": rendered.get("resume_id"),
            "template_id": rendered.get("template_id"),
            "language": rendered.get("language"),
            "width_mm": rendered.get("width_mm"),
            "height_mm": rendered.get("height_mm"),
            "content_width_mm": rendered.get("content_width_mm"),
            "margins": rendered.get("margins"),
            "show_page_numbers": rendered.get("show_page_numbers"),
            "allow_orphan_headings": rendered.get("allow_orphan_headings"),
            "avoid_split_blocks": rendered.get("avoid_split_blocks"),
            "unit_count": len(rendered.get("units", [])),
        }
