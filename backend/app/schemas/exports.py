from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.resume_document import ResumeDocument


ExportFormat = Literal["pdf", "docx"]
ExportDocType = Literal["resume", "cover_letter"]


class ExportSchemaModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExportHistoryItem(ExportSchemaModel):
    id: str
    document_id: str
    document_type: ExportDocType
    document_title: str
    format: ExportFormat
    template_id: str
    document_version: int
    filename: str
    file_size: int
    download_url: str
    saved_path: str = ""
    folder_path: str = ""
    project_id: str | None = None
    created_at: datetime


class ResumeVersionSummary(ExportSchemaModel):
    id: str
    resume_id: str
    version_number: int
    save_kind: str
    label: str
    origin: str = "api"
    created_at: datetime


class ResumeVersionDetail(ResumeVersionSummary):
    document_json: dict


class CreateVersionSnapshotRequest(ExportSchemaModel):
    label: str = ""


class RestoreVersionResponse(ExportSchemaModel):
    restored_from_version: int
    document: ResumeDocument
