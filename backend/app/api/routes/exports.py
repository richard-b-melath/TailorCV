from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.exports import ExportDocType, ExportHistoryItem
from app.services.export_manager import ExportManagerService, ExportNotFoundError

router = APIRouter(prefix="/exports", tags=["exports"])


@router.get("", response_model=list[ExportHistoryItem])
def list_all_exports(
    document_id: str | None = Query(default=None),
    document_type: ExportDocType | None = Query(default=None),
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ExportHistoryItem]:
    return ExportManagerService(db).list_exports(
        document_id=document_id,
        document_type=document_type,
        project_id=project_id,
    )


@router.get("/{export_id}", response_model=ExportHistoryItem)
def get_export_metadata(export_id: str, db: Session = Depends(get_db)) -> ExportHistoryItem:
    try:
        return ExportManagerService(db).get_export_item(export_id)
    except ExportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{export_id}/file")
def download_export_file(export_id: str, db: Session = Depends(get_db)) -> FileResponse:
    service = ExportManagerService(db)
    try:
        rec, disk_path = service.get_export_file(export_id)
    except ExportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    media_type = (
        "application/pdf"
        if rec.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return FileResponse(
        path=disk_path,
        media_type=media_type,
        filename=rec.filename,
        content_disposition_type="attachment",
    )
