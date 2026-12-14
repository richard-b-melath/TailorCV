from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.backup import BackupRestoreSummary
from app.services.backup import BackupValidationError, LocalBackupService

router = APIRouter(prefix="/backup", tags=["backup"])


@router.get("/export")
def export_full_backup(db: Session = Depends(get_db)) -> Response:
    zip_bytes, filename = LocalBackupService(db).export_backup_zip()
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/restore", response_model=BackupRestoreSummary)
async def restore_full_backup(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> BackupRestoreSummary:
    content = await file.read()
    try:
        return LocalBackupService(db).restore_backup_zip(content)
    except BackupValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
