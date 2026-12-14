from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


AssetCategory = Literal[
    "profile_photo",
    "signature",
    "certificate",
    "other_document",
    "additional_image",
]

IMAGE_ONLY_CATEGORIES: frozenset[str] = frozenset(
    {"profile_photo", "signature", "additional_image"}
)

ALL_ASSET_CATEGORIES: tuple[AssetCategory, ...] = (
    "profile_photo",
    "signature",
    "certificate",
    "other_document",
    "additional_image",
)


class AssetSchemaModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AssetReferenceInfo(AssetSchemaModel):
    source_type: Literal["resume", "template_config", "cover_letter"]
    source_id: str
    title: str
    usage: str


class AssetRead(AssetSchemaModel):
    id: str
    name: str
    original_filename: str
    category: AssetCategory
    mime_type: str
    file_size: int
    description: str
    width_px: int | None = None
    height_px: int | None = None
    file_url: str
    is_image: bool
    reference_count: int = 0
    references: list[AssetReferenceInfo] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class AssetListResponse(AssetSchemaModel):
    items: list[AssetRead]
    total: int


class AssetUpdateRequest(AssetSchemaModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: AssetCategory | None = None
    description: str | None = Field(default=None, max_length=2000)


class AssetUploadBase64Request(AssetSchemaModel):
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=4, max_length=20_000_000)
    category: AssetCategory = "additional_image"
    name: str | None = Field(default=None, max_length=200)
    description: str = Field(default="", max_length=2000)
    declared_content_type: str | None = Field(default=None, max_length=128)


class AssetReferencesResponse(AssetSchemaModel):
    asset_id: str
    in_use: bool
    reference_count: int
    references: list[AssetReferenceInfo]


class AssetDeleteConflict(AssetSchemaModel):
    detail: str
    asset_id: str
    references: list[AssetReferenceInfo]
