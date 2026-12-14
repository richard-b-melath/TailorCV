from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.backend_client import TailorCVBackendClient, TailorCVClientError
from mcp_server.tools import READ_ONLY_TOOL_ANNOTATIONS, paginate_items


SINGLETON_SLUGS: frozenset[str] = frozenset(
    {"personal-info", "professional-summary", "additional-info"}
)

COLLECTION_SLUGS: frozenset[str] = frozenset(
    {
        "employments",
        "educations",
        "technical-skills",
        "soft-skills",
        "projects",
        "certifications",
        "languages",
        "achievements",
    }
)

CANONICAL_SECTION_SLUGS: tuple[str, ...] = (
    "personal-info",
    "professional-summary",
    "employments",
    "educations",
    "technical-skills",
    "soft-skills",
    "projects",
    "certifications",
    "languages",
    "achievements",
    "additional-info",
)

SECTION_ALIASES: dict[str, str] = {
    "personal-info": "personal-info",
    "personal_info": "personal-info",
    "professional-summary": "professional-summary",
    "professional_summary": "professional-summary",
    "employments": "employments",
    "employment": "employments",
    "employment_history": "employments",
    "educations": "educations",
    "education": "educations",
    "technical-skills": "technical-skills",
    "technical_skills": "technical-skills",
    "soft-skills": "soft-skills",
    "soft_skills": "soft-skills",
    "projects": "projects",
    "certifications": "certifications",
    "languages": "languages",
    "achievements": "achievements",
    "additional-info": "additional-info",
    "additional_info": "additional-info",
}


def resolve_career_section_slug(raw_section: str) -> str:
    key = (raw_section or "").strip().lower()
    resolved = SECTION_ALIASES.get(key)
    if resolved is None:
        supported = ", ".join(CANONICAL_SECTION_SLUGS)
        raise ToolError(
            f"Unsupported Career Vault section '{raw_section}'. "
            f"Supported sections: {supported}."
        )
    return resolved


def register_career_vault_tools(mcp: FastMCP, client: TailorCVBackendClient) -> None:
    @mcp.tool(
        name="get_career_vault",
        title="Get Complete Career Vault",
        description=(
            "Retrieve all 11 verified Career Vault sections in structured JSON, "
            "preserving original field names, stable IDs, and nested structures."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_career_vault() -> dict[str, Any]:
        try:
            return await client.get_career_vault()
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="get_career_section",
        title="Get Career Vault Section",
        description=(
            "Retrieve a specific Career Vault section by identifier: "
            "personal-info, professional-summary, employments, educations, "
            "technical-skills, soft-skills, projects, certifications, languages, "
            "achievements, or additional-info. Supports pagination for collection sections."
        ),
        annotations=READ_ONLY_TOOL_ANNOTATIONS,
    )
    async def get_career_section(
        section: str,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        slug = resolve_career_section_slug(section)
        try:
            data = await client.get_career_section(slug)
        except TailorCVClientError as exc:
            raise ToolError(str(exc)) from exc

        if slug in SINGLETON_SLUGS:
            return {
                "section": slug,
                "kind": "singleton",
                "present": data is not None,
                "data": data,
            }

        items = list(data) if isinstance(data, list) else []
        paged = paginate_items(
            items,
            limit=limit,
            offset=offset,
            max_limit=client.config.max_page_limit,
        )
        return {
            "section": slug,
            "kind": "collection",
            **paged,
        }
