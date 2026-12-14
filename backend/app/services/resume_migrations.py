from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable

from app.schemas.resume_document import (
    CURRENT_SCHEMA_VERSION,
    ResumeDocument,
    new_id,
    utc_now,
)


class ResumeSchemaMigrationError(ValueError):
    """Raised when a resume JSON payload cannot be migrated to the current schema."""


MigrationStep = Callable[[dict[str, Any]], dict[str, Any]]


def _migrate_0_9_0_to_1_0_0(doc: dict[str, Any]) -> dict[str, Any]:
    """Upgrade legacy 0.9.0 flat page/section fields to structured 1.0.0 layout."""
    out = deepcopy(doc)
    now_iso = utc_now().isoformat()

    # Lift legacy flat title/status/timestamps into metadata
    if "metadata" not in out:
        out["metadata"] = {
            "title": out.pop("title", "Untitled Resume"),
            "target_role": out.pop("target_role", ""),
            "target_company": out.pop("target_company", ""),
            "status": out.pop("status", "draft"),
            "notes": out.pop("notes", ""),
            "created_at": out.pop("created_at", now_iso),
            "updated_at": out.pop("updated_at", now_iso),
        }

    # Lift legacy page_size / margins_mm into page_config
    if "page_config" not in out:
        legacy_size = out.pop("page_size", "A4")
        legacy_margins = out.pop("margins_mm", {})
        out["page_config"] = {
            "dimensions": {
                "format": legacy_size if legacy_size in {"A4", "Letter", "Custom"} else "A4",
                "orientation": out.pop("orientation", "portrait"),
            },
            "margins": {
                "top_mm": legacy_margins.get("top", 18.0),
                "right_mm": legacy_margins.get("right", 18.0),
                "bottom_mm": legacy_margins.get("bottom", 18.0),
                "left_mm": legacy_margins.get("left", 20.0),
            },
        }

    out.setdefault("document_version", out.pop("revision", 1))
    out.setdefault("template", "classic-dach")
    out.setdefault("language", "de-DE")

    # Normalize sections and blocks with stable IDs and parent references
    sections = out.get("sections", [])
    for sec_idx, section in enumerate(sections):
        sec_id = section.get("id") or new_id()
        section["id"] = sec_id
        section.setdefault("order", sec_idx)
        section.setdefault("visible", True)

        blocks = section.get("blocks", section.pop("elements", []))
        section["blocks"] = blocks
        for blk_idx, block in enumerate(blocks):
            block["id"] = block.get("id") or new_id()
            block["parent_section_id"] = sec_id
            block.setdefault("order", blk_idx)
            block.setdefault("visible", True)
            if isinstance(block.get("content"), str):
                block["content"] = {"text": block["content"]}
            elif "content" not in block:
                block["content"] = {}
            block.setdefault("style", {})
            block.setdefault("page_break", {})

    out["schema_version"] = "1.0.0"
    return out


def _migrate_1_0_0_to_1_1_0(doc: dict[str, Any]) -> dict[str, Any]:
    """Upgrade 1.0.0 documents with page-break defaults, width constraints, and tags."""
    out = deepcopy(doc)
    metadata = out.setdefault("metadata", {})
    metadata.setdefault("tags", [])

    page_config = out.setdefault("page_config", {})
    page_config.setdefault(
        "page_breaks",
        {
            "allow_orphan_headings": False,
            "avoid_split_blocks": True,
            "max_pages": None,
        },
    )

    for section in out.get("sections", []):
        section.setdefault("spacing", {})
        section.setdefault("page_break", {})
        for block in section.get("blocks", []):
            style = block.setdefault("style", {})
            style.setdefault("width", {"mode": "full"})
            block.setdefault("page_break", {})

    out["schema_version"] = "1.1.0"
    return out


def _migrate_1_1_0_to_1_2_0(doc: dict[str, Any]) -> dict[str, Any]:
    """Upgrade 1.1.0 documents with template_options defaults."""
    out = deepcopy(doc)
    out.setdefault("template_options", {})
    out["schema_version"] = "1.2.0"
    return out


def _migrate_1_2_0_to_1_3_0(doc: dict[str, Any]) -> dict[str, Any]:
    """Upgrade 1.2.0 documents with structured layout_config and element style extensions."""
    out = deepcopy(doc)
    tpl_opts = out.get("template_options") or {}
    layout_cfg = out.setdefault("layout_config", {})
    global_settings = layout_cfg.setdefault("global_settings", {})

    # Carry over any 1.2.0 template_options typography/spacing overrides into layout_config
    if tpl_opts.get("font_family") and "font_family" not in global_settings:
        global_settings["font_family"] = tpl_opts["font_family"]
    if tpl_opts.get("base_font_size_pt") is not None and "font_size_pt" not in global_settings:
        global_settings["font_size_pt"] = tpl_opts["base_font_size_pt"]
    if tpl_opts.get("line_height") is not None and "line_height" not in global_settings:
        global_settings["line_height"] = tpl_opts["line_height"]
    if tpl_opts.get("section_gap_mm") is not None and "section_spacing_mm" not in global_settings:
        global_settings["section_spacing_mm"] = tpl_opts["section_gap_mm"]
    if tpl_opts.get("block_gap_mm") is not None and "paragraph_spacing_mm" not in global_settings:
        global_settings["paragraph_spacing_mm"] = tpl_opts["block_gap_mm"]
    if tpl_opts.get("accent_color") and "accent_color" not in global_settings:
        global_settings["accent_color"] = tpl_opts["accent_color"]
    if tpl_opts.get("text_color") and "text_color" not in global_settings:
        global_settings["text_color"] = tpl_opts["text_color"]

    layout_cfg.setdefault("elements", {})

    for section in out.get("sections", []):
        for block in section.get("blocks", []):
            style = block.setdefault("style", {})
            style.setdefault("height", {"mode": "auto"})
            style.setdefault("border", {"width_pt": 0.0, "style": "none"})
            style.setdefault("before_spacing_mm", None)
            style.setdefault("after_spacing_mm", None)

    out["schema_version"] = "1.3.0"
    return out


def _migrate_1_3_0_to_1_4_0(doc: dict[str, Any]) -> dict[str, Any]:
    """Upgrade 1.3.0 documents with Asset Library photo crop/alignment and signature layout fields."""
    out = deepcopy(doc)
    tpl_opts = out.setdefault("template_options", {})
    tpl_opts.setdefault("photo_asset_id", None)
    tpl_opts.setdefault("photo_alignment", "start")
    tpl_opts.setdefault("photo_border_radius_mm", 0.0)
    tpl_opts.setdefault(
        "photo_crop",
        {"zoom": 1.0, "offset_x_pct": 0.0, "offset_y_pct": 0.0},
    )
    tpl_opts.setdefault("signature_asset_id", None)
    tpl_opts.setdefault("signature_width_mm", 45.0)
    tpl_opts.setdefault("signature_height_mm", 14.0)
    tpl_opts.setdefault("signature_alignment", "right")
    tpl_opts.setdefault("signature_position", "bottom-right")
    tpl_opts.setdefault("signature_spacing_before_mm", 8.0)
    tpl_opts.setdefault("signature_spacing_after_mm", 0.0)
    out["schema_version"] = "1.4.0"
    return out


MIGRATION_CHAIN: dict[str, tuple[str, MigrationStep]] = {
    "0.9.0": ("1.0.0", _migrate_0_9_0_to_1_0_0),
    "1.0.0": ("1.1.0", _migrate_1_0_0_to_1_1_0),
    "1.1.0": ("1.2.0", _migrate_1_1_0_to_1_2_0),
    "1.2.0": ("1.3.0", _migrate_1_2_0_to_1_3_0),
    "1.3.0": ("1.4.0", _migrate_1_3_0_to_1_4_0),
}


def migrate_resume_dict(raw_data: dict[str, Any]) -> tuple[ResumeDocument, list[str], str]:
    """Migrate a raw JSON dictionary across schema versions and validate with Pydantic."""
    if not isinstance(raw_data, dict):
        raise ResumeSchemaMigrationError("Resume JSON payload must be a JSON object.")

    current_payload = deepcopy(raw_data)
    # Strip computed field if serialized output is fed back in
    current_payload.pop("section_order", None)

    initial_version = str(current_payload.get("schema_version") or "0.9.0").strip()
    version = initial_version
    applied_steps: list[str] = []

    while version != CURRENT_SCHEMA_VERSION:
        if version not in MIGRATION_CHAIN:
            raise ResumeSchemaMigrationError(
                f"Unsupported resume schema_version '{version}'. "
                f"Supported versions: {', '.join([*MIGRATION_CHAIN.keys(), CURRENT_SCHEMA_VERSION])}."
            )
        next_version, step_fn = MIGRATION_CHAIN[version]
        current_payload = step_fn(current_payload)
        applied_steps.append(f"{version} -> {next_version}")
        version = next_version

    validated = ResumeDocument.model_validate(current_payload)
    return validated, applied_steps, initial_version
