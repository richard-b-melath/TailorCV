from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from app.schemas.assets import ALL_ASSET_CATEGORIES
from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import (
    DELETE_TOOL_ANNOTATIONS,
    READ_ONLY_TOOL_ANNOTATIONS,
    WRITE_TOOL_ANNOTATIONS,
    paginate_items,
)


def sanitize_asset_metadata(item: dict[str, Any]) -> dict[str, Any]:
    """Return structured asset metadata without filesystem paths."""
    return {
        "id": item.get("id"),
        "name": item.get("name"),
        "original_filename": item.get("original_filename"),
        "category": item.get("category"),
        "mime_type": item.get("mime_type"),
        "file_size": item.get("file_size"),
        "description": item.get("description", ""),
        "width_px": item.get("width_px"),
        "height_px": item.get("height_px"),
        "is_image": bool(item.get("is_image")),
        "reference_count": int(item.get("reference_count", 0)),
        "references": item.get("references", []),
        "created_at": item.get("created_at"),
        "updated_at": item.get("updated_at"),
    }


def register_asset_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="list_assets",
        title="List Asset Library Metadata",
        description=(
            "List reusable local asset metadata (profile photos, signatures, certificates, documents) "
            "including stable IDs, filenames, categories, MIME types, dimensions, and document references. "
            "Does not grant filesystem access."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def list_assets(
        category: str | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        cleaned_cat = (
            category.strip() if isinstance(category, str) and category.strip() else None
        )
        if cleaned_cat is not None and cleaned_cat not in ALL_ASSET_CATEGORIES:
            allowed = ", ".join(ALL_ASSET_CATEGORIES)
            raise ToolError(
                f"Invalid asset category '{category}'. Allowed categories: {allowed}."
            )
        cleaned_query = (
            query.strip() if isinstance(query, str) and query.strip() else None
        )

        try:
            resp = await client.list_assets(category=cleaned_cat, query=cleaned_query)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

        raw_items = resp.get("items", []) if isinstance(resp, dict) else []
        sanitized = [sanitize_asset_metadata(item) for item in raw_items]
        return paginate_items(
            sanitized,
            limit=limit,
            offset=offset,
            max_limit=client.config.max_page_limit,
        )

    @mcp.tool(
        name="get_asset",
        title="Inspect Asset Metadata",
        description="Retrieve metadata and current resume/cover-letter/template references for one asset ID.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_asset(asset_id: str) -> dict[str, Any]:
        try:
            item = await client.get_asset(asset_id)
            return sanitize_asset_metadata(item)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="get_asset_references",
        title="Check Asset References",
        description="Inspect every resume, template config, and cover letter currently referencing an asset ID.",
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_asset_references(asset_id: str) -> dict[str, Any]:
        try:
            return await client.get_asset_references(asset_id)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="upload_asset",
        title="Upload Validated Asset (Base64)",
        description=(
            "Upload a validated PNG/JPEG/WEBP image or PDF document (via content_base64) into the "
            "managed Asset Library under a category: profile_photo, signature, certificate, other_document, additional_image."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def upload_asset(
        filename: str,
        content_base64: str,
        category: Literal[
            "profile_photo",
            "signature",
            "certificate",
            "other_document",
            "additional_image",
        ] = "additional_image",
        name: str | None = None,
        description: str = "",
        declared_content_type: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "filename": filename,
            "content_base64": content_base64,
            "category": category,
            "description": description,
        }
        if name is not None:
            payload["name"] = name
        if declared_content_type is not None:
            payload["declared_content_type"] = declared_content_type
        try:
            created = await client.upload_asset_base64(payload)
            return sanitize_asset_metadata(created)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="update_asset_metadata",
        title="Update Asset Metadata",
        description="Rename an asset, change its Asset Library category, or update its description.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_asset_metadata(
        asset_id: str,
        name: str | None = None,
        category: Literal[
            "profile_photo",
            "signature",
            "certificate",
            "other_document",
            "additional_image",
        ]
        | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        patch = {
            k: v
            for k, v in {
                "name": name,
                "category": category,
                "description": description,
            }.items()
            if v is not None
        }
        if not patch:
            raise ToolError("Provide at least one asset field (name, category, description) to update.")
        try:
            updated = await client.update_asset(asset_id, patch)
            return sanitize_asset_metadata(updated)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="attach_resume_photo",
        title="Attach or Replace Resume Photo",
        description=(
            "Attach an existing Asset Library image as the resume's profile photograph, enabling photo rendering "
            "and optionally setting position, alignment, dimensions (mm), border radius, and crop."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def attach_resume_photo(
        resume_id: str,
        asset_id: str,
        enabled: bool = True,
        position: Literal["top-right", "top-left"] | None = None,
        alignment: Literal["start", "center", "end"] | None = None,
        width_mm: float | None = None,
        height_mm: float | None = None,
        border_radius_mm: float | None = None,
        crop: dict[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        try:
            asset = await client.get_asset(asset_id)
            if not asset.get("is_image"):
                raise ToolError(
                    f"Asset '{asset_id}' ({asset.get('mime_type')}) is not an image and cannot be used as a resume photo."
                )
            doc = await client.get_resume(resume_id)
            opts = dict(doc.get("template_options") or {})
            opts["photo_asset_id"] = asset_id
            opts["photo_enabled"] = enabled
            opts["photo_data_url"] = ""
            if position is not None:
                opts["photo_position"] = position
            if alignment is not None:
                opts["photo_alignment"] = alignment
            if width_mm is not None:
                opts["photo_width_mm"] = width_mm
            if height_mm is not None:
                opts["photo_height_mm"] = height_mm
            if border_radius_mm is not None:
                opts["photo_border_radius_mm"] = border_radius_mm
            if crop is not None:
                merged_crop = dict(opts.get("photo_crop") or {})
                merged_crop.update(crop)
                opts["photo_crop"] = merged_crop
            return await client.update_template_options(
                resume_id, opts, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="detach_resume_photo",
        title="Detach Resume Photo",
        description="Disable and detach the profile photograph from a resume document.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def detach_resume_photo(
        resume_id: str, expected_version: int | None = None
    ) -> dict[str, Any]:
        try:
            doc = await client.get_resume(resume_id)
            opts = dict(doc.get("template_options") or {})
            opts["photo_enabled"] = False
            opts["photo_asset_id"] = None
            opts["photo_data_url"] = ""
            return await client.update_template_options(
                resume_id, opts, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="attach_resume_signature",
        title="Attach or Replace Resume Signature",
        description=(
            "Attach an existing Asset Library signature image to a resume, enable signature rendering, "
            "and optionally configure typed name, place, date, alignment, position, dimensions, and spacing."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def attach_resume_signature(
        resume_id: str,
        asset_id: str | None = None,
        enabled: bool = True,
        signature_name: str | None = None,
        signature_place: str | None = None,
        signature_date: str | None = None,
        alignment: Literal["left", "center", "right"] | None = None,
        position: Literal["bottom-right", "bottom-left", "inline"] | None = None,
        width_mm: float | None = None,
        height_mm: float | None = None,
        spacing_before_mm: float | None = None,
        spacing_after_mm: float | None = None,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        try:
            if asset_id is not None:
                asset = await client.get_asset(asset_id)
                if not asset.get("is_image"):
                    raise ToolError(
                        f"Asset '{asset_id}' ({asset.get('mime_type')}) is not an image and cannot be used as a signature."
                    )
            doc = await client.get_resume(resume_id)
            opts = dict(doc.get("template_options") or {})
            opts["signature_enabled"] = enabled
            if asset_id is not None:
                opts["signature_asset_id"] = asset_id
                opts["signature_data_url"] = ""
            if signature_name is not None:
                opts["signature_name"] = signature_name
            if signature_place is not None:
                opts["signature_place"] = signature_place
            if signature_date is not None:
                opts["signature_date"] = signature_date
            if alignment is not None:
                opts["signature_alignment"] = alignment
            if position is not None:
                opts["signature_position"] = position
            if width_mm is not None:
                opts["signature_width_mm"] = width_mm
            if height_mm is not None:
                opts["signature_height_mm"] = height_mm
            if spacing_before_mm is not None:
                opts["signature_spacing_before_mm"] = spacing_before_mm
            if spacing_after_mm is not None:
                opts["signature_spacing_after_mm"] = spacing_after_mm
            return await client.update_template_options(
                resume_id, opts, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="detach_resume_signature",
        title="Detach Resume Signature",
        description="Disable and detach the signature image reference from a resume document.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def detach_resume_signature(
        resume_id: str, expected_version: int | None = None
    ) -> dict[str, Any]:
        try:
            doc = await client.get_resume(resume_id)
            opts = dict(doc.get("template_options") or {})
            opts["signature_enabled"] = False
            opts["signature_asset_id"] = None
            opts["signature_data_url"] = ""
            return await client.update_template_options(
                resume_id, opts, expected_version=expected_version
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="attach_block_asset",
        title="Attach Asset to Resume Block",
        description="Attach an Asset Library entry (e.g. certificate, logo, photo) to a specific resume content block.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def attach_block_asset(
        resume_id: str,
        section_id: str,
        element_id: str,
        asset_id: str,
        asset_type: Literal["photo", "signature", "certificate", "logo", "other"] = "other",
        alt_text: str = "",
        caption: str = "",
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        try:
            await client.get_asset(asset_id)
            return await client.update_content_block(
                resume_id,
                section_id,
                element_id,
                {
                    "asset_ref": {
                        "asset_id": asset_id,
                        "asset_type": asset_type,
                        "alt_text": alt_text,
                        "caption": caption,
                    }
                },
                expected_version=expected_version,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="detach_block_asset",
        title="Detach Asset from Resume Block",
        description="Clear asset_ref from a specific resume content block without deleting the underlying asset.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def detach_block_asset(
        resume_id: str,
        section_id: str,
        element_id: str,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        try:
            return await client.update_content_block(
                resume_id,
                section_id,
                element_id,
                {"asset_ref": None},
                expected_version=expected_version,
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="delete_asset",
        title="Delete Asset Library Item",
        description=(
            "Delete an Asset Library item by ID. Preserves reference protection: rejects deletion if "
            "referenced by any resume/template/cover letter unless force=True, and always requires "
            "explicit user confirmation (confirm_delete=True)."
        ),
        annotations=DELETE_TOOL_ANNOTATIONS,
    )
    async def delete_asset(
        asset_id: str, confirm_delete: bool = False, force: bool = False
    ) -> dict[str, Any]:
        if not confirm_delete:
            raise ToolError(
                f"Deletion of asset '{asset_id}' aborted: "
                "set confirm_delete=True only after explicit user confirmation."
            )
        try:
            return await client.delete_asset(asset_id, force=force)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc
