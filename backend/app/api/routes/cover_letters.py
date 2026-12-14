from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.career_vault import DeleteResponse
from app.schemas.cover_letter import (
    CoverLetterCreate,
    CoverLetterRead,
    CoverLetterRenderedPreview,
    CoverLetterStatus,
    CoverLetterUpdate,
)
from app.services.cover_letter import CoverLetterNotFoundError, CoverLetterService
from app.services.export_manager import build_export_headers
from app.services.export_settings import ExportLocationError
from app.services.pdf_export import PdfExportError

router = APIRouter(prefix="/cover-letters", tags=["cover-letters"])


@router.get("", response_model=list[CoverLetterRead])
def list_cover_letters(
    project_id: str | None = Query(default=None),
    status_filter: CoverLetterStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[CoverLetterRead]:
    return CoverLetterService(db).list_cover_letters(
        project_id=project_id, status=status_filter
    )


@router.post("", response_model=CoverLetterRead, status_code=status.HTTP_201_CREATED)
def create_cover_letter(
    payload: CoverLetterCreate,
    db: Session = Depends(get_db),
) -> CoverLetterRead:
    return CoverLetterService(db).create_cover_letter(payload)


@router.get("/{cover_letter_id}", response_model=CoverLetterRead)
def get_cover_letter(
    cover_letter_id: str,
    db: Session = Depends(get_db),
) -> CoverLetterRead:
    try:
        return CoverLetterService(db).get_cover_letter(cover_letter_id)
    except CoverLetterNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{cover_letter_id}", response_model=CoverLetterRead)
def update_cover_letter(
    cover_letter_id: str,
    payload: CoverLetterUpdate,
    db: Session = Depends(get_db),
) -> CoverLetterRead:
    try:
        return CoverLetterService(db).update_cover_letter(cover_letter_id, payload)
    except CoverLetterNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{cover_letter_id}", response_model=DeleteResponse)
def delete_cover_letter(
    cover_letter_id: str,
    db: Session = Depends(get_db),
) -> DeleteResponse:
    try:
        deleted_id = CoverLetterService(db).delete_cover_letter(cover_letter_id)
    except CoverLetterNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DeleteResponse(deleted=True, id=deleted_id)


@router.get("/{cover_letter_id}/preview", response_model=CoverLetterRenderedPreview)
def preview_cover_letter(
    cover_letter_id: str,
    db: Session = Depends(get_db),
) -> CoverLetterRenderedPreview:
    try:
        return CoverLetterService(db).render_html(cover_letter_id)
    except CoverLetterNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{cover_letter_id}/export/pdf")
def export_cover_letter_pdf(
    cover_letter_id: str,
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> Response:
    try:
        pdf_bytes, item = CoverLetterService(db).export_pdf(
            cover_letter_id, project_id=project_id
        )
    except CoverLetterNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExportLocationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except PdfExportError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers=build_export_headers(item),
    )


@router.post("/{cover_letter_id}/export/docx")
def export_cover_letter_docx(
    cover_letter_id: str,
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> Response:
    try:
        docx_bytes, item = CoverLetterService(db).export_docx(
            cover_letter_id, project_id=project_id
        )
    except CoverLetterNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExportLocationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers=build_export_headers(item),
    )
