from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.application_projects import (
    ApplicationProjectAssociateRequest,
    ApplicationProjectCreate,
    ApplicationProjectDocumentsResponse,
    ApplicationProjectExportPackageRequest,
    ApplicationProjectExportPackageResponse,
    ApplicationProjectRead,
    ApplicationProjectRenameRequest,
    ApplicationProjectStatus,
    ApplicationProjectUpdate,
)
from app.schemas.career_vault import DeleteResponse
from app.schemas.exports import ExportHistoryItem
from app.services.application_projects import (
    ApplicationProjectService,
    ProjectNotFoundError,
    ProjectValidationError,
)
from app.services.cover_letter import CoverLetterNotFoundError
from app.services.export_settings import ExportLocationError
from app.services.pdf_export import PdfExportError
from app.services.resume_document import ResumeNotFoundError

router = APIRouter(prefix="/projects", tags=["application-projects"])


def get_project_service(db: Session = Depends(get_db)) -> ApplicationProjectService:
    return ApplicationProjectService(db)


@router.get("", response_model=list[ApplicationProjectRead])
def list_projects(
    include_archived: bool = Query(default=True),
    status_filter: ApplicationProjectStatus | None = Query(default=None, alias="status"),
    service: ApplicationProjectService = Depends(get_project_service),
) -> list[ApplicationProjectRead]:
    return service.list_projects(include_archived=include_archived, status=status_filter)


@router.post("", response_model=ApplicationProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ApplicationProjectCreate,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectRead:
    return service.create_project(payload)


@router.get("/{project_id}", response_model=ApplicationProjectRead)
def get_project(
    project_id: str,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectRead:
    try:
        return service.get_project(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{project_id}", response_model=ApplicationProjectRead)
def update_project(
    project_id: str,
    payload: ApplicationProjectUpdate,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectRead:
    try:
        return service.update_project(project_id, payload)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.post("/{project_id}/rename", response_model=ApplicationProjectRead)
def rename_project(
    project_id: str,
    payload: ApplicationProjectRenameRequest,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectRead:
    try:
        return service.rename_project(project_id, payload)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.post("/{project_id}/archive", response_model=ApplicationProjectRead)
def archive_project(
    project_id: str,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectRead:
    try:
        return service.archive_project(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{project_id}", response_model=DeleteResponse)
def delete_project(
    project_id: str,
    service: ApplicationProjectService = Depends(get_project_service),
) -> DeleteResponse:
    try:
        deleted_id = service.delete_project(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DeleteResponse(deleted=True, id=deleted_id)


@router.get("/{project_id}/documents", response_model=ApplicationProjectDocumentsResponse)
def list_project_documents(
    project_id: str,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectDocumentsResponse:
    try:
        return service.list_project_documents(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{project_id}/resumes",
    response_model=ApplicationProjectDocumentsResponse,
)
def associate_resume(
    project_id: str,
    payload: ApplicationProjectAssociateRequest,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectDocumentsResponse:
    try:
        return service.associate_resume(project_id, payload.document_id)
    except (ProjectNotFoundError, ResumeNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.delete(
    "/{project_id}/resumes/{resume_id}",
    response_model=ApplicationProjectDocumentsResponse,
)
def detach_resume(
    project_id: str,
    resume_id: str,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectDocumentsResponse:
    try:
        return service.detach_resume(project_id, resume_id)
    except (ProjectNotFoundError, ResumeNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{project_id}/cover-letters",
    response_model=ApplicationProjectDocumentsResponse,
)
def associate_cover_letter(
    project_id: str,
    payload: ApplicationProjectAssociateRequest,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectDocumentsResponse:
    try:
        return service.associate_cover_letter(project_id, payload.document_id)
    except (ProjectNotFoundError, CoverLetterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.delete(
    "/{project_id}/cover-letters/{cover_letter_id}",
    response_model=ApplicationProjectDocumentsResponse,
)
def detach_cover_letter(
    project_id: str,
    cover_letter_id: str,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectDocumentsResponse:
    try:
        return service.detach_cover_letter(project_id, cover_letter_id)
    except (ProjectNotFoundError, CoverLetterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{project_id}/exports", response_model=list[ExportHistoryItem])
def list_project_exports(
    project_id: str,
    service: ApplicationProjectService = Depends(get_project_service),
) -> list[ExportHistoryItem]:
    try:
        return service.list_project_exports(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{project_id}/export-package",
    response_model=ApplicationProjectExportPackageResponse,
)
def export_project_package(
    project_id: str,
    payload: ApplicationProjectExportPackageRequest | None = None,
    service: ApplicationProjectService = Depends(get_project_service),
) -> ApplicationProjectExportPackageResponse:
    req = payload or ApplicationProjectExportPackageRequest()
    try:
        return service.export_project_package(project_id, req)
    except (ProjectNotFoundError, ResumeNotFoundError, CoverLetterNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (ProjectValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except ExportLocationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except PdfExportError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc
