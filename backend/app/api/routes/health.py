from __future__ import annotations

from datetime import datetime, timezone
import platform

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.migrations import get_current_revision, get_head_revision
from app.db.session import get_db
from app.schemas.health import (
    DatabaseStatus,
    HealthResponse,
    MinimalHealthResponse,
    SystemCapabilities,
    SystemInfoResponse,
)
from app.services.mcp_diagnostics import detect_claude_desktop, inspect_local_mcp_tools

router = APIRouter(tags=["system"])


def minimal_health_check(db: Session) -> MinimalHealthResponse:
    """Return unauthenticated minimal liveness status with zero private info."""
    connected = False
    try:
        db.execute(text("SELECT 1"))
        connected = True
    except Exception:
        connected = False
    dirs_ready = _directories_ready()
    return MinimalHealthResponse(
        status="ok" if (connected and dirs_ready) else "degraded",
        service="tailorcv",
    )


def _build_db_status(db: Session) -> DatabaseStatus:
    settings = get_settings()
    connected = False
    try:
        db.execute(text("SELECT 1"))
        connected = True
    except Exception:
        connected = False

    return DatabaseStatus(
        connected=connected,
        engine="sqlite",
        file=str(settings.paths.db_file),
        revision=get_current_revision() if connected else None,
        head_revision=get_head_revision(),
    )


def _directories_ready() -> bool:
    paths = get_settings().paths
    return all(
        d.exists() and d.is_dir()
        for d in (
            paths.root,
            paths.db_dir,
            paths.vault_dir,
            paths.assets_dir,
            paths.resumes_dir,
            paths.exports_dir,
            paths.templates_dir,
            paths.logs_dir,
        )
    )


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    db_status = _build_db_status(db)
    dirs_ready = _directories_ready()
    overall_status = "ok" if (db_status.connected and dirs_ready) else "degraded"
    return HealthResponse(
        status=overall_status,
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.env,
        directories_ready=dirs_ready,
        database=db_status,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/system/info", response_model=SystemInfoResponse)
def system_info(db: Session = Depends(get_db)) -> SystemInfoResponse:
    settings = get_settings()
    mcp_importable, tools, _ = inspect_local_mcp_tools(settings.paths.root)
    claude_cfg = detect_claude_desktop(claude_running=False)
    mcp_ready = bool((mcp_importable and len(tools) > 0) or claude_cfg.tailorcv_configured)
    return SystemInfoResponse(
        app_name=settings.app_name,
        version=settings.app_version,
        tagline=settings.tagline,
        environment=settings.env,
        os_name=f"{platform.system()} {platform.release()}".strip(),
        python_version=platform.python_version(),
        data_directories=settings.paths.to_dict(),
        database=_build_db_status(db),
        capabilities=SystemCapabilities(
            mcp_enabled=mcp_ready,
            document_rendering_enabled=True,
            offline_ready=True,
        ),
    )
