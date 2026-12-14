from __future__ import annotations

from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


CoverLetterStatus = Literal["draft", "ready"]
CoverLetterAlignment = Literal["left", "justify"]
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


class CoverLetterSchemaModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CoverLetterFormatting(CoverLetterSchemaModel):
    font_family: str = Field(
        default="Inter, 'Segoe UI', Arial, sans-serif", min_length=1, max_length=200
    )
    font_size_pt: float = Field(default=10.5, ge=8.0, le=14.0)
    line_height: float = Field(default=1.5, ge=1.1, le=2.2)
    accent_color: str = "#1e3a5f"
    text_color: str = "#111827"
    margin_top_mm: float = Field(default=22.0, ge=10.0, le=45.0)
    margin_right_mm: float = Field(default=22.0, ge=10.0, le=45.0)
    margin_bottom_mm: float = Field(default=22.0, ge=10.0, le=45.0)
    margin_left_mm: float = Field(default=25.0, ge=10.0, le=45.0)
    alignment: CoverLetterAlignment = "left"

    @field_validator("accent_color", "text_color")
    @classmethod
    def _check_hex_color(cls, value: str) -> str:
        cleaned = value.strip()
        if not _HEX_COLOR_RE.match(cleaned):
            raise ValueError("Color must be a valid hex color (e.g. #1e3a5f).")
        return cleaned.lower()


class CoverLetterCreate(CoverLetterSchemaModel):
    title: str = Field(min_length=1, max_length=255)
    language: str = Field(default="de-DE", min_length=2, max_length=16)
    company: str = Field(default="", max_length=200)
    recipient: str = Field(default="", max_length=200)
    position: str = Field(default="", max_length=200)
    date: str = Field(default="", max_length=64)
    subject: str = Field(default="", max_length=300)
    greeting: str = Field(default="", max_length=255)
    introduction: str = Field(default="", max_length=4000)
    body: str = Field(default="", max_length=16000)
    closing: str = Field(default="", max_length=255)
    signature_name: str = Field(default="", max_length=200)
    signature_place: str = Field(default="", max_length=120)
    signature_asset_id: str | None = Field(default=None, max_length=36)
    linked_resume_id: str | None = Field(default=None, max_length=36)
    project_id: str | None = Field(default=None, max_length=36)
    formatting: CoverLetterFormatting | None = None
    sender_name: str = Field(default="", max_length=200)
    sender_email: str = Field(default="", max_length=200)
    sender_phone: str = Field(default="", max_length=100)
    sender_address: str = Field(default="", max_length=300)
    status: CoverLetterStatus = "draft"
    prefill_from_vault: bool = True


class CoverLetterUpdate(CoverLetterSchemaModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    language: str | None = Field(default=None, min_length=2, max_length=16)
    company: str | None = Field(default=None, max_length=200)
    recipient: str | None = Field(default=None, max_length=200)
    position: str | None = Field(default=None, max_length=200)
    date: str | None = Field(default=None, max_length=64)
    subject: str | None = Field(default=None, max_length=300)
    greeting: str | None = Field(default=None, max_length=255)
    introduction: str | None = Field(default=None, max_length=4000)
    body: str | None = Field(default=None, max_length=16000)
    closing: str | None = Field(default=None, max_length=255)
    signature_name: str | None = Field(default=None, max_length=200)
    signature_place: str | None = Field(default=None, max_length=120)
    signature_asset_id: str | None = Field(default=None, max_length=36)
    linked_resume_id: str | None = Field(default=None, max_length=36)
    project_id: str | None = Field(default=None, max_length=36)
    formatting: CoverLetterFormatting | None = None
    sender_name: str | None = Field(default=None, max_length=200)
    sender_email: str | None = Field(default=None, max_length=200)
    sender_phone: str | None = Field(default=None, max_length=100)
    sender_address: str | None = Field(default=None, max_length=300)
    status: CoverLetterStatus | None = None


class CoverLetterRead(CoverLetterSchemaModel):
    id: str
    title: str
    language: str
    company: str
    recipient: str
    position: str
    date: str
    subject: str
    greeting: str
    introduction: str
    body: str
    closing: str
    signature_name: str
    signature_place: str
    signature_asset_id: str | None = None
    linked_resume_id: str | None = None
    project_id: str | None = None
    formatting: CoverLetterFormatting = Field(default_factory=CoverLetterFormatting)
    sender_name: str
    sender_email: str
    sender_phone: str
    sender_address: str
    status: CoverLetterStatus
    created_at: datetime
    updated_at: datetime


class CoverLetterRenderedPreview(CoverLetterSchemaModel):
    id: str
    language: str
    full_html: str
