from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.settings import (
    ExportLocationRead,
    ExportLocationUpdate,
    OpenExportFolderRequest,
    OpenExportFolderResponse,
)
from app.services.export_settings import ExportLocationError, ExportSettingsService

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/export-location", response_model=ExportLocationRead)
def get_export_location(db: Session = Depends(get_db)) -> ExportLocationRead:
    return ExportSettingsService(db).read_export_location()


@router.put("/export-location", response_model=ExportLocationRead)
def update_export_location(
    payload: ExportLocationUpdate,
    db: Session = Depends(get_db),
) -> ExportLocationRead:
    try:
        return ExportSettingsService(db).set_export_location(payload.export_dir)
    except ExportLocationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/export-location/reset", response_model=ExportLocationRead)
def reset_export_location(db: Session = Depends(get_db)) -> ExportLocationRead:
    try:
        return ExportSettingsService(db).reset_export_location()
    except ExportLocationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/export-location/open", response_model=OpenExportFolderResponse)
def open_export_folder(
    payload: OpenExportFolderRequest | None = None,
    db: Session = Depends(get_db),
) -> OpenExportFolderResponse:
    try:
        opened = ExportSettingsService(db).open_export_folder(
            payload.path if payload else None
        )
        return OpenExportFolderResponse(opened=True, path=str(opened))
    except ExportLocationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
