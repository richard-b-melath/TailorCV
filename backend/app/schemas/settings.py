from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ExportLocationRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    export_dir: str
    default_export_dir: str
    is_default: bool
    exists: bool
    writable: bool


class ExportLocationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    export_dir: str = Field(min_length=1, max_length=1024)


class OpenExportFolderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    path: str | None = Field(default=None, max_length=1024)


class OpenExportFolderResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opened: bool
    path: str
