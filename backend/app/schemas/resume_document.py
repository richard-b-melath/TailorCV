from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

CURRENT_SCHEMA_VERSION = "1.4.0"

HEX_COLOR_PATTERN = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
LOCALE_PATTERN = re.compile(r"^[a-z]{2}(?:-[A-Z]{2})?$")
IMAGE_URI_PATTERN = re.compile(
    r"^(?:data:image/(?:png|jpeg|jpg|webp|svg\+xml);base64,[A-Za-z0-9+/=]+|https?://.+|/.+)$"
)

PageFormat = Literal["A4", "Letter", "Custom"]
PageOrientation = Literal["portrait", "landscape"]
TextAlignment = Literal["left", "center", "right", "justify"]
FontStyle = Literal["normal", "italic"]
WidthMode = Literal["auto", "full", "percent", "mm"]
ResumeStatus = Literal["draft", "ready", "archived"]

ResumeSectionType = Literal[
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

ElementType = Literal[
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

AssetType = Literal["photo", "signature", "certificate", "logo", "other"]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid4())


def _validate_hex_color(value: str, field_name: str = "Color") -> str:
    cleaned = value.strip()
    if not HEX_COLOR_PATTERN.match(cleaned):
        raise ValueError(f"{field_name} must be a valid hex color (e.g. #0f172a).")
    return cleaned.lower()


def _validate_optional_hex_color(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return _validate_hex_color(cleaned)


class ResumeSchemaModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class BoxSpacing(ResumeSchemaModel):
    top_mm: float = Field(default=0.0, ge=0.0, le=100.0)
    right_mm: float = Field(default=0.0, ge=0.0, le=100.0)
    bottom_mm: float = Field(default=0.0, ge=0.0, le=100.0)
    left_mm: float = Field(default=0.0, ge=0.0, le=100.0)


class PageDimensions(ResumeSchemaModel):
    format: PageFormat = "A4"
    width_mm: float = Field(default=210.0, gt=20.0, le=1000.0)
    height_mm: float = Field(default=297.0, gt=20.0, le=1000.0)
    orientation: PageOrientation = "portrait"

    @model_validator(mode="after")
    def _sync_standard_dimensions(self) -> "PageDimensions":
        if self.format == "A4":
            base_w, base_h = 210.0, 297.0
        elif self.format == "Letter":
            base_w, base_h = 215.9, 279.4
        else:
            return self

        if self.orientation == "landscape":
            self.width_mm, self.height_mm = base_h, base_w
        else:
            self.width_mm, self.height_mm = base_w, base_h
        return self


class PageMargins(ResumeSchemaModel):
    top_mm: float = Field(default=18.0, ge=0.0, le=80.0)
    right_mm: float = Field(default=18.0, ge=0.0, le=80.0)
    bottom_mm: float = Field(default=18.0, ge=0.0, le=80.0)
    left_mm: float = Field(default=20.0, ge=0.0, le=80.0)


class DocumentPageBreakSettings(ResumeSchemaModel):
    allow_orphan_headings: bool = False
    avoid_split_blocks: bool = True
    max_pages: int | None = Field(default=None, ge=1, le=20)


class PageConfiguration(ResumeSchemaModel):
    dimensions: PageDimensions = Field(default_factory=PageDimensions)
    margins: PageMargins = Field(default_factory=PageMargins)
    page_breaks: DocumentPageBreakSettings = Field(default_factory=DocumentPageBreakSettings)

    @model_validator(mode="after")
    def _validate_printable_area(self) -> "PageConfiguration":
        if self.margins.left_mm + self.margins.right_mm >= self.dimensions.width_mm:
            raise ValueError("Horizontal margins must be smaller than page width.")
        if self.margins.top_mm + self.margins.bottom_mm >= self.dimensions.height_mm:
            raise ValueError("Vertical margins must be smaller than page height.")
        return self


class TypographyStyle(ResumeSchemaModel):
    font_family: str = Field(default="Inter", min_length=1, max_length=120)
    font_size_pt: float = Field(default=10.5, ge=6.0, le=72.0)
    font_weight: int = Field(default=400, ge=100, le=900)
    font_style: FontStyle = "normal"
    line_height: float = Field(default=1.4, ge=0.8, le=3.0)
    letter_spacing_em: float = Field(default=0.0, ge=-0.2, le=1.0)
    color: str = "#0f172a"

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str) -> str:
        return _validate_hex_color(value, "Typography color")


class WidthConstraint(ResumeSchemaModel):
    mode: WidthMode = "full"
    value: float | None = Field(default=None, gt=0.0, le=1000.0)
    min_width_mm: float | None = Field(default=None, ge=0.0, le=500.0)
    max_width_mm: float | None = Field(default=None, ge=0.0, le=500.0)

    @model_validator(mode="after")
    def _validate_width(self) -> "WidthConstraint":
        if self.mode == "percent":
            if self.value is None or self.value > 100.0:
                raise ValueError("Percent width mode requires a value between 0 and 100.")
        elif self.mode == "mm":
            if self.value is None:
                raise ValueError("Millimeter width mode requires a positive numeric value.")
        else:
            self.value = None

        if (
            self.min_width_mm is not None
            and self.max_width_mm is not None
            and self.max_width_mm < self.min_width_mm
        ):
            raise ValueError("max_width_mm cannot be smaller than min_width_mm.")
        return self


class HeightConstraint(ResumeSchemaModel):
    mode: Literal["auto", "mm"] = "auto"
    value_mm: float | None = Field(default=None, gt=0.0, le=500.0)
    min_height_mm: float | None = Field(default=None, ge=0.0, le=500.0)
    max_height_mm: float | None = Field(default=None, ge=0.0, le=500.0)

    @model_validator(mode="after")
    def _validate_height(self) -> "HeightConstraint":
        if self.mode == "mm":
            if self.value_mm is None:
                raise ValueError("Millimeter height mode requires a positive value_mm.")
        else:
            self.value_mm = None

        if (
            self.min_height_mm is not None
            and self.max_height_mm is not None
            and self.max_height_mm < self.min_height_mm
        ):
            raise ValueError("max_height_mm cannot be smaller than min_height_mm.")
        return self


class ElementBorder(ResumeSchemaModel):
    width_pt: float = Field(default=0.0, ge=0.0, le=12.0)
    style: Literal["none", "solid", "dashed"] = "none"
    color: str | None = None
    top: bool = True
    right: bool = True
    bottom: bool = True
    left: bool = True
    radius_mm: float = Field(default=0.0, ge=0.0, le=30.0)

    @field_validator("color")
    @classmethod
    def _check_border_color(cls, value: str | None) -> str | None:
        return _validate_optional_hex_color(value)


class ElementStyle(ResumeSchemaModel):
    typography: TypographyStyle = Field(default_factory=TypographyStyle)
    alignment: TextAlignment = "left"
    margin: BoxSpacing = Field(default_factory=BoxSpacing)
    padding: BoxSpacing = Field(default_factory=BoxSpacing)
    width: WidthConstraint = Field(default_factory=WidthConstraint)
    height: HeightConstraint = Field(default_factory=HeightConstraint)
    border: ElementBorder = Field(default_factory=ElementBorder)
    before_spacing_mm: float | None = Field(default=None, ge=0.0, le=60.0)
    after_spacing_mm: float | None = Field(default=None, ge=0.0, le=60.0)
    background_color: str | None = None
    border_color: str | None = None

    @field_validator("background_color", "border_color")
    @classmethod
    def _check_optional_colors(cls, value: str | None) -> str | None:
        return _validate_optional_hex_color(value)


class TypographyPatch(ResumeSchemaModel):
    font_family: str | None = Field(default=None, min_length=1, max_length=120)
    font_size_pt: float | None = Field(default=None, ge=6.0, le=72.0)
    font_weight: int | None = Field(default=None, ge=100, le=900)
    font_style: FontStyle | None = None
    line_height: float | None = Field(default=None, ge=0.8, le=3.0)
    letter_spacing_em: float | None = Field(default=None, ge=-0.2, le=1.0)
    color: str | None = None

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str | None) -> str | None:
        return _validate_optional_hex_color(value)


class ElementStylePatch(ResumeSchemaModel):
    typography: TypographyPatch | None = None
    alignment: TextAlignment | None = None
    margin: BoxSpacing | None = None
    padding: BoxSpacing | None = None
    width: WidthConstraint | None = None
    height: HeightConstraint | None = None
    border: ElementBorder | None = None
    before_spacing_mm: float | None = Field(default=None, ge=0.0, le=60.0)
    after_spacing_mm: float | None = Field(default=None, ge=0.0, le=60.0)
    background_color: str | None = None
    border_color: str | None = None

    @field_validator("background_color", "border_color")
    @classmethod
    def _check_colors(cls, value: str | None) -> str | None:
        return _validate_optional_hex_color(value)


class SourceProfileRef(ResumeSchemaModel):
    vault_section: str = Field(min_length=1, max_length=64)
    vault_entry_id: str | None = Field(default=None, max_length=64)
    synced_fields: list[str] = Field(default_factory=list)
    last_synced_at: datetime | None = None


class AssetReference(ResumeSchemaModel):
    asset_id: str = Field(min_length=1, max_length=128)
    asset_type: AssetType = "other"
    alt_text: str = Field(default="", max_length=255)
    caption: str = Field(default="", max_length=255)


class ElementPageBreak(ResumeSchemaModel):
    break_before: bool = False
    break_after: bool = False
    keep_with_next: bool = False
    avoid_split: bool = True


class SectionPageBreak(ResumeSchemaModel):
    break_before: bool = False
    break_after: bool = False
    keep_together: bool = False


class ElementContent(ResumeSchemaModel):
    text: str | None = None
    label: str | None = None
    items: list[str] = Field(default_factory=list)
    fields: dict[str, Any] = Field(default_factory=dict)


class ResumeElement(ResumeSchemaModel):
    id: str = Field(default_factory=new_id, min_length=1, max_length=64)
    element_type: ElementType
    parent_section_id: str = Field(min_length=1, max_length=64)
    order: int = Field(default=0, ge=0)
    visible: bool = True
    content: ElementContent = Field(default_factory=ElementContent)
    source_ref: SourceProfileRef | None = None
    asset_ref: AssetReference | None = None
    style: ElementStyle = Field(default_factory=ElementStyle)
    page_break: ElementPageBreak = Field(default_factory=ElementPageBreak)


class ResumeSection(ResumeSchemaModel):
    id: str = Field(default_factory=new_id, min_length=1, max_length=64)
    section_type: ResumeSectionType
    title: str = Field(min_length=1, max_length=160)
    order: int = Field(default=0, ge=0)
    visible: bool = True
    source_ref: SourceProfileRef | None = None
    spacing: BoxSpacing = Field(default_factory=BoxSpacing)
    page_break: SectionPageBreak = Field(default_factory=SectionPageBreak)
    blocks: list[ResumeElement] = Field(default_factory=list)


class DocumentMetadata(ResumeSchemaModel):
    title: str = Field(min_length=1, max_length=255)
    target_role: str = Field(default="", max_length=200)
    target_company: str = Field(default="", max_length=200)
    status: ResumeStatus = "draft"
    notes: str = Field(default="", max_length=4000)
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("title")
    @classmethod
    def _check_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Resume title is required.")
        return cleaned

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in value:
            cleaned = item.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                out.append(cleaned)
        return out


class PhotoCropConfig(ResumeSchemaModel):
    zoom: float = Field(default=1.0, ge=1.0, le=3.0)
    offset_x_pct: float = Field(default=0.0, ge=-50.0, le=50.0)
    offset_y_pct: float = Field(default=0.0, ge=-50.0, le=50.0)


class ResumeTemplateOptions(ResumeSchemaModel):
    photo_enabled: bool = False
    photo_asset_id: str | None = Field(default=None, max_length=64)
    photo_position: Literal["top-right", "top-left"] = "top-right"
    photo_alignment: Literal["start", "center", "end"] = "start"
    photo_width_mm: float = Field(default=34.0, ge=15.0, le=60.0)
    photo_height_mm: float = Field(default=44.0, ge=15.0, le=75.0)
    photo_border_radius_mm: float = Field(default=0.0, ge=0.0, le=30.0)
    photo_crop: PhotoCropConfig = Field(default_factory=PhotoCropConfig)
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
    font_family: str | None = Field(default=None, min_length=1, max_length=200)
    base_font_size_pt: float | None = Field(default=None, ge=8.0, le=14.0)
    line_height: float | None = Field(default=None, ge=1.1, le=2.0)
    section_gap_mm: float | None = Field(default=None, ge=1.5, le=16.0)
    block_gap_mm: float | None = Field(default=None, ge=0.5, le=12.0)
    accent_color: str | None = None
    text_color: str | None = None

    @field_validator("photo_data_url", "signature_data_url")
    @classmethod
    def _check_image_uris(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        if not IMAGE_URI_PATTERN.match(cleaned):
            raise ValueError(
                "Image source must be a valid data:image URI, local path, or http(s) URL."
            )
        return cleaned

    @field_validator("accent_color", "text_color")
    @classmethod
    def _check_override_colors(cls, value: str | None) -> str | None:
        return _validate_optional_hex_color(value)


class SemanticElementLayout(ResumeSchemaModel):
    """Independent spacing, dimension, and typography controls for a semantic resume element."""

    before_mm: float | None = Field(default=None, ge=0.0, le=40.0)
    after_mm: float | None = Field(default=None, ge=0.0, le=40.0)
    padding_top_mm: float | None = Field(default=None, ge=0.0, le=30.0)
    padding_bottom_mm: float | None = Field(default=None, ge=0.0, le=30.0)
    font_size_pt: float | None = Field(default=None, ge=6.0, le=40.0)
    font_weight: int | None = Field(default=None, ge=100, le=900)
    line_height: float | None = Field(default=None, ge=0.9, le=2.5)
    letter_spacing_em: float | None = Field(default=None, ge=-0.2, le=0.6)
    color: str | None = None
    alignment: TextAlignment | None = None
    width_mm: float | None = Field(default=None, ge=5.0, le=200.0)
    height_mm: float | None = Field(default=None, ge=5.0, le=150.0)

    @field_validator("color")
    @classmethod
    def _check_sem_color(cls, value: str | None) -> str | None:
        return _validate_optional_hex_color(value)


class IndependentElementSpacing(ResumeSchemaModel):
    """Independent spacing/typography overrides for all 14 core CV elements."""

    full_name: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    contact_info: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    profile_summary: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    section_headings: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    job_titles: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    company_names: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    employment_dates: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    bullet_points: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    education_entries: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    skills: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    projects: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    languages: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    photograph: SemanticElementLayout = Field(default_factory=SemanticElementLayout)
    signature: SemanticElementLayout = Field(default_factory=SemanticElementLayout)


class GlobalLayoutSettings(ResumeSchemaModel):
    """Global layout parameters (None inherits from active template configuration)."""

    header_spacing_mm: float | None = Field(default=None, ge=0.0, le=40.0)
    footer_spacing_mm: float | None = Field(default=None, ge=0.0, le=40.0)
    content_width_mm: float | None = Field(default=None, ge=60.0, le=250.0)
    font_family: str | None = Field(default=None, min_length=1, max_length=200)
    font_size_pt: float | None = Field(default=None, ge=8.0, le=14.0)
    heading_scale: float | None = Field(default=None, ge=1.0, le=2.0)
    line_height: float | None = Field(default=None, ge=1.1, le=2.2)
    paragraph_spacing_mm: float | None = Field(default=None, ge=0.0, le=20.0)
    section_spacing_mm: float | None = Field(default=None, ge=1.0, le=24.0)
    column_gap_mm: float | None = Field(default=None, ge=1.0, le=24.0)
    text_color: str | None = None
    muted_color: str | None = None
    accent_color: str | None = None

    @field_validator("text_color", "muted_color", "accent_color")
    @classmethod
    def _check_global_colors(cls, value: str | None) -> str | None:
        return _validate_optional_hex_color(value)


class DocumentLayoutConfig(ResumeSchemaModel):
    """Complete structured layout & spacing configuration stored on ResumeDocument."""

    global_settings: GlobalLayoutSettings = Field(default_factory=GlobalLayoutSettings)
    elements: IndependentElementSpacing = Field(default_factory=IndependentElementSpacing)


class ResumeDocument(ResumeSchemaModel):
    resume_id: str = Field(default_factory=new_id, min_length=1, max_length=64)
    schema_version: str = Field(default=CURRENT_SCHEMA_VERSION, min_length=1, max_length=32)
    document_version: int = Field(default=1, ge=1)
    template: str = Field(default="classic", min_length=1, max_length=100)
    language: str = Field(default="de-DE", min_length=2, max_length=16)
    metadata: DocumentMetadata
    page_config: PageConfiguration = Field(default_factory=PageConfiguration)
    template_options: ResumeTemplateOptions = Field(default_factory=ResumeTemplateOptions)
    layout_config: DocumentLayoutConfig = Field(default_factory=DocumentLayoutConfig)
    project_id: str | None = Field(default=None, max_length=64)
    sections: list[ResumeSection] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _consume_computed_section_order(cls, data: Any) -> Any:
        if isinstance(data, dict) and "section_order" in data:
            copied = dict(data)
            provided_order = copied.pop("section_order")
            sections = copied.get("sections")
            if isinstance(sections, list) and isinstance(provided_order, list):
                actual_order = [
                    sec.get("id") if isinstance(sec, dict) else getattr(sec, "id", None)
                    for sec in sections
                ]
                if provided_order != actual_order:
                    raise ValueError("section_order does not match sections array order.")
            return copied
        return data

    @computed_field  # type: ignore[prop-decorator]
    @property
    def section_order(self) -> list[str]:
        return [section.id for section in self.sections]

    @field_validator("language")
    @classmethod
    def _check_language(cls, value: str) -> str:
        cleaned = value.strip()
        if not LOCALE_PATTERN.match(cleaned):
            raise ValueError("Language must be an ISO code like 'de-DE', 'en-GB', or 'de'.")
        return cleaned

    @model_validator(mode="after")
    def _validate_structure_invariants(self) -> "ResumeDocument":
        seen_section_ids: set[str] = set()
        seen_element_ids: set[str] = set()

        for sec_idx, section in enumerate(self.sections):
            if section.id in seen_section_ids:
                raise ValueError(f"Duplicate section ID detected: {section.id}")
            seen_section_ids.add(section.id)
            section.order = sec_idx

            for blk_idx, block in enumerate(section.blocks):
                if block.id in seen_element_ids:
                    raise ValueError(f"Duplicate element ID detected: {block.id}")
                seen_element_ids.add(block.id)
                if block.parent_section_id != section.id:
                    raise ValueError(
                        f"Element '{block.id}' has parent_section_id '{block.parent_section_id}' "
                        f"but belongs to section '{section.id}'."
                    )
                block.order = blk_idx

        return self


# ------------------------------------------------------------------
# Request / Response DTOs for ResumeDocumentService & FastAPI
# ------------------------------------------------------------------

class CreateResumeRequest(ResumeSchemaModel):
    title: str = Field(min_length=1, max_length=255)
    template: str = Field(default="classic", min_length=1, max_length=100)
    language: str = Field(default="de-DE", min_length=2, max_length=16)
    target_role: str = Field(default="", max_length=200)
    target_company: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=4000)
    tags: list[str] = Field(default_factory=list)
    page_config: PageConfiguration | None = None
    template_options: ResumeTemplateOptions | None = None
    project_id: str | None = Field(default=None, max_length=64)
    seed_from_vault: bool = False


class UpdateResumeRequest(ResumeSchemaModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    template: str | None = Field(default=None, min_length=1, max_length=100)
    language: str | None = Field(default=None, min_length=2, max_length=16)
    target_role: str | None = Field(default=None, max_length=200)
    target_company: str | None = Field(default=None, max_length=200)
    status: ResumeStatus | None = None
    notes: str | None = Field(default=None, max_length=4000)
    tags: list[str] | None = None
    project_id: str | None = Field(default=None, max_length=64)


class UpdateSectionRequest(ResumeSchemaModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    visible: bool | None = None
    spacing: BoxSpacing | None = None
    page_break: SectionPageBreak | None = None


class AddSectionRequest(ResumeSchemaModel):
    section_type: ResumeSectionType
    title: str = Field(min_length=1, max_length=160)
    position: int | None = Field(default=None, ge=0)
    visible: bool = True
    source_ref: SourceProfileRef | None = None
    spacing: BoxSpacing | None = None
    page_break: SectionPageBreak | None = None


class ReorderSectionsRequest(ResumeSchemaModel):
    section_ids: list[str] = Field(min_length=1)


class ReorderBlocksRequest(ResumeSchemaModel):
    element_ids: list[str] = Field(min_length=1)


class AddContentBlockRequest(ResumeSchemaModel):
    element_type: ElementType
    content: ElementContent = Field(default_factory=ElementContent)
    position: int | None = Field(default=None, ge=0)
    visible: bool = True
    source_ref: SourceProfileRef | None = None
    asset_ref: AssetReference | None = None
    style: ElementStyle | None = None
    page_break: ElementPageBreak | None = None


class UpdateContentBlockRequest(ResumeSchemaModel):
    element_type: ElementType | None = None
    content: ElementContent | None = None
    position: int | None = Field(default=None, ge=0)
    visible: bool | None = None
    source_ref: SourceProfileRef | None = None
    asset_ref: AssetReference | None = None
    page_break: ElementPageBreak | None = None


class DuplicateResumeRequest(ResumeSchemaModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    project_id: str | None = Field(default=None, max_length=64)


class ResumeSummaryItem(ResumeSchemaModel):
    resume_id: str
    title: str
    template: str
    language: str
    status: ResumeStatus
    schema_version: str
    document_version: int
    section_count: int
    project_id: str | None = None
    created_at: datetime
    updated_at: datetime


class ResumeMigrationResult(ResumeSchemaModel):
    from_version: str
    to_version: str
    applied_steps: list[str]
    document: ResumeDocument
