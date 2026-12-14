from __future__ import annotations

from datetime import date, datetime
import re
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
YEAR_MONTH_PATTERN = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
YEAR_MONTH_DAY_PATTERN = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")

EmploymentType = Literal[
    "full_time",
    "part_time",
    "contract",
    "freelance",
    "internship",
    "working_student",
    "apprenticeship",
    "other",
]

SkillProficiency = Literal["beginner", "intermediate", "advanced", "expert"]
LanguageProficiency = Literal["A1", "A2", "B1", "B2", "C1", "C2", "Native"]


def _strip_required(value: str, field_label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} is required.")
    return cleaned


def _parse_date_tuple(value: str) -> tuple[int, int, int]:
    cleaned = value.strip()
    ym = YEAR_MONTH_PATTERN.match(cleaned)
    if ym:
        return (int(ym.group(1)), int(ym.group(2)), 1)
    ymd = YEAR_MONTH_DAY_PATTERN.match(cleaned)
    if ymd:
        parsed = date.fromisoformat(cleaned)
        return (parsed.year, parsed.month, parsed.day)
    raise ValueError("Date must use YYYY-MM or YYYY-MM-DD format.")


def _validate_optional_date(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    _parse_date_tuple(cleaned)
    return cleaned


def _validate_required_date(value: str, field_label: str = "Start date") -> str:
    cleaned = _strip_required(value, field_label)
    _parse_date_tuple(cleaned)
    return cleaned


def _validate_date_range(start: str | None, end: str | None, label: str = "End date") -> None:
    if start and end and _parse_date_tuple(end) < _parse_date_tuple(start):
        raise ValueError(f"{label} cannot be earlier than start date.")


def _validate_optional_url(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https:// and include a valid host.")
    return cleaned


def _normalize_str_list(items: list[str] | None) -> list[str]:
    if not items:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for raw in items:
        cleaned = raw.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


class VaultModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


# 1. Personal Information
class PersonalInfoPayload(VaultModel):
    first_name: str = Field(min_length=1, max_length=120)
    last_name: str = Field(min_length=1, max_length=120)
    professional_title: str = Field(default="", max_length=180)
    email: str = Field(min_length=3, max_length=255)
    phone: str = Field(default="", max_length=64)
    street_address: str = Field(default="", max_length=255)
    postal_code: str = Field(default="", max_length=32)
    city: str = Field(default="", max_length=120)
    country: str = Field(default="", max_length=120)
    date_of_birth: str = Field(default="", max_length=32)
    nationality: str = Field(default="", max_length=120)
    linkedin_url: str = Field(default="", max_length=500)
    github_url: str = Field(default="", max_length=500)
    portfolio_url: str = Field(default="", max_length=500)

    @field_validator("first_name", "last_name")
    @classmethod
    def _check_names(cls, v: str, info) -> str:
        return _strip_required(v, info.field_name.replace("_", " ").title())

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: str) -> str:
        cleaned = _strip_required(v, "Email")
        if not EMAIL_PATTERN.match(cleaned):
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @field_validator("date_of_birth")
    @classmethod
    def _check_dob(cls, v: str) -> str:
        if not v.strip():
            return ""
        parsed = _validate_optional_date(v)
        return parsed or ""

    @field_validator("linkedin_url", "github_url", "portfolio_url")
    @classmethod
    def _check_urls(cls, v: str) -> str:
        return _validate_optional_url(v)


class PersonalInfoRead(PersonalInfoPayload):
    id: str
    created_at: datetime
    updated_at: datetime


# 2. Professional Summary
class ProfessionalSummaryPayload(VaultModel):
    headline: str = Field(default="", max_length=200)
    summary: str = Field(min_length=1, max_length=5000)
    years_of_experience: Annotated[int | None, Field(default=None, ge=0, le=70)]
    core_strengths: list[str] = Field(default_factory=list)

    @field_validator("summary")
    @classmethod
    def _check_summary(cls, v: str) -> str:
        return _strip_required(v, "Professional summary")

    @field_validator("core_strengths")
    @classmethod
    def _check_strengths(cls, v: list[str]) -> list[str]:
        return _normalize_str_list(v)


class ProfessionalSummaryRead(ProfessionalSummaryPayload):
    id: str
    created_at: datetime
    updated_at: datetime


# 3. Employment History
class EmploymentPayload(VaultModel):
    employer: str = Field(min_length=1, max_length=200)
    position: str = Field(min_length=1, max_length=200)
    location: str = Field(default="", max_length=180)
    employment_type: EmploymentType = "full_time"
    start_date: str = Field(min_length=4, max_length=16)
    end_date: str | None = Field(default=None, max_length=16)
    is_current: bool = False
    responsibilities: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)

    @field_validator("employer", "position")
    @classmethod
    def _check_required_fields(cls, v: str, info) -> str:
        return _strip_required(v, info.field_name.title())

    @field_validator("start_date")
    @classmethod
    def _check_start_date(cls, v: str) -> str:
        return _validate_required_date(v, "Start date")

    @field_validator("end_date")
    @classmethod
    def _check_end_date(cls, v: str | None) -> str | None:
        return _validate_optional_date(v)

    @field_validator("responsibilities", "achievements", "technologies")
    @classmethod
    def _check_lists(cls, v: list[str]) -> list[str]:
        return _normalize_str_list(v)

    @model_validator(mode="after")
    def _check_dates(self) -> "EmploymentPayload":
        if self.is_current:
            self.end_date = None
        else:
            _validate_date_range(self.start_date, self.end_date)
        return self


class EmploymentRead(EmploymentPayload):
    id: str
    display_order: int
    created_at: datetime
    updated_at: datetime


# 4. Education
class EducationPayload(VaultModel):
    institution: str = Field(min_length=1, max_length=200)
    degree: str = Field(min_length=1, max_length=160)
    field_of_study: str = Field(min_length=1, max_length=200)
    start_date: str = Field(min_length=4, max_length=16)
    end_date: str | None = Field(default=None, max_length=16)
    is_current: bool = False
    grade: str = Field(default="", max_length=64)
    coursework: list[str] = Field(default_factory=list)

    @field_validator("institution", "degree", "field_of_study")
    @classmethod
    def _check_required(cls, v: str, info) -> str:
        return _strip_required(v, info.field_name.replace("_", " ").title())

    @field_validator("start_date")
    @classmethod
    def _check_start_date(cls, v: str) -> str:
        return _validate_required_date(v, "Start date")

    @field_validator("end_date")
    @classmethod
    def _check_end_date(cls, v: str | None) -> str | None:
        return _validate_optional_date(v)

    @field_validator("coursework")
    @classmethod
    def _check_coursework(cls, v: list[str]) -> list[str]:
        return _normalize_str_list(v)

    @model_validator(mode="after")
    def _check_dates(self) -> "EducationPayload":
        if self.is_current:
            self.end_date = None
        else:
            _validate_date_range(self.start_date, self.end_date)
        return self


class EducationRead(EducationPayload):
    id: str
    display_order: int
    created_at: datetime
    updated_at: datetime


# 5. Technical Skills
class TechnicalSkillPayload(VaultModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=100)
    proficiency: SkillProficiency = "intermediate"
    years_experience: Annotated[float | None, Field(default=None, ge=0, le=70)]

    @field_validator("name", "category")
    @classmethod
    def _check_required(cls, v: str, info) -> str:
        return _strip_required(v, info.field_name.title())


class TechnicalSkillRead(TechnicalSkillPayload):
    id: str
    display_order: int
    created_at: datetime
    updated_at: datetime


# 6. Soft Skills
class SoftSkillPayload(VaultModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)

    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        return _strip_required(v, "Skill name")


class SoftSkillRead(SoftSkillPayload):
    id: str
    display_order: int
    created_at: datetime
    updated_at: datetime


# 7. Projects
class ProjectPayload(VaultModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    technologies: list[str] = Field(default_factory=list)
    role: str = Field(default="", max_length=160)
    achievements: list[str] = Field(default_factory=list)
    url: str = Field(default="", max_length=500)
    start_date: str | None = Field(default=None, max_length=16)
    end_date: str | None = Field(default=None, max_length=16)

    @field_validator("name", "description")
    @classmethod
    def _check_required(cls, v: str, info) -> str:
        return _strip_required(v, info.field_name.title())

    @field_validator("technologies", "achievements")
    @classmethod
    def _check_lists(cls, v: list[str]) -> list[str]:
        return _normalize_str_list(v)

    @field_validator("url")
    @classmethod
    def _check_url(cls, v: str) -> str:
        return _validate_optional_url(v)

    @field_validator("start_date", "end_date")
    @classmethod
    def _check_dates_fmt(cls, v: str | None) -> str | None:
        return _validate_optional_date(v)

    @model_validator(mode="after")
    def _check_date_range(self) -> "ProjectPayload":
        _validate_date_range(self.start_date, self.end_date)
        return self


class ProjectRead(ProjectPayload):
    id: str
    display_order: int
    created_at: datetime
    updated_at: datetime


# 8. Certifications
class CertificationPayload(VaultModel):
    name: str = Field(min_length=1, max_length=200)
    issuer: str = Field(min_length=1, max_length=200)
    issue_date: str | None = Field(default=None, max_length=16)
    expiry_date: str | None = Field(default=None, max_length=16)
    credential_id: str = Field(default="", max_length=160)
    credential_url: str = Field(default="", max_length=500)

    @field_validator("name", "issuer")
    @classmethod
    def _check_required(cls, v: str, info) -> str:
        return _strip_required(v, info.field_name.title())

    @field_validator("issue_date", "expiry_date")
    @classmethod
    def _check_dates(cls, v: str | None) -> str | None:
        return _validate_optional_date(v)

    @field_validator("credential_url")
    @classmethod
    def _check_url(cls, v: str) -> str:
        return _validate_optional_url(v)

    @model_validator(mode="after")
    def _check_expiry(self) -> "CertificationPayload":
        _validate_date_range(self.issue_date, self.expiry_date, label="Expiry date")
        return self


class CertificationRead(CertificationPayload):
    id: str
    display_order: int
    created_at: datetime
    updated_at: datetime


# 9. Languages
class LanguagePayload(VaultModel):
    language: str = Field(min_length=1, max_length=100)
    proficiency_level: LanguageProficiency
    notes: str = Field(default="", max_length=255)

    @field_validator("language")
    @classmethod
    def _check_language(cls, v: str) -> str:
        return _strip_required(v, "Language")


class LanguageRead(LanguagePayload):
    id: str
    display_order: int
    created_at: datetime
    updated_at: datetime


# 10. Achievements
class AchievementPayload(VaultModel):
    title: str = Field(min_length=1, max_length=200)
    issuer: str = Field(default="", max_length=200)
    date: str | None = Field(default=None, max_length=16)
    description: str = Field(default="", max_length=2000)

    @field_validator("title")
    @classmethod
    def _check_title(cls, v: str) -> str:
        return _strip_required(v, "Title")

    @field_validator("date")
    @classmethod
    def _check_date(cls, v: str | None) -> str | None:
        return _validate_optional_date(v)


class AchievementRead(AchievementPayload):
    id: str
    display_order: int
    created_at: datetime
    updated_at: datetime


# 11. Additional Information
class AdditionalInfoPayload(VaultModel):
    notice_period: str = Field(default="", max_length=160)
    work_authorization: str = Field(default="", max_length=200)
    relocation_willingness: str = Field(default="", max_length=160)
    driving_license: str = Field(default="", max_length=100)
    volunteering: str = Field(default="", max_length=2000)
    interests: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=4000)

    @field_validator("interests")
    @classmethod
    def _check_interests(cls, v: list[str]) -> list[str]:
        return _normalize_str_list(v)

    @model_validator(mode="after")
    def _require_at_least_one_field(self) -> "AdditionalInfoPayload":
        has_content = any(
            [
                self.notice_period,
                self.work_authorization,
                self.relocation_willingness,
                self.driving_license,
                self.volunteering,
                self.interests,
                self.notes,
            ]
        )
        if not has_content:
            raise ValueError("Provide at least one field before saving additional information.")
        return self


class AdditionalInfoRead(AdditionalInfoPayload):
    id: str
    created_at: datetime
    updated_at: datetime


# Shared Reorder, Delete, Summary & Full Profile Schemas
class ReorderPayload(BaseModel):
    ids: list[str] = Field(min_length=1)

    @field_validator("ids")
    @classmethod
    def _check_unique_ids(cls, v: list[str]) -> list[str]:
        cleaned = [item.strip() for item in v if item.strip()]
        if len(cleaned) != len(v) or len(set(cleaned)) != len(cleaned):
            raise ValueError("Reorder IDs must be non-empty and unique.")
        return cleaned


class DeleteResponse(BaseModel):
    deleted: bool
    id: str


class CareerVaultSummary(BaseModel):
    personal_info_present: bool
    professional_summary_present: bool
    additional_info_present: bool
    counts: dict[str, int]
    populated_sections: int
    total_sections: int = 11


class CareerVaultProfile(BaseModel):
    personal_info: PersonalInfoRead | None = None
    professional_summary: ProfessionalSummaryRead | None = None
    employment_history: list[EmploymentRead] = Field(default_factory=list)
    education: list[EducationRead] = Field(default_factory=list)
    technical_skills: list[TechnicalSkillRead] = Field(default_factory=list)
    soft_skills: list[SoftSkillRead] = Field(default_factory=list)
    projects: list[ProjectRead] = Field(default_factory=list)
    certifications: list[CertificationRead] = Field(default_factory=list)
    languages: list[LanguageRead] = Field(default_factory=list)
    achievements: list[AchievementRead] = Field(default_factory=list)
    additional_info: AdditionalInfoRead | None = None
    summary: CareerVaultSummary


# ------------------------------------------------------------------
# Two-Step Bulk Populate (Preview & Confirmed Apply)
# ------------------------------------------------------------------
class CareerVaultBulkItem(BaseModel):
    """Flexible input item for bulk populate (allows optional stable id for updates)."""

    model_config = ConfigDict(extra="allow", str_strip_whitespace=True)
    id: str | None = None


class CareerVaultPopulateData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    personal_info: dict[str, Any] | None = None
    professional_summary: dict[str, Any] | None = None
    employment_history: list[dict[str, Any]] | None = None
    education: list[dict[str, Any]] | None = None
    technical_skills: list[dict[str, Any]] | None = None
    soft_skills: list[dict[str, Any]] | None = None
    projects: list[dict[str, Any]] | None = None
    certifications: list[dict[str, Any]] | None = None
    languages: list[dict[str, Any]] | None = None
    achievements: list[dict[str, Any]] | None = None
    additional_info: dict[str, Any] | None = None


class CareerVaultPopulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: CareerVaultPopulateData
    mode: Literal["preview", "apply"] = "preview"
    preview_token: str | None = None
    user_confirmed: bool = False
    update_existing_singletons: bool = False


class CareerVaultPopulateChangeItem(BaseModel):
    section: str
    action: Literal["create", "update", "unchanged", "duplicate_skipped", "error"]
    existing_id: str | None = None
    summary: str
    changed_fields: list[str] = Field(default_factory=list)
    missing_or_uncertain_fields: list[str] = Field(default_factory=list)
    error: str | None = None


class CareerVaultPopulateResponse(BaseModel):
    mode: Literal["preview", "apply"]
    applied: bool
    preview_token: str
    requires_user_confirmation: bool
    valid: bool
    to_create: list[CareerVaultPopulateChangeItem] = Field(default_factory=list)
    to_update: list[CareerVaultPopulateChangeItem] = Field(default_factory=list)
    unchanged: list[CareerVaultPopulateChangeItem] = Field(default_factory=list)
    duplicates_skipped: list[CareerVaultPopulateChangeItem] = Field(default_factory=list)
    validation_errors: list[CareerVaultPopulateChangeItem] = Field(default_factory=list)
    missing_or_uncertain_fields: list[dict[str, Any]] = Field(default_factory=list)
    created_ids: dict[str, list[str]] = Field(default_factory=dict)
    updated_ids: dict[str, list[str]] = Field(default_factory=dict)
    summary_message: str
