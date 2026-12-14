from __future__ import annotations

import re
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.events import publish_change_event
from app.db.models import (
    ApplicationProjectRecord,
    CoverLetterRecord,
    ExportHistoryRecord,
    ResumeDocumentRecord,
)
from app.schemas.application_projects import (
    ApplicationProjectCreate,
    ApplicationProjectDocumentsResponse,
    ApplicationProjectExportPackageRequest,
    ApplicationProjectExportPackageResponse,
    ApplicationProjectRead,
    ApplicationProjectRenameRequest,
    ApplicationProjectStatus,
    ApplicationProjectUpdate,
)
from app.schemas.exports import ExportHistoryItem
from app.schemas.resume_document import ResumeSummaryItem, UpdateResumeRequest
from app.services.cover_letter import CoverLetterNotFoundError, CoverLetterService
from app.services.export_manager import ExportManagerService
from app.services.resume_document import ResumeDocumentService, ResumeNotFoundError


class ProjectNotFoundError(LookupError):
    """Raised when an application project does not exist."""


class ProjectValidationError(ValueError):
    """Raised when project input, folder slug, or associations are invalid."""


_WINDOWS_RESERVED_NAMES: frozenset[str] = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


def sanitize_folder_slug(raw: str) -> str:
    """Produce a cross-platform safe folder name like 'BMW_Werkstudent_Data_Analyst'."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw.strip()).strip("_.")
    if not cleaned or cleaned in {".", ".."}:
        cleaned = "Application_Project"
    if cleaned.upper() in _WINDOWS_RESERVED_NAMES:
        cleaned = f"Project_{cleaned}"
    return cleaned[:100]


class ApplicationProjectService:
    """Manage dedicated job Application Projects, linked documents, and structured exports."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _ensure_unique_slug(self, raw_slug: str, *, exclude_id: str | None = None) -> str:
        base = sanitize_folder_slug(raw_slug)
        candidate = base
        for idx in range(2, 200):
            stmt = select(ApplicationProjectRecord).where(
                ApplicationProjectRecord.folder_slug == candidate
            )
            if exclude_id:
                stmt = stmt.where(ApplicationProjectRecord.id != exclude_id)
            existing = self.db.scalar(stmt)
            if existing is None:
                return candidate
            candidate = f"{base[:90]}_{idx}"
        return f"{base[:85]}_{uuid4().hex[:6]}"

    def _count_links(self, project_id: str) -> tuple[int, int, int]:
        resume_count = int(
            self.db.scalar(
                select(func.count()).select_from(ResumeDocumentRecord).where(
                    ResumeDocumentRecord.project_id == project_id
                )
            )
            or 0
        )
        cl_count = int(
            self.db.scalar(
                select(func.count()).select_from(CoverLetterRecord).where(
                    CoverLetterRecord.project_id == project_id
                )
            )
            or 0
        )
        export_count = int(
            self.db.scalar(
                select(func.count()).select_from(ExportHistoryRecord).where(
                    ExportHistoryRecord.project_id == project_id
                )
            )
            or 0
        )
        return resume_count, cl_count, export_count

    def _to_read(self, rec: ApplicationProjectRecord) -> ApplicationProjectRead:
        resume_count, cl_count, export_count = self._count_links(rec.id)
        return ApplicationProjectRead(
            id=rec.id,
            name=rec.name,
            folder_slug=rec.folder_slug,
            company=rec.company,
            role_title=rec.role_title,
            job_url=rec.job_url,
            job_description=rec.job_description,
            notes=rec.notes,
            tags=list(rec.tags or []),
            status=rec.status,  # type: ignore[arg-type]
            resume_count=resume_count,
            cover_letter_count=cl_count,
            export_count=export_count,
            created_at=rec.created_at,
            updated_at=rec.updated_at,
        )

    def _get_record(self, project_id: str) -> ApplicationProjectRecord:
        rec = self.db.get(ApplicationProjectRecord, project_id)
        if rec is None:
            raise ProjectNotFoundError(f"Application project '{project_id}' not found.")
        return rec

    def list_projects(
        self, *, include_archived: bool = True, status: ApplicationProjectStatus | None = None
    ) -> list[ApplicationProjectRead]:
        stmt = select(ApplicationProjectRecord).order_by(
            ApplicationProjectRecord.updated_at.desc()
        )
        if status is not None:
            stmt = stmt.where(ApplicationProjectRecord.status == status)
        elif not include_archived:
            stmt = stmt.where(ApplicationProjectRecord.status != "archived")
        rows = self.db.scalars(stmt).all()
        return [self._to_read(row) for row in rows]

    def get_project(self, project_id: str) -> ApplicationProjectRead:
        return self._to_read(self._get_record(project_id))

    def create_project(self, payload: ApplicationProjectCreate) -> ApplicationProjectRead:
        slug_source = payload.folder_slug or payload.name
        folder_slug = self._ensure_unique_slug(slug_source)
        rec = ApplicationProjectRecord(
            name=payload.name,
            folder_slug=folder_slug,
            company=payload.company,
            role_title=payload.role_title,
            job_url=payload.job_url,
            job_description=payload.job_description,
            notes=payload.notes,
            tags=list(payload.tags),
            status=payload.status,
        )
        self.db.add(rec)
        self.db.commit()
        self.db.refresh(rec)
        publish_change_event("application_project", "created", rec.id)
        return self._to_read(rec)

    def update_project(
        self, project_id: str, payload: ApplicationProjectUpdate
    ) -> ApplicationProjectRead:
        rec = self._get_record(project_id)
        updates = payload.model_dump(exclude_unset=True)
        if "folder_slug" in updates and updates["folder_slug"] is not None:
            rec.folder_slug = self._ensure_unique_slug(
                updates.pop("folder_slug"), exclude_id=rec.id
            )
        if "name" in updates and updates["name"] is not None:
            rec.name = updates.pop("name").strip()
            if not rec.name:
                raise ProjectValidationError("Project name cannot be empty.")
        if "tags" in updates and updates["tags"] is not None:
            seen: set[str] = set()
            clean_tags: list[str] = []
            for item in updates.pop("tags"):
                cleaned = str(item).strip()
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    clean_tags.append(cleaned)
            rec.tags = clean_tags
        for key, value in updates.items():
            if value is not None:
                setattr(rec, key, value)
        self.db.commit()
        self.db.refresh(rec)
        publish_change_event("application_project", "updated", rec.id)
        return self._to_read(rec)

    def rename_project(
        self, project_id: str, payload: ApplicationProjectRenameRequest
    ) -> ApplicationProjectRead:
        rec = self._get_record(project_id)
        rec.name = payload.name.strip()
        if not rec.name:
            raise ProjectValidationError("Project name cannot be empty.")
        if payload.update_folder_slug:
            rec.folder_slug = self._ensure_unique_slug(rec.name, exclude_id=rec.id)
        self.db.commit()
        self.db.refresh(rec)
        publish_change_event("application_project", "updated", rec.id)
        return self._to_read(rec)

    def archive_project(self, project_id: str) -> ApplicationProjectRead:
        rec = self._get_record(project_id)
        rec.status = "archived"
        self.db.commit()
        self.db.refresh(rec)
        publish_change_event("application_project", "archived", rec.id)
        return self._to_read(rec)

    def delete_project(self, project_id: str) -> str:
        rec = self._get_record(project_id)
        resumes = self.db.scalars(
            select(ResumeDocumentRecord).where(ResumeDocumentRecord.project_id == project_id)
        ).all()
        resume_service = ResumeDocumentService(self.db)
        for r in resumes:
            r.project_id = None
            resume_service.detach_project_silent(r.id)
        letters = self.db.scalars(
            select(CoverLetterRecord).where(CoverLetterRecord.project_id == project_id)
        ).all()
        for cl in letters:
            cl.project_id = None
        exports = self.db.scalars(
            select(ExportHistoryRecord).where(ExportHistoryRecord.project_id == project_id)
        ).all()
        for ex in exports:
            ex.project_id = None
        self.db.delete(rec)
        self.db.commit()
        publish_change_event("application_project", "deleted", project_id)
        return project_id

    def associate_resume(
        self, project_id: str, resume_id: str | None
    ) -> ApplicationProjectDocumentsResponse:
        self._get_record(project_id)
        if not resume_id:
            raise ProjectValidationError("resume_id is required.")
        resume_service = ResumeDocumentService(self.db)
        resume_service.update_resume(
            resume_id, UpdateResumeRequest(project_id=project_id)
        )
        publish_change_event("application_project", "updated", project_id)
        return self.list_project_documents(project_id)

    def detach_resume(
        self, project_id: str, resume_id: str
    ) -> ApplicationProjectDocumentsResponse:
        self._get_record(project_id)
        resume_service = ResumeDocumentService(self.db)
        doc = resume_service.get_resume(resume_id)
        if doc.project_id == project_id:
            resume_service.update_resume(
                resume_id, UpdateResumeRequest(project_id=None)
            )
            publish_change_event("application_project", "updated", project_id)
        return self.list_project_documents(project_id)

    def associate_cover_letter(
        self, project_id: str, cover_letter_id: str | None
    ) -> ApplicationProjectDocumentsResponse:
        self._get_record(project_id)
        if not cover_letter_id:
            raise ProjectValidationError("cover_letter_id is required.")
        cl_rec = self.db.get(CoverLetterRecord, cover_letter_id)
        if cl_rec is None:
            raise CoverLetterNotFoundError(f"Cover letter '{cover_letter_id}' not found.")
        cl_rec.project_id = project_id
        self.db.commit()
        publish_change_event("cover_letter", "updated", cl_rec.id)
        publish_change_event("application_project", "updated", project_id)
        return self.list_project_documents(project_id)

    def detach_cover_letter(
        self, project_id: str, cover_letter_id: str
    ) -> ApplicationProjectDocumentsResponse:
        self._get_record(project_id)
        cl_rec = self.db.get(CoverLetterRecord, cover_letter_id)
        if cl_rec is None:
            raise CoverLetterNotFoundError(f"Cover letter '{cover_letter_id}' not found.")
        if cl_rec.project_id == project_id:
            cl_rec.project_id = None
            self.db.commit()
            publish_change_event("cover_letter", "updated", cl_rec.id)
            publish_change_event("application_project", "updated", project_id)
        return self.list_project_documents(project_id)

    def list_project_documents(self, project_id: str) -> ApplicationProjectDocumentsResponse:
        project = self.get_project(project_id)
        resumes: list[ResumeSummaryItem] = ResumeDocumentService(self.db).list_resumes(
            project_id=project_id
        )
        cover_letters = CoverLetterService(self.db).list_cover_letters(project_id=project_id)
        return ApplicationProjectDocumentsResponse(
            project=project,
            resumes=resumes,
            cover_letters=cover_letters,
        )

    def list_project_exports(self, project_id: str) -> list[ExportHistoryItem]:
        self._get_record(project_id)
        return ExportManagerService(self.db).list_exports(project_id=project_id)

    def export_project_package(
        self, project_id: str, request: ApplicationProjectExportPackageRequest
    ) -> ApplicationProjectExportPackageResponse:
        if not request.include_pdf and not request.include_docx:
            raise ProjectValidationError(
                "At least one of include_pdf or include_docx must be True."
            )
        rec = self._get_record(project_id)
        docs = self.list_project_documents(project_id)

        resume_id = request.resume_id or (
            docs.resumes[0].resume_id if docs.resumes else None
        )
        cover_letter_id = request.cover_letter_id or (
            docs.cover_letters[0].id if docs.cover_letters else None
        )
        if not resume_id and not cover_letter_id:
            raise ProjectValidationError(
                "No resume or cover letter is linked to or specified for this Application Project."
            )

        resume_service = ResumeDocumentService(self.db)
        cl_service = CoverLetterService(self.db)

        if resume_id:
            resume_service.get_resume(resume_id)
        if cover_letter_id:
            cl_service.get_cover_letter(cover_letter_id)

        session_dir = ExportManagerService(self.db).create_export_session_dir(
            project_folder=rec.folder_slug
        )
        exported_items: list[ExportHistoryItem] = []

        if resume_id:
            if request.include_pdf:
                _, item = resume_service.export_pdf(
                    resume_id,
                    template_override=request.template_override,
                    project_id=rec.id,
                    project_folder=rec.folder_slug,
                    session_dir=session_dir,
                    filename_override="CV.pdf",
                )
                exported_items.append(item)
            if request.include_docx:
                _, item = resume_service.export_docx(
                    resume_id,
                    template_override=request.template_override,
                    project_id=rec.id,
                    project_folder=rec.folder_slug,
                    session_dir=session_dir,
                    filename_override="CV.docx",
                )
                exported_items.append(item)

        if cover_letter_id:
            if request.include_pdf:
                _, item = cl_service.export_pdf(
                    cover_letter_id,
                    project_id=rec.id,
                    project_folder=rec.folder_slug,
                    session_dir=session_dir,
                    filename_override="Cover_Letter.pdf",
                )
                exported_items.append(item)
            if request.include_docx:
                _, item = cl_service.export_docx(
                    cover_letter_id,
                    project_id=rec.id,
                    project_folder=rec.folder_slug,
                    session_dir=session_dir,
                    filename_override="Cover_Letter.docx",
                )
                exported_items.append(item)

        return ApplicationProjectExportPackageResponse(
            project_id=rec.id,
            project_name=rec.name,
            folder_slug=rec.folder_slug,
            session_folder=str(session_dir),
            exports=exported_items,
        )
