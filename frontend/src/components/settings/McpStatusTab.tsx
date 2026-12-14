import {
  Activity,
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  FileWarning,
  FolderOpen,
  PlugZap,
  RefreshCw,
  ScrollText,
  Shield,
  Terminal,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  fetchMcpLogs,
  fetchMcpStatus,
  openMcpLogTarget,
  runMcpDiagnostics,
  testMcpConnection,
} from "../../api/mcp";
import type {
  DiagnosticCheckStatus,
  McpCapabilityMatrix,
  McpDiagnosticsReport,
  McpDomainToolsSummary,
  McpErrorExplanation,
  McpHandshakeTestResult,
  McpLogsResponse,
  McpStatusOverview,
} from "../../api/types";

const CAPABILITY_LABELS: Array<{ key: keyof McpCapabilityMatrix; label: string }> = [
  { key: "read_access", label: "Read Access" },
  { key: "write_access", label: "Write Access" },
  { key: "career_vault_crud", label: "Career Vault CRUD" },
  { key: "application_projects_crud", label: "Application Projects CRUD" },
  { key: "resume_crud", label: "Resume CRUD" },
  { key: "structured_document_editing", label: "Structured Document Editing" },
  { key: "layout_editing", label: "Layout Editing" },
  { key: "template_editing", label: "Template Editing" },
  { key: "asset_management", label: "Asset Management" },
  { key: "cover_letter_management", label: "Cover Letter Management" },
  { key: "version_snapshots_and_restore", label: "Version Snapshots & Restoration" },
  { key: "pdf_docx_exports", label: "PDF / DOCX Exports" },
  { key: "export_settings", label: "Export Settings" },
];

function StatusBadge({ status }: { status: DiagnosticCheckStatus }) {
  const styles: Record<DiagnosticCheckStatus, string> = {
    PASS: "bg-emerald-50 text-emerald-700 border-emerald-200",
    FAIL: "bg-rose-50 text-rose-700 border-rose-200",
    WARNING: "bg-amber-50 text-amber-800 border-amber-200",
    "NOT OBSERVABLE": "bg-slate-100 text-slate-700 border-slate-300",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-semibold tracking-wide ${styles[status]}`}
    >
      {status}
    </span>
  );
}

function ErrorExplanationCard({ error }: { error: McpErrorExplanation }) {
  return (
    <div className="mt-2.5 rounded-lg border border-rose-200 bg-rose-50/70 p-3 text-xs text-rose-950 space-y-1">
      <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
        <span>{error.what_failed}</span>
        <span className="rounded bg-rose-100 px-1.5 py-0.5 font-mono text-[10px] text-rose-800">
          {error.component} · {error.error_code}
        </span>
      </div>
      <p className="font-mono text-[11px] text-rose-900 break-words">
        {error.sanitized_message}
      </p>
      <p className="text-[11px] text-amber-900">
        <span className="font-semibold">Likely Cause:</span>{" "}
        {error.likely_cause_hypothesis}
      </p>
      <p className="text-[11px] text-slate-800">
        <span className="font-semibold">Suggested Action:</span>{" "}
        {error.suggested_action}
      </p>
    </div>
  );
}

export function McpStatusTab() {
  const [status, setStatus] = useState<McpStatusOverview | null>(null);
  const [diagnostics, setDiagnostics] = useState<McpDiagnosticsReport | null>(null);
  const [handshake, setHandshake] = useState<McpHandshakeTestResult | null>(null);
  const [logs, setLogs] = useState<McpLogsResponse | null>(null);
  const [showLogsPanel, setShowLogsPanel] = useState(false);
  const [expandedDomain, setExpandedDomain] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isRunningDiagnostics, setIsRunningDiagnostics] = useState(false);
  const [isTestingHandshake, setIsTestingHandshake] = useState(false);
  const [isLoadingLogs, setIsLoadingLogs] = useState(false);
  const [copiedReport, setCopiedReport] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const loadStatus = useCallback(async (signal?: AbortSignal) => {
    setIsLoading(true);
    setActionError(null);
    try {
      const data = await fetchMcpStatus(signal);
      setStatus(data);
    } catch (err) {
      if (!signal?.aborted) {
        setActionError(
          err instanceof Error ? err.message : "Failed to load MCP status overview."
        );
      }
    } finally {
      if (!signal?.aborted) {
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadStatus(controller.signal);
    return () => controller.abort();
  }, [loadStatus]);

  const handleRunDiagnostics = async () => {
    setIsRunningDiagnostics(true);
    setActionError(null);
    setActionNotice(null);
    try {
      const report = await runMcpDiagnostics();
      setDiagnostics(report);
      setStatus(report.overview);
      setActionNotice(
        `Diagnostics complete: ${report.pass_count} PASS, ${report.fail_count} FAIL, ${report.warning_count} WARNING, ${report.not_observable_count} NOT OBSERVABLE.`
      );
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to run MCP diagnostics."
      );
    } finally {
      setIsRunningDiagnostics(false);
    }
  };

  const handleTestHandshake = async () => {
    setIsTestingHandshake(true);
    setActionError(null);
    setActionNotice(null);
    try {
      const res = await testMcpConnection();
      setHandshake(res);
      await loadStatus();
      if (res.success) {
        setActionNotice(
          `Live MCP STDIO handshake succeeded (${res.tool_count} tools, ${res.resource_count} resources in ${res.duration_ms} ms).`
        );
      } else {
        setActionError(
          res.error_explanation?.what_failed || "MCP handshake failed."
        );
      }
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to execute MCP handshake test."
      );
    } finally {
      setIsTestingHandshake(false);
    }
  };

  const handleLoadAndShowLogs = async () => {
    setIsLoadingLogs(true);
    setActionError(null);
    try {
      const logResp = await fetchMcpLogs();
      setLogs(logResp);
      setShowLogsPanel(true);
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to load MCP/backend logs."
      );
    } finally {
      setIsLoadingLogs(false);
    }
  };

  const handleRevealLog = async (
    target: "mcp" | "backend" | "claude_mcp" | "logs_dir"
  ) => {
    setActionError(null);
    try {
      const res = await openMcpLogTarget(target);
      setActionNotice(`Opened folder / revealed: ${res.path}`);
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to open log destination."
      );
    }
  };

  const handleCopyDiagnosticReport = async () => {
    setActionError(null);
    const activeDomains: McpDomainToolsSummary[] =
      handshake?.tools_by_domain?.length
        ? handshake.tools_by_domain
        : status?.tools_by_domain ?? [];
    const lines: string[] = [
      "# TailorCV MCP Diagnostic Report (Sanitized)",
      `Generated: ${new Date().toISOString()}`,
      "",
      "## Connection Overview",
      `- Backend Health: ${status?.backend_health ?? "unknown"} (${status?.backend_url ?? "n/a"}, port=${status?.active_port ?? "n/a"}, PID=${status?.runtime_pid ?? "n/a"})`,
      `- Runtime Discovery: found=${status?.runtime_file_found ?? false}, valid=${status?.runtime_file_valid ?? false}`,
      `- IPC Token Auth: enforced=${status?.ipc_auth_enforced ?? false}, configured=${status?.ipc_token_configured ?? false} (token redacted)`,
      `- Database: connected=${status?.database_connected ?? false}, revision=${status?.database_revision ?? "n/a"} / head=${status?.database_head_revision ?? "n/a"}`,
      `- Schema Version: ${status?.schema_version ?? "n/a"}`,
      `- MCP Enabled: ${status?.mcp_enabled ?? false}`,
      `- Read-Only Mode: ${status?.read_only ?? true}`,
      `- MCP Process Status: ${status?.mcp_process_status ?? "not_observable"}${status?.mcp_process_pids.length ? ` (PIDs: ${status.mcp_process_pids.join(", ")})` : ""}`,
      `- Registered Tools: ${handshake?.tool_count ?? status?.registered_tool_count ?? 0}`,
      `- Claude Desktop Config Detected: ${status?.claude_desktop.config_detected ?? false} (tailorcv configured=${status?.claude_desktop.tailorcv_configured ?? false})`,
      `- Claude Desktop Live Session: ${status?.claude_desktop.connection_status_label ?? "Not observable"}`,
      `- Last Successful Check: ${status?.last_successful_connection_check ?? "none"}`,
      `- Last Error: ${status?.last_error ? `${status.last_error.error_code}: ${status.last_error.sanitized_message}` : "none"}`,
      "",
      "## Tool Domains",
      ...activeDomains.map(
        (d) =>
          `- ${d.label} (${d.domain}): ${d.tool_count} tools (R:${d.read_tools} W:${d.write_tools} D:${d.destructive_tools}), routes_ok=${d.backend_routes_ok}`
      ),
    ];

    if (diagnostics) {
      lines.push("", `## Diagnostic Checks (${diagnostics.overall_status})`);
      for (const c of diagnostics.checks) {
        lines.push(`- [${c.status}] ${c.name} (${c.duration_ms} ms): ${c.summary}`);
        if (c.error_explanation) {
          lines.push(
            `  - Error (${c.error_explanation.error_code}): ${c.error_explanation.sanitized_message}`,
            `  - ${c.error_explanation.likely_cause_hypothesis}`,
            `  - Action: ${c.error_explanation.suggested_action}`
          );
        }
      }
    }

    if (handshake) {
      lines.push(
        "",
        `## Live STDIO Handshake Test`,
        `- Success: ${handshake.success} (${handshake.duration_ms} ms)`,
        `- Server: ${handshake.server_name ?? "n/a"} v${handshake.server_version ?? "n/a"}`,
        `- Tools Discovered: ${handshake.tool_count}, Resources: ${handshake.resource_count}, Templates: ${handshake.resource_template_count}`
      );
    }

    const scrubPrivateInfo = (raw: string): string =>
      raw
        .replace(/([A-Za-z]:[/\\]Users[/\\])([^/\\\s"']+)/gi, "$1<USER>")
        .replace(/(\/(?:Users|home)\/)([^/\s"']+)/g, "$1<USER>")
        .replace(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, "[REDACTED_EMAIL]")
        .replace(/\b[0-9a-f]{32,}\b/gi, "[REDACTED_TOKEN]");

    try {
      await navigator.clipboard.writeText(scrubPrivateInfo(lines.join("\n")));
      setCopiedReport(true);
      setActionNotice("Sanitized diagnostic report copied to clipboard.");
      window.setTimeout(() => setCopiedReport(false), 2500);
    } catch {
      setActionError("Could not write to system clipboard.");
    }
  };

  if (isLoading && !status) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
        Inspecting live MCP server, Claude Desktop config, runtime discovery, and backend routes...
      </div>
    );
  }

  const displayedDomains =
    handshake?.tools_by_domain?.length
      ? handshake.tools_by_domain
      : status?.tools_by_domain ?? [];
  const totalToolCount =
    handshake && handshake.success
      ? handshake.tool_count
      : status?.registered_tool_count ?? 0;

  return (
    <div className="space-y-6">
      {/* Action Header Bar */}
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex flex-col justify-between gap-4 border-b border-slate-100 pb-4 lg:flex-row lg:items-center">
          <div>
            <div className="flex items-center gap-2">
              <PlugZap className="h-4 w-4 text-slate-700" />
              <h3 className="text-sm font-semibold text-slate-900">
                MCP Integration &amp; Runtime Diagnostics
              </h3>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Live runtime checks across backend health, runtime.json discovery, IPC authentication,
              Claude Desktop config, dynamic MCP tool inventory, and isolated write verification.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={isLoading}
              onClick={() => void loadStatus()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              disabled={isRunningDiagnostics}
              onClick={() => void handleRunDiagnostics()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <Activity className="h-3.5 w-3.5" />
              <span>
                {isRunningDiagnostics ? "Running Diagnostics..." : "Run Diagnostics"}
              </span>
            </button>
            <button
              type="button"
              disabled={isTestingHandshake}
              onClick={() => void handleTestHandshake()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
            >
              <Terminal className="h-3.5 w-3.5" />
              <span>
                {isTestingHandshake ? "Testing Handshake..." : "Test MCP Connection"}
              </span>
            </button>
            <button
              type="button"
              disabled={isLoadingLogs}
              onClick={() => void handleLoadAndShowLogs()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <ScrollText className="h-3.5 w-3.5" />
              <span>{isLoadingLogs ? "Loading Logs..." : "Open Logs"}</span>
            </button>
            <button
              type="button"
              onClick={() => void handleCopyDiagnosticReport()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              {copiedReport ? (
                <Check className="h-3.5 w-3.5 text-emerald-600" />
              ) : (
                <Copy className="h-3.5 w-3.5" />
              )}
              <span>{copiedReport ? "Copied Report" : "Copy Diagnostic Report"}</span>
            </button>
          </div>
        </div>

        {actionError ? (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800">
            {actionError}
          </div>
        ) : null}
        {actionNotice ? (
          <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-800">
            {actionNotice}
          </div>
        ) : null}

        {/* Connection Overview Grid (15 items) */}
        {status ? (
          <dl className="mt-5 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">MCP Server Process Status</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {status.mcp_process_status === "running"
                  ? `Running (PID ${status.mcp_process_pids.join(", ")})`
                  : status.mcp_process_status === "not_running"
                    ? "Not Running (spawns on-demand by client)"
                    : "Not observable"}
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">MCP Server Version / Build</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {status.mcp_server_name} v{status.mcp_server_version}
                <span className="ml-1.5 text-[11px] font-normal text-slate-500">
                  ({status.mcp_server_available ? "module importable" : "external / unbundled"})
                </span>
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Claude Desktop Configuration</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {status.claude_desktop.config_detected
                  ? status.claude_desktop.tailorcv_configured
                    ? `Detected ('tailorcv' + ${status.claude_desktop.other_servers_count} other)`
                    : "Config found (missing 'tailorcv')"
                  : "Not detected"}
              </dd>
              {status.claude_desktop.config_path ? (
                <p className="mt-1 break-all font-mono text-[10px] text-slate-500">
                  {status.claude_desktop.config_path}
                </p>
              ) : null}
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Claude Desktop Connection Status</dt>
              <dd className="mt-1 flex items-center gap-2 font-semibold text-slate-900">
                <span>{status.claude_desktop.connection_status_label}</span>
                <StatusBadge status="NOT OBSERVABLE" />
              </dd>
              <p className="mt-1 text-[10px] text-slate-500">
                {status.claude_desktop.claude_process_running
                  ? "Claude.exe running"
                  : "Claude.exe not running"}
                {status.claude_desktop.last_claude_log_activity
                  ? ` · Log activity: ${status.claude_desktop.last_claude_log_activity}`
                  : ""}
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">TailorCV Backend Health</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {status.backend_health === "ok" ? "Healthy (ok)" : status.backend_health}
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Backend URL &amp; Active Port</dt>
              <dd className="mt-1 font-mono text-slate-900">
                {status.backend_url} (port {status.active_port ?? "—"})
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Runtime PID</dt>
              <dd className="mt-1 font-mono text-slate-900">
                {status.runtime_pid ?? "—"}
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Runtime File Discovery Status</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {status.runtime_file_valid
                  ? "Found & Valid"
                  : status.runtime_file_found
                    ? "Found (Stale / Mismatched)"
                    : "Not Found"}
              </dd>
              <p className="mt-1 break-all font-mono text-[10px] text-slate-500">
                {status.runtime_file_path}
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">IPC Token Authentication Status</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {status.ipc_token_configured
                  ? status.ipc_auth_enforced
                    ? "Enforced (X-TailorCV-Token active)"
                    : "Token Configured (Dev Mode)"
                  : "Not Initialized"}
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Database Connection Status</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {status.database_connected ? "Connected (SQLite)" : "Disconnected"}
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Current Database Migration Revision</dt>
              <dd className="mt-1 font-mono text-slate-900">
                {status.database_revision ?? "—"}
                {status.database_up_to_date ? " (up-to-date)" : " (outdated)"}
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">MCP Enabled / Access Mode</dt>
              <dd className="mt-1 flex flex-wrap items-center gap-2 font-semibold text-slate-900">
                <span>MCP Enabled: {status.mcp_enabled ? "Yes" : "No"}</span>
                <span>·</span>
                <span>Read-Only: {status.read_only ? "True" : "False"}</span>
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 sm:col-span-2 lg:col-span-2">
              <dt className="text-slate-500">Last Successful Connection Check</dt>
              <dd className="mt-1 font-mono text-slate-900">
                {status.last_successful_connection_check ?? "None recorded yet — click Run Diagnostics or Test MCP Connection"}
              </dd>
            </div>

            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Schema Version</dt>
              <dd className="mt-1 font-mono text-slate-900">
                {status.schema_version}
              </dd>
            </div>
          </dl>
        ) : null}

        {status?.last_error ? (
          <div className="mt-4">
            <p className="text-xs font-semibold text-rose-800">Last Recorded Error</p>
            <ErrorExplanationCard error={status.last_error} />
          </div>
        ) : null}

        {status?.claude_desktop.issues?.length ? (
          <div className="mt-4 space-y-2">
            <p className="text-xs font-semibold text-amber-900">
              Claude Desktop Config Findings
            </p>
            {status.claude_desktop.issues.map((issue, idx) => (
              <ErrorExplanationCard key={idx} error={issue} />
            ))}
          </div>
        ) : null}
      </section>

      {/* Permissions, Capabilities & Dynamic Tool Domains */}
      {status ? (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-slate-700" />
              <h3 className="text-sm font-semibold text-slate-900">
                Permissions, Capabilities &amp; Registered MCP Tools
              </h3>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <span className="rounded-full bg-slate-900 px-3 py-1 font-semibold text-white">
                {totalToolCount} Registered Tools
              </span>
              <span className="rounded-full bg-slate-100 px-2.5 py-1 font-medium text-slate-700">
                {displayedDomains.filter((d) => d.tool_count > 0).length} Active Domains
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 text-xs">
            {CAPABILITY_LABELS.map(({ key, label }) => {
              const ok = status.capabilities[key];
              return (
                <div
                  key={key}
                  className={`flex items-center justify-between rounded-lg border px-3 py-2 ${
                    ok
                      ? "border-emerald-200 bg-emerald-50/50 text-emerald-900"
                      : "border-rose-200 bg-rose-50/50 text-rose-900"
                  }`}
                >
                  <span className="font-medium">{label}</span>
                  {ok ? (
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Enabled
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-700">
                      <XCircle className="h-3.5 w-3.5" />
                      Unavailable
                    </span>
                  )}
                </div>
              );
            })}
          </div>

          <div className="space-y-2 border-t border-slate-100 pt-4">
            <h4 className="text-xs font-semibold text-slate-800">
              MCP Tools Grouped by Domain ({displayedDomains.length} Domains)
            </h4>
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {displayedDomains.map((dom) => {
                const isOpen = expandedDomain === dom.domain;
                return (
                  <div key={dom.domain} className="text-xs">
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedDomain(isOpen ? null : dom.domain)
                      }
                      className="flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left hover:bg-slate-50"
                    >
                      <div className="flex items-center gap-2">
                        {isOpen ? (
                          <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
                        )}
                        <span className="font-semibold text-slate-900">
                          {dom.label}
                        </span>
                        <span className="font-mono text-[11px] text-slate-500">
                          ({dom.domain})
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                          {dom.tool_count} tools
                        </span>
                        <span className="text-[11px] text-slate-500">
                          R:{dom.read_tools} · W:{dom.write_tools}
                          {dom.destructive_tools > 0
                            ? ` · Confirm-Delete:${dom.destructive_tools}`
                            : ""}
                        </span>
                        {!dom.backend_routes_ok ? (
                          <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-semibold text-rose-800">
                            Missing Routes
                          </span>
                        ) : null}
                      </div>
                    </button>
                    {isOpen ? (
                      <div className="border-t border-slate-100 bg-slate-50 px-4 py-2.5 flex flex-wrap gap-1.5">
                        {dom.tools.length > 0 ? (
                          dom.tools.map((toolName) => (
                            <code
                              key={toolName}
                              className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-[11px] text-slate-800"
                            >
                              {toolName}
                            </code>
                          ))
                        ) : (
                          <span className="text-slate-500">No tools registered in this domain.</span>
                        )}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      ) : null}

      {/* Live Handshake Test Result */}
      {handshake ? (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              Live MCP STDIO Connection Handshake
            </h3>
            <StatusBadge status={handshake.success ? "PASS" : "FAIL"} />
          </div>
          <dl className="grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 sm:col-span-2">
              <dt className="text-slate-500">Executed Launcher</dt>
              <dd className="mt-1 break-all font-mono text-slate-900">
                {handshake.command_display}
              </dd>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-slate-500">Discovered Surface</dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {handshake.tool_count} tools · {handshake.resource_count} resources ·{" "}
                {handshake.resource_template_count} templates ({handshake.duration_ms} ms)
              </dd>
            </div>
          </dl>
          {handshake.tailorcv_status_response ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="text-[11px] font-semibold text-slate-700 mb-1.5">
                tailorcv_status() Live Handshake Payload
              </p>
              <pre className="overflow-x-auto font-mono text-[11px] text-slate-800">
                {JSON.stringify(handshake.tailorcv_status_response, null, 2)}
              </pre>
            </div>
          ) : null}
          {handshake.error_explanation ? (
            <ErrorExplanationCard error={handshake.error_explanation} />
          ) : null}
        </section>
      ) : null}

      {/* Diagnostic Checks Results */}
      {diagnostics ? (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Diagnostic Suite Report
              </h3>
              <p className="text-xs text-slate-500">
                {diagnostics.pass_count} PASS · {diagnostics.fail_count} FAIL ·{" "}
                {diagnostics.warning_count} WARNING · {diagnostics.not_observable_count} NOT OBSERVABLE
              </p>
            </div>
            <StatusBadge status={diagnostics.overall_status} />
          </div>

          <div className="space-y-2.5">
            {diagnostics.checks.map((chk) => (
              <div
                key={chk.id}
                className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold text-slate-900">
                    {chk.status === "WARNING" ? (
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                    ) : null}
                    <span>{chk.name}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[10px] text-slate-500">
                      {chk.duration_ms} ms
                    </span>
                    <StatusBadge status={chk.status} />
                  </div>
                </div>
                <p className="mt-1 text-slate-700">{chk.summary}</p>
                {chk.error_explanation ? (
                  <ErrorExplanationCard error={chk.error_explanation} />
                ) : null}
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Sanitized Logs Panel */}
      {showLogsPanel && logs ? (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Sanitized Log Excerpts
              </h3>
              <p className="font-mono text-[11px] text-slate-500">{logs.logs_dir}</p>
            </div>
            <button
              type="button"
              onClick={() => void handleRevealLog("logs_dir")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <FolderOpen className="h-3.5 w-3.5" />
              <span>Open Logs Folder</span>
            </button>
          </div>

          <div className="space-y-4">
            {logs.logs.map((entry) => (
              <div
                key={entry.id}
                className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold text-slate-900">{entry.title}</p>
                    <p className="break-all font-mono text-[10px] text-slate-500">
                      {entry.path ?? "Log file not found"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {entry.error_count > 0 ? (
                      <span className="inline-flex items-center gap-1 rounded bg-rose-100 px-2 py-0.5 text-[10px] font-semibold text-rose-800">
                        <FileWarning className="h-3 w-3" />
                        {entry.error_count} error(s)
                      </span>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => void handleRevealLog(entry.id)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                    >
                      Reveal File
                    </button>
                  </div>
                </div>

                {entry.error_lines.length > 0 ? (
                  <div className="rounded border border-rose-200 bg-rose-50 p-2">
                    <p className="mb-1 text-[10px] font-semibold text-rose-800">
                      Recent Errors
                    </p>
                    <pre className="max-h-32 overflow-auto font-mono text-[10px] text-rose-950 whitespace-pre-wrap">
                      {entry.error_lines.join("\n")}
                    </pre>
                  </div>
                ) : null}

                {entry.exists && entry.recent_lines.length > 0 ? (
                  <pre className="max-h-40 overflow-auto rounded border border-slate-200 bg-white p-2.5 font-mono text-[10px] text-slate-700 whitespace-pre-wrap">
                    {entry.recent_lines.slice(-15).join("\n")}
                  </pre>
                ) : (
                  <p className="text-[11px] text-slate-500">No log entries recorded.</p>
                )}
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
