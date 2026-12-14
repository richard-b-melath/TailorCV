from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import READ_ONLY_TOOL_ANNOTATIONS, WRITE_TOOL_ANNOTATIONS


def register_layout_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="get_resume_layout",
        title="Get Resume Layout & Typography Configuration",
        description=(
            "Retrieve active template, page_config (dimensions, margins, page_breaks), "
            "template_options (typography overrides, photo & signature positioning), and "
            "layout_config (global_settings and 14 independent semantic element spacing controls)."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_resume_layout(resume_id: str) -> dict[str, Any]:
        try:
            doc = await client.get_resume(resume_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        return {
            "resume_id": doc.get("resume_id"),
            "document_version": doc.get("document_version"),
            "template": doc.get("template"),
            "page_config": doc.get("page_config"),
            "template_options": doc.get("template_options"),
            "layout_config": doc.get("layout_config"),
        }

    @mcp.tool(
        name="update_resume_page_config",
        title="Update Resume Page Configuration",
        description=(
            "Update page format (A4/Letter/Custom), dimensions (mm), orientation, margins (mm), "
            "or page-break rules (allow_orphan_headings, avoid_split_blocks, max_pages). "
            "Merges partial inputs onto existing page_config."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_resume_page_config(
        resume_id: str,
        dimensions: dict[str, Any] | None = None,
        margins: dict[str, Any] | None = None,
        page_breaks: dict[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        if dimensions is None and margins is None and page_breaks is None:
            raise ToolError("Provide at least one of dimensions, margins, or page_breaks.")
        try:
            doc = await client.get_resume(resume_id)
            current = dict(doc.get("page_config") or {})
            if dimensions is not None:
                merged_dims = dict(current.get("dimensions") or {})
                merged_dims.update(dimensions)
                current["dimensions"] = merged_dims
            if margins is not None:
                merged_margins = dict(current.get("margins") or {})
                merged_margins.update(margins)
                current["margins"] = merged_margins
            if page_breaks is not None:
                merged_breaks = dict(current.get("page_breaks") or {})
                merged_breaks.update(page_breaks)
                current["page_breaks"] = merged_breaks
            return await client.update_page_configuration(
                resume_id, current, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_resume_layout_config",
        title="Update Resume Global & Independent Element Spacing",
        description=(
            "Partially update DocumentLayoutConfig global_settings (header_spacing_mm, footer_spacing_mm, "
            "content_width_mm, font_family, font_size_pt, heading_scale, line_height, paragraph_spacing_mm, "
            "section_spacing_mm, column_gap_mm, text_color, muted_color, accent_color) and/or independent "
            "semantic element spacing/typography under elements (full_name, contact_info, profile_summary, "
            "section_headings, job_titles, company_names, employment_dates, bullet_points, education_entries, "
            "skills, projects, languages, photograph, signature)."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_resume_layout_config(
        resume_id: str,
        global_settings: dict[str, Any] | None = None,
        elements: dict[str, dict[str, Any]] | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        if global_settings is None and elements is None:
            raise ToolError("Provide global_settings and/or elements to update layout_config.")
        try:
            doc = await client.get_resume(resume_id)
            current = dict(doc.get("layout_config") or {})
            if global_settings is not None:
                merged_global = dict(current.get("global_settings") or {})
                merged_global.update(global_settings)
                current["global_settings"] = merged_global
            if elements is not None:
                merged_elements = dict(current.get("elements") or {})
                for elem_key, patch in elements.items():
                    if isinstance(patch, dict):
                        elem_cur = dict(merged_elements.get(elem_key) or {})
                        elem_cur.update(patch)
                        merged_elements[elem_key] = elem_cur
                current["elements"] = merged_elements
            return await client.update_layout_config(
                resume_id, current, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_resume_template_options",
        title="Update Resume Template Options (Photo, Signature & Typography Overrides)",
        description=(
            "Partially update resume template_options including show_page_numbers, font_family, "
            "base_font_size_pt, line_height, section_gap_mm, block_gap_mm, accent_color, text_color, "
            "photo positioning/dimensions/crop/border radius, and signature positioning/alignment/spacing."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_resume_template_options(
        resume_id: str,
        options: dict[str, Any],
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        if not options:
            raise ToolError("Provide at least one template_options field to update.")
        try:
            doc = await client.get_resume(resume_id)
            current = dict(doc.get("template_options") or {})
            current.update(options)
            return await client.update_template_options(
                resume_id, current, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_resume_element_style",
        title="Update Individual Element Style",
        description=(
            "Update styling for a single content block by section_id and element_id: "
            "typography, alignment (left/center/right/justify), margin, padding, width, height, "
            "border, before_spacing_mm, after_spacing_mm, background_color, border_color."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_resume_element_style(
        resume_id: str,
        section_id: str,
        element_id: str,
        typography: dict[str, Any] | None = None,
        alignment: Literal["left", "center", "right", "justify"] | None = None,
        margin: dict[str, Any] | None = None,
        padding: dict[str, Any] | None = None,
        width: dict[str, Any] | None = None,
        height: dict[str, Any] | None = None,
        border: dict[str, Any] | None = None,
        before_spacing_mm: float | None = None,
        after_spacing_mm: float | None = None,
        background_color: str | None = None,
        border_color: str | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        patch = {
            k: v
            for k, v in {
                "typography": typography,
                "alignment": alignment,
                "margin": margin,
                "padding": padding,
                "width": width,
                "height": height,
                "border": border,
                "before_spacing_mm": before_spacing_mm,
                "after_spacing_mm": after_spacing_mm,
                "background_color": background_color,
                "border_color": border_color,
            }.items()
            if v is not None
        }
        if not patch:
            raise ToolError("Provide at least one element style property to update.")
        try:
            return await client.update_element_styling(
                resume_id,
                section_id,
                element_id,
                patch,
                expected_version=expected_version,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
