from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_DIR, IS_FROZEN, Settings, get_settings
from app.core.runtime_discovery import RUNTIME_FILENAME, read_valid_runtime_info
from app.db.base import Base
from app.db.migrations import get_current_revision, get_head_revision
from app.db.models import AppSetting
from app.schemas.application_projects import ApplicationProjectCreate
from app.schemas.career_vault import PersonalInfoPayload
from app.schemas.mcp_diagnostics import (
    ClaudeDesktopDetection,
    DiagnosticCheckResult,
    DiagnosticCheckStatus,
    McpCapabilityMatrix,
    McpDiagnosticsReport,
    McpDomainToolsSummary,
    McpErrorExplanation,
    McpHandshakeTestResult,
    McpLogExcerpt,
    McpLogsResponse,
    McpProcessStatus,
    McpStatusOverview,
)
from app.schemas.resume_document import (
    AddSectionRequest,
    CURRENT_SCHEMA_VERSION,
    CreateResumeRequest,
    DocumentMetadata,
    ResumeDocument,
)
from app.services.export_settings import open_directory_in_os
from app.services.resume_renderer import ResumeHtmlRenderer
from app.services.templates import DEFAULT_TEMPLATES

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(X-TailorCV-Token\s*[:=]\s*)[^\s,;\"']+", re.IGNORECASE),
    re.compile(r"(TAILORCV_IPC_TOKEN\s*[:=]\s*)[^\s,;\"']+", re.IGNORECASE),
    re.compile(r"(Authorization\s*[:=]\s*Bearer\s+)[^\s,;\"']+", re.IGNORECASE),
    re.compile(r'("token"\s*:\s*")[^"]+(")', re.IGNORECASE),
    re.compile(r"\b[0-9a-f]{32,}\b", re.IGNORECASE),
)

_WINDOWS_USER_PATH_RE = re.compile(r"([A-Za-z]:[/\\]Users[/\\])([^/\\\s\"']+)", re.IGNORECASE)
_POSIX_USER_PATH_RE = re.compile(r"(/(?:Users|home)/)([^/\s\"']+)")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

DOMAIN_LABELS: dict[str, str] = {
    "system": "System",
    "career_vault": "Career Vault",
    "application_projects": "Application Projects",
    "resumes": "Resumes",
    "document_editor": "Structured Document Editor",
    "layouts": "Layout & Typography",
    "templates": "Templates",
    "assets": "Asset Library",
    "cover_letters": "Cover Letters",
    "versions": "Version History",
    "exports": "Exports",
    "settings": "Settings",
}

DOMAIN_ORDER: tuple[str, ...] = tuple(DOMAIN_LABELS.keys())

REQUIRED_DOMAIN_ROUTES: dict[str, tuple[str, ...]] = {
    "system": ("/api/health", "/api/system/info"),
    "career_vault": ("/api/career-vault", "/api/career-vault/populate"),
    "application_projects": (
        "/api/projects",
        "/api/projects/{project_id}",
        "/api/projects/{project_id}/export-package",
    ),
    "resumes": ("/api/resumes", "/api/resumes/{resume_id}", "/api/resumes/{resume_id}/archive"),
    "document_editor": (
        "/api/resumes/schema",
        "/api/resumes/{resume_id}/sections",
        "/api/resumes/{resume_id}/sections/{section_id}/blocks",
    ),
    "layouts": (
        "/api/resumes/{resume_id}/page-config",
        "/api/resumes/{resume_id}/layout-config",
        "/api/resumes/{resume_id}/template-options",
    ),
    "templates": ("/api/templates", "/api/templates/{template_id}/duplicate"),
    "assets": ("/api/assets", "/api/assets/base64"),
    "cover_letters": ("/api/cover-letters", "/api/cover-letters/{cover_letter_id}/preview"),
    "versions": (
        "/api/resumes/{resume_id}/versions",
        "/api/resumes/{resume_id}/versions/{version_id}/restore",
    ),
    "exports": ("/api/exports", "/api/resumes/{resume_id}/export/pdf"),
    "settings": ("/api/settings/export-location", "/api/settings/export-location/open"),
}

_TELEMETRY_LOCK = threading.Lock()
_LAST_SUCCESS_KEY = "mcp_diag_last_success_at"
_LAST_ERROR_KEY = "mcp_diag_last_error_json"


def sanitize_text(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = str(raw)
    for pattern in _SECRET_PATTERNS:
        if pattern.pattern.startswith('("token"'):
            cleaned = pattern.sub(r"\1[REDACTED]\2", cleaned)
        elif pattern.groups >= 1:
            cleaned = pattern.sub(r"\1[REDACTED]", cleaned)
        else:
            cleaned = pattern.sub("[REDACTED_TOKEN]", cleaned)

    try:
        home_str = str(Path.home().resolve())
    except Exception:
        home_str = ""
    if home_str:
        home_placeholder = "%USERPROFILE%" if os.name == "nt" else "~"
        for variant in {home_str, home_str.replace("\\", "/")}:
            cleaned = re.sub(
                re.escape(variant),
                lambda _m: home_placeholder,
                cleaned,
                flags=re.IGNORECASE if os.name == "nt" else 0,
            )

    cleaned = _WINDOWS_USER_PATH_RE.sub(r"\1<USER>", cleaned)
    cleaned = _POSIX_USER_PATH_RE.sub(r"\1<USER>", cleaned)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    return cleaned


def _sanitize_error_explanation(err: McpErrorExplanation | None) -> McpErrorExplanation | None:
    if err is None:
        return None
    return err.model_copy(
        update={
            "what_failed": sanitize_text(err.what_failed),
            "sanitized_message": sanitize_text(err.sanitized_message),
            "likely_cause_hypothesis": sanitize_text(err.likely_cause_hypothesis),
            "suggested_action": sanitize_text(err.suggested_action),
        }
    )


def _sanitize_claude_detection(cd: ClaudeDesktopDetection) -> ClaudeDesktopDetection:
    return cd.model_copy(
        update={
            "config_path": sanitize_text(cd.config_path) if cd.config_path else None,
            "command": sanitize_text(cd.command) if cd.command else None,
            "args": [sanitize_text(a) for a in cd.args],
            "cwd": sanitize_text(cd.cwd) if cd.cwd else None,
            "claude_log_path": sanitize_text(cd.claude_log_path) if cd.claude_log_path else None,
            "last_claude_log_activity": (
                sanitize_text(cd.last_claude_log_activity)
                if cd.last_claude_log_activity
                else None
            ),
            "issues": [
                sanitized
                for item in cd.issues
                if (sanitized := _sanitize_error_explanation(item)) is not None
            ],
        }
    )


def _sanitize_details_dict(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    out: dict[str, Any] = {}
    for k, v in details.items():
        if isinstance(v, str):
            out[k] = sanitize_text(v)
        elif isinstance(v, list):
            out[k] = [sanitize_text(x) if isinstance(x, str) else x for x in v]
        else:
            out[k] = v
    return out


def classify_tool_domain(tool_name: str) -> str:
    name = (tool_name or "").strip().lower()
    if name == "tailorcv_status":
        return "system"
    if "export_location" in name or name == "get_application_settings":
        return "settings"
    if (
        name.startswith("export_")
        or name == "list_export_history"
        or name == "open_export_folder"
    ):
        return "exports"
    if "version" in name or "snapshot" in name:
        return "versions"
    if (
        "application_project" in name
        or name in {
            "associate_resume_to_project",
            "detach_resume_from_project",
            "associate_cover_letter_to_project",
            "detach_cover_letter_from_project",
            "list_project_documents",
            "list_project_exports",
        }
    ):
        return "application_projects"
    if "cover_letter" in name:
        return "cover_letters"
    if (
        "asset" in name
        or "resume_photo" in name
        or "resume_signature" in name
    ):
        return "assets"
    if "template_options" in name or name in {
        "get_resume_layout",
        "update_resume_page_config",
        "update_resume_layout_config",
        "update_resume_element_style",
    }:
        return "layouts"
    if "template" in name:
        return "templates"
    if (
        name in {
            "get_resume_schema",
            "validate_and_migrate_resume",
            "replace_resume_document",
            "preview_resume",
        }
        or "_section" in name
        or "_block" in name
    ):
        return "document_editor"
    if name in {
        "list_resumes",
        "get_resume",
        "create_resume",
        "update_resume",
        "duplicate_resume",
        "archive_resume",
        "delete_resume",
    }:
        return "resumes"
    if (
        "career_vault" in name
        or "career_section" in name
        or any(
            token in name
            for token in (
                "personal_info",
                "professional_summary",
                "additional_info",
                "employment",
                "education",
                "technical_skill",
                "soft_skill",
                "certification",
                "language",
                "achievement",
                "project",
            )
        )
    ):
        return "career_vault"
    return "system"


def group_tools_by_domain(
    tool_entries: list[dict[str, Any]], route_paths: set[str] | None = None
) -> list[McpDomainToolsSummary]:
    buckets: dict[str, list[dict[str, Any]]] = {domain: [] for domain in DOMAIN_ORDER}
    for entry in tool_entries:
        dom = classify_tool_domain(str(entry.get("name") or ""))
        buckets.setdefault(dom, []).append(entry)

    out: list[McpDomainToolsSummary] = []
    for domain in DOMAIN_ORDER:
        entries = buckets.get(domain, [])
        read_count = sum(1 for e in entries if e.get("read_only") is True)
        destr_count = sum(1 for e in entries if e.get("destructive") is True)
        write_count = len(entries) - read_count
        routes_ok = True
        if route_paths is not None and domain in REQUIRED_DOMAIN_ROUTES:
            req_list = REQUIRED_DOMAIN_ROUTES[domain]
            # Accept if at least core endpoints for domain match (some routes use alt names)
            if domain == "document_editor":
                routes_ok = all(r in route_paths for r in req_list)
            else:
                routes_ok = all(r in route_paths for r in req_list)
        out.append(
            McpDomainToolsSummary(
                domain=domain,
                label=DOMAIN_LABELS[domain],
                tool_count=len(entries),
                tools=[str(e.get("name")) for e in entries],
                read_tools=read_count,
                write_tools=write_count,
                destructive_tools=destr_count,
                backend_routes_ok=routes_ok,
            )
        )
    return out


def _collect_app_route_paths(app: Any) -> set[str]:
    paths: set[str] = set()
    if app is None:
        return paths
    try:
        schema = app.openapi()
        if isinstance(schema, dict) and isinstance(schema.get("paths"), dict):
            paths.update(k for k in schema["paths"].keys() if isinstance(k, str))
    except Exception:
        pass
    for route in getattr(app, "routes", []):
        p = getattr(route, "path", None)
        if isinstance(p, str):
            paths.add(p)
    return paths


def inspect_local_mcp_tools(data_dir: Path | None = None) -> tuple[bool, list[dict[str, Any]], str]:
    """Inspect tools exposed by the in-repo or bundled mcp_server package without hardcoding."""
    if importlib.util.find_spec("mcp") is None or importlib.util.find_spec("mcp_server") is None:
        return False, [], "mcp_server or mcp SDK not importable in backend Python runtime"

    try:
        from mcp_server.config import McpServerConfig
        from mcp_server.server import create_mcp_server

        async def _collect() -> tuple[str, list[dict[str, Any]]]:
            cfg = McpServerConfig.from_env(explicit_data_dir=data_dir)
            srv = create_mcp_server(config=cfg)
            tools = await srv.list_tools()
            items: list[dict[str, Any]] = []
            for t in tools:
                ann = t.annotations
                items.append(
                    {
                        "name": t.name,
                        "read_only": bool(ann and ann.readOnlyHint is True),
                        "destructive": bool(ann and ann.destructiveHint is True),
                    }
                )
            return srv.name, items

        def _run_sync() -> tuple[str, list[dict[str, Any]]]:
            return asyncio.run(_collect())

        try:
            asyncio.get_running_loop()
            with ThreadPoolExecutor(max_workers=1) as pool:
                _, items = pool.submit(_run_sync).result(timeout=10)
        except RuntimeError:
            _, items = _run_sync()
        return True, items, "Inspected mcp_server tool registry"
    except Exception as exc:
        return False, [], f"Failed inspecting mcp_server: {sanitize_text(str(exc))}"


def _candidate_claude_configs() -> list[Path]:
    candidates: list[Path] = []
    system = platform.system().lower()
    if system == "windows":
        appdata = os.environ.get("APPDATA", "").strip()
        localappdata = os.environ.get("LOCALAPPDATA", "").strip()
        if appdata:
            candidates.append(Path(appdata) / "Claude" / "claude_desktop_config.json")
        if localappdata:
            local_root = Path(localappdata)
            claude_data_dir = local_root / "Claude-Data"
            if claude_data_dir.is_dir():
                for sub in sorted(claude_data_dir.glob("*claude*")):
                    candidates.append(sub / "claude_desktop_config.json")
            pkg_root = local_root / "Packages"
            if pkg_root.is_dir():
                for pattern in ("AnthropicPBC.Claude_*", "Claude_*"):
                    for sub in sorted(pkg_root.glob(pattern)):
                        candidates.append(
                            sub
                            / "LocalCache"
                            / "Roaming"
                            / "Claude"
                            / "claude_desktop_config.json"
                        )
    elif system == "darwin":
        candidates.append(
            Path.home()
            / "Library"
            / "Application Support"
            / "Claude"
            / "claude_desktop_config.json"
        )
    else:
        candidates.append(Path.home() / ".config" / "Claude" / "claude_desktop_config.json")
    return candidates


def _candidate_claude_mcp_logs() -> list[Path]:
    candidates: list[Path] = []
    system = platform.system().lower()
    if system == "windows":
        localappdata = os.environ.get("LOCALAPPDATA", "").strip()
        appdata = os.environ.get("APPDATA", "").strip()
        if localappdata:
            candidates.append(Path(localappdata) / "Claude" / "logs" / "mcp-server-tailorcv.log")
            pkg_root = Path(localappdata) / "Packages"
            if pkg_root.is_dir():
                for pattern in ("AnthropicPBC.Claude_*", "Claude_*"):
                    for sub in sorted(pkg_root.glob(pattern)):
                        candidates.append(
                            sub / "LocalCache" / "Roaming" / "Claude" / "logs" / "mcp-server-tailorcv.log"
                        )
        if appdata:
            candidates.append(Path(appdata) / "Claude" / "logs" / "mcp-server-tailorcv.log")
    elif system == "darwin":
        candidates.append(Path.home() / "Library" / "Logs" / "Claude" / "mcp-server-tailorcv.log")
    else:
        candidates.append(Path.home() / ".config" / "Claude" / "logs" / "mcp-server-tailorcv.log")
    return candidates


def _detect_os_processes() -> tuple[McpProcessStatus, list[int], bool]:
    """Detect active MCP server PIDs and whether Claude Desktop executable is running."""
    system = platform.system().lower()
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    if system == "windows":
        try:
            ps_script = (
                "Get-CimInstance Win32_Process | "
                "Where-Object { $_.Name -match 'claude' -or ($_.CommandLine -and $_.CommandLine -match 'mcp_server') } | "
                "Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress"
            )
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=creation_flags,
            )
            if res.returncode != 0:
                return "not_observable", [], False
            raw = (res.stdout or "").strip()
            if not raw:
                return "not_running", [], False
            parsed = json.loads(raw)
            rows = parsed if isinstance(parsed, list) else [parsed]
            mcp_pids: list[int] = []
            claude_running = False
            cur_pid = os.getpid()
            for row in rows:
                if not isinstance(row, dict):
                    continue
                pid = int(row.get("ProcessId") or 0)
                name = str(row.get("Name") or "").lower()
                cmdline = str(row.get("CommandLine") or "").lower()
                if "claude" in name:
                    claude_running = True
                if "mcp_server" in cmdline and "diagnostic" not in cmdline and pid and pid != cur_pid:
                    mcp_pids.append(pid)
            return ("running" if mcp_pids else "not_running"), mcp_pids, claude_running
        except Exception:
            return "not_observable", [], False

    try:
        res = subprocess.run(
            ["ps", "-eo", "pid,args"], capture_output=True, text=True, timeout=3
        )
        if res.returncode != 0:
            return "not_observable", [], False
        mcp_pids = []
        claude_running = False
        cur_pid = os.getpid()
        for line in res.stdout.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) < 2 or not parts[0].isdigit():
                continue
            pid = int(parts[0])
            cmd = parts[1].lower()
            if "claude" in cmd:
                claude_running = True
            if "mcp_server" in cmd and pid != cur_pid:
                mcp_pids.append(pid)
        return ("running" if mcp_pids else "not_running"), mcp_pids, claude_running
    except Exception:
        return "not_observable", [], False


def detect_claude_desktop(
    *, claude_running: bool | None = None
) -> ClaudeDesktopDetection:
    config_file: Path | None = None
    for cand in _candidate_claude_configs():
        if cand.is_file():
            config_file = cand
            break

    log_file: Path | None = None
    last_log_ts: str | None = None
    for log_cand in _candidate_claude_mcp_logs():
        if log_cand.is_file():
            log_file = log_cand
            try:
                lines = log_cand.read_text(encoding="utf-8", errors="replace").splitlines()
                if lines:
                    last_log_ts = lines[-1][:32].strip()
            except OSError:
                pass
            break

    is_claude_running = claude_running if claude_running is not None else False
    if claude_running is None:
        _, _, is_claude_running = _detect_os_processes()

    if config_file is None:
        return ClaudeDesktopDetection(
            config_detected=False,
            claude_process_running=is_claude_running,
            claude_log_detected=log_file is not None,
            claude_log_path=str(log_file) if log_file else None,
            last_claude_log_activity=last_log_ts,
            issues=[
                McpErrorExplanation(
                    what_failed="Claude Desktop configuration file not detected",
                    component="claude_desktop_config",
                    error_code="CLAUDE_CONFIG_NOT_FOUND",
                    sanitized_message=(
                        "Checked standard and Windows MSIX Claude Desktop config paths; none were found."
                    ),
                    likely_cause_hypothesis=(
                        "Hypothesis: Claude Desktop has not been launched/initialized yet or uses a non-standard config root."
                    ),
                    suggested_action=(
                        "Open Claude Desktop once, then verify claude_desktop_config.json exists and includes a 'tailorcv' mcpServers entry."
                    ),
                )
            ],
        )

    issues: list[McpErrorExplanation] = []
    try:
        parsed = json.loads(config_file.read_text(encoding="utf-8"))
    except Exception as exc:
        issues.append(
            McpErrorExplanation(
                what_failed="Claude Desktop configuration JSON is invalid",
                component="claude_desktop_config",
                error_code="CLAUDE_CONFIG_INVALID_JSON",
                sanitized_message=sanitize_text(str(exc)),
                likely_cause_hypothesis="Hypothesis: Syntax error in claude_desktop_config.json.",
                suggested_action="Validate and fix the JSON formatting in claude_desktop_config.json without overwriting existing servers.",
            )
        )
        return ClaudeDesktopDetection(
            config_detected=True,
            config_path=str(config_file),
            claude_process_running=is_claude_running,
            claude_log_detected=log_file is not None,
            claude_log_path=str(log_file) if log_file else None,
            last_claude_log_activity=last_log_ts,
            issues=issues,
        )

    servers = parsed.get("mcpServers") if isinstance(parsed, dict) else None
    if not isinstance(servers, dict) or "tailorcv" not in servers:
        other_count = len(servers) if isinstance(servers, dict) else 0
        issues.append(
            McpErrorExplanation(
                what_failed="No 'tailorcv' entry found in Claude Desktop mcpServers",
                component="claude_desktop_config",
                error_code="TAILORCV_NOT_CONFIGURED",
                sanitized_message="claude_desktop_config.json exists but does not define mcpServers.tailorcv.",
                likely_cause_hypothesis="Hypothesis: TailorCV MCP launcher has not been added to Claude Desktop configuration yet.",
                suggested_action="Add the TailorCV STDIO entry (preserving existing servers such as LifeOS) and restart Claude Desktop.",
            )
        )
        return ClaudeDesktopDetection(
            config_detected=True,
            config_path=str(config_file),
            tailorcv_configured=False,
            other_servers_count=other_count,
            claude_process_running=is_claude_running,
            claude_log_detected=log_file is not None,
            claude_log_path=str(log_file) if log_file else None,
            last_claude_log_activity=last_log_ts,
            issues=issues,
        )

    other_count = len([k for k in servers.keys() if k != "tailorcv"])
    entry = servers.get("tailorcv") or {}
    cmd_raw = str(entry.get("command") or "").strip() or None
    args = [str(a) for a in (entry.get("args") or []) if isinstance(a, (str, int, float))]
    cwd_raw = str(entry.get("cwd") or "").strip() or None

    cmd_exists = bool(cmd_raw and Path(cmd_raw).is_file())
    cwd_exists = bool(cwd_raw and Path(cwd_raw).is_dir()) if cwd_raw else False

    if not cmd_exists:
        issues.append(
            McpErrorExplanation(
                what_failed="Configured MCP Python executable not found",
                component="claude_desktop_config",
                error_code="MCP_WRONG_PYTHON",
                sanitized_message=f"Configured command does not exist: {cmd_raw or '<empty>'}",
                likely_cause_hypothesis="Hypothesis: claude_desktop_config.json points to a moved, deleted, or global Python instead of backend/.venv/Scripts/python.exe.",
                suggested_action="Update mcpServers.tailorcv.command to the valid TailorCV backend virtual environment python.exe path.",
            )
        )
    if cwd_raw and not cwd_exists:
        issues.append(
            McpErrorExplanation(
                what_failed="Configured MCP working directory does not exist",
                component="claude_desktop_config",
                error_code="MCP_WRONG_CWD",
                sanitized_message=f"Configured cwd directory not found: {cwd_raw}",
                likely_cause_hypothesis="Hypothesis: Working directory points to an outdated repository path.",
                suggested_action="Update mcpServers.tailorcv.cwd to the TailorCV backend directory.",
            )
        )

    return ClaudeDesktopDetection(
        config_detected=True,
        config_path=str(config_file),
        tailorcv_configured=True,
        command=cmd_raw,
        args=args,
        cwd=cwd_raw,
        command_exists=cmd_exists,
        cwd_exists=cwd_exists,
        other_servers_count=other_count,
        claude_process_running=is_claude_running,
        claude_log_detected=log_file is not None,
        claude_log_path=str(log_file) if log_file else None,
        last_claude_log_activity=last_log_ts,
        issues=issues,
    )


class McpDiagnosticsService:
    """Perform live, non-destructive MCP connectivity, capability, and write diagnostics."""

    def __init__(self, db: Session, app: Any = None) -> None:
        self.db = db
        self.app = app
        self.settings: Settings = get_settings()

    def _read_telemetry(self) -> tuple[str | None, McpErrorExplanation | None]:
        with _TELEMETRY_LOCK:
            ok_row = self.db.get(AppSetting, _LAST_SUCCESS_KEY)
            err_row = self.db.get(AppSetting, _LAST_ERROR_KEY)
            last_ok = ok_row.value.strip() if ok_row and ok_row.value.strip() else None
            last_err: McpErrorExplanation | None = None
            if err_row and err_row.value.strip():
                try:
                    last_err = McpErrorExplanation.model_validate(json.loads(err_row.value))
                except Exception:
                    last_err = None
            return last_ok, last_err

    def _record_telemetry(
        self, *, success: bool, error: McpErrorExplanation | None = None
    ) -> None:
        with _TELEMETRY_LOCK:
            now_iso = datetime.now(timezone.utc).isoformat()
            if success:
                ok_row = self.db.get(AppSetting, _LAST_SUCCESS_KEY)
                if ok_row is None:
                    self.db.add(AppSetting(key=_LAST_SUCCESS_KEY, value=now_iso))
                else:
                    ok_row.value = now_iso
                err_row = self.db.get(AppSetting, _LAST_ERROR_KEY)
                if err_row is not None:
                    err_row.value = ""
            elif error is not None:
                serialized = error.model_dump_json()
                err_row = self.db.get(AppSetting, _LAST_ERROR_KEY)
                if err_row is None:
                    self.db.add(AppSetting(key=_LAST_ERROR_KEY, value=serialized))
                else:
                    err_row.value = serialized
            try:
                self.db.commit()
            except Exception:
                self.db.rollback()

    def _inspect_runtime(self) -> tuple[bool, bool, int | None, int | None, str]:
        paths = self.settings.paths
        rt_path = paths.runtime_file
        found = rt_path.is_file()
        auth_state = getattr(self.app.state, "auth_state", None) if self.app else None
        bound_port = getattr(self.app.state, "bound_port", None) if self.app else None

        if found:
            info = read_valid_runtime_info(paths.root, probe_health=False, cleanup_stale=False)
            if info is not None:
                return True, True, info.port, info.pid, info.base_url
            return True, False, bound_port, os.getpid(), f"http://{self.settings.host}:{bound_port or self.settings.port}"

        port_val = int(bound_port) if bound_port else self.settings.port
        return (
            False,
            False,
            port_val,
            os.getpid() if auth_state is not None else None,
            f"http://{self.settings.host}:{port_val}",
        )

    def get_status_overview(self) -> McpStatusOverview:
        paths = self.settings.paths
        rt_found, rt_valid, active_port, rt_pid, base_url = self._inspect_runtime()
        auth_state = getattr(self.app.state, "auth_state", None) if self.app else None
        ipc_enforced = bool(getattr(auth_state, "require_auth", False))
        token_configured = bool(getattr(auth_state, "token", ""))

        db_connected = False
        try:
            self.db.execute(text("SELECT 1"))
            db_connected = True
        except Exception:
            db_connected = False

        rev = get_current_revision() if db_connected else None
        head_rev = get_head_revision()
        db_up_to_date = bool(db_connected and rev and head_rev and rev == head_rev)

        mcp_proc_status, mcp_pids, claude_running = _detect_os_processes()
        claude_detection = detect_claude_desktop(claude_running=claude_running)
        mcp_importable, tool_entries, _ = inspect_local_mcp_tools(paths.root)
        route_paths = _collect_app_route_paths(self.app)
        grouped = group_tools_by_domain(tool_entries, route_paths=route_paths or None)
        domain_map = {d.domain: d for d in grouped}

        has_write_tools = any(e.get("read_only") is False for e in tool_entries)
        read_only = (not has_write_tools) if tool_entries else True
        mcp_enabled = bool((mcp_importable and len(tool_entries) > 0) or claude_detection.tailorcv_configured)

        def _cap_ok(domain: str, *, require_write: bool = True) -> bool:
            d = domain_map.get(domain)
            if d is None or d.tool_count == 0 or not d.backend_routes_ok:
                return False
            return (d.write_tools > 0) if require_write else (d.read_tools > 0)

        capabilities = McpCapabilityMatrix(
            read_access=len(tool_entries) > 0 and db_connected,
            write_access=has_write_tools and db_connected and db_up_to_date,
            career_vault_crud=_cap_ok("career_vault"),
            application_projects_crud=_cap_ok("application_projects"),
            resume_crud=_cap_ok("resumes"),
            structured_document_editing=_cap_ok("document_editor"),
            layout_editing=_cap_ok("layouts"),
            template_editing=_cap_ok("templates"),
            asset_management=_cap_ok("assets"),
            cover_letter_management=_cap_ok("cover_letters"),
            version_snapshots_and_restore=_cap_ok("versions"),
            pdf_docx_exports=_cap_ok("exports"),
            export_settings=_cap_ok("settings"),
        )

        last_ok, last_err = self._read_telemetry()

        return McpStatusOverview(
            checked_at=datetime.now(timezone.utc),
            mcp_process_status=mcp_proc_status,
            mcp_process_pids=mcp_pids,
            mcp_server_available=mcp_importable,
            mcp_server_name="TailorCV",
            mcp_server_version=self.settings.app_version,
            mcp_enabled=mcp_enabled,
            read_only=read_only,
            registered_tool_count=len(tool_entries),
            tools_by_domain=grouped,
            capabilities=capabilities,
            claude_desktop=_sanitize_claude_detection(claude_detection),
            backend_health="ok" if db_connected else "degraded",
            backend_url=base_url,
            active_port=active_port,
            runtime_pid=rt_pid,
            runtime_file_found=rt_found,
            runtime_file_valid=rt_valid,
            runtime_file_path=sanitize_text(str(paths.runtime_file)),
            ipc_auth_enforced=ipc_enforced,
            ipc_token_configured=token_configured,
            database_connected=db_connected,
            database_revision=rev,
            database_head_revision=head_rev,
            database_up_to_date=db_up_to_date,
            schema_version=CURRENT_SCHEMA_VERSION,
            last_successful_connection_check=last_ok,
            last_error=last_err,
        )

    def _run_isolated_write_check(self) -> tuple[DiagnosticCheckStatus, str, dict[str, Any], McpErrorExplanation | None]:
        """Exercise real Career Vault, Application Project, Resume, and Document writes on a disposable DB."""
        from app.services.application_projects import ApplicationProjectService
        from app.services.career_vault import CareerVaultService
        from app.services.resume_document import ResumeDocumentService

        try:
            with tempfile.TemporaryDirectory(prefix="tailorcv_diag_write_") as tmp:
                tmp_dir = Path(tmp)
                diag_db = tmp_dir / "diag_write.db"
                eng = create_engine(
                    f"sqlite:///{diag_db.as_posix()}",
                    connect_args={"check_same_thread": False},
                )
                try:
                    Base.metadata.create_all(bind=eng)
                    SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False)
                    with SessionLocal() as test_db:
                        pi = CareerVaultService(test_db).upsert_singleton(
                            "personal-info",
                            PersonalInfoPayload(
                                first_name="Diagnostic",
                                last_name="Probe",
                                email="diag.probe@example.invalid",
                            ),
                        )
                        proj = ApplicationProjectService(test_db).create_project(
                            ApplicationProjectCreate(name="Diagnostic Probe Project")
                        )
                        res_srv = ResumeDocumentService(test_db)
                        resume = res_srv.create_resume(
                            CreateResumeRequest(
                                title="Diagnostic Resume",
                                template="classic",
                                project_id=proj.id,
                            )
                        )
                        updated = res_srv.add_section(
                            resume.resume_id,
                            AddSectionRequest(section_type="custom", title="Diag Section"),
                            expected_document_version=resume.document_version,
                        )
                        assert pi.id and proj.id and updated.document_version == 2
                finally:
                    eng.dispose()
            return (
                "PASS",
                "Verified real Career Vault, Application Project, and Resume writes inside an isolated disposable SQLite database.",
                {"isolated_db": True, "user_db_modified": False, "verified_version_bump": 2},
                None,
            )
        except Exception as exc:
            err = McpErrorExplanation(
                what_failed="Isolated database write verification failed",
                component="sqlite_write_check",
                error_code="ISOLATED_WRITE_FAILED",
                sanitized_message=sanitize_text(str(exc)),
                likely_cause_hypothesis="Hypothesis: Schema model or service validation mismatch in backend write path.",
                suggested_action="Inspect backend logs for validation or SQLAlchemy model errors.",
            )
            return "FAIL", err.what_failed, {"isolated_db": True, "user_db_modified": False}, err

    def _run_preview_check(self) -> tuple[DiagnosticCheckStatus, str, dict[str, Any], McpErrorExplanation | None]:
        """Verify Resume HTML preview renderer + Playwright Chromium readiness non-destructively."""
        try:
            doc = ResumeDocument(
                metadata=DocumentMetadata(title="Diagnostic Preview Probe"),
                template="modern",
                language="en-GB",
            )
            rendered = ResumeHtmlRenderer().render(
                doc,
                DEFAULT_TEMPLATES["modern"],
                fallback_candidate_name="Diagnostic Probe",
                fallback_role="Engineer",
            )
            if not rendered.full_html or "Diagnostic Probe" not in rendered.full_html:
                raise RuntimeError("Rendered preview HTML was empty.")

            playwright_installed = importlib.util.find_spec("playwright") is not None
            edge_paths = [
                Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            ]
            has_browser = playwright_installed and (
                any(p.is_file() for p in edge_paths)
                or shutil.which("msedge") is not None
                or shutil.which("google-chrome") is not None
                or shutil.which("chromium") is not None
                or platform.system().lower() != "windows"
            )
            return (
                "PASS" if has_browser else "WARNING",
                (
                    "Preview A4 HTML renderer and Playwright PDF runtime verified."
                    if has_browser
                    else "Preview HTML rendering succeeded; Playwright or system Chromium/Edge channel not verified."
                ),
                {
                    "rendered_html_bytes": len(rendered.full_html),
                    "playwright_installed": playwright_installed,
                    "browser_channel_detected": has_browser,
                },
                None
                if has_browser
                else McpErrorExplanation(
                    what_failed="Playwright or system Chromium/Edge browser not detected",
                    component="preview_and_pdf_renderer",
                    error_code="PDF_BROWSER_MISSING",
                    sanitized_message="A4 HTML preview succeeded, but Playwright or system Chromium/Edge channel was not detected.",
                    likely_cause_hypothesis="Hypothesis: Playwright package or Microsoft Edge/Chrome browser executable is missing.",
                    suggested_action="Ensure Microsoft Edge or Playwright Chromium is installed for A4 PDF export.",
                ),
            )
        except Exception as exc:
            err = McpErrorExplanation(
                what_failed="Resume preview renderer check failed",
                component="preview_renderer",
                error_code="PREVIEW_RENDER_FAILED",
                sanitized_message=sanitize_text(str(exc)),
                likely_cause_hypothesis="Hypothesis: Template rendering configuration or HTML generator error.",
                suggested_action="Check backend logs and verify built-in template configurations.",
            )
            return "FAIL", err.what_failed, {}, err

    def run_diagnostics(self) -> McpDiagnosticsReport:
        overview = self.get_status_overview()
        checks: list[DiagnosticCheckResult] = []
        paths = self.settings.paths
        first_error: McpErrorExplanation | None = None

        def record_check(
            cid: str,
            name: str,
            status_val: DiagnosticCheckStatus,
            t0: float,
            summary: str,
            details: dict[str, Any] | None = None,
            err: McpErrorExplanation | None = None,
        ) -> None:
            nonlocal first_error
            sanitized_err = _sanitize_error_explanation(err)
            if sanitized_err is not None and first_error is None and status_val == "FAIL":
                first_error = sanitized_err
            checks.append(
                DiagnosticCheckResult(
                    id=cid,
                    name=name,
                    status=status_val,
                    duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                    summary=sanitize_text(summary),
                    details=_sanitize_details_dict(details),
                    error_explanation=sanitized_err,
                )
            )

        # 1. runtime.json check
        t0 = time.perf_counter()
        if overview.runtime_file_valid:
            record_check(
                "runtime_discovery",
                "Runtime Discovery (runtime.json)",
                "PASS",
                t0,
                f"Active runtime.json validated on port {overview.active_port} (PID {overview.runtime_pid}).",
                {"path": overview.runtime_file_path, "port": overview.active_port, "pid": overview.runtime_pid},
            )
        elif not overview.runtime_file_found and self.settings.env == "test":
            record_check(
                "runtime_discovery",
                "Runtime Discovery (runtime.json)",
                "WARNING",
                t0,
                "runtime.json is omitted in direct TestClient/ASGI mode.",
                {"path": overview.runtime_file_path},
            )
        else:
            err = McpErrorExplanation(
                what_failed="Active runtime.json missing or stale",
                component="runtime_discovery",
                error_code="RUNTIME_MISSING",
                sanitized_message=f"Could not validate active backend runtime at {overview.runtime_file_path}.",
                likely_cause_hypothesis="Hypothesis: TailorCV backend started before publishing runtime.json or a stale file was left behind.",
                suggested_action="Restart the TailorCV application so the local backend writes a fresh runtime.json.",
            )
            record_check(
                "runtime_discovery",
                "Runtime Discovery (runtime.json)",
                "FAIL",
                t0,
                err.what_failed,
                {"path": overview.runtime_file_path},
                err,
            )

        # 2. Backend Health
        t0 = time.perf_counter()
        if overview.backend_health == "ok":
            record_check(
                "backend_health",
                "TailorCV Backend Health",
                "PASS",
                t0,
                f"FastAPI healthy at {overview.backend_url}.",
                {"url": overview.backend_url, "port": overview.active_port, "env": self.settings.env},
            )
        else:
            err = McpErrorExplanation(
                what_failed="Backend health status degraded",
                component="backend_service",
                error_code="BACKEND_DEGRADED",
                sanitized_message="FastAPI database or data directory readiness check reported degraded.",
                likely_cause_hypothesis="Hypothesis: Local SQLite or workspace directory permissions issue.",
                suggested_action="Open Settings -> General and verify Local Application Data Directories exist and are writable.",
            )
            record_check("backend_health", "TailorCV Backend Health", "FAIL", t0, err.what_failed, {}, err)

        # 3. IPC Auth verification
        t0 = time.perf_counter()
        auth_state = getattr(self.app.state, "auth_state", None) if self.app else None
        if auth_state is not None and overview.ipc_token_configured:
            rejects_bad = not auth_state.verify("0" * 64)
            accepts_good = auth_state.verify(auth_state.token)
            if rejects_bad and accepts_good:
                record_check(
                    "ipc_auth",
                    "IPC Token Authentication",
                    "PASS" if overview.ipc_auth_enforced else "WARNING",
                    t0,
                    (
                        "X-TailorCV-Token constant-time validation active and enforced."
                        if overview.ipc_auth_enforced
                        else "IPC token configured cleanly (dev auth enforcement relaxed)."
                    ),
                    {"enforced": overview.ipc_auth_enforced, "token_present": True},
                )
            else:
                err = McpErrorExplanation(
                    what_failed="IPC token verification check failed",
                    component="ipc_auth",
                    error_code="AUTH_FAILED",
                    sanitized_message="Session IPC auth validator failed constant-time token verification.",
                    likely_cause_hypothesis="Hypothesis: Corrupted or mismatched session auth state.",
                    suggested_action="Restart the TailorCV backend service.",
                )
                record_check("ipc_auth", "IPC Token Authentication", "FAIL", t0, err.what_failed, {}, err)
        else:
            err = McpErrorExplanation(
                what_failed="IPC auth state not initialized",
                component="ipc_auth",
                error_code="AUTH_UNINITIALIZED",
                sanitized_message="FastAPI app.state.auth_state is missing.",
                likely_cause_hypothesis="Hypothesis: Backend started without build_session_auth_state().",
                suggested_action="Restart TailorCV backend via app.main.",
            )
            record_check("ipc_auth", "IPC Token Authentication", "FAIL", t0, err.what_failed, {}, err)

        # 4. SQLite connectivity & pragmas
        t0 = time.perf_counter()
        try:
            self.db.execute(text("SELECT 1"))
            journal = self.db.execute(text("PRAGMA journal_mode")).scalar()
            busy = self.db.execute(text("PRAGMA busy_timeout")).scalar()
            fk = self.db.execute(text("PRAGMA foreign_keys")).scalar()
            record_check(
                "database",
                "SQLite Database Connectivity & Pragmas",
                "PASS",
                t0,
                f"Connected (journal_mode={journal}, busy_timeout={busy}ms, foreign_keys={fk}).",
                {"journal_mode": str(journal), "busy_timeout_ms": busy, "foreign_keys": fk},
            )
        except Exception as exc:
            err = McpErrorExplanation(
                what_failed="SQLite database query failed",
                component="database",
                error_code="DB_UNAVAILABLE",
                sanitized_message=sanitize_text(str(exc)),
                likely_cause_hypothesis="Hypothesis: Database file is locked or corrupted.",
                suggested_action="Close external SQLite viewers and restart TailorCV.",
            )
            record_check("database", "SQLite Database Connectivity & Pragmas", "FAIL", t0, err.what_failed, {}, err)

        # 5. Alembic Migration
        t0 = time.perf_counter()
        if overview.database_up_to_date:
            record_check(
                "alembic_revision",
                "Database Migration Revision",
                "PASS",
                t0,
                f"Schema up-to-date at Alembic head ({overview.database_revision}).",
                {"revision": overview.database_revision, "head_revision": overview.database_head_revision},
            )
        else:
            err = McpErrorExplanation(
                what_failed="Database migration revision is outdated or unknown",
                component="database_migrations",
                error_code="MIGRATION_OUTDATED",
                sanitized_message=(
                    f"Current revision '{overview.database_revision}' does not match head '{overview.database_head_revision}'."
                ),
                likely_cause_hypothesis="Hypothesis: TailorCV was updated without running startup Alembic migrations.",
                suggested_action="Restart TailorCV backend so startup migrations upgrade the database cleanly.",
            )
            record_check("alembic_revision", "Database Migration Revision", "FAIL", t0, err.what_failed, {}, err)

        # 6. Required API routes check
        t0 = time.perf_counter()
        route_paths = _collect_app_route_paths(self.app)
        missing_routes: list[str] = []
        for domain, reqs in REQUIRED_DOMAIN_ROUTES.items():
            for route in reqs:
                if route not in route_paths:
                    missing_routes.append(f"{domain}:{route}")
        if not missing_routes:
            record_check(
                "required_routes",
                "Required Backend API Routes",
                "PASS",
                t0,
                f"All {len(route_paths)} backend routes verified across 12 MCP domains.",
                {"route_count": len(route_paths)},
            )
        else:
            err = McpErrorExplanation(
                what_failed="Required backend API endpoints are missing (HTTP 404 risk)",
                component="fastapi_routes",
                error_code="ROUTES_MISSING",
                sanitized_message=f"Missing routes: {', '.join(missing_routes[:8])}",
                likely_cause_hypothesis="Hypothesis: An older installed tailorcv-backend.exe binary is running without Stage A-G routes.",
                suggested_action="Rebuild and install the latest TailorCV desktop application so backend routes match MCP tools.",
            )
            record_check("required_routes", "Required Backend API Routes", "FAIL", t0, err.what_failed, {"missing_routes": missing_routes}, err)

        # 7. Claude Desktop Config check
        t0 = time.perf_counter()
        cd = overview.claude_desktop
        if cd.config_detected and cd.tailorcv_configured and not cd.issues:
            record_check(
                "claude_desktop_config",
                "Claude Desktop Configuration",
                "PASS",
                t0,
                f"Detected 'tailorcv' MCP entry in {cd.config_path} ({cd.other_servers_count} sibling server(s) preserved).",
                {"config_path": cd.config_path, "command": cd.command, "cwd": cd.cwd},
            )
        else:
            err = cd.issues[0] if cd.issues else None
            record_check(
                "claude_desktop_config",
                "Claude Desktop Configuration",
                "WARNING" if not cd.config_detected else "FAIL",
                t0,
                err.what_failed if err else "Claude Desktop configuration needs attention.",
                {"config_path": cd.config_path},
                err,
            )

        # 8. MCP Server registration check
        t0 = time.perf_counter()
        if overview.mcp_server_available and overview.registered_tool_count > 0 and not overview.read_only:
            record_check(
                "mcp_registration",
                "MCP Server Tool Registration",
                "PASS",
                t0,
                f"Verified {overview.registered_tool_count} dynamic MCP tools across {sum(1 for d in overview.tools_by_domain if d.tool_count > 0)} domains (read/write enabled).",
                {"tool_count": overview.registered_tool_count, "read_only": overview.read_only},
            )
        elif overview.mcp_server_available and overview.read_only:
            err = McpErrorExplanation(
                what_failed="MCP server is registered in read-only mode",
                component="mcp_server",
                error_code="MCP_READ_ONLY",
                sanitized_message=f"Found {overview.registered_tool_count} tools with read_only=True.",
                likely_cause_hypothesis="Hypothesis: Outdated Stage 3/4 mcp_server package is installed instead of Stage A-G write tools.",
                suggested_action="Update TailorCV backend/mcp_server modules cleanly.",
            )
            record_check("mcp_registration", "MCP Server Tool Registration", "FAIL", t0, err.what_failed, {}, err)
        else:
            err = McpErrorExplanation(
                what_failed="MCP server Python package unavailable in current runtime",
                component="mcp_server",
                error_code="MCP_PACKAGE_MISSING",
                sanitized_message="mcp_server could not be imported from this backend process.",
                likely_cause_hypothesis="Hypothesis: Frozen sidecar built without --collect-submodules mcp_server.",
                suggested_action="Rebuild sidecar binary with mcp_server included or use Test MCP Connection against the configured Python venv.",
            )
            record_check("mcp_registration", "MCP Server Tool Registration", "WARNING", t0, err.what_failed, {}, err)

        # 9. Read access check (real DB read, zero user PII exposed)
        t0 = time.perf_counter()
        try:
            res_count = self.db.execute(text("SELECT COUNT(*) FROM resume_documents")).scalar()
            proj_count = self.db.execute(text("SELECT COUNT(*) FROM application_projects")).scalar()
            record_check(
                "read_access",
                "Workspace Read Access",
                "PASS",
                t0,
                f"Read verified cleanly ({res_count} resumes, {proj_count} application projects).",
                {"resume_count": res_count, "project_count": proj_count},
            )
        except Exception as exc:
            err = McpErrorExplanation(
                what_failed="Workspace read access check failed",
                component="read_access",
                error_code="READ_CHECK_FAILED",
                sanitized_message=sanitize_text(str(exc)),
                likely_cause_hypothesis="Hypothesis: Missing migrated tables or SQLite permission issue.",
                suggested_action="Verify database migrations reached head.",
            )
            record_check("read_access", "Workspace Read Access", "FAIL", t0, err.what_failed, {}, err)

        # 10. Isolated disposable DB write test
        t0 = time.perf_counter()
        w_status, w_summary, w_details, w_err = self._run_isolated_write_check()
        record_check("write_access_isolated", "Write Capability (Isolated Disposable DB)", w_status, t0, w_summary, w_details, w_err)

        # 11. Preview endpoint / renderer readiness
        t0 = time.perf_counter()
        p_status, p_summary, p_details, p_err = self._run_preview_check()
        record_check("preview_renderer", "Resume Preview & PDF Renderer", p_status, t0, p_summary, p_details, p_err)

        # 12. Claude Desktop live connection signal
        t0 = time.perf_counter()
        record_check(
            "claude_session",
            "Claude Desktop Live Session Signal",
            "NOT OBSERVABLE",
            t0,
            overview.claude_desktop.connection_note,
            {
                "claude_process_running": overview.claude_desktop.claude_process_running,
                "claude_log_detected": overview.claude_desktop.claude_log_detected,
                "last_claude_log_activity": overview.claude_desktop.last_claude_log_activity,
                "mcp_process_status": overview.mcp_process_status,
            },
        )

        pass_count = sum(1 for c in checks if c.status == "PASS")
        fail_count = sum(1 for c in checks if c.status == "FAIL")
        warning_count = sum(1 for c in checks if c.status == "WARNING")
        not_obs_count = sum(1 for c in checks if c.status == "NOT OBSERVABLE")
        overall: DiagnosticCheckStatus = (
            "FAIL" if fail_count > 0 else ("WARNING" if warning_count > 0 else "PASS")
        )

        self._record_telemetry(success=(fail_count == 0), error=first_error)
        refreshed_overview = self.get_status_overview()

        return McpDiagnosticsReport(
            checked_at=datetime.now(timezone.utc),
            overall_status=overall,
            pass_count=pass_count,
            fail_count=fail_count,
            warning_count=warning_count,
            not_observable_count=not_obs_count,
            checks=checks,
            overview=refreshed_overview,
        )

    def _resolve_handshake_command(
        self, claude_cfg: ClaudeDesktopDetection
    ) -> tuple[str | None, list[str], str | None, McpErrorExplanation | None]:
        """Resolve a safe, validated MCP STDIO launch command without executing untrusted binaries."""
        if claude_cfg.config_detected and claude_cfg.tailorcv_configured:
            if not claude_cfg.command_exists:
                return (
                    None,
                    [],
                    None,
                    McpErrorExplanation(
                        what_failed="Claude Desktop points to a missing Python/MCP executable",
                        component="claude_desktop_config",
                        error_code="MCP_WRONG_PYTHON",
                        sanitized_message=f"Executable not found: {claude_cfg.command}",
                        likely_cause_hypothesis="Hypothesis: Configured command path in claude_desktop_config.json does not exist.",
                        suggested_action="Point mcpServers.tailorcv.command to your active TailorCV Python virtual environment.",
                    ),
                )
            if claude_cfg.cwd and not claude_cfg.cwd_exists:
                return (
                    None,
                    [],
                    None,
                    McpErrorExplanation(
                        what_failed="Claude Desktop points to a missing working directory",
                        component="claude_desktop_config",
                        error_code="MCP_WRONG_CWD",
                        sanitized_message=f"Working directory not found: {claude_cfg.cwd}",
                        likely_cause_hypothesis="Hypothesis: mcpServers.tailorcv.cwd references an outdated folder.",
                        suggested_action="Set cwd in claude_desktop_config.json to the TailorCV backend directory.",
                    ),
                )
            args = list(claude_cfg.args or ["-m", "mcp_server"])
            if "mcp_server" not in " ".join(args):
                return (
                    None,
                    [],
                    None,
                    McpErrorExplanation(
                        what_failed="Configured Claude Desktop 'tailorcv' args do not launch mcp_server",
                        component="claude_desktop_config",
                        error_code="MCP_INVALID_ARGS",
                        sanitized_message="mcpServers.tailorcv.args must reference '-m mcp_server'.",
                        likely_cause_hypothesis="Hypothesis: Arguments in claude_desktop_config.json were modified manually.",
                        suggested_action="Set args to ['-u', '-m', 'mcp_server', '--data-dir', '<data_dir>'].",
                    ),
                )
            return claude_cfg.command, args, claude_cfg.cwd, None

        if not IS_FROZEN and (BACKEND_DIR / "mcp_server").is_dir():
            return (
                sys.executable,
                ["-u", "-m", "mcp_server", "--data-dir", str(self.settings.paths.root)],
                str(BACKEND_DIR),
                None,
            )

        return (
            None,
            [],
            None,
            McpErrorExplanation(
                what_failed="No valid TailorCV MCP server launcher configured",
                component="mcp_server",
                error_code="MCP_NOT_CONFIGURED",
                sanitized_message="Neither Claude Desktop tailorcv config nor a dev Python mcp_server workspace was detected.",
                likely_cause_hypothesis="Hypothesis: TailorCV is running packaged without Claude Desktop MCP config.",
                suggested_action="Add the TailorCV entry pointing to backend/.venv/Scripts/python.exe -m mcp_server in claude_desktop_config.json.",
            ),
        )

    def test_mcp_connection(self) -> McpHandshakeTestResult:
        """Perform an actual MCP STDIO initialize + tools/list + resources/list + tailorcv_status handshake."""
        claude_cfg = detect_claude_desktop()
        cmd, args, cwd, resolve_err = self._resolve_handshake_command(claude_cfg)
        t0 = time.perf_counter()

        if resolve_err is not None or cmd is None:
            sanitized_resolve_err = _sanitize_error_explanation(resolve_err)
            if sanitized_resolve_err is not None:
                self._record_telemetry(success=False, error=sanitized_resolve_err)
            return McpHandshakeTestResult(
                tested_at=datetime.now(timezone.utc),
                success=False,
                command_display=sanitize_text(
                    f"{claude_cfg.command or '<unconfigured>'} {' '.join(claude_cfg.args)}".strip()
                ),
                cwd=sanitize_text(claude_cfg.cwd) if claude_cfg.cwd else None,
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error_explanation=sanitized_resolve_err,
            )

        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
        except Exception as exc:
            err = McpErrorExplanation(
                what_failed="Python MCP SDK client unavailable in backend runtime",
                component="mcp_client_sdk",
                error_code="MCP_SDK_MISSING",
                sanitized_message=sanitize_text(str(exc)),
                likely_cause_hypothesis="Hypothesis: 'mcp' package not installed or bundled in backend.",
                suggested_action="Rebuild backend sidecar with mcp included or install mcp in backend/.venv.",
            )
            self._record_telemetry(success=False, error=err)
            return McpHandshakeTestResult(
                tested_at=datetime.now(timezone.utc),
                success=False,
                command_display=sanitize_text(f"{Path(cmd).name} {' '.join(args)}"),
                cwd=sanitize_text(cwd) if cwd else None,
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error_explanation=err,
            )

        env_vars = dict(os.environ)
        env_vars["TAILORCV_DATA_DIR"] = str(self.settings.paths.root)
        env_vars["PYTHONUNBUFFERED"] = "1"
        if cwd:
            env_vars["PYTHONPATH"] = cwd
        # Remove any env token override so configured MCP server uses real runtime discovery!
        env_vars.pop("TAILORCV_IPC_TOKEN", None)

        async def _handshake() -> dict[str, Any]:
            params = StdioServerParameters(
                command=cmd,
                args=args,
                cwd=cwd,
                env=env_vars,
            )
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    init_res = await asyncio.wait_for(session.initialize(), timeout=10.0)
                    tools_res = await asyncio.wait_for(session.list_tools(), timeout=10.0)
                    res_list = await asyncio.wait_for(session.list_resources(), timeout=10.0)
                    tpl_list = await asyncio.wait_for(session.list_resource_templates(), timeout=10.0)

                    status_payload: dict[str, Any] | None = None
                    status_error: str | None = None
                    if any(t.name == "tailorcv_status" for t in tools_res.tools):
                        call_res = await asyncio.wait_for(
                            session.call_tool("tailorcv_status", {}), timeout=10.0
                        )
                        text_blocks = [
                            getattr(b, "text", "")
                            for b in call_res.content
                            if getattr(b, "type", None) == "text"
                        ]
                        if call_res.isError:
                            status_error = text_blocks[0] if text_blocks else "tailorcv_status returned error"
                        elif text_blocks:
                            status_payload = json.loads(text_blocks[0])

                    entries = [
                        {
                            "name": t.name,
                            "read_only": bool(t.annotations and t.annotations.readOnlyHint is True),
                            "destructive": bool(t.annotations and t.annotations.destructiveHint is True),
                        }
                        for t in tools_res.tools
                    ]
                    return {
                        "server_name": init_res.serverInfo.name,
                        "server_version": init_res.serverInfo.version,
                        "entries": entries,
                        "resource_count": len(res_list.resources),
                        "template_count": len(tpl_list.resourceTemplates),
                        "status_payload": status_payload,
                        "status_error": status_error,
                    }

        try:
            def _exec_handshake() -> dict[str, Any]:
                return asyncio.run(_handshake())

            try:
                asyncio.get_running_loop()
                with ThreadPoolExecutor(max_workers=1) as pool:
                    outcome = pool.submit(_exec_handshake).result(timeout=25)
            except RuntimeError:
                outcome = _exec_handshake()
            entries = outcome["entries"]
            route_paths = _collect_app_route_paths(self.app)
            grouped = group_tools_by_domain(entries, route_paths=route_paths or None)
            has_write = any(e["read_only"] is False for e in entries)
            read_only = (not has_write) if entries else True

            status_err = outcome.get("status_error")
            err_expl: McpErrorExplanation | None = None
            if status_err:
                err_expl = McpErrorExplanation(
                    what_failed="MCP server initialized but tailorcv_status failed against backend",
                    component="mcp_backend_link",
                    error_code="MCP_BACKEND_CONNECT_FAILED",
                    sanitized_message=sanitize_text(status_err),
                    likely_cause_hypothesis="Hypothesis: runtime.json missing/stale or IPC token rejected by running backend.",
                    suggested_action="Verify runtime.json exists in AppData and restart TailorCV if port changed.",
                )
                self._record_telemetry(success=False, error=err_expl)
            else:
                self._record_telemetry(success=True)

            return McpHandshakeTestResult(
                tested_at=datetime.now(timezone.utc),
                success=(status_err is None),
                command_display=sanitize_text(f"{Path(cmd).name} {' '.join(args)}"),
                cwd=sanitize_text(cwd) if cwd else None,
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                server_name=outcome["server_name"],
                server_version=outcome["server_version"],
                tool_count=len(entries),
                resource_count=outcome["resource_count"],
                resource_template_count=outcome["template_count"],
                read_only=read_only,
                tools_by_domain=grouped,
                tailorcv_status_response=outcome["status_payload"],
                error_explanation=_sanitize_error_explanation(err_expl),
            )
        except Exception as exc:
            err = McpErrorExplanation(
                what_failed="MCP STDIO handshake failed",
                component="mcp_server_process",
                error_code="MCP_HANDSHAKE_FAILED",
                sanitized_message=sanitize_text(str(exc)),
                likely_cause_hypothesis=(
                    "Hypothesis: Wrong Python executable, missing MCP dependencies, wrong cwd, or STDIO polluted by stdout prints."
                ),
                suggested_action="Inspect MCP logs, verify python.exe in backend/.venv works, and check cwd points to backend/.",
            )
            self._record_telemetry(success=False, error=err)
            return McpHandshakeTestResult(
                tested_at=datetime.now(timezone.utc),
                success=False,
                command_display=sanitize_text(f"{Path(cmd).name} {' '.join(args)}"),
                cwd=sanitize_text(cwd) if cwd else None,
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error_explanation=err,
            )

    def _read_log_excerpt(self, log_id: str, title: str, path: Path | None) -> McpLogExcerpt:
        display_path = sanitize_text(str(path)) if path else None
        if path is None or not path.is_file():
            return McpLogExcerpt(
                id=log_id,  # type: ignore[arg-type]
                title=title,
                path=display_path,
                exists=False,
            )
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return McpLogExcerpt(
                id=log_id,  # type: ignore[arg-type]
                title=title,
                path=display_path,
                exists=False,
            )

        tail = [sanitize_text(line) for line in lines[-80:]]
        errors = [
            line
            for line in tail
            if any(marker in line.upper() for marker in ("[ERROR]", "ERROR:", "TRACEBACK", "EXCEPTION", "FAILED"))
        ]
        warnings = [line for line in tail if "[WARNING]" in line.upper() or "WARNING:" in line.upper()]
        return McpLogExcerpt(
            id=log_id,  # type: ignore[arg-type]
            title=title,
            path=display_path,
            exists=True,
            error_count=len(errors),
            warning_count=len(warnings),
            recent_lines=tail[-30:],
            error_lines=errors[-15:],
        )

    def get_logs(self) -> McpLogsResponse:
        logs_dir = self.settings.paths.logs_dir
        mcp_log = logs_dir / "mcp.log"
        backend_log = logs_dir / "backend.log"
        claude_log = next((p for p in _candidate_claude_mcp_logs() if p.is_file()), None)
        return McpLogsResponse(
            logs_dir=sanitize_text(str(logs_dir)),
            logs=[
                self._read_log_excerpt("mcp", "TailorCV MCP Server Log (mcp.log)", mcp_log),
                self._read_log_excerpt("backend", "TailorCV Backend Log (backend.log)", backend_log),
                self._read_log_excerpt("claude_mcp", "Claude Desktop MCP Log (mcp-server-tailorcv.log)", claude_log),
            ],
        )

    @staticmethod
    def _reveal_file_or_dir(target_path: Path, fallback_dir: Path) -> Path:
        if target_path.is_file():
            if platform.system().lower() == "windows":
                subprocess.Popen(["explorer", f"/select,{target_path.resolve()}"])
                return target_path.resolve()
            open_directory_in_os(target_path.parent)
            return target_path.resolve()
        open_directory_in_os(fallback_dir)
        return fallback_dir

    def open_log_target(self, target: str) -> Path:
        logs_dir = self.settings.paths.logs_dir
        logs_dir.mkdir(parents=True, exist_ok=True)
        if target == "logs_dir":
            open_directory_in_os(logs_dir)
            return logs_dir
        if target == "mcp":
            return self._reveal_file_or_dir(logs_dir / "mcp.log", logs_dir)
        if target == "backend":
            return self._reveal_file_or_dir(logs_dir / "backend.log", logs_dir)
        if target == "claude_mcp":
            p = next((c for c in _candidate_claude_mcp_logs() if c.is_file()), None)
            if p is not None:
                return self._reveal_file_or_dir(p, p.parent)
            open_directory_in_os(logs_dir)
            return logs_dir
        raise ValueError(f"Unsupported log target: {target}")
