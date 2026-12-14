from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, status
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.career_vault import DeleteResponse
from app.schemas.exports import (
    CreateVersionSnapshotRequest,
    ExportHistoryItem,
    RestoreVersionResponse,
    ResumeVersionDetail,
    ResumeVersionSummary,
)
from app.schemas.resume_document import (
    AddContentBlockRequest,
    AddSectionRequest,
    CURRENT_SCHEMA_VERSION,
    CreateResumeRequest,
    DocumentLayoutConfig,
    DuplicateResumeRequest,
    ElementStylePatch,
    PageConfiguration,
    ReorderBlocksRequest,
    ReorderSectionsRequest,
    ResumeDocument,
    ResumeMigrationResult,
    ResumeStatus,
    ResumeSummaryItem,
    ResumeTemplateOptions,
    UpdateContentBlockRequest,
    UpdateResumeRequest,
    UpdateSectionRequest,
)
from app.schemas.templates import RenderedResumePreview, TemplateConfig
from app.services.assets import AssetLibraryService
from app.services.export_manager import build_export_headers
from app.services.export_settings import ExportLocationError
from app.services.pdf_export import PdfExportError
from app.services.resume_document import (
    ResumeDocumentService,
    ResumeNotFoundError,
    ResumeValidationError,
    ResumeVersionConflictError,
)
from app.services.resume_migrations import (
    ResumeSchemaMigrationError,
    migrate_resume_dict,
)
from app.services.resume_renderer import ResumeHtmlRenderer
from app.services.templates import TemplateConfigService

router = APIRouter(prefix="/resumes", tags=["resumes"])


def get_resume_service(db: Session = Depends(get_db)) -> ResumeDocumentService:
    return ResumeDocumentService(db)


@router.get("/schema", tags=["resumes"])
def get_resume_json_schema() -> dict[str, Any]:
    """Expose the canonical JSON Schema for external inspection and future MCP tooling."""
    return {
        "schema_version": CURRENT_SCHEMA_VERSION,
        "json_schema": ResumeDocument.model_json_schema(),
    }


@router.post("/migrate", response_model=ResumeMigrationResult)
def validate_and_migrate_resume(
    raw_document: dict[str, Any] = Body(...),
) -> ResumeMigrationResult:
    """Validate and migrate an arbitrary resume JSON payload to the current schema."""
    try:
        doc, applied_steps, initial_version = migrate_resume_dict(raw_document)
    except (ResumeSchemaMigrationError, ValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    return ResumeMigrationResult(
        from_version=initial_version,
        to_version=doc.schema_version,
        applied_steps=applied_steps,
        document=doc,
    )


def _resolve_expected_version(
    expected_version: int | None, if_match: str | None
) -> int | None:
    if expected_version is not None:
        return expected_version
    if if_match:
        cleaned = if_match.strip().strip('"').lstrip("vV")
        if cleaned.isdigit():
            return int(cleaned)
    return None


def _conflict_response(exc: ResumeVersionConflictError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "detail": str(exc),
            "resume_id": exc.resume_id,
            "expected_version": exc.expected_version,
            "current_version": exc.current_version,
        },
    )


@router.get("", response_model=list[ResumeSummaryItem])
def list_resumes(
    project_id: str | None = Query(default=None),
    status_filter: ResumeStatus | None = Query(default=None, alias="status"),
    service: ResumeDocumentService = Depends(get_resume_service),
) -> list[ResumeSummaryItem]:
    return service.list_resumes(project_id=project_id, status=status_filter)


@router.post("", response_model=ResumeDocument, status_code=status.HTTP_201_CREATED)
def create_resume(
    payload: CreateResumeRequest,
    service: ResumeDocumentService = Depends(get_resume_service),
) -> ResumeDocument:
    return service.create_resume(payload)


@router.get("/{resume_id}", response_model=ResumeDocument)
def get_resume(
    resume_id: str,
    service: ResumeDocumentService = Depends(get_resume_service),
) -> ResumeDocument:
    try:
        return service.get_resume(resume_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{resume_id}", response_model=ResumeDocument)
def update_resume(
    resume_id: str,
    payload: UpdateResumeRequest,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.update_resume(
            resume_id, payload, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.post("/{resume_id}/archive", response_model=ResumeDocument)
def archive_resume(
    resume_id: str,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.archive_resume(resume_id, expected_document_version=resolved_expected)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.delete("/{resume_id}", response_model=DeleteResponse)
def delete_resume(
    resume_id: str,
    service: ResumeDocumentService = Depends(get_resume_service),
) -> DeleteResponse:
    try:
        deleted_id = service.delete_resume(resume_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DeleteResponse(deleted=True, id=deleted_id)


@router.post(
    "/{resume_id}/duplicate",
    response_model=ResumeDocument,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_resume(
    resume_id: str,
    payload: DuplicateResumeRequest | None = None,
    service: ResumeDocumentService = Depends(get_resume_service),
) -> ResumeDocument:
    try:
        return service.duplicate_resume(resume_id, payload)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


class RenderPreviewRequest(BaseModel):
    document: ResumeDocument
    template_config: TemplateConfig | None = None


@router.post("/render-preview", response_model=RenderedResumePreview)
def render_ad_hoc_preview(
    payload: RenderPreviewRequest,
    db: Session = Depends(get_db),
) -> RenderedResumePreview:
    """Render an arbitrary validated ResumeDocument using the unified HTML/CSS renderer."""
    tpl_cfg = payload.template_config or TemplateConfigService(db).get_template_config(
        payload.document.template
    )
    renderer = ResumeHtmlRenderer()
    asset_ids = renderer.collect_asset_ids(payload.document, tpl_cfg)
    asset_data_urls = AssetLibraryService(db).build_image_data_url_map(asset_ids)
    vault_name, vault_role, _ = ResumeDocumentService(db).resolve_vault_identity()
    return renderer.render(
        payload.document,
        tpl_cfg,
        asset_data_urls=asset_data_urls,
        fallback_candidate_name=vault_name,
        fallback_role=vault_role,
    )


@router.get("/{resume_id}/preview", response_model=RenderedResumePreview)
def preview_resume(
    resume_id: str,
    template: str | None = Query(default=None),
    service: ResumeDocumentService = Depends(get_resume_service),
) -> RenderedResumePreview:
    try:
        return service.render_preview(resume_id, template_override=template)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get("/{resume_id}/render", response_class=HTMLResponse)
def render_resume_html(
    resume_id: str,
    template: str | None = Query(default=None),
    service: ResumeDocumentService = Depends(get_resume_service),
) -> HTMLResponse:
    """Return standalone HTML+CSS document for Playwright PDF export and direct inspection."""
    try:
        rendered = service.render_preview(resume_id, template_override=template)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    return HTMLResponse(content=rendered.full_html)


@router.get("/{resume_id}/versions", response_model=list[ResumeVersionSummary])
def list_resume_versions(
    resume_id: str,
    service: ResumeDocumentService = Depends(get_resume_service),
) -> list[ResumeVersionSummary]:
    try:
        return service.list_versions(resume_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{resume_id}/versions",
    response_model=ResumeVersionSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_resume_snapshot(
    resume_id: str,
    payload: CreateVersionSnapshotRequest | None = None,
    service: ResumeDocumentService = Depends(get_resume_service),
) -> ResumeVersionSummary:
    try:
        return service.create_version_snapshot(
            resume_id, label=(payload.label if payload else "")
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{resume_id}/versions/{version_id}", response_model=ResumeVersionDetail)
def get_resume_version_detail(
    resume_id: str,
    version_id: str,
    service: ResumeDocumentService = Depends(get_resume_service),
) -> ResumeVersionDetail:
    try:
        return service.get_version_detail(resume_id, version_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{resume_id}/versions/{version_id}/restore",
    response_model=RestoreVersionResponse,
)
def restore_resume_version(
    resume_id: str,
    version_id: str,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.restore_version(
            resume_id, version_id, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.get("/{resume_id}/exports", response_model=list[ExportHistoryItem])
def list_resume_exports(
    resume_id: str,
    service: ResumeDocumentService = Depends(get_resume_service),
) -> list[ExportHistoryItem]:
    try:
        return service.list_exports(resume_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{resume_id}/export/pdf")
def export_resume_pdf(
    resume_id: str,
    template: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    service: ResumeDocumentService = Depends(get_resume_service),
) -> Response:
    try:
        pdf_bytes, item = service.export_pdf(
            resume_id, template_override=template, project_id=project_id
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExportLocationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except PdfExportError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers=build_export_headers(item),
    )


@router.post("/{resume_id}/export/docx")
def export_resume_docx(
    resume_id: str,
    template: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    service: ResumeDocumentService = Depends(get_resume_service),
) -> Response:
    try:
        docx_bytes, item = service.export_docx(
            resume_id, template_override=template, project_id=project_id
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExportLocationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers=build_export_headers(item),
    )


@router.put("/{resume_id}/document", response_model=ResumeDocument)
def replace_resume_document(
    resume_id: str,
    payload: ResumeDocument,
    save_mode: Literal["manual", "autosave"] = Query(default="manual"),
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.replace_document(
            resume_id,
            payload,
            save_mode=save_mode,
            expected_document_version=resolved_expected,
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)
    except ResumeValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.put("/{resume_id}/page-config", response_model=ResumeDocument)
def update_page_configuration(
    resume_id: str,
    payload: PageConfiguration,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.update_page_configuration(
            resume_id, payload, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.put("/{resume_id}/template-options", response_model=ResumeDocument)
def update_template_options(
    resume_id: str,
    payload: ResumeTemplateOptions,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.update_template_options(
            resume_id, payload, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.put("/{resume_id}/layout-config", response_model=ResumeDocument)
def update_layout_config(
    resume_id: str,
    payload: DocumentLayoutConfig,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.update_layout_config(
            resume_id, payload, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.post(
    "/{resume_id}/sections",
    response_model=ResumeDocument,
    status_code=status.HTTP_201_CREATED,
)
def add_section(
    resume_id: str,
    payload: AddSectionRequest,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.add_section(
            resume_id, payload, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.put("/{resume_id}/sections/reorder", response_model=ResumeDocument)
def reorder_sections(
    resume_id: str,
    payload: ReorderSectionsRequest,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.reorder_sections(
            resume_id, payload.section_ids, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)
    except ResumeValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.patch("/{resume_id}/sections/{section_id}", response_model=ResumeDocument)
def update_section(
    resume_id: str,
    section_id: str,
    payload: UpdateSectionRequest,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.update_section(
            resume_id, section_id, payload, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.delete("/{resume_id}/sections/{section_id}", response_model=ResumeDocument)
def delete_section(
    resume_id: str,
    section_id: str,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.delete_section(
            resume_id, section_id, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.post(
    "/{resume_id}/sections/{section_id}/blocks",
    response_model=ResumeDocument,
    status_code=status.HTTP_201_CREATED,
)
def add_content_block(
    resume_id: str,
    section_id: str,
    payload: AddContentBlockRequest,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.add_content_block(
            resume_id, section_id, payload, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.put("/{resume_id}/sections/{section_id}/blocks/reorder", response_model=ResumeDocument)
def reorder_content_blocks(
    resume_id: str,
    section_id: str,
    payload: ReorderBlocksRequest,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.reorder_content_blocks(
            resume_id,
            section_id,
            payload.element_ids,
            expected_document_version=resolved_expected,
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)
    except ResumeValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.patch(
    "/{resume_id}/sections/{section_id}/blocks/{element_id}",
    response_model=ResumeDocument,
)
def update_content_block(
    resume_id: str,
    section_id: str,
    element_id: str,
    payload: UpdateContentBlockRequest,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.update_content_block(
            resume_id,
            section_id,
            element_id,
            payload,
            expected_document_version=resolved_expected,
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.patch(
    "/{resume_id}/sections/{section_id}/blocks/{element_id}/style",
    response_model=ResumeDocument,
)
def update_element_styling(
    resume_id: str,
    section_id: str,
    element_id: str,
    payload: ElementStylePatch,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.update_element_styling(
            resume_id,
            section_id,
            element_id,
            payload,
            expected_document_version=resolved_expected,
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.post(
    "/{resume_id}/sections/{section_id}/blocks/{element_id}/duplicate",
    response_model=ResumeDocument,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_content_block(
    resume_id: str,
    section_id: str,
    element_id: str,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.duplicate_content_block(
            resume_id, section_id, element_id, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)


@router.delete(
    "/{resume_id}/sections/{section_id}/blocks/{element_id}",
    response_model=ResumeDocument,
)
def delete_content_block(
    resume_id: str,
    section_id: str,
    element_id: str,
    expected_version: int | None = Query(default=None, ge=1),
    if_match: str | None = Header(default=None, alias="If-Match"),
    service: ResumeDocumentService = Depends(get_resume_service),
):
    resolved_expected = _resolve_expected_version(expected_version, if_match)
    try:
        return service.delete_content_block(
            resume_id, section_id, element_id, expected_document_version=resolved_expected
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ResumeVersionConflictError as exc:
        return _conflict_response(exc)
