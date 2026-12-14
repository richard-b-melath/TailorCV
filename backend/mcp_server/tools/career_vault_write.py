from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import (
    DELETE_TOOL_ANNOTATIONS,
    REORDER_TOOL_ANNOTATIONS,
    WRITE_TOOL_ANNOTATIONS,
)

_METADATA_KEYS: frozenset[str] = frozenset(
    {"id", "created_at", "updated_at", "sort_order", "display_order"}
)

EmploymentTypeArg = Literal[
    "full_time",
    "part_time",
    "contract",
    "freelance",
    "internship",
    "working_student",
    "apprenticeship",
    "other",
]
SkillProficiencyArg = Literal["beginner", "intermediate", "advanced", "expert"]
LanguageProficiencyArg = Literal["A1", "A2", "B1", "B2", "C1", "C2", "Native"]


def _clean_patch(values: dict[str, Any], *, nullable_keys: frozenset[str] = frozenset()) -> dict[str, Any]:
    """Keep explicitly supplied fields and convert empty strings on nullable fields to None."""
    patch: dict[str, Any] = {}
    for key, value in values.items():
        if value is None:
            continue
        if key in nullable_keys and value == "":
            patch[key] = None
        else:
            patch[key] = value
    return patch


def _merge_payload(existing: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    base = {k: v for k, v in existing.items() if k not in _METADATA_KEYS}
    base.update(patch)
    return base


def _changed_fields(existing: dict[str, Any] | None, patch: dict[str, Any]) -> list[str]:
    if existing is None:
        return sorted(patch.keys())
    return sorted(k for k, v in patch.items() if existing.get(k) != v)


async def _create_singleton(
    client: TailorCVBackendClient,
    section_slug: str,
    update_tool_name: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    try:
        existing = await client.get_career_section(section_slug)
        if existing is not None:
            raise ToolError(
                f"Career Vault '{section_slug}' already exists (id={existing.get('id')}). "
                f"Use '{update_tool_name}' to update existing fields without silently overwriting."
            )
        created = await client.create_career_singleton(section_slug, payload)
        return {
            "action": "created",
            "section": section_slug,
            "record": created,
            "changed_fields": sorted(payload.keys()),
        }
    except TailorCVClientError as exc:
        raise ToolError(str(exc)) from exc


async def _update_singleton(
    client: TailorCVBackendClient,
    section_slug: str,
    create_tool_name: str,
    patch: dict[str, Any],
) -> dict[str, Any]:
    if not patch:
        raise ToolError("Provide at least one field to update.")
    try:
        existing = await client.get_career_section(section_slug)
        if existing is None:
            raise ToolError(
                f"Career Vault '{section_slug}' has not been created yet. "
                f"Use '{create_tool_name}' first."
            )
        merged = _merge_payload(existing, patch)
        updated = await client.update_career_singleton(section_slug, merged)
        return {
            "action": "updated",
            "section": section_slug,
            "record": updated,
            "changed_fields": _changed_fields(existing, patch),
        }
    except TailorCVClientError as exc:
        raise ToolError(str(exc)) from exc


async def _create_entry(
    client: TailorCVBackendClient,
    section_slug: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    try:
        created = await client.create_career_entry(section_slug, payload)
        return {
            "action": "created",
            "section": section_slug,
            "record": created,
            "changed_fields": sorted(payload.keys()),
        }
    except TailorCVClientError as exc:
        raise ToolError(str(exc)) from exc


async def _update_entry(
    client: TailorCVBackendClient,
    section_slug: str,
    entry_id: str,
    patch: dict[str, Any],
) -> dict[str, Any]:
    if not patch:
        raise ToolError("Provide at least one field to update.")
    try:
        entries = await client.get_career_section(section_slug)
        existing = next(
            (item for item in entries if isinstance(item, dict) and item.get("id") == entry_id),
            None,
        )
        if existing is None:
            raise ToolError(f"No '{section_slug}' entry found with id '{entry_id}'.")
        merged = _merge_payload(existing, patch)
        updated = await client.update_career_entry(section_slug, entry_id, merged)
        return {
            "action": "updated",
            "section": section_slug,
            "record": updated,
            "changed_fields": _changed_fields(existing, patch),
        }
    except TailorCVClientError as exc:
        raise ToolError(str(exc)) from exc


async def _reorder_entries(
    client: TailorCVBackendClient,
    section_slug: str,
    ids: list[str],
) -> dict[str, Any]:
    if not ids:
        raise ToolError("Provide the ordered list of entry IDs to reorder.")
    try:
        reordered = await client.reorder_career_entries(section_slug, ids)
        return {
            "action": "reordered",
            "section": section_slug,
            "ordered_ids": [item.get("id") for item in reordered if isinstance(item, dict)],
            "count": len(reordered),
            "records": reordered,
        }
    except TailorCVClientError as exc:
        raise ToolError(str(exc)) from exc


def register_career_vault_write_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    # ------------------------------------------------------------------
    # 1. Personal Information (singleton)
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_personal_info",
        title="Create Personal Information",
        description=(
            "Create Career Vault personal information when none exists yet. "
            "Fails instead of overwriting if personal info already exists."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_personal_info(
        first_name: str,
        last_name: str,
        email: str,
        professional_title: str = "",
        phone: str = "",
        street_address: str = "",
        postal_code: str = "",
        city: str = "",
        country: str = "",
        date_of_birth: str = "",
        nationality: str = "",
        linkedin_url: str = "",
        github_url: str = "",
        portfolio_url: str = "",
    ) -> dict[str, Any]:
        payload = {
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "professional_title": professional_title,
            "phone": phone,
            "street_address": street_address,
            "postal_code": postal_code,
            "city": city,
            "country": country,
            "date_of_birth": date_of_birth,
            "nationality": nationality,
            "linkedin_url": linkedin_url,
            "github_url": github_url,
            "portfolio_url": portfolio_url,
        }
        return await _create_singleton(client, "personal-info", "update_personal_info", payload)

    @mcp.tool(
        name="update_personal_info",
        title="Update Personal Information",
        description=(
            "Partially update existing Career Vault personal information. "
            "Unchanged fields remain preserved."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_personal_info(
        first_name: str | None = None,
        last_name: str | None = None,
        professional_title: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        street_address: str | None = None,
        postal_code: str | None = None,
        city: str | None = None,
        country: str | None = None,
        date_of_birth: str | None = None,
        nationality: str | None = None,
        linkedin_url: str | None = None,
        github_url: str | None = None,
        portfolio_url: str | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "first_name": first_name,
                "last_name": last_name,
                "professional_title": professional_title,
                "email": email,
                "phone": phone,
                "street_address": street_address,
                "postal_code": postal_code,
                "city": city,
                "country": country,
                "date_of_birth": date_of_birth,
                "nationality": nationality,
                "linkedin_url": linkedin_url,
                "github_url": github_url,
                "portfolio_url": portfolio_url,
            }
        )
        return await _update_singleton(client, "personal-info", "create_personal_info", patch)

    # ------------------------------------------------------------------
    # 2. Professional Summary (singleton)
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_professional_summary",
        title="Create Professional Summary",
        description=(
            "Create Career Vault professional summary when none exists yet. "
            "Fails instead of overwriting if a summary already exists."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_professional_summary(
        summary: str,
        headline: str = "",
        years_of_experience: int | None = None,
        core_strengths: list[str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "headline": headline,
            "summary": summary,
            "years_of_experience": years_of_experience,
            "core_strengths": core_strengths if core_strengths is not None else [],
        }
        return await _create_singleton(
            client, "professional-summary", "update_professional_summary", payload
        )

    @mcp.tool(
        name="update_professional_summary",
        title="Update Professional Summary",
        description=(
            "Partially update existing Career Vault professional summary. "
            "Unchanged fields remain preserved."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_professional_summary(
        headline: str | None = None,
        summary: str | None = None,
        years_of_experience: int | None = None,
        core_strengths: list[str] | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "headline": headline,
                "summary": summary,
                "years_of_experience": years_of_experience,
                "core_strengths": core_strengths,
            }
        )
        return await _update_singleton(
            client, "professional-summary", "create_professional_summary", patch
        )

    # ------------------------------------------------------------------
    # 3. Employment History
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_employment",
        title="Create Employment Entry",
        description=(
            "Add a verified employment entry to Career Vault employment history. "
            "Dates must use YYYY-MM or YYYY-MM-DD."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_employment(
        employer: str,
        position: str,
        start_date: str,
        location: str = "",
        employment_type: EmploymentTypeArg = "full_time",
        end_date: str | None = None,
        is_current: bool = False,
        responsibilities: list[str] | None = None,
        achievements: list[str] | None = None,
        technologies: list[str] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "employer": employer,
            "position": position,
            "location": location,
            "employment_type": employment_type,
            "start_date": start_date,
            "end_date": None if end_date in (None, "") else end_date,
            "is_current": is_current,
            "responsibilities": responsibilities if responsibilities is not None else [],
            "achievements": achievements if achievements is not None else [],
            "technologies": technologies if technologies is not None else [],
        }
        return await _create_entry(client, "employments", payload)

    @mcp.tool(
        name="update_employment",
        title="Update Employment Entry",
        description=(
            "Partially update an existing Career Vault employment entry by stable ID. "
            "Fields not provided remain unchanged."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_employment(
        entry_id: str,
        employer: str | None = None,
        position: str | None = None,
        location: str | None = None,
        employment_type: EmploymentTypeArg | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        is_current: bool | None = None,
        responsibilities: list[str] | None = None,
        achievements: list[str] | None = None,
        technologies: list[str] | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "employer": employer,
                "position": position,
                "location": location,
                "employment_type": employment_type,
                "start_date": start_date,
                "end_date": end_date,
                "is_current": is_current,
                "responsibilities": responsibilities,
                "achievements": achievements,
                "technologies": technologies,
            },
            nullable_keys=frozenset({"end_date"}),
        )
        if patch.get("is_current") is True and "end_date" not in patch:
            patch["end_date"] = None
        return await _update_entry(client, "employments", entry_id, patch)

    @mcp.tool(
        name="reorder_employments",
        title="Reorder Employment Entries",
        description="Reorder Career Vault employment entries using a complete ordered list of entry IDs.",
        annotations=REORDER_TOOL_ANNOTATIONS,
    )
    async def reorder_employments(ids: list[str]) -> dict[str, Any]:
        return await _reorder_entries(client, "employments", ids)

    # ------------------------------------------------------------------
    # 4. Education
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_education",
        title="Create Education Entry",
        description=(
            "Add a verified education entry to Career Vault. "
            "Dates must use YYYY-MM or YYYY-MM-DD."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_education(
        institution: str,
        degree: str,
        field_of_study: str,
        start_date: str,
        end_date: str | None = None,
        is_current: bool = False,
        grade: str = "",
        coursework: list[str] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "institution": institution,
            "degree": degree,
            "field_of_study": field_of_study,
            "start_date": start_date,
            "end_date": None if end_date in (None, "") else end_date,
            "is_current": is_current,
            "grade": grade,
            "coursework": coursework if coursework is not None else [],
        }
        return await _create_entry(client, "educations", payload)

    @mcp.tool(
        name="update_education",
        title="Update Education Entry",
        description="Partially update an existing Career Vault education entry by stable ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_education(
        entry_id: str,
        institution: str | None = None,
        degree: str | None = None,
        field_of_study: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        is_current: bool | None = None,
        grade: str | None = None,
        coursework: list[str] | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "institution": institution,
                "degree": degree,
                "field_of_study": field_of_study,
                "start_date": start_date,
                "end_date": end_date,
                "is_current": is_current,
                "grade": grade,
                "coursework": coursework,
            },
            nullable_keys=frozenset({"end_date"}),
        )
        if patch.get("is_current") is True and "end_date" not in patch:
            patch["end_date"] = None
        return await _update_entry(client, "educations", entry_id, patch)

    @mcp.tool(
        name="reorder_education",
        title="Reorder Education Entries",
        description="Reorder Career Vault education entries using a complete ordered list of entry IDs.",
        annotations=REORDER_TOOL_ANNOTATIONS,
    )
    async def reorder_education(ids: list[str]) -> dict[str, Any]:
        return await _reorder_entries(client, "educations", ids)

    # ------------------------------------------------------------------
    # 5. Technical Skills
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_technical_skill",
        title="Create Technical Skill",
        description="Add a technical skill to Career Vault.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_technical_skill(
        name: str,
        category: str,
        proficiency: SkillProficiencyArg = "intermediate",
        years_experience: float | None = None,
    ) -> dict[str, Any]:
        payload = {
            "name": name,
            "category": category,
            "proficiency": proficiency,
            "years_experience": years_experience,
        }
        return await _create_entry(client, "technical-skills", payload)

    @mcp.tool(
        name="update_technical_skill",
        title="Update Technical Skill",
        description="Partially update an existing Career Vault technical skill by stable ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_technical_skill(
        entry_id: str,
        name: str | None = None,
        category: str | None = None,
        proficiency: SkillProficiencyArg | None = None,
        years_experience: float | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "name": name,
                "category": category,
                "proficiency": proficiency,
                "years_experience": years_experience,
            }
        )
        return await _update_entry(client, "technical-skills", entry_id, patch)

    @mcp.tool(
        name="reorder_technical_skills",
        title="Reorder Technical Skills",
        description="Reorder Career Vault technical skills using a complete ordered list of entry IDs.",
        annotations=REORDER_TOOL_ANNOTATIONS,
    )
    async def reorder_technical_skills(ids: list[str]) -> dict[str, Any]:
        return await _reorder_entries(client, "technical-skills", ids)

    # ------------------------------------------------------------------
    # 6. Soft Skills
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_soft_skill",
        title="Create Soft Skill",
        description="Add a soft skill to Career Vault.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_soft_skill(
        name: str,
        description: str = "",
    ) -> dict[str, Any]:
        payload = {"name": name, "description": description}
        return await _create_entry(client, "soft-skills", payload)

    @mcp.tool(
        name="update_soft_skill",
        title="Update Soft Skill",
        description="Partially update an existing Career Vault soft skill by stable ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_soft_skill(
        entry_id: str,
        name: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch({"name": name, "description": description})
        return await _update_entry(client, "soft-skills", entry_id, patch)

    @mcp.tool(
        name="reorder_soft_skills",
        title="Reorder Soft Skills",
        description="Reorder Career Vault soft skills using a complete ordered list of entry IDs.",
        annotations=REORDER_TOOL_ANNOTATIONS,
    )
    async def reorder_soft_skills(ids: list[str]) -> dict[str, Any]:
        return await _reorder_entries(client, "soft-skills", ids)

    # ------------------------------------------------------------------
    # 7. Projects
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_project",
        title="Create Project",
        description="Add a project entry to Career Vault.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_project(
        name: str,
        description: str,
        technologies: list[str] | None = None,
        role: str = "",
        achievements: list[str] | None = None,
        url: str = "",
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "name": name,
            "description": description,
            "technologies": technologies if technologies is not None else [],
            "role": role,
            "achievements": achievements if achievements is not None else [],
            "url": url,
            "start_date": None if start_date in (None, "") else start_date,
            "end_date": None if end_date in (None, "") else end_date,
        }
        return await _create_entry(client, "projects", payload)

    @mcp.tool(
        name="update_project",
        title="Update Project",
        description="Partially update an existing Career Vault project entry by stable ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_project(
        entry_id: str,
        name: str | None = None,
        description: str | None = None,
        technologies: list[str] | None = None,
        role: str | None = None,
        achievements: list[str] | None = None,
        url: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "name": name,
                "description": description,
                "technologies": technologies,
                "role": role,
                "achievements": achievements,
                "url": url,
                "start_date": start_date,
                "end_date": end_date,
            },
            nullable_keys=frozenset({"start_date", "end_date"}),
        )
        return await _update_entry(client, "projects", entry_id, patch)

    @mcp.tool(
        name="reorder_projects",
        title="Reorder Projects",
        description="Reorder Career Vault project entries using a complete ordered list of entry IDs.",
        annotations=REORDER_TOOL_ANNOTATIONS,
    )
    async def reorder_projects(ids: list[str]) -> dict[str, Any]:
        return await _reorder_entries(client, "projects", ids)

    # ------------------------------------------------------------------
    # 8. Certifications
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_certification",
        title="Create Certification",
        description="Add a certification entry to Career Vault.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_certification(
        name: str,
        issuer: str,
        issue_date: str | None = None,
        expiry_date: str | None = None,
        credential_id: str = "",
        credential_url: str = "",
    ) -> dict[str, Any]:
        payload = {
            "name": name,
            "issuer": issuer,
            "issue_date": None if issue_date in (None, "") else issue_date,
            "expiry_date": None if expiry_date in (None, "") else expiry_date,
            "credential_id": credential_id,
            "credential_url": credential_url,
        }
        return await _create_entry(client, "certifications", payload)

    @mcp.tool(
        name="update_certification",
        title="Update Certification",
        description="Partially update an existing Career Vault certification by stable ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_certification(
        entry_id: str,
        name: str | None = None,
        issuer: str | None = None,
        issue_date: str | None = None,
        expiry_date: str | None = None,
        credential_id: str | None = None,
        credential_url: str | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "name": name,
                "issuer": issuer,
                "issue_date": issue_date,
                "expiry_date": expiry_date,
                "credential_id": credential_id,
                "credential_url": credential_url,
            },
            nullable_keys=frozenset({"issue_date", "expiry_date"}),
        )
        return await _update_entry(client, "certifications", entry_id, patch)

    @mcp.tool(
        name="reorder_certifications",
        title="Reorder Certifications",
        description="Reorder Career Vault certifications using a complete ordered list of entry IDs.",
        annotations=REORDER_TOOL_ANNOTATIONS,
    )
    async def reorder_certifications(ids: list[str]) -> dict[str, Any]:
        return await _reorder_entries(client, "certifications", ids)

    # ------------------------------------------------------------------
    # 9. Languages
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_language",
        title="Create Language Entry",
        description="Add a language and CEFR/Native proficiency level to Career Vault.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_language(
        language: str,
        proficiency_level: LanguageProficiencyArg,
        notes: str = "",
    ) -> dict[str, Any]:
        payload = {
            "language": language,
            "proficiency_level": proficiency_level,
            "notes": notes,
        }
        return await _create_entry(client, "languages", payload)

    @mcp.tool(
        name="update_language",
        title="Update Language Entry",
        description="Partially update an existing Career Vault language entry by stable ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_language(
        entry_id: str,
        language: str | None = None,
        proficiency_level: LanguageProficiencyArg | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "language": language,
                "proficiency_level": proficiency_level,
                "notes": notes,
            }
        )
        return await _update_entry(client, "languages", entry_id, patch)

    @mcp.tool(
        name="reorder_languages",
        title="Reorder Language Entries",
        description="Reorder Career Vault language entries using a complete ordered list of entry IDs.",
        annotations=REORDER_TOOL_ANNOTATIONS,
    )
    async def reorder_languages(ids: list[str]) -> dict[str, Any]:
        return await _reorder_entries(client, "languages", ids)

    # ------------------------------------------------------------------
    # 10. Achievements
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_achievement",
        title="Create Achievement",
        description="Add an achievement entry to Career Vault.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_achievement(
        title: str,
        issuer: str = "",
        date: str | None = None,
        description: str = "",
    ) -> dict[str, Any]:
        payload = {
            "title": title,
            "issuer": issuer,
            "date": None if date in (None, "") else date,
            "description": description,
        }
        return await _create_entry(client, "achievements", payload)

    @mcp.tool(
        name="update_achievement",
        title="Update Achievement",
        description="Partially update an existing Career Vault achievement entry by stable ID.",
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_achievement(
        entry_id: str,
        title: str | None = None,
        issuer: str | None = None,
        date: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "title": title,
                "issuer": issuer,
                "date": date,
                "description": description,
            },
            nullable_keys=frozenset({"date"}),
        )
        return await _update_entry(client, "achievements", entry_id, patch)

    @mcp.tool(
        name="reorder_achievements",
        title="Reorder Achievements",
        description="Reorder Career Vault achievement entries using a complete ordered list of entry IDs.",
        annotations=REORDER_TOOL_ANNOTATIONS,
    )
    async def reorder_achievements(ids: list[str]) -> dict[str, Any]:
        return await _reorder_entries(client, "achievements", ids)

    # ------------------------------------------------------------------
    # 11. Additional Information (singleton)
    # ------------------------------------------------------------------
    @mcp.tool(
        name="create_additional_info",
        title="Create Additional Information",
        description=(
            "Create Career Vault additional information when none exists yet "
            "(at least one field must be non-empty). Fails instead of overwriting if already present."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def create_additional_info(
        notice_period: str = "",
        work_authorization: str = "",
        relocation_willingness: str = "",
        driving_license: str = "",
        volunteering: str = "",
        interests: list[str] | None = None,
        notes: str = "",
    ) -> dict[str, Any]:
        payload = {
            "notice_period": notice_period,
            "work_authorization": work_authorization,
            "relocation_willingness": relocation_willingness,
            "driving_license": driving_license,
            "volunteering": volunteering,
            "interests": interests if interests is not None else [],
            "notes": notes,
        }
        return await _create_singleton(
            client, "additional-info", "update_additional_info", payload
        )

    @mcp.tool(
        name="update_additional_info",
        title="Update Additional Information",
        description=(
            "Partially update existing Career Vault additional information. "
            "Unchanged fields remain preserved."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def update_additional_info(
        notice_period: str | None = None,
        work_authorization: str | None = None,
        relocation_willingness: str | None = None,
        driving_license: str | None = None,
        volunteering: str | None = None,
        interests: list[str] | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        patch = _clean_patch(
            {
                "notice_period": notice_period,
                "work_authorization": work_authorization,
                "relocation_willingness": relocation_willingness,
                "driving_license": driving_license,
                "volunteering": volunteering,
                "interests": interests,
                "notes": notes,
            }
        )
        return await _update_singleton(
            client, "additional-info", "create_additional_info", patch
        )

    # ------------------------------------------------------------------
    # 12. Controlled Bulk Import (Preview + Confirmed Apply)
    # ------------------------------------------------------------------
    @mcp.tool(
        name="populate_career_vault",
        title="Populate Career Vault (Two-Step Preview & Apply)",
        description=(
            "Bulk-populate or update any combination of all 11 Career Vault sections "
            "using canonical profile keys (personal_info, professional_summary, "
            "employment_history, education, technical_skills, soft_skills, projects, "
            "certifications, languages, achievements, additional_info). "
            "ALWAYS run mode='preview' first and show the user to_create, to_update, "
            "unchanged, duplicates_skipped, validation_errors, and missing_or_uncertain_fields. "
            "ONLY call mode='apply' with the exact returned preview_token and "
            "user_confirmed=True AFTER the user explicitly confirms the preview."
        ),
        annotations=WRITE_TOOL_ANNOTATIONS,
    )
    async def populate_career_vault(
        data: dict[str, Any],
        mode: Literal["preview", "apply"] = "preview",
        preview_token: str | None = None,
        user_confirmed: bool = False,
        update_existing_singletons: bool = False,
    ) -> dict[str, Any]:
        try:
            return await client.populate_career_vault(
                {
                    "data": data,
                    "mode": mode,
                    "preview_token": preview_token,
                    "user_confirmed": user_confirmed,
                    "update_existing_singletons": update_existing_singletons,
                }
            )
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    # ------------------------------------------------------------------
    # 13. Confirmed Delete Operations across All 11 Career Vault Sections
    # ------------------------------------------------------------------
    def _register_singleton_delete(tool_name: str, slug: str, label: str) -> None:
        @mcp.tool(
            name=tool_name,
            title=f"Delete {label}",
            description=(
                f"Delete Career Vault {label} ({slug}). Destructive operation: "
                "requires explicit user confirmation (confirm_delete=True)."
            ),
            annotations=DELETE_TOOL_ANNOTATIONS,
        )
        async def _delete_singleton(confirm_delete: bool = False) -> dict[str, Any]:
            if not confirm_delete:
                raise ToolError(
                    f"Deletion of '{slug}' aborted: set confirm_delete=True only after explicit user confirmation."
                )
            try:
                res = await client.delete_career_singleton(slug)
                return {"action": "deleted", "section": slug, **res}
            except TailorCVClientError as exc:
                raise ToolError(str(exc)) from exc

    def _register_entry_delete(tool_name: str, slug: str, label: str) -> None:
        @mcp.tool(
            name=tool_name,
            title=f"Delete {label}",
            description=(
                f"Delete a specific {label} entry from Career Vault ({slug}) by stable entry_id. "
                "Destructive operation: requires explicit user confirmation (confirm_delete=True)."
            ),
            annotations=DELETE_TOOL_ANNOTATIONS,
        )
        async def _delete_entry(
            entry_id: str,
            confirm_delete: bool = False,
        ) -> dict[str, Any]:
            if not confirm_delete:
                raise ToolError(
                    f"Deletion of '{slug}' entry '{entry_id}' aborted: "
                    "set confirm_delete=True only after explicit user confirmation."
                )
            try:
                res = await client.delete_career_entry(slug, entry_id)
                return {"action": "deleted", "section": slug, **res}
            except TailorCVClientError as exc:
                raise ToolError(str(exc)) from exc

    for _tool_name, _slug, _label in (
        ("delete_personal_info", "personal-info", "Personal Information"),
        ("delete_professional_summary", "professional-summary", "Professional Summary"),
        ("delete_additional_info", "additional-info", "Additional Information"),
    ):
        _register_singleton_delete(_tool_name, _slug, _label)

    for _tool_name, _slug, _label in (
        ("delete_employment", "employments", "Employment Entry"),
        ("delete_education", "educations", "Education Entry"),
        ("delete_technical_skill", "technical-skills", "Technical Skill"),
        ("delete_soft_skill", "soft-skills", "Soft Skill"),
        ("delete_project", "projects", "Project Entry"),
        ("delete_certification", "certifications", "Certification"),
        ("delete_language", "languages", "Language Entry"),
        ("delete_achievement", "achievements", "Achievement"),
    ):
        _register_entry_delete(_tool_name, _slug, _label)
