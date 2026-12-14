from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import (
    DELETE_TOOL_ANNOTATIONS,
    READ_ONLY_TOOL_ANNOTATIONS,
    WRITE_TOOL_ANNOTATIONS,
)


def register_template_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="list_templates",
        title="List Resume Templates",
        description=(
            "List built-in German/EU resume templates (classic, modern, minimal, professional) "
            "plus any saved custom duplicated templates along with margins, typography, spacing, "
            "layout options, and independent element settings."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_templates() -> dict[str, Any]:
        try:
            templates = await client.list_templates()
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
        return {
            "items": templates,
            "total": len(templates),
        }

    @mcp.tool(
        name="get_template",
        title="Get Resume Template Configuration",
        description="Retrieve the complete saved configuration for a built-in or custom template ID.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_template(template_id: str) -> dict[str, Any]:
        try:
            return await client.get_template(template_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_template_config",
        title="Customize Resume Template Configuration",
        description=(
            "Persist custom margins, typography, spacing, layout options, or independent element spacing "
            "for a built-in or custom template ID."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_template_config(
        template_id: str,
        name: str | None = None,
        description: str | None = None,
        default_margins: dict[str, Any] | None = None,
        typography: dict[str, Any] | None = None,
        spacing: dict[str, Any] | None = None,
        layout: dict[str, Any] | None = None,
        element_spacing: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        try:
            current = await client.get_template(template_id)
            if name is not None:
                payload["name"] = name
            if description is not None:
                payload["description"] = description
            if default_margins is not None:
                merged_margins = dict(current.get("default_margins") or {})
                merged_margins.update(default_margins)
                payload["default_margins"] = merged_margins
            if typography is not None:
                merged_typo = dict(current.get("typography") or {})
                merged_typo.update(typography)
                payload["typography"] = merged_typo
            if spacing is not None:
                merged_spacing = dict(current.get("spacing") or {})
                merged_spacing.update(spacing)
                payload["spacing"] = merged_spacing
            if layout is not None:
                merged_layout = dict(current.get("layout") or {})
                merged_layout.update(layout)
                payload["layout"] = merged_layout
            if element_spacing is not None:
                merged_es = dict(current.get("element_spacing") or {})
                for key, patch in element_spacing.items():
                    if isinstance(patch, dict):
                        cur_el = dict(merged_es.get(key) or {})
                        cur_el.update(patch)
                        merged_es[key] = cur_el
                payload["element_spacing"] = merged_es
            if not payload:
                raise ToolError("Provide at least one template configuration field to update.")
            return await client.save_template_config(template_id, payload)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="duplicate_template",
        title="Duplicate Resume Template",
        description=(
            "Duplicate an existing built-in or custom template configuration under a new custom template name "
            "and optional template_id slug so template variants remain saved cleanly."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def duplicate_template(
        source_template_id: str,
        name: str,
        template_id: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"name": name}
        if template_id is not None:
            payload["template_id"] = template_id
        if description is not None:
            payload["description"] = description
        try:
            return await client.duplicate_template(source_template_id, payload)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="reset_template_config",
        title="Reset Template Configuration",
        description="Reset a template configuration back to its default preset values.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def reset_template_config(template_id: str) -> dict[str, Any]:
        try:
            return await client.reset_template_config(template_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="delete_custom_template",
        title="Delete Custom Template",
        description=(
            "Delete a duplicated custom template (built-in classic/modern/minimal/professional presets cannot be deleted). "
            "Requires explicit confirmation (confirm_delete=True)."
        ),
        annotations=DELETE_TOOL_ANNOTATIONS,
    )
    async def delete_custom_template(
        template_id: str, confirm_delete: bool = False
    ) -> dict[str, Any]:
        if not confirm_delete:
            raise ToolError(
                f"Deletion of custom template '{template_id}' aborted: "
                "set confirm_delete=True only after explicit user confirmation."
            )
        try:
            return await client.delete_custom_template(template_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
