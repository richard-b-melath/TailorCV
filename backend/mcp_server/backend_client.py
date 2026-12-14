from __future__ import annotations

import asyncio
import logging
import re
from typing import Any
from urllib.parse import quote

import httpx

from app.core.runtime_discovery import RuntimeDiscoveryInfo
from mcp_server.config import McpServerConfig
from mcp_server.discovery import TailorCVDiscoveryError, discover_active_runtime


logger = logging.getLogger("tailorcv.mcp")

SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


class TailorCVClientError(RuntimeError):
    """Base error for read-only TailorCV MCP backend calls."""


class TailorCVUnavailableError(TailorCVClientError):
    """Raised when TailorCV backend is closed or unreachable."""


class TailorCVNotFoundError(TailorCVClientError):
    """Raised when a requested record ID does not exist."""


class TailorCVValidationError(TailorCVClientError):
    """Raised when an input identifier or query fails validation."""


class TailorCVAuthError(TailorCVClientError):
    """Raised when IPC token authentication fails even after rediscovery."""


class TailorCVConflictError(TailorCVClientError):
    """Raised on HTTP 409 optimistic concurrency or asset-reference conflicts."""

    def __init__(self, message: str, *, payload: dict[str, Any] | None = None) -> None:
        self.payload = payload or {}
        super().__init__(message)


def validate_stable_id(value: str, label: str = "ID") -> str:
    """Validate stable identifiers safely before embedding into API URLs."""
    cleaned = (value or "").strip()
    if not cleaned or not SAFE_ID_PATTERN.match(cleaned) or ".." in cleaned:
        raise TailorCVValidationError(
            f"Invalid {label}: '{value}'. Expected a valid alphanumeric/UUID identifier."
        )
    return cleaned


class TailorCVBackendClient:
    """Strictly read-only authenticated HTTP client wrapping the running TailorCV backend."""

    def __init__(self, config: McpServerConfig) -> None:
        self.config = config
        self._runtime: RuntimeDiscoveryInfo | None = None
        self._lock = asyncio.Lock()

    async def get_runtime(self, *, force_refresh: bool = False) -> RuntimeDiscoveryInfo:
        async with self._lock:
            if self._runtime is None or force_refresh:
                try:
                    self._runtime = await asyncio.to_thread(
                        discover_active_runtime, self.config
                    )
                except TailorCVDiscoveryError as exc:
                    self._runtime = None
                    raise TailorCVUnavailableError(str(exc)) from exc
            return self._runtime

    async def invalidate_runtime(self) -> None:
        async with self._lock:
            self._runtime = None

    async def get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        authenticated: bool = True,
    ) -> Any:
        """Perform a GET request, reconnecting once automatically on backend restart."""
        return await self._request_json("GET", path, params=params, authenticated=authenticated)

    async def _request_raw(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        authenticated: bool = True,
    ) -> httpx.Response:
        """Perform an authenticated HTTP request, reconnecting once on backend restart."""
        runtime = await self.get_runtime(force_refresh=False)
        for attempt in range(2):
            headers: dict[str, str] = {
                "Accept": "application/json",
                "X-TailorCV-Client": "mcp",
            }
            if authenticated:
                headers["X-TailorCV-Token"] = runtime.token

            try:
                async with httpx.AsyncClient(
                    base_url=runtime.base_url,
                    timeout=self.config.request_timeout_seconds,
                ) as client:
                    response = await client.request(
                        method,
                        path,
                        params=params,
                        json=json_body,
                        headers=headers,
                    )
            except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError, OSError) as exc:
                logger.warning("Backend request failed (%s); attempting rediscovery", type(exc).__name__)
                if attempt == 0:
                    runtime = await self.get_runtime(force_refresh=True)
                    continue
                await self.invalidate_runtime()
                raise TailorCVUnavailableError(
                    "TailorCV local backend connection lost. Ensure TailorCV is open and retry."
                ) from exc

            if response.status_code in (401, 403):
                if attempt == 0:
                    logger.info("Backend IPC token rotated; refreshing runtime discovery")
                    runtime = await self.get_runtime(force_refresh=True)
                    continue
                await self.invalidate_runtime()
                raise TailorCVAuthError(
                    "TailorCV rejected the local IPC credential after reconnection."
                )

            if response.status_code == 404:
                detail = self._extract_error_detail(response) or "Requested record was not found."
                raise TailorCVNotFoundError(detail)

            if response.status_code == 409:
                try:
                    conflict_payload = response.json()
                    if not isinstance(conflict_payload, dict):
                        conflict_payload = {}
                except Exception:
                    conflict_payload = {}
                detail = self._extract_error_detail(response) or "Conflict detected."
                if "references" in conflict_payload and isinstance(conflict_payload["references"], list):
                    refs = ", ".join(
                        f"{r.get('source_type')}:{r.get('title')} ({r.get('usage')})"
                        for r in conflict_payload["references"]
                        if isinstance(r, dict)
                    )
                    if refs:
                        detail = f"{detail} Referenced by: {refs}"
                raise TailorCVConflictError(detail, payload=conflict_payload)

            if response.status_code in (400, 422):
                detail = self._extract_error_detail(response) or "Invalid request parameter."
                raise TailorCVValidationError(detail)

            if response.status_code >= 500:
                detail = self._extract_error_detail(response) or f"Backend returned HTTP {response.status_code}."
                raise TailorCVClientError(detail)

            response.raise_for_status()
            return response

        raise TailorCVUnavailableError("Unable to reach active TailorCV backend.")

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        authenticated: bool = True,
    ) -> Any:
        response = await self._request_raw(
            method,
            path,
            params=params,
            json_body=json_body,
            authenticated=authenticated,
        )
        return response.json()

    async def _post_export_metadata(
        self, path: str, *, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        response = await self._request_raw("POST", path, params=params)
        export_id = response.headers.get("X-TailorCV-Export-Id")
        if not export_id:
            raise TailorCVClientError("Backend export succeeded without returning an export ID.")
        return await self.get_json(f"/api/exports/{quote(export_id, safe='')}")

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str | None:
        try:
            body = response.json()
            if isinstance(body, dict):
                detail = body.get("detail")
                if isinstance(detail, str):
                    return detail
                if isinstance(detail, list):
                    msgs = [
                        f"{'.'.join(str(x) for x in item.get('loc', []))}: {item.get('msg', '')}".strip(": ")
                        for item in detail
                        if isinstance(item, dict)
                    ]
                    if msgs:
                        return "; ".join(msgs)
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------
    # Typed Read-Only Domain Accessors (strictly GET endpoints)
    # ------------------------------------------------------------------
    async def fetch_status(self) -> dict[str, Any]:
        runtime = await self.get_runtime(force_refresh=True)
        root_health = await self.get_json("/health", authenticated=False)
        api_health = await self.get_json("/api/health", authenticated=True)
        system_info = await self.get_json("/api/system/info", authenticated=True)
        schema_info = await self.get_json("/api/resumes/schema", authenticated=True)
        vault_summary = await self.get_json("/api/career-vault/summary", authenticated=True)
        return {
            "runtime": {
                "pid": runtime.pid,
                "port": runtime.port,
                "env": runtime.env,
                "started_at": runtime.started_at,
            },
            "root_health": root_health,
            "api_health": api_health,
            "system_info": system_info,
            "schema_info": schema_info,
            "vault_summary": vault_summary,
        }

    async def get_career_vault(self) -> dict[str, Any]:
        return await self.get_json("/api/career-vault")

    async def get_career_section(self, section_slug: str) -> Any:
        safe_slug = quote(section_slug, safe="-")
        return await self.get_json(f"/api/career-vault/{safe_slug}")

    async def list_resumes(
        self, *, project_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if project_id:
            params["project_id"] = validate_stable_id(project_id, "project_id")
        if status:
            params["status"] = status
        return await self.get_json("/api/resumes", params=params or None)

    async def get_resume(self, resume_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self.get_json(f"/api/resumes/{quote(safe_id, safe='')}")

    async def list_templates(self) -> list[dict[str, Any]]:
        return await self.get_json("/api/templates")

    async def get_template(self, template_id: str) -> dict[str, Any]:
        safe_tpl = validate_stable_id(template_id, "template_id")
        return await self.get_json(f"/api/templates/{quote(safe_tpl, safe='')}")

    async def list_assets(
        self,
        *,
        category: str | None = None,
        query: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, str] = {}
        if category:
            params["category"] = category
        if query:
            params["q"] = query
        return await self.get_json("/api/assets", params=params or None)

    async def list_cover_letters(
        self, *, project_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if project_id:
            params["project_id"] = validate_stable_id(project_id, "project_id")
        if status:
            params["status"] = status
        return await self.get_json("/api/cover-letters", params=params or None)

    async def get_cover_letter(self, cover_letter_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(cover_letter_id, "cover_letter_id")
        return await self.get_json(f"/api/cover-letters/{quote(safe_id, safe='')}")

    # ------------------------------------------------------------------
    # Career Vault Write Accessors (strictly scoped to /api/career-vault/*)
    # ------------------------------------------------------------------
    async def create_career_singleton(
        self, section_slug: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_slug = quote(section_slug, safe="-")
        return await self._request_json("POST", f"/api/career-vault/{safe_slug}", json_body=payload)

    async def update_career_singleton(
        self, section_slug: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_slug = quote(section_slug, safe="-")
        return await self._request_json("PUT", f"/api/career-vault/{safe_slug}", json_body=payload)

    async def create_career_entry(
        self, section_slug: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_slug = quote(section_slug, safe="-")
        return await self._request_json("POST", f"/api/career-vault/{safe_slug}", json_body=payload)

    async def update_career_entry(
        self, section_slug: str, entry_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_slug = quote(section_slug, safe="-")
        safe_id = validate_stable_id(entry_id, "entry_id")
        return await self._request_json(
            "PUT",
            f"/api/career-vault/{safe_slug}/{quote(safe_id, safe='')}",
            json_body=payload,
        )

    async def reorder_career_entries(
        self, section_slug: str, ids: list[str]
    ) -> list[dict[str, Any]]:
        safe_slug = quote(section_slug, safe="-")
        validated_ids = [validate_stable_id(item, "entry_id") for item in ids]
        return await self._request_json(
            "PUT",
            f"/api/career-vault/{safe_slug}/reorder",
            json_body={"ids": validated_ids},
        )

    async def populate_career_vault(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request_json(
            "POST",
            "/api/career-vault/populate",
            json_body=payload,
        )

    async def delete_career_singleton(self, section_slug: str) -> dict[str, Any]:
        safe_slug = quote(section_slug, safe="-")
        return await self._request_json("DELETE", f"/api/career-vault/{safe_slug}")

    async def delete_career_entry(self, section_slug: str, entry_id: str) -> dict[str, Any]:
        safe_slug = quote(section_slug, safe="-")
        safe_id = validate_stable_id(entry_id, "entry_id")
        return await self._request_json(
            "DELETE",
            f"/api/career-vault/{safe_slug}/{quote(safe_id, safe='')}",
        )

    # ------------------------------------------------------------------
    # Application Projects Accessors
    # ------------------------------------------------------------------
    async def list_projects(
        self, *, include_archived: bool = True, status: str | None = None
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"include_archived": str(include_archived).lower()}
        if status:
            params["status"] = status
        return await self.get_json("/api/projects", params=params)

    async def get_project(self, project_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(project_id, "project_id")
        return await self.get_json(f"/api/projects/{quote(safe_id, safe='')}")

    async def create_project(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request_json("POST", "/api/projects", json_body=payload)

    async def update_project(
        self, project_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(project_id, "project_id")
        return await self._request_json(
            "PATCH", f"/api/projects/{quote(safe_id, safe='')}", json_body=payload
        )

    async def rename_project(
        self, project_id: str, name: str, *, update_folder_slug: bool = True
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(project_id, "project_id")
        return await self._request_json(
            "POST",
            f"/api/projects/{quote(safe_id, safe='')}/rename",
            json_body={"name": name, "update_folder_slug": update_folder_slug},
        )

    async def archive_project(self, project_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(project_id, "project_id")
        return await self._request_json(
            "POST", f"/api/projects/{quote(safe_id, safe='')}/archive"
        )

    async def delete_project(self, project_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(project_id, "project_id")
        return await self._request_json(
            "DELETE", f"/api/projects/{quote(safe_id, safe='')}"
        )

    async def list_project_documents(self, project_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(project_id, "project_id")
        return await self.get_json(f"/api/projects/{quote(safe_id, safe='')}/documents")

    async def associate_resume_to_project(
        self, project_id: str, resume_id: str
    ) -> dict[str, Any]:
        safe_pid = validate_stable_id(project_id, "project_id")
        safe_rid = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "POST",
            f"/api/projects/{quote(safe_pid, safe='')}/resumes",
            json_body={"document_id": safe_rid},
        )

    async def detach_resume_from_project(
        self, project_id: str, resume_id: str
    ) -> dict[str, Any]:
        safe_pid = validate_stable_id(project_id, "project_id")
        safe_rid = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "DELETE",
            f"/api/projects/{quote(safe_pid, safe='')}/resumes/{quote(safe_rid, safe='')}",
        )

    async def associate_cover_letter_to_project(
        self, project_id: str, cover_letter_id: str
    ) -> dict[str, Any]:
        safe_pid = validate_stable_id(project_id, "project_id")
        safe_clid = validate_stable_id(cover_letter_id, "cover_letter_id")
        return await self._request_json(
            "POST",
            f"/api/projects/{quote(safe_pid, safe='')}/cover-letters",
            json_body={"document_id": safe_clid},
        )

    async def detach_cover_letter_from_project(
        self, project_id: str, cover_letter_id: str
    ) -> dict[str, Any]:
        safe_pid = validate_stable_id(project_id, "project_id")
        safe_clid = validate_stable_id(cover_letter_id, "cover_letter_id")
        return await self._request_json(
            "DELETE",
            f"/api/projects/{quote(safe_pid, safe='')}/cover-letters/{quote(safe_clid, safe='')}",
        )

    async def list_project_exports(self, project_id: str) -> list[dict[str, Any]]:
        safe_id = validate_stable_id(project_id, "project_id")
        return await self.get_json(f"/api/projects/{quote(safe_id, safe='')}/exports")

    async def export_project_package(
        self, project_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(project_id, "project_id")
        return await self._request_json(
            "POST",
            f"/api/projects/{quote(safe_id, safe='')}/export-package",
            json_body=payload,
        )

    # ------------------------------------------------------------------
    # Resumes, Document Editor, Layouts & Versions Accessors
    # ------------------------------------------------------------------
    @staticmethod
    def _version_params(expected_version: int | None) -> dict[str, Any] | None:
        return {"expected_version": expected_version} if expected_version is not None else None

    async def get_resume_schema(self) -> dict[str, Any]:
        return await self.get_json("/api/resumes/schema")

    async def validate_and_migrate_resume(self, raw_document: dict[str, Any]) -> dict[str, Any]:
        return await self._request_json("POST", "/api/resumes/migrate", json_body=raw_document)

    async def create_resume(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request_json("POST", "/api/resumes", json_body=payload)

    async def update_resume(
        self, resume_id: str, payload: dict[str, Any], *, expected_version: int | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "PATCH",
            f"/api/resumes/{quote(safe_id, safe='')}",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def duplicate_resume(
        self, resume_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "POST",
            f"/api/resumes/{quote(safe_id, safe='')}/duplicate",
            json_body=payload,
        )

    async def archive_resume(
        self, resume_id: str, *, expected_version: int | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "POST",
            f"/api/resumes/{quote(safe_id, safe='')}/archive",
            params=self._version_params(expected_version),
        )

    async def delete_resume(self, resume_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self._request_json("DELETE", f"/api/resumes/{quote(safe_id, safe='')}")

    async def replace_resume_document(
        self,
        resume_id: str,
        document: dict[str, Any],
        *,
        save_mode: str = "manual",
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        params: dict[str, Any] = {"save_mode": save_mode}
        if expected_version is not None:
            params["expected_version"] = expected_version
        return await self._request_json(
            "PUT",
            f"/api/resumes/{quote(safe_id, safe='')}/document",
            params=params,
            json_body=document,
        )

    async def preview_resume(
        self, resume_id: str, *, template_override: str | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        params = {"template": template_override} if template_override else None
        return await self.get_json(f"/api/resumes/{quote(safe_id, safe='')}/preview", params=params)

    async def update_page_configuration(
        self, resume_id: str, payload: dict[str, Any], *, expected_version: int | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "PUT",
            f"/api/resumes/{quote(safe_id, safe='')}/page-config",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def update_template_options(
        self, resume_id: str, payload: dict[str, Any], *, expected_version: int | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "PUT",
            f"/api/resumes/{quote(safe_id, safe='')}/template-options",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def update_layout_config(
        self, resume_id: str, payload: dict[str, Any], *, expected_version: int | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "PUT",
            f"/api/resumes/{quote(safe_id, safe='')}/layout-config",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def add_section(
        self, resume_id: str, payload: dict[str, Any], *, expected_version: int | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "POST",
            f"/api/resumes/{quote(safe_id, safe='')}/sections",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def update_section(
        self,
        resume_id: str,
        section_id: str,
        payload: dict[str, Any],
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_sid = validate_stable_id(section_id, "section_id")
        return await self._request_json(
            "PATCH",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/{quote(safe_sid, safe='')}",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def reorder_sections(
        self,
        resume_id: str,
        section_ids: list[str],
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        validated_secs = [validate_stable_id(s, "section_id") for s in section_ids]
        return await self._request_json(
            "PUT",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/reorder",
            params=self._version_params(expected_version),
            json_body={"section_ids": validated_secs},
        )

    async def delete_section(
        self,
        resume_id: str,
        section_id: str,
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_sid = validate_stable_id(section_id, "section_id")
        return await self._request_json(
            "DELETE",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/{quote(safe_sid, safe='')}",
            params=self._version_params(expected_version),
        )

    async def add_content_block(
        self,
        resume_id: str,
        section_id: str,
        payload: dict[str, Any],
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_sid = validate_stable_id(section_id, "section_id")
        return await self._request_json(
            "POST",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/{quote(safe_sid, safe='')}/blocks",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def update_content_block(
        self,
        resume_id: str,
        section_id: str,
        element_id: str,
        payload: dict[str, Any],
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_sid = validate_stable_id(section_id, "section_id")
        safe_eid = validate_stable_id(element_id, "element_id")
        return await self._request_json(
            "PATCH",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/{quote(safe_sid, safe='')}/blocks/{quote(safe_eid, safe='')}",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def reorder_content_blocks(
        self,
        resume_id: str,
        section_id: str,
        element_ids: list[str],
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_sid = validate_stable_id(section_id, "section_id")
        validated_eids = [validate_stable_id(e, "element_id") for e in element_ids]
        return await self._request_json(
            "PUT",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/{quote(safe_sid, safe='')}/blocks/reorder",
            params=self._version_params(expected_version),
            json_body={"element_ids": validated_eids},
        )

    async def duplicate_content_block(
        self,
        resume_id: str,
        section_id: str,
        element_id: str,
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_sid = validate_stable_id(section_id, "section_id")
        safe_eid = validate_stable_id(element_id, "element_id")
        return await self._request_json(
            "POST",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/{quote(safe_sid, safe='')}/blocks/{quote(safe_eid, safe='')}/duplicate",
            params=self._version_params(expected_version),
        )

    async def delete_content_block(
        self,
        resume_id: str,
        section_id: str,
        element_id: str,
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_sid = validate_stable_id(section_id, "section_id")
        safe_eid = validate_stable_id(element_id, "element_id")
        return await self._request_json(
            "DELETE",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/{quote(safe_sid, safe='')}/blocks/{quote(safe_eid, safe='')}",
            params=self._version_params(expected_version),
        )

    async def update_element_styling(
        self,
        resume_id: str,
        section_id: str,
        element_id: str,
        payload: dict[str, Any],
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_sid = validate_stable_id(section_id, "section_id")
        safe_eid = validate_stable_id(element_id, "element_id")
        return await self._request_json(
            "PATCH",
            f"/api/resumes/{quote(safe_rid, safe='')}/sections/{quote(safe_sid, safe='')}/blocks/{quote(safe_eid, safe='')}/style",
            params=self._version_params(expected_version),
            json_body=payload,
        )

    async def list_resume_versions(self, resume_id: str) -> list[dict[str, Any]]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        return await self.get_json(f"/api/resumes/{quote(safe_rid, safe='')}/versions")

    async def get_resume_version(
        self, resume_id: str, version_id: str
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_vid = validate_stable_id(version_id, "version_id")
        return await self.get_json(
            f"/api/resumes/{quote(safe_rid, safe='')}/versions/{quote(safe_vid, safe='')}"
        )

    async def create_resume_snapshot(
        self, resume_id: str, label: str = ""
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        return await self._request_json(
            "POST",
            f"/api/resumes/{quote(safe_rid, safe='')}/versions",
            json_body={"label": label},
        )

    async def restore_resume_version(
        self,
        resume_id: str,
        version_id: str,
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        safe_rid = validate_stable_id(resume_id, "resume_id")
        safe_vid = validate_stable_id(version_id, "version_id")
        return await self._request_json(
            "POST",
            f"/api/resumes/{quote(safe_rid, safe='')}/versions/{quote(safe_vid, safe='')}/restore",
            params=self._version_params(expected_version),
        )

    # ------------------------------------------------------------------
    # Templates Accessors
    # ------------------------------------------------------------------
    async def save_template_config(
        self, template_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_tpl = validate_stable_id(template_id, "template_id")
        return await self._request_json(
            "PUT", f"/api/templates/{quote(safe_tpl, safe='')}", json_body=payload
        )

    async def duplicate_template(
        self, template_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_tpl = validate_stable_id(template_id, "template_id")
        return await self._request_json(
            "POST",
            f"/api/templates/{quote(safe_tpl, safe='')}/duplicate",
            json_body=payload,
        )

    async def reset_template_config(self, template_id: str) -> dict[str, Any]:
        safe_tpl = validate_stable_id(template_id, "template_id")
        return await self._request_json(
            "POST", f"/api/templates/{quote(safe_tpl, safe='')}/reset"
        )

    async def delete_custom_template(self, template_id: str) -> dict[str, Any]:
        safe_tpl = validate_stable_id(template_id, "template_id")
        return await self._request_json(
            "DELETE", f"/api/templates/{quote(safe_tpl, safe='')}"
        )

    # ------------------------------------------------------------------
    # Assets Accessors
    # ------------------------------------------------------------------
    async def get_asset(self, asset_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(asset_id, "asset_id")
        return await self.get_json(f"/api/assets/{quote(safe_id, safe='')}")

    async def get_asset_references(self, asset_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(asset_id, "asset_id")
        return await self.get_json(f"/api/assets/{quote(safe_id, safe='')}/references")

    async def upload_asset_base64(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request_json("POST", "/api/assets/base64", json_body=payload)

    async def update_asset(
        self, asset_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(asset_id, "asset_id")
        return await self._request_json(
            "PATCH", f"/api/assets/{quote(safe_id, safe='')}", json_body=payload
        )

    async def delete_asset(self, asset_id: str, *, force: bool = False) -> dict[str, Any]:
        safe_id = validate_stable_id(asset_id, "asset_id")
        return await self._request_json(
            "DELETE",
            f"/api/assets/{quote(safe_id, safe='')}",
            params={"force": str(force).lower()},
        )

    # ------------------------------------------------------------------
    # Cover Letters Accessors
    # ------------------------------------------------------------------
    async def create_cover_letter(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request_json("POST", "/api/cover-letters", json_body=payload)

    async def update_cover_letter(
        self, cover_letter_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(cover_letter_id, "cover_letter_id")
        return await self._request_json(
            "PATCH", f"/api/cover-letters/{quote(safe_id, safe='')}", json_body=payload
        )

    async def delete_cover_letter(self, cover_letter_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(cover_letter_id, "cover_letter_id")
        return await self._request_json(
            "DELETE", f"/api/cover-letters/{quote(safe_id, safe='')}"
        )

    async def preview_cover_letter(self, cover_letter_id: str) -> dict[str, Any]:
        safe_id = validate_stable_id(cover_letter_id, "cover_letter_id")
        return await self.get_json(f"/api/cover-letters/{quote(safe_id, safe='')}/preview")

    # ------------------------------------------------------------------
    # Exports & Settings Accessors
    # ------------------------------------------------------------------
    async def export_resume_pdf(
        self,
        resume_id: str,
        *,
        template_override: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        params: dict[str, Any] = {}
        if template_override:
            params["template"] = template_override
        if project_id:
            params["project_id"] = validate_stable_id(project_id, "project_id")
        return await self._post_export_metadata(
            f"/api/resumes/{quote(safe_id, safe='')}/export/pdf",
            params=params or None,
        )

    async def export_resume_docx(
        self,
        resume_id: str,
        *,
        template_override: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(resume_id, "resume_id")
        params: dict[str, Any] = {}
        if template_override:
            params["template"] = template_override
        if project_id:
            params["project_id"] = validate_stable_id(project_id, "project_id")
        return await self._post_export_metadata(
            f"/api/resumes/{quote(safe_id, safe='')}/export/docx",
            params=params or None,
        )

    async def export_cover_letter_pdf(
        self, cover_letter_id: str, *, project_id: str | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(cover_letter_id, "cover_letter_id")
        params = (
            {"project_id": validate_stable_id(project_id, "project_id")}
            if project_id
            else None
        )
        return await self._post_export_metadata(
            f"/api/cover-letters/{quote(safe_id, safe='')}/export/pdf", params=params
        )

    async def export_cover_letter_docx(
        self, cover_letter_id: str, *, project_id: str | None = None
    ) -> dict[str, Any]:
        safe_id = validate_stable_id(cover_letter_id, "cover_letter_id")
        params = (
            {"project_id": validate_stable_id(project_id, "project_id")}
            if project_id
            else None
        )
        return await self._post_export_metadata(
            f"/api/cover-letters/{quote(safe_id, safe='')}/export/docx", params=params
        )

    async def list_export_history(
        self,
        *,
        document_id: str | None = None,
        document_type: str | None = None,
        project_id: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if document_id:
            params["document_id"] = validate_stable_id(document_id, "document_id")
        if document_type:
            params["document_type"] = document_type
        if project_id:
            params["project_id"] = validate_stable_id(project_id, "project_id")
        return await self.get_json("/api/exports", params=params or None)

    async def get_export_location(self) -> dict[str, Any]:
        return await self.get_json("/api/settings/export-location")

    async def set_export_location(self, export_dir: str) -> dict[str, Any]:
        return await self._request_json(
            "PUT", "/api/settings/export-location", json_body={"export_dir": export_dir}
        )

    async def reset_export_location(self) -> dict[str, Any]:
        return await self._request_json("POST", "/api/settings/export-location/reset")

    async def open_export_folder(self, path: str | None = None) -> dict[str, Any]:
        return await self._request_json(
            "POST",
            "/api/settings/export-location/open",
            json_body={"path": path} if path else {},
        )

    async def get_system_info(self) -> dict[str, Any]:
        return await self.get_json("/api/system/info")
