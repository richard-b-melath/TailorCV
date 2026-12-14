from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.career_vault import DeleteResponse
from app.schemas.templates import (
    TemplateConfig,
    TemplateCustomizationUpdate,
    TemplateDuplicateRequest,
)
from app.services.templates import TemplateConfigService

router = APIRouter(prefix="/templates", tags=["templates"])


def get_template_service(db: Session = Depends(get_db)) -> TemplateConfigService:
    return TemplateConfigService(db)


@router.get("", response_model=list[TemplateConfig])
def list_templates(
    service: TemplateConfigService = Depends(get_template_service),
) -> list[TemplateConfig]:
    return service.list_templates()


@router.get("/{template_id}", response_model=TemplateConfig)
def get_template(
    template_id: str,
    service: TemplateConfigService = Depends(get_template_service),
) -> TemplateConfig:
    try:
        return service.get_template_config(template_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.put("/{template_id}", response_model=TemplateConfig)
def save_template_customization(
    template_id: str,
    payload: TemplateCustomizationUpdate,
    service: TemplateConfigService = Depends(get_template_service),
) -> TemplateConfig:
    try:
        return service.save_template_config(template_id, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post("/{template_id}/duplicate", response_model=TemplateConfig, status_code=status.HTTP_201_CREATED)
def duplicate_template(
    template_id: str,
    payload: TemplateDuplicateRequest,
    service: TemplateConfigService = Depends(get_template_service),
) -> TemplateConfig:
    try:
        return service.duplicate_template(template_id, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post("/{template_id}/reset", response_model=TemplateConfig)
def reset_template_customization(
    template_id: str,
    service: TemplateConfigService = Depends(get_template_service),
) -> TemplateConfig:
    try:
        return service.reset_template_config(template_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.delete("/{template_id}", response_model=DeleteResponse)
def delete_custom_template(
    template_id: str,
    service: TemplateConfigService = Depends(get_template_service),
) -> DeleteResponse:
    try:
        deleted_id = service.delete_custom_template(template_id)
    except ValueError as exc:
        detail = str(exc)
        code = (
            status.HTTP_400_BAD_REQUEST
            if "cannot be deleted" in detail.lower()
            else status.HTTP_404_NOT_FOUND
        )
        raise HTTPException(status_code=code, detail=detail) from exc
    return DeleteResponse(deleted=True, id=deleted_id)
