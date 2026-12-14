from __future__ import annotations

from copy import deepcopy
import re
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.events import publish_change_event
from app.db.models import TemplateConfigRecord
from app.schemas.resume_document import IndependentElementSpacing, PageMargins
from app.schemas.templates import (
    BuiltinTemplateId,
    TEMPLATE_ALIASES,
    TemplateConfig,
    TemplateCustomizationUpdate,
    TemplateDuplicateRequest,
    TemplateId,
    TemplateLayoutOptions,
    TemplateSpacingConfig,
    TemplateTypographyConfig,
    resolve_template_id,
)

TEMPLATE_ORDER: tuple[TemplateId, ...] = ("classic", "modern", "minimal", "professional")

DEFAULT_TEMPLATES: dict[TemplateId, TemplateConfig] = {
    "classic": TemplateConfig(
        template_id="classic",
        name="Classic",
        description=(
            "Traditional German tabular Lebenslauf with crisp two-column date/content "
            "alignment, optional portrait slot, and formal signature footer."
        ),
        ats_notes="Clean semantic table/grid rows with clear headings and standard fonts.",
        default_margins=PageMargins(top_mm=18.0, right_mm=18.0, bottom_mm=18.0, left_mm=20.0),
        typography=TemplateTypographyConfig(
            font_family="Inter, 'Segoe UI', Arial, sans-serif",
            base_font_size_pt=10.0,
            heading_scale=1.35,
            line_height=1.38,
            text_color="#111827",
            muted_color="#4b5563",
            accent_color="#1f2937",
        ),
        spacing=TemplateSpacingConfig(
            section_gap_mm=5.5,
            block_gap_mm=3.0,
            header_gap_mm=6.0,
        ),
        layout=TemplateLayoutOptions(
            photo_enabled=False,
            photo_position="top-right",
            signature_enabled=False,
            show_page_numbers=True,
        ),
    ),
    "modern": TemplateConfig(
        template_id="modern",
        name="Modern",
        description=(
            "Restrained contemporary European design with a subtle left header accent, "
            "right-aligned timeline metadata, and generous white space."
        ),
        ats_notes="Single-column reading order with restrained slate-navy accent rule.",
        default_margins=PageMargins(top_mm=16.0, right_mm=18.0, bottom_mm=16.0, left_mm=18.0),
        typography=TemplateTypographyConfig(
            font_family="Inter, 'Segoe UI', Roboto, Arial, sans-serif",
            base_font_size_pt=10.0,
            heading_scale=1.4,
            line_height=1.42,
            text_color="#0f172a",
            muted_color="#475569",
            accent_color="#1e3a5f",
        ),
        spacing=TemplateSpacingConfig(
            section_gap_mm=6.0,
            block_gap_mm=3.2,
            header_gap_mm=6.5,
        ),
        layout=TemplateLayoutOptions(
            photo_enabled=False,
            photo_position="top-right",
            signature_enabled=False,
            show_page_numbers=True,
        ),
    ),
    "minimal": TemplateConfig(
        template_id="minimal",
        name="Minimal",
        description=(
            "Compact black-and-white layout maximizing information density without color "
            "distractions—ideal for concise single-page applications."
        ),
        ats_notes="Pure monochrome typography, hairline rules, zero decorative graphics.",
        default_margins=PageMargins(top_mm=14.0, right_mm=15.0, bottom_mm=14.0, left_mm=15.0),
        typography=TemplateTypographyConfig(
            font_family="Inter, 'Helvetica Neue', Arial, sans-serif",
            base_font_size_pt=9.5,
            heading_scale=1.25,
            line_height=1.32,
            text_color="#000000",
            muted_color="#3f3f46",
            accent_color="#000000",
        ),
        spacing=TemplateSpacingConfig(
            section_gap_mm=4.0,
            block_gap_mm=2.2,
            header_gap_mm=4.5,
        ),
        layout=TemplateLayoutOptions(
            photo_enabled=False,
            photo_position="top-right",
            signature_enabled=False,
            show_page_numbers=True,
        ),
    ),
    "professional": TemplateConfig(
        template_id="professional",
        name="Professional",
        description=(
            "Structured corporate and engineering layout with bold section dividers, "
            "clear metadata headers, and balanced technical hierarchy."
        ),
        ats_notes="Deterministic heading hierarchy tailored for technical and corporate ATS.",
        default_margins=PageMargins(top_mm=17.0, right_mm=17.0, bottom_mm=17.0, left_mm=18.0),
        typography=TemplateTypographyConfig(
            font_family="Georgia, 'Times New Roman', serif",
            base_font_size_pt=10.0,
            heading_scale=1.35,
            line_height=1.4,
            text_color="#111827",
            muted_color="#4b5563",
            accent_color="#0f2942",
        ),
        spacing=TemplateSpacingConfig(
            section_gap_mm=5.5,
            block_gap_mm=3.0,
            header_gap_mm=6.0,
        ),
        layout=TemplateLayoutOptions(
            photo_enabled=False,
            photo_position="top-right",
            signature_enabled=False,
            show_page_numbers=True,
        ),
    ),
}


class TemplateConfigService:
    """Manage built-in German resume template presets and saved user customizations."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _apply_stored_config(
        self, base: TemplateConfig, record: TemplateConfigRecord
    ) -> TemplateConfig:
        stored = record.config_json or {}
        if "default_margins" in stored:
            base.default_margins = PageMargins.model_validate(stored["default_margins"])
        if "typography" in stored:
            base.typography = TemplateTypographyConfig.model_validate(stored["typography"])
        if "spacing" in stored:
            base.spacing = TemplateSpacingConfig.model_validate(stored["spacing"])
        if "layout" in stored:
            base.layout = TemplateLayoutOptions.model_validate(stored["layout"])
        if "element_spacing" in stored:
            base.element_spacing = IndependentElementSpacing.model_validate(
                stored["element_spacing"]
            )
        if record.is_custom:
            base.template_id = record.template_id
            base.is_custom = True
            if record.name:
                base.name = record.name
            if record.description is not None:
                base.description = record.description
        base.is_customized = True
        base.updated_at = record.updated_at
        return base

    def get_default_config(self, raw_template_id: str) -> TemplateConfig:
        template_id = resolve_template_id(raw_template_id)
        cfg = deepcopy(DEFAULT_TEMPLATES[template_id])
        cfg.base_template_id = template_id
        cfg.is_custom = False
        return cfg

    def get_template_config(self, raw_template_id: str) -> TemplateConfig:
        cleaned = (raw_template_id or "").strip()
        lowered = cleaned.lower()
        if lowered in TEMPLATE_ALIASES:
            template_id = resolve_template_id(lowered)
            base = self.get_default_config(template_id)
            record = self.db.get(TemplateConfigRecord, template_id)
            if record is None:
                return base
            return self._apply_stored_config(base, record)

        record = self.db.get(TemplateConfigRecord, cleaned)
        if record is None or not record.is_custom:
            raise ValueError(
                f"Unsupported template '{raw_template_id}'. Choose from built-in presets (classic, modern, minimal, professional) or a saved custom template ID."
            )
        base_id: BuiltinTemplateId = resolve_template_id(record.base_template_id or "classic")
        base = self.get_default_config(base_id)
        return self._apply_stored_config(base, record)

    def list_templates(self) -> list[TemplateConfig]:
        items = [self.get_template_config(tid) for tid in TEMPLATE_ORDER]
        custom_rows = self.db.scalars(
            select(TemplateConfigRecord)
            .where(TemplateConfigRecord.is_custom.is_(True))
            .order_by(TemplateConfigRecord.created_at.asc())
        ).all()
        for row in custom_rows:
            items.append(self.get_template_config(row.template_id))
        return items

    def _serialize_config_json(self, cfg: TemplateConfig) -> dict:
        return {
            "default_margins": cfg.default_margins.model_dump(mode="json"),
            "typography": cfg.typography.model_dump(mode="json"),
            "spacing": cfg.spacing.model_dump(mode="json"),
            "layout": cfg.layout.model_dump(mode="json"),
            "element_spacing": cfg.element_spacing.model_dump(mode="json"),
        }

    def _resolve_unique_custom_id(self, requested_id: str | None, name: str) -> str:
        seed = (requested_id or name).strip().lower()
        slug = re.sub(r"[^a-z0-9_-]+", "-", seed).strip("-_")
        if not slug:
            slug = "custom-template"
        if slug in TEMPLATE_ALIASES:
            slug = f"{slug}-custom"
        candidate = slug[:56]
        for idx in range(2, 200):
            if candidate not in TEMPLATE_ALIASES and self.db.get(TemplateConfigRecord, candidate) is None:
                return candidate
            candidate = f"{slug[:50]}-{idx}"
        return f"{slug[:48]}-{uuid4().hex[:6]}"

    def duplicate_template(
        self, raw_source_template_id: str, payload: TemplateDuplicateRequest
    ) -> TemplateConfig:
        source = self.get_template_config(raw_source_template_id)
        custom_id = self._resolve_unique_custom_id(payload.template_id, payload.name)
        config_json = self._serialize_config_json(source)
        record = TemplateConfigRecord(
            template_id=custom_id,
            base_template_id=source.base_template_id,
            name=payload.name.strip(),
            description=(
                payload.description.strip()
                if payload.description is not None
                else f"Custom copy of {source.name}. {source.description}"
            ),
            is_custom=True,
            config_json=config_json,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        publish_change_event("template", "created", custom_id)
        return self.get_template_config(custom_id)

    def save_template_config(
        self, raw_template_id: str, update: TemplateCustomizationUpdate
    ) -> TemplateConfig:
        current = self.get_template_config(raw_template_id)

        if update.default_margins is not None:
            current.default_margins = update.default_margins
        if update.typography is not None:
            current.typography = update.typography
        if update.spacing is not None:
            current.spacing = update.spacing
        if update.layout is not None:
            current.layout = update.layout
        if update.element_spacing is not None:
            current.element_spacing = update.element_spacing

        payload = self._serialize_config_json(current)

        record = self.db.get(TemplateConfigRecord, current.template_id)
        if record is None:
            record = TemplateConfigRecord(
                template_id=current.template_id,
                base_template_id=current.base_template_id,
                is_custom=False,
                config_json=payload,
            )
            self.db.add(record)
        else:
            record.config_json = payload
            if record.is_custom:
                if update.name is not None:
                    record.name = update.name
                if update.description is not None:
                    record.description = update.description
        self.db.commit()
        self.db.refresh(record)
        publish_change_event("template", "updated", current.template_id)
        return self.get_template_config(current.template_id)

    def reset_template_config(self, raw_template_id: str) -> TemplateConfig:
        current = self.get_template_config(raw_template_id)
        record = self.db.get(TemplateConfigRecord, current.template_id)
        if not current.is_custom:
            if record is not None:
                self.db.delete(record)
                self.db.commit()
                publish_change_event("template", "reset", current.template_id)
            return self.get_default_config(current.base_template_id)

        default_cfg = self.get_default_config(current.base_template_id)
        if record is not None:
            record.config_json = self._serialize_config_json(default_cfg)
            self.db.commit()
            publish_change_event("template", "reset", current.template_id)
        return self.get_template_config(current.template_id)

    def delete_custom_template(self, raw_template_id: str) -> str:
        cleaned = (raw_template_id or "").strip()
        if cleaned.lower() in TEMPLATE_ALIASES:
            raise ValueError(f"Built-in template '{cleaned}' cannot be deleted.")
        record = self.db.get(TemplateConfigRecord, cleaned)
        if record is None or not record.is_custom:
            raise ValueError(f"Custom template '{raw_template_id}' not found.")
        self.db.delete(record)
        self.db.commit()
        publish_change_event("template", "deleted", cleaned)
        return cleaned
