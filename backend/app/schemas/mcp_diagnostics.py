from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


DiagnosticCheckStatus = Literal["PASS", "FAIL", "WARNING", "NOT OBSERVABLE"]
McpProcessStatus = Literal["running", "not_running", "not_observable"]
ClaudeConnectionStatus = Literal["not_observable"]


class DiagnosticsModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class McpErrorExplanation(DiagnosticsModel):
    what_failed: str
    component: str
    error_code: str
    sanitized_message: str
    likely_cause_hypothesis: str
    suggested_action: str


class McpDomainToolsSummary(DiagnosticsModel):
    domain: str
    label: str
    tool_count: int
    tools: list[str] = Field(default_factory=list)
    read_tools: int = 0
    write_tools: int = 0
    destructive_tools: int = 0
    backend_routes_ok: bool = True


class McpCapabilityMatrix(DiagnosticsModel):
    read_access: bool
    write_access: bool
    career_vault_crud: bool
    application_projects_crud: bool
    resume_crud: bool
    structured_document_editing: bool
    layout_editing: bool
    template_editing: bool
    asset_management: bool
    cover_letter_management: bool
    version_snapshots_and_restore: bool
    pdf_docx_exports: bool
    export_settings: bool


class ClaudeDesktopDetection(DiagnosticsModel):
    config_detected: bool
    config_path: str | None = None
    tailorcv_configured: bool = False
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    cwd: str | None = None
    command_exists: bool = False
    cwd_exists: bool = False
    other_servers_count: int = 0
    claude_process_running: bool = False
    claude_log_detected: bool = False
    claude_log_path: str | None = None
    last_claude_log_activity: str | None = None
    connection_status: ClaudeConnectionStatus = "not_observable"
    connection_status_label: str = "Not observable"
    connection_note: str = (
        "Claude Desktop does not expose an external live session API; "
        "process and log presence do not guarantee an active interactive chat session."
    )
    issues: list[McpErrorExplanation] = Field(default_factory=list)


class McpStatusOverview(DiagnosticsModel):
    checked_at: datetime
    mcp_process_status: McpProcessStatus
    mcp_process_pids: list[int] = Field(default_factory=list)
    mcp_server_available: bool
    mcp_server_name: str = "TailorCV"
    mcp_server_version: str
    mcp_enabled: bool
    read_only: bool
    registered_tool_count: int
    tools_by_domain: list[McpDomainToolsSummary] = Field(default_factory=list)
    capabilities: McpCapabilityMatrix
    claude_desktop: ClaudeDesktopDetection
    backend_health: str
    backend_url: str
    active_port: int | None = None
    runtime_pid: int | None = None
    runtime_file_found: bool
    runtime_file_valid: bool
    runtime_file_path: str
    ipc_auth_enforced: bool
    ipc_token_configured: bool
    database_connected: bool
    database_revision: str | None = None
    database_head_revision: str | None = None
    database_up_to_date: bool = False
    schema_version: str
    last_successful_connection_check: str | None = None
    last_error: McpErrorExplanation | None = None


class DiagnosticCheckResult(DiagnosticsModel):
    id: str
    name: str
    status: DiagnosticCheckStatus
    duration_ms: float
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)
    error_explanation: McpErrorExplanation | None = None


class McpDiagnosticsReport(DiagnosticsModel):
    checked_at: datetime
    overall_status: DiagnosticCheckStatus
    pass_count: int
    fail_count: int
    warning_count: int
    not_observable_count: int
    checks: list[DiagnosticCheckResult]
    overview: McpStatusOverview


class McpHandshakeTestResult(DiagnosticsModel):
    tested_at: datetime
    success: bool
    transport: str = "stdio"
    command_display: str
    cwd: str | None = None
    duration_ms: float
    server_name: str | None = None
    server_version: str | None = None
    tool_count: int = 0
    resource_count: int = 0
    resource_template_count: int = 0
    read_only: bool | None = None
    tools_by_domain: list[McpDomainToolsSummary] = Field(default_factory=list)
    tailorcv_status_response: dict[str, Any] | None = None
    error_explanation: McpErrorExplanation | None = None


class McpLogExcerpt(DiagnosticsModel):
    id: Literal["mcp", "backend", "claude_mcp"]
    title: str
    path: str | None = None
    exists: bool
    error_count: int = 0
    warning_count: int = 0
    recent_lines: list[str] = Field(default_factory=list)
    error_lines: list[str] = Field(default_factory=list)


class McpLogsResponse(DiagnosticsModel):
    logs_dir: str
    logs: list[McpLogExcerpt]


class OpenMcpLogRequest(DiagnosticsModel):
    target: Literal["mcp", "backend", "claude_mcp", "logs_dir"] = "logs_dir"


class OpenMcpLogResponse(DiagnosticsModel):
    opened: bool
    path: str
