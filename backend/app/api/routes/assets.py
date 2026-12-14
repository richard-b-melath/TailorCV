from __future__ import annotations

import base64
import binascii

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.assets import (
    AssetDeleteConflict,
    AssetListResponse,
    AssetRead,
    AssetReferencesResponse,
    AssetUpdateRequest,
    AssetUploadBase64Request,
)
from app.schemas.career_vault import DeleteResponse
from app.services.assets import (
    AssetInUseError,
    AssetLibraryService,
    AssetNotFoundError,
    AssetValidationError,
)

router = APIRouter(prefix="/assets", tags=["assets"])


@router.post("", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
async def upload_asset(
    file: UploadFile = File(...),
    category: str = Form("additional_image"),
    name: str | None = Form(None),
    description: str = Form(""),
    db: Session = Depends(get_db),
) -> AssetRead:
    content = await file.read()
    service = AssetLibraryService(db)
    try:
        return service.upload_asset(
            filename=file.filename,
            content=content,
            category=category,
            name=name,
            description=description,
            declared_content_type=file.content_type,
        )
    except AssetValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/base64", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
def upload_asset_base64(
    payload: AssetUploadBase64Request,
    db: Session = Depends(get_db),
) -> AssetRead:
    raw = payload.content_base64.strip()
    declared_type = payload.declared_content_type
    if raw.startswith("data:") and ";base64," in raw:
        header, _, b64_part = raw.partition(";base64,")
        if not declared_type:
            declared_type = header[5:]
        raw = b64_part
    try:
        content = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 payload for uploaded asset.",
        ) from exc
    service = AssetLibraryService(db)
    try:
        return service.upload_asset(
            filename=payload.filename,
            content=content,
            category=payload.category,
            name=payload.name,
            description=payload.description,
            declared_content_type=declared_type,
        )
    except AssetValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("", response_model=AssetListResponse)
def list_assets(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AssetListResponse:
    service = AssetLibraryService(db)
    try:
        return service.list_assets(category=category, q=q)
    except AssetValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{asset_id}", response_model=AssetRead)
def get_asset(asset_id: str, db: Session = Depends(get_db)) -> AssetRead:
    service = AssetLibraryService(db)
    try:
        return service.get_asset(asset_id)
    except AssetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{asset_id}/references", response_model=AssetReferencesResponse)
def get_asset_references(
    asset_id: str, db: Session = Depends(get_db)
) -> AssetReferencesResponse:
    service = AssetLibraryService(db)
    try:
        return service.get_asset_references(asset_id)
    except AssetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{asset_id}/file")
def download_asset_file(asset_id: str, db: Session = Depends(get_db)) -> FileResponse:
    service = AssetLibraryService(db)
    try:
        record, disk_path = service.get_asset_file(asset_id)
    except AssetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AssetValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return FileResponse(
        path=disk_path,
        media_type=record.mime_type,
        filename=record.original_filename,
        content_disposition_type="inline",
    )


@router.patch("/{asset_id}", response_model=AssetRead)
def update_asset(
    asset_id: str,
    payload: AssetUpdateRequest,
    db: Session = Depends(get_db),
) -> AssetRead:
    service = AssetLibraryService(db)
    try:
        return service.update_asset(asset_id, payload)
    except AssetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AssetValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{asset_id}", response_model=DeleteResponse)
def delete_asset(
    asset_id: str,
    force: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> DeleteResponse | JSONResponse:
    service = AssetLibraryService(db)
    try:
        return service.delete_asset(asset_id, force=force)
    except AssetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AssetInUseError as exc:
        conflict = AssetDeleteConflict(
            detail=str(exc),
            asset_id=exc.asset_id,
            references=exc.references,
        )
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=conflict.model_dump(mode="json"),
        )
    except AssetValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
