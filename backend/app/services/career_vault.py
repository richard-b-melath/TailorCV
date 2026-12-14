from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import threading
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.events import publish_change_event

from app.db.models import (
    CareerAchievement,
    CareerAdditionalInfo,
    CareerCertification,
    CareerEducation,
    CareerEmployment,
    CareerLanguage,
    CareerPersonalInfo,
    CareerProfessionalSummary,
    CareerProject,
    CareerSoftSkill,
    CareerTechnicalSkill,
)
from app.schemas.career_vault import (
    AchievementPayload,
    AchievementRead,
    AdditionalInfoPayload,
    AdditionalInfoRead,
    CareerVaultPopulateChangeItem,
    CareerVaultPopulateData,
    CareerVaultPopulateRequest,
    CareerVaultPopulateResponse,
    CareerVaultProfile,
    CareerVaultSummary,
    CertificationPayload,
    CertificationRead,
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
    SoftSkillPayload,
    SoftSkillRead,
    TechnicalSkillPayload,
    TechnicalSkillRead,
)

ModelT = TypeVar("ModelT")
ReadT = TypeVar("ReadT", bound=BaseModel)


class VaultNotFoundError(LookupError):
    """Raised when a Career Vault entry cannot be found."""


class VaultValidationError(ValueError):
    """Raised when a Career Vault operation fails semantic validation (e.g. reorder)."""


@dataclass(frozen=True)
class SingletonSpec:
    model: type[Any]
    payload_schema: type[BaseModel]
    read_schema: type[BaseModel]
    label: str


@dataclass(frozen=True)
class ListSectionSpec:
    model: type[Any]
    payload_schema: type[BaseModel]
    read_schema: type[BaseModel]
    label: str


SINGLETON_SECTIONS: dict[str, SingletonSpec] = {
    "personal-info": SingletonSpec(
        model=CareerPersonalInfo,
        payload_schema=PersonalInfoPayload,
        read_schema=PersonalInfoRead,
        label="Personal information",
    ),
    "professional-summary": SingletonSpec(
        model=CareerProfessionalSummary,
        payload_schema=ProfessionalSummaryPayload,
        read_schema=ProfessionalSummaryRead,
        label="Professional summary",
    ),
    "additional-info": SingletonSpec(
        model=CareerAdditionalInfo,
        payload_schema=AdditionalInfoPayload,
        read_schema=AdditionalInfoRead,
        label="Additional information",
    ),
}

LIST_SECTIONS: dict[str, ListSectionSpec] = {
    "employments": ListSectionSpec(
        model=CareerEmployment,
        payload_schema=EmploymentPayload,
        read_schema=EmploymentRead,
        label="Employment entry",
    ),
    "educations": ListSectionSpec(
        model=CareerEducation,
        payload_schema=EducationPayload,
        read_schema=EducationRead,
        label="Education entry",
    ),
    "technical-skills": ListSectionSpec(
        model=CareerTechnicalSkill,
        payload_schema=TechnicalSkillPayload,
        read_schema=TechnicalSkillRead,
        label="Technical skill",
    ),
    "soft-skills": ListSectionSpec(
        model=CareerSoftSkill,
        payload_schema=SoftSkillPayload,
        read_schema=SoftSkillRead,
        label="Soft skill",
    ),
    "projects": ListSectionSpec(
        model=CareerProject,
        payload_schema=ProjectPayload,
        read_schema=ProjectRead,
        label="Project",
    ),
    "certifications": ListSectionSpec(
        model=CareerCertification,
        payload_schema=CertificationPayload,
        read_schema=CertificationRead,
        label="Certification",
    ),
    "languages": ListSectionSpec(
        model=CareerLanguage,
        payload_schema=LanguagePayload,
        read_schema=LanguageRead,
        label="Language",
    ),
    "achievements": ListSectionSpec(
        model=CareerAchievement,
        payload_schema=AchievementPayload,
        read_schema=AchievementRead,
        label="Achievement",
    ),
}


class CareerVaultService:
    """Reusable local service for reading, mutating, and exporting the Career Vault.

    Designed for direct reuse by FastAPI routes, future resume generators, and future
    MCP integrations without tying career data to any specific resume document.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Singleton section operations
    # ------------------------------------------------------------------
    def get_singleton(self, section: str) -> BaseModel | None:
        spec = SINGLETON_SECTIONS[section]
        row = self.db.scalar(select(spec.model).limit(1))
        if row is None:
            return None
        return spec.read_schema.model_validate(row)

    def upsert_singleton(self, section: str, payload: BaseModel) -> BaseModel:
        spec = SINGLETON_SECTIONS[section]
        data = payload.model_dump()
        row = self.db.scalar(select(spec.model).limit(1))
        if row is None:
            row = spec.model(**data)
            self.db.add(row)
        else:
            for field, value in data.items():
                setattr(row, field, value)
        self.db.commit()
        self.db.refresh(row)
        publish_change_event("career_vault", "updated", section)
        return spec.read_schema.model_validate(row)

    def delete_singleton(self, section: str) -> str:
        spec = SINGLETON_SECTIONS[section]
        row = self.db.scalar(select(spec.model).limit(1))
        if row is None:
            raise VaultNotFoundError(f"{spec.label} is not set.")
        deleted_id = row.id
        self.db.delete(row)
        self.db.commit()
        publish_change_event("career_vault", "deleted", section)
        return deleted_id

    # ------------------------------------------------------------------
    # List section operations (ordered CRUD + reorder)
    # ------------------------------------------------------------------
    def list_entries(self, section: str) -> list[BaseModel]:
        spec = LIST_SECTIONS[section]
        rows = self.db.scalars(
            select(spec.model).order_by(spec.model.display_order.asc(), spec.model.created_at.asc())
        ).all()
        return [spec.read_schema.model_validate(row) for row in rows]

    def create_entry(self, section: str, payload: BaseModel) -> BaseModel:
        spec = LIST_SECTIONS[section]
        max_order = self.db.scalar(select(func.max(spec.model.display_order)))
        next_order = 0 if max_order is None else int(max_order) + 1
        row = spec.model(**payload.model_dump(), display_order=next_order)
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        publish_change_event("career_vault", "created", f"{section}:{row.id}")
        return spec.read_schema.model_validate(row)

    def update_entry(self, section: str, entry_id: str, payload: BaseModel) -> BaseModel:
        spec = LIST_SECTIONS[section]
        row = self.db.get(spec.model, entry_id)
        if row is None:
            raise VaultNotFoundError(f"{spec.label} '{entry_id}' not found.")
        for field, value in payload.model_dump().items():
            setattr(row, field, value)
        self.db.commit()
        self.db.refresh(row)
        publish_change_event("career_vault", "updated", f"{section}:{row.id}")
        return spec.read_schema.model_validate(row)

    def delete_entry(self, section: str, entry_id: str) -> str:
        spec = LIST_SECTIONS[section]
        row = self.db.get(spec.model, entry_id)
        if row is None:
            raise VaultNotFoundError(f"{spec.label} '{entry_id}' not found.")
        self.db.delete(row)
        self.db.flush()
        remaining = self.db.scalars(
            select(spec.model).order_by(spec.model.display_order.asc(), spec.model.created_at.asc())
        ).all()
        for idx, item in enumerate(remaining):
            item.display_order = idx
        self.db.commit()
        publish_change_event("career_vault", "deleted", f"{section}:{entry_id}")
        return entry_id

    def reorder_entries(self, section: str, ordered_ids: list[str]) -> list[BaseModel]:
        spec = LIST_SECTIONS[section]
        rows = self.db.scalars(select(spec.model)).all()
        by_id = {row.id: row for row in rows}
        if set(ordered_ids) != set(by_id.keys()):
            raise VaultValidationError(
                f"Reorder IDs must match all existing {spec.label.lower()} records."
            )
        for idx, entry_id in enumerate(ordered_ids):
            by_id[entry_id].display_order = idx
        self.db.commit()
        publish_change_event("career_vault", "reordered", section)
        return self.list_entries(section)

    # ------------------------------------------------------------------
    # Whole-profile & summary accessors (for UI, resume builder, MCP)
    # ------------------------------------------------------------------
    def get_summary(self) -> CareerVaultSummary:
        personal_present = self.db.scalar(select(CareerPersonalInfo.id).limit(1)) is not None
        summary_present = (
            self.db.scalar(select(CareerProfessionalSummary.id).limit(1)) is not None
        )
        additional_present = self.db.scalar(select(CareerAdditionalInfo.id).limit(1)) is not None

        counts = {
            key: int(self.db.scalar(select(func.count()).select_from(spec.model)) or 0)
            for key, spec in LIST_SECTIONS.items()
        }
        populated = sum([personal_present, summary_present, additional_present]) + sum(
            1 for count in counts.values() if count > 0
        )

        return CareerVaultSummary(
            personal_info_present=personal_present,
            professional_summary_present=summary_present,
            additional_info_present=additional_present,
            counts=counts,
            populated_sections=populated,
            total_sections=11,
        )

    def get_full_profile(self) -> CareerVaultProfile:
        return CareerVaultProfile(
            personal_info=self.get_singleton("personal-info"),  # type: ignore[arg-type]
            professional_summary=self.get_singleton("professional-summary"),  # type: ignore[arg-type]
            employment_history=self.list_entries("employments"),  # type: ignore[arg-type]
            education=self.list_entries("educations"),  # type: ignore[arg-type]
            technical_skills=self.list_entries("technical-skills"),  # type: ignore[arg-type]
            soft_skills=self.list_entries("soft-skills"),  # type: ignore[arg-type]
            projects=self.list_entries("projects"),  # type: ignore[arg-type]
            certifications=self.list_entries("certifications"),  # type: ignore[arg-type]
            languages=self.list_entries("languages"),  # type: ignore[arg-type]
            achievements=self.list_entries("achievements"),  # type: ignore[arg-type]
            additional_info=self.get_singleton("additional-info"),  # type: ignore[arg-type]
            summary=self.get_summary(),
        )


# ------------------------------------------------------------------
# Two-Step Preview Token Registry (process-local, short TTL)
# ------------------------------------------------------------------
_PREVIEW_LOCK = threading.Lock()
_PENDING_PREVIEWS: dict[str, tuple[str, float]] = {}
_PREVIEW_TTL_SECONDS = 1800.0  # 30 minutes


def _prune_expired_previews(now: float) -> None:
    expired = [k for k, (_, exp) in _PENDING_PREVIEWS.items() if exp < now]
    for k in expired:
        _PENDING_PREVIEWS.pop(k, None)


def _norm_key_part(val: Any) -> str:
    return str(val or "").strip().lower()


def _collection_semantic_key(section_slug: str, data: dict[str, Any]) -> tuple[str, ...]:
    if section_slug == "employments":
        return (
            _norm_key_part(data.get("employer")),
            _norm_key_part(data.get("position")),
            _norm_key_part(data.get("start_date")),
        )
    if section_slug == "educations":
        return (
            _norm_key_part(data.get("institution")),
            _norm_key_part(data.get("degree")),
            _norm_key_part(data.get("field_of_study")),
            _norm_key_part(data.get("start_date")),
        )
    if section_slug == "technical-skills":
        return (_norm_key_part(data.get("name")), _norm_key_part(data.get("category")))
    if section_slug == "soft-skills":
        return (_norm_key_part(data.get("name")),)
    if section_slug == "projects":
        return (_norm_key_part(data.get("name")),)
    if section_slug == "certifications":
        return (_norm_key_part(data.get("name")), _norm_key_part(data.get("issuer")))
    if section_slug == "languages":
        return (_norm_key_part(data.get("language")),)
    if section_slug == "achievements":
        return (_norm_key_part(data.get("title")), _norm_key_part(data.get("issuer")))
    return (json.dumps(data, sort_keys=True),)


def _item_summary_label(section_slug: str, data: dict[str, Any]) -> str:
    if section_slug == "personal-info":
        return f"{data.get('first_name', '')} {data.get('last_name', '')}".strip() or "Personal info"
    if section_slug == "professional-summary":
        return str(data.get("headline") or "Professional summary")[:80]
    if section_slug == "additional-info":
        return "Additional info"
    if section_slug == "employments":
        return f"{data.get('position', '')} @ {data.get('employer', '')}".strip()
    if section_slug == "educations":
        return f"{data.get('degree', '')} in {data.get('field_of_study', '')} ({data.get('institution', '')})".strip()
    if section_slug in {"technical-skills", "soft-skills", "projects", "certifications"}:
        return str(data.get("name") or section_slug)
    if section_slug == "languages":
        return f"{data.get('language', '')} ({data.get('proficiency_level', '')})".strip()
    if section_slug == "achievements":
        return str(data.get("title") or section_slug)
    return section_slug


def _missing_or_uncertain_for_item(section_slug: str, data: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    if section_slug == "personal-info":
        for f in ("phone", "city", "country", "professional_title"):
            if not str(data.get(f) or "").strip():
                missing.append(f)
    elif section_slug == "professional-summary":
        if data.get("years_of_experience") is None:
            missing.append("years_of_experience")
        if not data.get("core_strengths"):
            missing.append("core_strengths")
    elif section_slug == "employments":
        if not data.get("is_current") and not data.get("end_date"):
            missing.append("end_date")
        if not data.get("technologies"):
            missing.append("technologies")
    elif section_slug == "educations":
        if not data.get("is_current") and not data.get("end_date"):
            missing.append("end_date")
        if not str(data.get("grade") or "").strip():
            missing.append("grade")
    elif section_slug == "projects":
        if not data.get("technologies"):
            missing.append("technologies")
    elif section_slug == "certifications":
        if not str(data.get("issue_date") or "").strip():
            missing.append("issue_date")
    return missing


SINGLETON_DATA_FIELD_MAP: tuple[tuple[str, str], ...] = (
    ("personal_info", "personal-info"),
    ("professional_summary", "professional-summary"),
    ("additional_info", "additional-info"),
)

LIST_DATA_FIELD_MAP: tuple[tuple[str, str], ...] = (
    ("employment_history", "employments"),
    ("education", "educations"),
    ("technical_skills", "technical-skills"),
    ("soft_skills", "soft-skills"),
    ("projects", "projects"),
    ("certifications", "certifications"),
    ("languages", "languages"),
    ("achievements", "achievements"),
)


def _format_validation_error(exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", []))
        msg = err.get("msg", "Invalid value")
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "; ".join(parts)


def populate_career_vault_two_step(
    db: Session, request: CareerVaultPopulateRequest
) -> CareerVaultPopulateResponse:
    """Preview or atomically apply multi-section Career Vault population with rollback safety."""
    service = CareerVaultService(db)
    data = request.data

    to_create: list[CareerVaultPopulateChangeItem] = []
    to_update: list[CareerVaultPopulateChangeItem] = []
    unchanged: list[CareerVaultPopulateChangeItem] = []
    duplicates_skipped: list[CareerVaultPopulateChangeItem] = []
    validation_errors: list[CareerVaultPopulateChangeItem] = []
    missing_or_uncertain: list[dict[str, Any]] = []

    planned_singleton_writes: list[tuple[str, str, BaseModel, Any]] = []
    planned_list_creates: list[tuple[str, BaseModel]] = []
    planned_list_updates: list[tuple[str, Any, BaseModel]] = []

    # 1. Inspect & validate singleton sections
    for data_attr, slug in SINGLETON_DATA_FIELD_MAP:
        raw_item = getattr(data, data_attr)
        if raw_item is None:
            continue
        spec = SINGLETON_SECTIONS[slug]
        existing_row = db.scalar(select(spec.model).limit(1))
        merged_dict = dict(raw_item)
        requested_id = merged_dict.pop("id", None)

        if existing_row is not None:
            if requested_id is not None and requested_id != existing_row.id:
                validation_errors.append(
                    CareerVaultPopulateChangeItem(
                        section=slug,
                        action="error",
                        existing_id=existing_row.id,
                        summary=_item_summary_label(slug, merged_dict),
                        error=(
                            f"Singleton {slug} already exists with id '{existing_row.id}'; "
                            f"cannot match supplied id '{requested_id}'."
                        ),
                    )
                )
                continue

            existing_data = spec.payload_schema.model_validate(existing_row).model_dump()
            candidate_merged = {**existing_data, **merged_dict}
            try:
                validated = spec.payload_schema.model_validate(candidate_merged)
            except ValidationError as exc:
                validation_errors.append(
                    CareerVaultPopulateChangeItem(
                        section=slug,
                        action="error",
                        existing_id=existing_row.id,
                        summary=_item_summary_label(slug, candidate_merged),
                        error=_format_validation_error(exc),
                    )
                )
                continue

            validated_dict = validated.model_dump()
            changed = [k for k, v in validated_dict.items() if existing_data.get(k) != v]
            uncertain = _missing_or_uncertain_for_item(slug, validated_dict)
            if uncertain:
                missing_or_uncertain.append(
                    {"section": slug, "existing_id": existing_row.id, "fields": uncertain}
                )

            if not changed:
                unchanged.append(
                    CareerVaultPopulateChangeItem(
                        section=slug,
                        action="unchanged",
                        existing_id=existing_row.id,
                        summary=_item_summary_label(slug, validated_dict),
                        missing_or_uncertain_fields=uncertain,
                    )
                )
            elif not request.update_existing_singletons and requested_id != existing_row.id:
                duplicates_skipped.append(
                    CareerVaultPopulateChangeItem(
                        section=slug,
                        action="duplicate_skipped",
                        existing_id=existing_row.id,
                        summary=_item_summary_label(slug, existing_data),
                        changed_fields=changed,
                        missing_or_uncertain_fields=uncertain,
                        error=(
                            f"Existing {slug} preserved (id '{existing_row.id}'). "
                            "Set update_existing_singletons=true or include matching id to update."
                        ),
                    )
                )
            else:
                to_update.append(
                    CareerVaultPopulateChangeItem(
                        section=slug,
                        action="update",
                        existing_id=existing_row.id,
                        summary=_item_summary_label(slug, validated_dict),
                        changed_fields=changed,
                        missing_or_uncertain_fields=uncertain,
                    )
                )
                planned_singleton_writes.append(("update", slug, validated, existing_row))
        else:
            try:
                validated = spec.payload_schema.model_validate(merged_dict)
            except ValidationError as exc:
                validation_errors.append(
                    CareerVaultPopulateChangeItem(
                        section=slug,
                        action="error",
                        summary=_item_summary_label(slug, merged_dict),
                        error=_format_validation_error(exc),
                    )
                )
                continue

            validated_dict = validated.model_dump()
            uncertain = _missing_or_uncertain_for_item(slug, validated_dict)
            if uncertain:
                missing_or_uncertain.append({"section": slug, "fields": uncertain})
            to_create.append(
                CareerVaultPopulateChangeItem(
                    section=slug,
                    action="create",
                    summary=_item_summary_label(slug, validated_dict),
                    missing_or_uncertain_fields=uncertain,
                )
            )
            planned_singleton_writes.append(("create", slug, validated, None))

    # 2. Inspect & validate collection sections
    for data_attr, slug in LIST_DATA_FIELD_MAP:
        raw_items = getattr(data, data_attr)
        if raw_items is None:
            continue
        spec = LIST_SECTIONS[slug]
        existing_rows = list(
            db.scalars(
                select(spec.model).order_by(spec.model.display_order.asc(), spec.model.created_at.asc())
            ).all()
        )
        by_id = {row.id: row for row in existing_rows}
        by_semantic: dict[tuple[str, ...], Any] = {}
        for row in existing_rows:
            row_dict = spec.payload_schema.model_validate(row).model_dump()
            by_semantic[_collection_semantic_key(slug, row_dict)] = row
        seen_batch_keys: set[tuple[str, ...]] = set()

        for raw_entry in raw_items:
            entry_dict = dict(raw_entry)
            raw_id = entry_dict.pop("id", None)
            entry_id = raw_id.strip() if isinstance(raw_id, str) and raw_id.strip() else None

            if entry_id is not None:
                existing_row = by_id.get(entry_id)
                if existing_row is None:
                    validation_errors.append(
                        CareerVaultPopulateChangeItem(
                            section=slug,
                            action="error",
                            summary=_item_summary_label(slug, entry_dict),
                            error=f"{spec.label} id '{entry_id}' does not exist.",
                        )
                    )
                    continue

                existing_data = spec.payload_schema.model_validate(existing_row).model_dump()
                candidate_merged = {**existing_data, **entry_dict}
                try:
                    validated = spec.payload_schema.model_validate(candidate_merged)
                except ValidationError as exc:
                    validation_errors.append(
                        CareerVaultPopulateChangeItem(
                            section=slug,
                            action="error",
                            existing_id=existing_row.id,
                            summary=_item_summary_label(slug, candidate_merged),
                            error=_format_validation_error(exc),
                        )
                    )
                    continue

                validated_dict = validated.model_dump()
                changed = [k for k, v in validated_dict.items() if existing_data.get(k) != v]
                uncertain = _missing_or_uncertain_for_item(slug, validated_dict)
                if uncertain:
                    missing_or_uncertain.append(
                        {"section": slug, "existing_id": existing_row.id, "fields": uncertain}
                    )

                if not changed:
                    unchanged.append(
                        CareerVaultPopulateChangeItem(
                            section=slug,
                            action="unchanged",
                            existing_id=existing_row.id,
                            summary=_item_summary_label(slug, validated_dict),
                            missing_or_uncertain_fields=uncertain,
                        )
                    )
                else:
                    to_update.append(
                        CareerVaultPopulateChangeItem(
                            section=slug,
                            action="update",
                            existing_id=existing_row.id,
                            summary=_item_summary_label(slug, validated_dict),
                            changed_fields=changed,
                            missing_or_uncertain_fields=uncertain,
                        )
                    )
                    planned_list_updates.append((slug, existing_row, validated))
            else:
                try:
                    validated = spec.payload_schema.model_validate(entry_dict)
                except ValidationError as exc:
                    validation_errors.append(
                        CareerVaultPopulateChangeItem(
                            section=slug,
                            action="error",
                            summary=_item_summary_label(slug, entry_dict),
                            error=_format_validation_error(exc),
                        )
                    )
                    continue

                validated_dict = validated.model_dump()
                sem_key = _collection_semantic_key(slug, validated_dict)
                uncertain = _missing_or_uncertain_for_item(slug, validated_dict)
                matched_existing = by_semantic.get(sem_key)
                if matched_existing is not None:
                    duplicates_skipped.append(
                        CareerVaultPopulateChangeItem(
                            section=slug,
                            action="duplicate_skipped",
                            existing_id=matched_existing.id,
                            summary=_item_summary_label(slug, validated_dict),
                            missing_or_uncertain_fields=uncertain,
                            error=(
                                f"Duplicate detected: matches existing record '{matched_existing.id}'. "
                                "Include id to update existing entry."
                            ),
                        )
                    )
                    continue
                if sem_key in seen_batch_keys:
                    duplicates_skipped.append(
                        CareerVaultPopulateChangeItem(
                            section=slug,
                            action="duplicate_skipped",
                            summary=_item_summary_label(slug, validated_dict),
                            error="Duplicate entry within the same populate request skipped.",
                        )
                    )
                    continue
                seen_batch_keys.add(sem_key)

                if uncertain:
                    missing_or_uncertain.append({"section": slug, "fields": uncertain})
                to_create.append(
                    CareerVaultPopulateChangeItem(
                        section=slug,
                        action="create",
                        summary=_item_summary_label(slug, validated_dict),
                        missing_or_uncertain_fields=uncertain,
                    )
                )
                planned_list_creates.append((slug, validated))

    plan_payload = {
        "data": data.model_dump(mode="json", exclude_none=True),
        "update_existing_singletons": request.update_existing_singletons,
        "to_create": [item.model_dump(mode="json") for item in to_create],
        "to_update": [item.model_dump(mode="json") for item in to_update],
    }
    plan_hash = hashlib.sha256(
        json.dumps(plan_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    preview_token = plan_hash[:24]

    if request.mode == "preview":
        now = time.monotonic()
        with _PREVIEW_LOCK:
            _prune_expired_previews(now)
            _PENDING_PREVIEWS[preview_token] = (plan_hash, now + _PREVIEW_TTL_SECONDS)

        return CareerVaultPopulateResponse(
            mode="preview",
            applied=False,
            preview_token=preview_token,
            requires_user_confirmation=True,
            valid=len(validation_errors) == 0,
            to_create=to_create,
            to_update=to_update,
            unchanged=unchanged,
            duplicates_skipped=duplicates_skipped,
            validation_errors=validation_errors,
            missing_or_uncertain_fields=missing_or_uncertain,
            summary_message=(
                f"Preview ready: {len(to_create)} create, {len(to_update)} update, "
                f"{len(unchanged)} unchanged, {len(duplicates_skipped)} duplicate(s) skipped, "
                f"{len(validation_errors)} validation error(s). "
                "Explicit user confirmation required before calling mode='apply'."
            ),
        )

    # Apply mode guards
    if validation_errors:
        raise VaultValidationError(
            f"Bulk apply aborted due to {len(validation_errors)} validation error(s); "
            "zero records were modified."
        )
    if not request.user_confirmed:
        raise VaultValidationError(
            "Explicit user confirmation is required (user_confirmed=true after user approval) before applying bulk Career Vault changes."
        )
    provided_token = (request.preview_token or "").strip()
    if not provided_token:
        raise VaultValidationError(
            "Missing preview_token. Run populate_career_vault with mode='preview' first and confirm with the user."
        )

    now = time.monotonic()
    with _PREVIEW_LOCK:
        _prune_expired_previews(now)
        expected = _PENDING_PREVIEWS.get(provided_token)
        if expected is None or expected[0] != plan_hash:
            raise VaultValidationError(
                "Invalid, expired, or mismatched preview_token for the submitted Career Vault payload. "
                "Re-run mode='preview' and obtain fresh user confirmation."
            )
        _PENDING_PREVIEWS.pop(provided_token, None)

    created_ids: dict[str, list[str]] = {}
    updated_ids: dict[str, list[str]] = {}

    try:
        for action_kind, slug, validated_payload, existing_row in planned_singleton_writes:
            spec = SINGLETON_SECTIONS[slug]
            payload_data = validated_payload.model_dump()
            if action_kind == "create":
                row = spec.model(**payload_data)
                db.add(row)
                db.flush()
                created_ids.setdefault(slug, []).append(row.id)
            else:
                for field, value in payload_data.items():
                    setattr(existing_row, field, value)
                db.flush()
                updated_ids.setdefault(slug, []).append(existing_row.id)

        next_order_cache: dict[str, int] = {}
        for slug, validated_payload in planned_list_creates:
            spec = LIST_SECTIONS[slug]
            if slug not in next_order_cache:
                max_order = db.scalar(select(func.max(spec.model.display_order)))
                next_order_cache[slug] = 0 if max_order is None else int(max_order) + 1
            order_val = next_order_cache[slug]
            next_order_cache[slug] = order_val + 1
            row = spec.model(**validated_payload.model_dump(), display_order=order_val)
            db.add(row)
            db.flush()
            created_ids.setdefault(slug, []).append(row.id)

        for slug, existing_row, validated_payload in planned_list_updates:
            for field, value in validated_payload.model_dump().items():
                setattr(existing_row, field, value)
            db.flush()
            updated_ids.setdefault(slug, []).append(existing_row.id)

        db.commit()
    except Exception:
        db.rollback()
        raise

    if created_ids or updated_ids:
        publish_change_event("career_vault", "bulk_populated", "populate")

    return CareerVaultPopulateResponse(
        mode="apply",
        applied=True,
        preview_token=provided_token,
        requires_user_confirmation=False,
        valid=True,
        to_create=to_create,
        to_update=to_update,
        unchanged=unchanged,
        duplicates_skipped=duplicates_skipped,
        validation_errors=[],
        missing_or_uncertain_fields=missing_or_uncertain,
        created_ids=created_ids,
        updated_ids=updated_ids,
        summary_message=(
            f"Applied Career Vault updates cleanly: {sum(len(v) for v in created_ids.values())} created, "
            f"{sum(len(v) for v in updated_ids.values())} updated, "
            f"{len(unchanged)} unchanged, {len(duplicates_skipped)} duplicate(s) skipped."
        ),
    )
