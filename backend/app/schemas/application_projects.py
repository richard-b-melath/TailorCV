from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.cover_letter import CoverLetterRead
from app.schemas.exports import ExportHistoryItem
from app.schemas.resume_document import ResumeSummaryItem


ApplicationProjectStatus = Literal["active", "archived"]


class ProjectSchemaModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ApplicationProjectCreate(ProjectSchemaModel):
    name: str = Field(min_length=1, max_length=255)
    folder_slug: str | None = Field(default=None, min_length=1, max_length=120)
    company: str = Field(default="", max_length=200)
    role_title: str = Field(default="", max_length=200)
    job_url: str = Field(default="", max_length=1000)
    job_description: str = Field(default="", max_length=50000)
    notes: str = Field(default="", max_length=20000)
    tags: list[str] = Field(default_factory=list)
    status: ApplicationProjectStatus = "active"

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Project name cannot be empty.")
        return cleaned

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in value:
            cleaned = item.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                out.append(cleaned)
        return out


class ApplicationProjectUpdate(ProjectSchemaModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    folder_slug: str | None = Field(default=None, min_length=1, max_length=120)
    company: str | None = Field(default=None, max_length=200)
    role_title: str | None = Field(default=None, max_length=200)
    job_url: str | None = Field(default=None, max_length=1000)
    job_description: str | None = Field(default=None, max_length=50000)
    notes: str | None = Field(default=None, max_length=20000)
    tags: list[str] | None = None
    status: ApplicationProjectStatus | None = None


class ApplicationProjectRenameRequest(ProjectSchemaModel):
    name: str = Field(min_length=1, max_length=255)
    update_folder_slug: bool = True


class ApplicationProjectAssociateRequest(ProjectSchemaModel):
    document_id: str | None = Field(default=None, min_length=1, max_length=64)


class ApplicationProjectRead(ProjectSchemaModel):
    id: str
    name: str
    folder_slug: str
    company: str
    role_title: str
    job_url: str
    job_description: str
    notes: str
    tags: list[str]
    status: ApplicationProjectStatus
    resume_count: int = 0
    cover_letter_count: int = 0
    export_count: int = 0
    created_at: datetime
    updated_at: datetime


class ApplicationProjectDocumentsResponse(ProjectSchemaModel):
    project: ApplicationProjectRead
    resumes: list[ResumeSummaryItem] = Field(default_factory=list)
    cover_letters: list[CoverLetterRead] = Field(default_factory=list)


class ApplicationProjectExportPackageRequest(ProjectSchemaModel):
    resume_id: str | None = Field(default=None, max_length=64)
    cover_letter_id: str | None = Field(default=None, max_length=64)
    include_pdf: bool = True
    include_docx: bool = True
    template_override: str | None = Field(default=None, max_length=100)


class ApplicationProjectExportPackageResponse(ProjectSchemaModel):
    project_id: str
    project_name: str
    folder_slug: str
    session_folder: str
    exports: list[ExportHistoryItem] = Field(default_factory=list)
