from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.mcp_diagnostics import (
    McpDiagnosticsReport,
    McpHandshakeTestResult,
    McpLogsResponse,
    McpStatusOverview,
    OpenMcpLogRequest,
    OpenMcpLogResponse,
)
from app.services.mcp_diagnostics import McpDiagnosticsService

router = APIRouter(prefix="/mcp", tags=["mcp"])


@router.get("/status", response_model=McpStatusOverview)
def get_mcp_status(request: Request, db: Session = Depends(get_db)) -> McpStatusOverview:
    return McpDiagnosticsService(db, app=request.app).get_status_overview()


@router.post("/diagnostics", response_model=McpDiagnosticsReport)
def run_mcp_diagnostics(
    request: Request, db: Session = Depends(get_db)
) -> McpDiagnosticsReport:
    return McpDiagnosticsService(db, app=request.app).run_diagnostics()


@router.post("/test-connection", response_model=McpHandshakeTestResult)
def test_mcp_connection(
    request: Request, db: Session = Depends(get_db)
) -> McpHandshakeTestResult:
    return McpDiagnosticsService(db, app=request.app).test_mcp_connection()


@router.get("/logs", response_model=McpLogsResponse)
def get_mcp_logs(request: Request, db: Session = Depends(get_db)) -> McpLogsResponse:
    return McpDiagnosticsService(db, app=request.app).get_logs()


@router.post("/logs/open", response_model=OpenMcpLogResponse)
def open_mcp_logs(
    request: Request,
    payload: OpenMcpLogRequest | None = None,
    db: Session = Depends(get_db),
) -> OpenMcpLogResponse:
    req = payload or OpenMcpLogRequest()
    try:
        opened = McpDiagnosticsService(db, app=request.app).open_log_target(req.target)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return OpenMcpLogResponse(opened=True, path=str(opened))
