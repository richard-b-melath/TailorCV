import {
  Archive,
  CheckCircle2,
  Database,
  Download,
  Folder,
  FolderOpen,
  Monitor,
  PlugZap,
  RotateCcw,
  Server,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { downloadFullBackupZip, restoreFullBackupZip } from "../api/backup";
import { getApiBaseUrl } from "../api/client";
import { pickExportDirectory } from "../api/desktop";
import {
  fetchExportLocation,
  openExportFolder,
  resetExportLocation,
  updateExportLocation,
} from "../api/settings";
import { McpStatusTab } from "../components/settings/McpStatusTab";
import type {
  BackupRestoreSummary,
  DesktopRuntimeInfo,
  ExportLocationRead,
  HealthResponse,
  SystemInfoResponse,
} from "../api/types";

interface SettingsPageProps {
  health: HealthResponse | null;
  systemInfo: SystemInfoResponse | null;
  desktopInfo: DesktopRuntimeInfo | null;
  backendError: string | null;
  onRefresh: () => void;
  onRestartBackend?: () => void;
}

export function SettingsPage({
  health,
  systemInfo,
  desktopInfo,
  backendError,
  onRefresh,
  onRestartBackend,
}: SettingsPageProps) {
  const [activeTab, setActiveTab] = useState<"general" | "exports" | "mcp">("general");
  const apiBaseUrl = desktopInfo?.api_base_url || getApiBaseUrl();
  const directories = systemInfo?.data_directories ?? {};
  const [isExportingBackup, setIsExportingBackup] = useState(false);
  const [isRestoringBackup, setIsRestoringBackup] = useState(false);
  const [backupNotice, setBackupNotice] = useState<string | null>(null);
  const [backupError, setBackupError] = useState<string | null>(null);
  const [restoreSummary, setRestoreSummary] = useState<BackupRestoreSummary | null>(null);

  // Download & Export Location state
  const [exportLocation, setExportLocation] = useState<ExportLocationRead | null>(null);
  const [isLoadingExportLoc, setIsLoadingExportLoc] = useState(true);
  const [isUpdatingExportLoc, setIsUpdatingExportLoc] = useState(false);
  const [isEditingWebPath, setIsEditingWebPath] = useState(false);
  const [webPathInput, setWebPathInput] = useState("");
  const [exportLocNotice, setExportLocNotice] = useState<string | null>(null);
  const [exportLocError, setExportLocError] = useState<string | null>(null);

  const loadExportLocation = useCallback(async (signal?: AbortSignal) => {
    setIsLoadingExportLoc(true);
    try {
      const loc = await fetchExportLocation(signal);
      setExportLocation(loc);
      setWebPathInput(loc.export_dir);
      setExportLocError(null);
    } catch (err) {
      if (!signal?.aborted) {
        setExportLocError(
          err instanceof Error
            ? err.message
            : "Failed to load export destination settings."
        );
      }
    } finally {
      if (!signal?.aborted) {
        setIsLoadingExportLoc(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadExportLocation(controller.signal);
    return () => controller.abort();
  }, [loadExportLocation, health?.status]);

  const handleSaveExportDir = async (dirPath: string) => {
    setIsUpdatingExportLoc(true);
    setExportLocError(null);
    setExportLocNotice(null);
    try {
      const updated = await updateExportLocation(dirPath);
      setExportLocation(updated);
      setWebPathInput(updated.export_dir);
      setIsEditingWebPath(false);
      setExportLocNotice(`Export destination updated to: ${updated.export_dir}`);
    } catch (err) {
      setExportLocError(
        err instanceof Error
          ? err.message
          : "Failed to update export destination."
      );
    } finally {
      setIsUpdatingExportLoc(false);
    }
  };

  const handleBrowseExportDir = async () => {
    setExportLocError(null);
    setExportLocNotice(null);
    if (desktopInfo?.is_tauri) {
      try {
        const picked = await pickExportDirectory(exportLocation?.export_dir);
        if (picked) {
          await handleSaveExportDir(picked);
        }
      } catch (err) {
        setExportLocError(
          err instanceof Error
            ? err.message
            : "Could not open native directory picker."
        );
      }
    } else {
      setWebPathInput(exportLocation?.export_dir ?? "");
      setIsEditingWebPath((prev) => !prev);
    }
  };

  const handleResetExportDir = async () => {
    setIsUpdatingExportLoc(true);
    setExportLocError(null);
    setExportLocNotice(null);
    try {
      const reset = await resetExportLocation();
      setExportLocation(reset);
      setWebPathInput(reset.export_dir);
      setIsEditingWebPath(false);
      setExportLocNotice(
        `Export destination reset to default: ${reset.export_dir}`
      );
    } catch (err) {
      setExportLocError(
        err instanceof Error
          ? err.message
          : "Failed to reset export destination."
      );
    } finally {
      setIsUpdatingExportLoc(false);
    }
  };

  const handleOpenConfiguredFolder = async () => {
    setExportLocError(null);
    try {
      await openExportFolder(exportLocation?.export_dir);
    } catch (err) {
      setExportLocError(
        err instanceof Error ? err.message : "Failed to open export folder."
      );
    }
  };

  const handleExportBackup = async () => {
    setIsExportingBackup(true);
    setBackupError(null);
    setBackupNotice(null);
    try {
      const res = await downloadFullBackupZip();
      setBackupNotice(`Exported full workspace backup: ${res.filename}`);
    } catch (err) {
      setBackupError(err instanceof Error ? err.message : "Backup export failed.");
    } finally {
      setIsExportingBackup(false);
    }
  };

  const handleRestoreBackup = async (file: File) => {
    setIsRestoringBackup(true);
    setBackupError(null);
    setBackupNotice(null);
    try {
      const summary = await restoreFullBackupZip(file);
      setRestoreSummary(summary);
      setBackupNotice(
        `Backup restored cleanly (${summary.restored_asset_files} asset file(s) restored).`
      );
      onRefresh();
    } catch (err) {
      setBackupError(err instanceof Error ? err.message : "Backup restore failed.");
    } finally {
      setIsRestoringBackup(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Settings Navigation Tabs */}
      <div
        role="tablist"
        aria-label="Settings sections"
        className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-200 bg-white p-1.5"
      >
        {(
          [
            { id: "general", label: "General", icon: Server },
            { id: "exports", label: "Export & Downloads", icon: FolderOpen },
            { id: "mcp", label: "MCP Status", icon: PlugZap },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition-colors ${
                isActive
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <Icon className={`h-3.5 w-3.5 ${isActive ? "text-slate-200" : "text-slate-400"}`} />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {activeTab === "mcp" ? <McpStatusTab /> : null}

      {activeTab === "general" ? (
        <div className="space-y-6">
      {/* Service & Runtime Overview */}
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex flex-col justify-between gap-4 border-b border-slate-100 pb-4 sm:flex-row sm:items-center">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Runtime & Local Service
            </h3>
            <p className="text-xs text-slate-500">
              Live status from FastAPI ({apiBaseUrl}) and desktop shell
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {desktopInfo?.is_tauri && onRestartBackend ? (
              <button
                type="button"
                onClick={onRestartBackend}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                Restart Local Service
              </button>
            ) : null}
            <button
              type="button"
              onClick={onRefresh}
              className="self-start rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 sm:self-auto"
            >
              Refresh Diagnostics
            </button>
          </div>
        </div>

        {backendError ? (
          <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            Unable to reach backend at {apiBaseUrl}: {backendError}
          </div>
        ) : null}

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
              <Server className="h-3.5 w-3.5" />
              <span>FastAPI Backend</span>
            </div>
            <p className="mt-1.5 text-sm font-semibold text-slate-900">
              {health?.status === "ok" ? "Healthy & Connected" : "Unavailable"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {systemInfo
                ? `Python ${systemInfo.python_version} · ${systemInfo.os_name} (${systemInfo.environment})`
                : "Awaiting system info response"}
            </p>
          </div>

          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
              <Monitor className="h-3.5 w-3.5" />
              <span>Frontend Runtime</span>
            </div>
            <p className="mt-1.5 text-sm font-semibold text-slate-900">
              {desktopInfo?.is_tauri ? "Tauri 2 Desktop Window" : "Standalone Web Mode"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {desktopInfo
                ? `Target: ${desktopInfo.os} (${desktopInfo.arch}) · Supervisor: ${desktopInfo.backend_status}${desktopInfo.restart_count > 0 ? ` · Restarts: ${desktopInfo.restart_count}` : ""}`
                : "Detecting runtime..."}
            </p>
          </div>
        </div>
      </section>

      {/* SQLite & Alembic */}
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2">
          <Database className="h-4 w-4 text-slate-600" />
          <h3 className="text-sm font-semibold text-slate-900">
            SQLite Database & Migrations
          </h3>
        </div>
        <dl className="mt-4 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <dt className="text-slate-500">Connection Status</dt>
            <dd className="mt-1 font-medium text-slate-900">
              {health?.database.connected ? "Connected (SQLite WAL)" : "Disconnected"}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <dt className="text-slate-500">Alembic Revision</dt>
            <dd className="mt-1 font-mono text-slate-900">
              {health?.database.revision ?? "—"}
              {health?.database.head_revision &&
              health.database.revision === health.database.head_revision
                ? " (head)"
                : ""}
            </dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 sm:col-span-2">
            <dt className="text-slate-500">Database File</dt>
            <dd className="mt-1 break-all font-mono text-slate-900">
              {health?.database.file ?? "Unavailable"}
            </dd>
          </div>
        </dl>
      </section>
        </div>
      ) : null}

      {activeTab === "exports" ? (
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <FolderOpen className="h-4 w-4 text-slate-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                Download &amp; Export Location
              </h3>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Every Resume and Cover Letter PDF or DOCX export creates a unique
              timestamped subfolder (<code className="font-mono">YYYY-MM-DD_HH-mm-ss</code>)
              inside this destination so existing files are never overwritten.
            </p>
          </div>

          {exportLocation ? (
            <div className="flex items-center gap-2">
              <span
                className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                  exportLocation.is_default
                    ? "bg-slate-100 text-slate-700"
                    : "bg-blue-50 text-blue-700"
                }`}
              >
                {exportLocation.is_default ? "Default" : "Custom"}
              </span>
              <span
                className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                  exportLocation.writable
                    ? "bg-emerald-50 text-emerald-700"
                    : "bg-rose-50 text-rose-700"
                }`}
              >
                {exportLocation.writable ? "Writable" : "Not Writable"}
              </span>
            </div>
          ) : null}
        </div>

        <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-slate-500">
            Current Export Directory
          </div>
          <div className="mt-1 break-all font-mono text-xs text-slate-900">
            {isLoadingExportLoc && !exportLocation
              ? "Loading export destination..."
              : exportLocation?.export_dir ?? "Unavailable"}
          </div>
          {exportLocation && !exportLocation.is_default ? (
            <div className="mt-1.5 break-all text-[11px] text-slate-500">
              Default: <span className="font-mono">{exportLocation.default_export_dir}</span>
            </div>
          ) : null}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={isUpdatingExportLoc || isLoadingExportLoc}
            onClick={() => void handleBrowseExportDir()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <Folder className="h-3.5 w-3.5" />
            <span>{desktopInfo?.is_tauri ? "Browse" : "Change Folder"}</span>
          </button>

          <button
            type="button"
            disabled={isUpdatingExportLoc || !exportLocation}
            onClick={() => void handleOpenConfiguredFolder()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <FolderOpen className="h-3.5 w-3.5" />
            <span>Open Folder</span>
          </button>

          <button
            type="button"
            disabled={
              isUpdatingExportLoc || !exportLocation || exportLocation.is_default
            }
            onClick={() => void handleResetExportDir()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset to Default</span>
          </button>
        </div>

        {isEditingWebPath ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSaveExportDir(webPathInput);
            }}
            className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3"
          >
            <input
              type="text"
              value={webPathInput}
              onChange={(e) => setWebPathInput(e.target.value)}
              placeholder="Enter target export directory path..."
              className="min-w-[260px] flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-mono text-xs text-slate-900"
            />
            <button
              type="submit"
              disabled={isUpdatingExportLoc || !webPathInput.trim()}
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {isUpdatingExportLoc ? "Saving..." : "Save Path"}
            </button>
            <button
              type="button"
              onClick={() => setIsEditingWebPath(false)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
            >
              Cancel
            </button>
          </form>
        ) : null}

        {exportLocError ? (
          <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {exportLocError}
          </div>
        ) : null}

        {exportLocNotice ? (
          <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            {exportLocNotice}
          </div>
        ) : null}
      </section>
      ) : null}

      {activeTab === "general" ? (
        <div className="space-y-6">
      {/* Local Application Directories */}
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2">
          <Folder className="h-4 w-4 text-slate-600" />
          <h3 className="text-sm font-semibold text-slate-900">
            Local Application Data Directories
          </h3>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Cross-platform user data paths provisioned automatically by the backend service.
        </p>

        {Object.keys(directories).length > 0 ? (
          <div className="mt-4 divide-y divide-slate-100 rounded-lg border border-slate-200">
            {Object.entries(directories).map(([key, path]) => (
              <div
                key={key}
                className="flex flex-col justify-between gap-1 px-4 py-2.5 text-xs sm:flex-row sm:items-center"
              >
                <span className="font-medium text-slate-600">{key}</span>
                <span className="break-all font-mono text-slate-900">{path}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-4 text-xs text-slate-500">
            Connect to the backend service to inspect provisioned local directories.
          </p>
        )}
      </section>

      {/* Local Backup & Restore */}
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2">
          <Archive className="h-4 w-4 text-slate-600" />
          <h3 className="text-sm font-semibold text-slate-900">
            Local Backup & Restore
          </h3>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Export a complete portable ZIP containing your SQLite Career Vault, resumes,
          version history, cover letters, template settings, and uploaded Asset Library files.
        </p>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={isExportingBackup}
            onClick={() => void handleExportBackup()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            <span>
              {isExportingBackup ? "Exporting..." : "Export Full Backup (.zip)"}
            </span>
          </button>

          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50">
            <Upload className="h-3.5 w-3.5" />
            <span>
              {isRestoringBackup ? "Restoring..." : "Restore from Backup (.zip)"}
            </span>
            <input
              type="file"
              accept=".zip,application/zip"
              disabled={isRestoringBackup}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void handleRestoreBackup(file);
              }}
              className="hidden"
            />
          </label>
        </div>

        {backupError ? (
          <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {backupError}
          </div>
        ) : null}

        {backupNotice ? (
          <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            {backupNotice}
            {restoreSummary ? (
              <span className="ml-2 text-emerald-700">
                (Resumes: {restoreSummary.restored_counts.resume_documents ?? 0}, Assets:{" "}
                {restoreSummary.restored_counts.assets ?? 0}, Cover Letters:{" "}
                {restoreSummary.restored_counts.cover_letters ?? 0})
              </span>
            ) : null}
          </div>
        ) : null}
      </section>

      {/* Workspace Capabilities */}
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-slate-600" />
          <h3 className="text-sm font-semibold text-slate-900">
            Workspace Capabilities
          </h3>
        </div>
        <ul className="mt-3 space-y-2 text-xs text-slate-600">
          <li className="flex items-center gap-2">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            <span>
              Offline-first architecture:{" "}
              {systemInfo?.capabilities.offline_ready ? "Ready" : "Pending"}
            </span>
          </li>
          <li className="flex items-center gap-2">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            <span>Career Vault (11-section SQLite profile): Active</span>
          </li>
          <li className="flex items-center gap-2">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            <span>
              Structured Resume Engine, Layout Controls, Asset Library & Cover Letter Studio: Active
            </span>
          </li>
          <li className="flex items-center gap-2">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            <span>
              PDF (Playwright) & DOCX (python-docx) export:{" "}
              {systemInfo?.capabilities.document_rendering_enabled ? "Active" : "Pending"}
            </span>
          </li>
          <li className="flex items-center gap-2">
            {systemInfo?.capabilities.mcp_enabled ? (
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            ) : (
              <span className="inline-block h-3.5 w-3.5 rounded-full border border-slate-300" />
            )}
            <span>
              MCP / Claude Desktop integration:{" "}
              {systemInfo?.capabilities.mcp_enabled ? "Enabled (see MCP Status tab)" : "Unavailable"}
            </span>
          </li>
        </ul>
      </section>
        </div>
      ) : null}
    </div>
  );
}
