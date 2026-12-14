import { apiGet, apiPost } from "./client";
import type {
  McpDiagnosticsReport,
  McpHandshakeTestResult,
  McpLogsResponse,
  McpStatusOverview,
  OpenMcpLogResponse,
} from "./types";

export function fetchMcpStatus(signal?: AbortSignal): Promise<McpStatusOverview> {
  return apiGet<McpStatusOverview>("/api/mcp/status", signal);
}

export function runMcpDiagnostics(): Promise<McpDiagnosticsReport> {
  return apiPost<McpDiagnosticsReport>("/api/mcp/diagnostics", {});
}

export function testMcpConnection(): Promise<McpHandshakeTestResult> {
  return apiPost<McpHandshakeTestResult>("/api/mcp/test-connection", {});
}

export function fetchMcpLogs(signal?: AbortSignal): Promise<McpLogsResponse> {
  return apiGet<McpLogsResponse>("/api/mcp/logs", signal);
}

export function openMcpLogTarget(
  target: "mcp" | "backend" | "claude_mcp" | "logs_dir"
): Promise<OpenMcpLogResponse> {
  return apiPost<OpenMcpLogResponse>("/api/mcp/logs/open", { target });
}
