from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.career_vault import (
    AchievementPayload,
    AchievementRead,
    AdditionalInfoPayload,
    AdditionalInfoRead,
    CareerVaultPopulateRequest,
    CareerVaultPopulateResponse,
    CareerVaultProfile,
    CareerVaultSummary,
    CertificationPayload,
    CertificationRead,
    DeleteResponse,
    EducationPayload,
    EducationRead,
    EmploymentPayload,
    EmploymentRead,
    LanguagePayload,
    LanguageRead,
    PersonalInfoPayload,
    PersonalInfoRead,
    ProfessionalSummaryPayload,
    ProfessionalSummaryRead,
    ProjectPayload,
    ProjectRead,
    ReorderPayload,
    SoftSkillPayload,
    SoftSkillRead,
    TechnicalSkillPayload,
    TechnicalSkillRead,
)
from app.services.career_vault import (
    CareerVaultService,
    VaultNotFoundError,
    VaultValidationError,
    populate_career_vault_two_step,
)

router = APIRouter(prefix="/career-vault", tags=["career-vault"])


def get_vault_service(db: Session = Depends(get_db)) -> CareerVaultService:
    return CareerVaultService(db)


@router.get("", response_model=CareerVaultProfile)
def get_career_vault_profile(
    service: CareerVaultService = Depends(get_vault_service),
) -> CareerVaultProfile:
    return service.get_full_profile()


@router.get("/summary", response_model=CareerVaultSummary)
def get_career_vault_summary(
    service: CareerVaultService = Depends(get_vault_service),
) -> CareerVaultSummary:
    return service.get_summary()


@router.post("/populate", response_model=CareerVaultPopulateResponse)
def populate_career_vault(
    payload: CareerVaultPopulateRequest,
    db: Session = Depends(get_db),
) -> CareerVaultPopulateResponse:
    try:
        return populate_career_vault_two_step(db, payload)
    except VaultValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


def _register_singleton_routes(
    section_slug: str,
    payload_cls: type,
    read_cls: type,
) -> None:
    def get_singleton(service: CareerVaultService = Depends(get_vault_service)):
        return service.get_singleton(section_slug)

    def create_singleton(
        payload,
        service: CareerVaultService = Depends(get_vault_service),
    ):
        return service.upsert_singleton(section_slug, payload)

    create_singleton.__annotations__["payload"] = payload_cls

    def update_singleton(
        payload,
        service: CareerVaultService = Depends(get_vault_service),
    ):
        return service.upsert_singleton(section_slug, payload)

    update_singleton.__annotations__["payload"] = payload_cls

    def delete_singleton(
        service: CareerVaultService = Depends(get_vault_service),
    ) -> DeleteResponse:
        try:
            deleted_id = service.delete_singleton(section_slug)
        except VaultNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        return DeleteResponse(deleted=True, id=deleted_id)

    router.get(f"/{section_slug}", response_model=read_cls | None)(get_singleton)
    router.post(
        f"/{section_slug}",
        response_model=read_cls,
        status_code=status.HTTP_201_CREATED,
    )(create_singleton)
    router.put(f"/{section_slug}", response_model=read_cls)(update_singleton)
    router.delete(f"/{section_slug}", response_model=DeleteResponse)(delete_singleton)


def _register_list_routes(
    section_slug: str,
    payload_cls: type,
    read_cls: type,
) -> None:
    def list_entries(service: CareerVaultService = Depends(get_vault_service)):
        return service.list_entries(section_slug)

    def create_entry(
        payload,
        service: CareerVaultService = Depends(get_vault_service),
    ):
        return service.create_entry(section_slug, payload)

    create_entry.__annotations__["payload"] = payload_cls

    def reorder_entries(
        payload: ReorderPayload,
        service: CareerVaultService = Depends(get_vault_service),
    ):
        try:
            return service.reorder_entries(section_slug, payload.ids)
        except VaultValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

    def update_entry(
        entry_id: str,
        payload,
        service: CareerVaultService = Depends(get_vault_service),
    ):
        try:
            return service.update_entry(section_slug, entry_id, payload)
        except VaultNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    update_entry.__annotations__["payload"] = payload_cls

    def delete_entry(
        entry_id: str,
        service: CareerVaultService = Depends(get_vault_service),
    ) -> DeleteResponse:
        try:
            deleted_id = service.delete_entry(section_slug, entry_id)
        except VaultNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        return DeleteResponse(deleted=True, id=deleted_id)

    router.get(f"/{section_slug}", response_model=list[read_cls])(list_entries)  # type: ignore[valid-type]
    router.post(
        f"/{section_slug}",
        response_model=read_cls,
        status_code=status.HTTP_201_CREATED,
    )(create_entry)
    router.put(f"/{section_slug}/reorder", response_model=list[read_cls])(reorder_entries)  # type: ignore[valid-type]
    router.put(f"/{section_slug}/{{entry_id}}", response_model=read_cls)(update_entry)
    router.delete(f"/{section_slug}/{{entry_id}}", response_model=DeleteResponse)(delete_entry)


_register_singleton_routes("personal-info", PersonalInfoPayload, PersonalInfoRead)
_register_singleton_routes(
    "professional-summary", ProfessionalSummaryPayload, ProfessionalSummaryRead
)
_register_singleton_routes("additional-info", AdditionalInfoPayload, AdditionalInfoRead)

_register_list_routes("employments", EmploymentPayload, EmploymentRead)
_register_list_routes("educations", EducationPayload, EducationRead)
_register_list_routes("technical-skills", TechnicalSkillPayload, TechnicalSkillRead)
_register_list_routes("soft-skills", SoftSkillPayload, SoftSkillRead)
_register_list_routes("projects", ProjectPayload, ProjectRead)
_register_list_routes("certifications", CertificationPayload, CertificationRead)
_register_list_routes("languages", LanguagePayload, LanguageRead)
_register_list_routes("achievements", AchievementPayload, AchievementRead)
