from __future__ import annotations

from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.resume_document import (
    HEX_COLOR_PATTERN,
    IndependentElementSpacing,
    PageMargins,
)

BuiltinTemplateId = Literal["classic", "modern", "minimal", "professional"]
TemplateId = BuiltinTemplateId

TEMPLATE_ALIASES: dict[str, BuiltinTemplateId] = {
    "classic": "classic",
    "classic-dach": "classic",
    "modern": "modern",
    "minimal": "minimal",
    "minimal-eu": "minimal",
    "professional": "professional",
}

DATA_IMAGE_OR_LOCAL_URL_PATTERN = re.compile(
    r"^(?:data:image/(?:png|jpeg|jpg|webp|svg\+xml);base64,[A-Za-z0-9+/=]+|https?://.+|/.+)$"
)


def resolve_template_id(raw: str) -> TemplateId:
    key = raw.strip().lower()
    if key in TEMPLATE_ALIASES:
        return TEMPLATE_ALIASES[key]
    raise ValueError(
        f"Unsupported template '{raw}'. Choose from: classic, modern, minimal, professional."
    )


def _validate_hex(value: str, label: str = "Color") -> str:
    cleaned = value.strip()
    if not HEX_COLOR_PATTERN.match(cleaned):
        raise ValueError(f"{label} must be a valid hex color (e.g. #1e3a5f).")
    return cleaned.lower()


def _validate_optional_image_source(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        return ""
    if not DATA_IMAGE_OR_LOCAL_URL_PATTERN.match(cleaned):
        raise ValueError(
            "Image source must be a valid data:image URI, local path, or http(s) URL."
        )
    return cleaned


class TemplateSchemaModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class TemplateTypographyConfig(TemplateSchemaModel):
    font_family: str = Field(
        default="Inter, 'Segoe UI', Roboto, Arial, sans-serif",
        min_length=1,
        max_length=200,
    )
    base_font_size_pt: float = Field(default=10.0, ge=8.0, le=14.0)
    heading_scale: float = Field(default=1.35, ge=1.0, le=2.0)
    line_height: float = Field(default=1.4, ge=1.1, le=2.0)
    text_color: str = "#111827"
    muted_color: str = "#4b5563"
    accent_color: str = "#1e3a5f"

    @field_validator("text_color", "muted_color", "accent_color")
    @classmethod
    def _check_colors(cls, value: str) -> str:
        return _validate_hex(value)


class TemplateTypographyPatch(TemplateSchemaModel):
    font_family: str | None = Field(default=None, min_length=1, max_length=200)
    base_font_size_pt: float | None = Field(default=None, ge=8.0, le=14.0)
    heading_scale: float | None = Field(default=None, ge=1.0, le=2.0)
    line_height: float | None = Field(default=None, ge=1.1, le=2.0)
    text_color: str | None = None
    muted_color: str | None = None
    accent_color: str | None = None

    @field_validator("text_color", "muted_color", "accent_color")
    @classmethod
    def _check_colors(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_hex(value)


class TemplateSpacingConfig(TemplateSchemaModel):
    section_gap_mm: float = Field(default=5.5, ge=1.0, le=24.0)
    block_gap_mm: float = Field(default=3.0, ge=0.5, le=16.0)
    header_gap_mm: float = Field(default=6.0, ge=0.0, le=40.0)
    footer_spacing_mm: float = Field(default=6.0, ge=0.0, le=40.0)
    paragraph_spacing_mm: float = Field(default=1.5, ge=0.0, le=20.0)
    column_gap_mm: float = Field(default=5.0, ge=1.0, le=24.0)
    content_width_mm: float | None = Field(default=None, ge=60.0, le=250.0)


class TemplateSpacingPatch(TemplateSchemaModel):
    section_gap_mm: float | None = Field(default=None, ge=1.0, le=24.0)
    block_gap_mm: float | None = Field(default=None, ge=0.5, le=16.0)
    header_gap_mm: float | None = Field(default=None, ge=0.0, le=40.0)
    footer_spacing_mm: float | None = Field(default=None, ge=0.0, le=40.0)
    paragraph_spacing_mm: float | None = Field(default=None, ge=0.0, le=20.0)
    column_gap_mm: float | None = Field(default=None, ge=1.0, le=24.0)
    content_width_mm: float | None = Field(default=None, ge=60.0, le=250.0)


class TemplatePhotoCropConfig(TemplateSchemaModel):
    zoom: float = Field(default=1.0, ge=1.0, le=3.0)
    offset_x_pct: float = Field(default=0.0, ge=-50.0, le=50.0)
    offset_y_pct: float = Field(default=0.0, ge=-50.0, le=50.0)


class TemplateLayoutOptions(TemplateSchemaModel):
    photo_enabled: bool = False
    photo_asset_id: str | None = Field(default=None, max_length=64)
    photo_position: Literal["top-right", "top-left"] = "top-right"
    photo_alignment: Literal["start", "center", "end"] = "start"
    photo_width_mm: float = Field(default=34.0, ge=15.0, le=60.0)
    photo_height_mm: float = Field(default=44.0, ge=15.0, le=75.0)
    photo_border_radius_mm: float = Field(default=0.0, ge=0.0, le=30.0)
    photo_crop: TemplatePhotoCropConfig = Field(default_factory=TemplatePhotoCropConfig)
    photo_data_url: str = Field(default="", max_length=2_000_000)
    signature_enabled: bool = False
    signature_asset_id: str | None = Field(default=None, max_length=64)
    signature_place: str = Field(default="", max_length=120)
    signature_date: str = Field(default="", max_length=40)
    signature_name: str = Field(default="", max_length=160)
    signature_data_url: str = Field(default="", max_length=2_000_000)
    signature_width_mm: float = Field(default=45.0, ge=15.0, le=120.0)
    signature_height_mm: float = Field(default=14.0, ge=5.0, le=45.0)
    signature_alignment: Literal["left", "center", "right"] = "right"
    signature_position: Literal["bottom-right", "bottom-left", "inline"] = "bottom-right"
    signature_spacing_before_mm: float = Field(default=8.0, ge=0.0, le=40.0)
    signature_spacing_after_mm: float = Field(default=0.0, ge=0.0, le=40.0)
    show_page_numbers: bool = True

    @field_validator("photo_data_url", "signature_data_url")
    @classmethod
    def _check_images(cls, value: str) -> str:
        return _validate_optional_image_source(value)


class TemplateConfig(TemplateSchemaModel):
    template_id: str = Field(min_length=1, max_length=64)
    base_template_id: BuiltinTemplateId = "classic"
    name: str
    description: str
    ats_notes: str
    is_custom: bool = False
    is_customized: bool = False
    default_margins: PageMargins = Field(default_factory=PageMargins)
    typography: TemplateTypographyConfig = Field(default_factory=TemplateTypographyConfig)
    spacing: TemplateSpacingConfig = Field(default_factory=TemplateSpacingConfig)
    layout: TemplateLayoutOptions = Field(default_factory=TemplateLayoutOptions)
    element_spacing: IndependentElementSpacing = Field(
        default_factory=IndependentElementSpacing
    )
    updated_at: datetime | None = None


class TemplateCustomizationUpdate(TemplateSchemaModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    default_margins: PageMargins | None = None
    typography: TemplateTypographyConfig | None = None
    spacing: TemplateSpacingConfig | None = None
    layout: TemplateLayoutOptions | None = None
    element_spacing: IndependentElementSpacing | None = None


class TemplateDuplicateRequest(TemplateSchemaModel):
    name: str = Field(min_length=1, max_length=160)
    template_id: str | None = Field(default=None, min_length=2, max_length=64)
    description: str | None = Field(default=None, max_length=1000)


class RenderedPreviewUnit(TemplateSchemaModel):
    unit_id: str
    section_id: str
    section_type: str
    kind: Literal["section_header", "block", "signature"]
    break_before: bool = False
    break_after: bool = False
    keep_with_next: bool = False
    keep_together: bool = False
    html: str


class RenderedResumePreview(TemplateSchemaModel):
    resume_id: str
    template_id: TemplateId
    language: str
    width_mm: float
    height_mm: float
    content_width_mm: float | None = None
    footer_spacing_mm: float = 6.0
    margins: PageMargins
    show_page_numbers: bool
    allow_orphan_headings: bool
    avoid_split_blocks: bool
    css: str
    header_html: str
    units: list[RenderedPreviewUnit]
    full_html: str
