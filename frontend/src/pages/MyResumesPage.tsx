import {
  Copy,
  Download,
  Edit3,
  ExternalLink,
  FileCheck2,
  FileDown,
  FolderOpen,
  History,
  Plus,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiDownloadFile } from "../api/client";
import {
  createResume,
  deleteResume,
  downloadResumeDocx,
  downloadResumePdf,
  duplicateResume,
  listResumeExports,
  listResumeVersions,
  listResumes,
  restoreResumeVersion,
  updateResume,
} from "../api/resumes";
import type {
  ExportHistoryItem,
  ResumeSummaryItem,
  ResumeVersionSummary,
} from "../api/types";
import { openExportFolder } from "../api/settings";
import { EmptyState } from "../components/EmptyState";
import {
  ExportSuccessBanner,
  type ExportSuccessBannerData,
} from "../components/ExportSuccessBanner";
import type { NavSectionId } from "../types/navigation";

interface MyResumesPageProps {
  onOpenResume: (resumeId: string) => void;
  onDocumentsChanged: () => void;
  onNavigate: (section: NavSectionId) => void;
  syncNonce?: number;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function MyResumesPage({
  onOpenResume,
  onDocumentsChanged,
  onNavigate,
  syncNonce = 0,
}: MyResumesPageProps) {
  const [items, setItems] = useState<ResumeSummaryItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [exportFeedback, setExportFeedback] = useState<ExportSuccessBannerData | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  // Create form
  const [isCreating, setIsCreating] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newTemplate, setNewTemplate] = useState("classic");
  const [newLanguage, setNewLanguage] = useState("de-DE");
  const [isSubmittingCreate, setIsSubmittingCreate] = useState(false);

  // Rename state
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");

  // Export busy indicator per resume
  const [exportingKey, setExportingKey] = useState<string | null>(null);

  // Version & Export History modal
  const [historyTarget, setHistoryTarget] = useState<ResumeSummaryItem | null>(null);
  const [versions, setVersions] = useState<ResumeVersionSummary[]>([]);
  const [exportsList, setExportsList] = useState<ExportHistoryItem[]>([]);
  const [historyTab, setHistoryTab] = useState<"versions" | "exports">("versions");
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);

  const load = useCallback(async (signal?: AbortSignal) => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await listResumes(signal);
      setItems(data);
    } catch (err) {
      if (!signal?.aborted) {
        setError(err instanceof Error ? err.message : "Could not load resumes.");
      }
    } finally {
      if (!signal?.aborted) setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load, syncNonce]);

  const loadHistory = async (item: ResumeSummaryItem) => {
    setHistoryTarget(item);
    setIsLoadingHistory(true);
    setError(null);
    try {
      const [verData, expData] = await Promise.all([
        listResumeVersions(item.resume_id),
        listResumeExports(item.resume_id),
      ]);
      setVersions(verData);
      setExportsList(expData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load history.");
    } finally {
      setIsLoadingHistory(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setIsSubmittingCreate(true);
    setError(null);
    try {
      const created = await createResume({
        title: newTitle.trim(),
        template: newTemplate,
        language: newLanguage,
        seed_from_vault: true,
      });
      setIsCreating(false);
      setNewTitle("");
      await load();
      onDocumentsChanged();
      onOpenResume(created.resume_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create resume.");
    } finally {
      setIsSubmittingCreate(false);
    }
  };

  const handleRenameSubmit = async (id: string) => {
    const clean = renameValue.trim();
    if (!clean) return;
    setError(null);
    try {
      await updateResume(id, { title: clean });
      setRenamingId(null);
      setNotice(`Renamed resume to "${clean}".`);
      await load();
      onDocumentsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rename failed.");
    }
  };

  const handleDuplicate = async (item: ResumeSummaryItem) => {
    setError(null);
    try {
      await duplicateResume(item.resume_id);
      setNotice(`Duplicated "${item.title}".`);
      await load();
      onDocumentsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Duplicate failed.");
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await deleteResume(id);
      setConfirmDeleteId(null);
      await load();
      onDocumentsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  const handleExport = async (item: ResumeSummaryItem, format: "pdf" | "docx") => {
    const key = `${item.resume_id}-${format}`;
    setExportingKey(key);
    setError(null);
    setNotice(null);
    setExportFeedback(null);
    try {
      const res =
        format === "pdf"
          ? await downloadResumePdf(item.resume_id, `${item.title}.pdf`)
          : await downloadResumeDocx(item.resume_id, `${item.title}.docx`);
      setExportFeedback({ format, result: res });
      if (historyTarget?.resume_id === item.resume_id) {
        const expData = await listResumeExports(item.resume_id);
        setExportsList(expData);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : `${format.toUpperCase()} export failed.`);
    } finally {
      setExportingKey(null);
    }
  };

  const handleRestoreVersion = async (version: ResumeVersionSummary) => {
    setError(null);
    try {
      const res = await restoreResumeVersion(version.resume_id, version.id);
      setNotice(
        `Restored "${res.document.metadata.title}" from v${res.restored_from_version} (now v${res.document.document_version}).`
      );
      await load();
      if (historyTarget) {
        await loadHistory({
          ...historyTarget,
          document_version: res.document.document_version,
          title: res.document.metadata.title,
        });
      }
      onDocumentsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Version restore failed.");
    }
  };

  if (isLoading) {
    return (
      <div className="mx-auto max-w-5xl rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading saved resumes...
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">My Resumes</h3>
          <p className="text-xs text-slate-500">
            Create, rename, duplicate, restore version history, and export A4 PDF or Word DOCX
            documents.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setIsCreating((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Create Resume</span>
          </button>
          <button
            type="button"
            onClick={() => onNavigate("resume-builder")}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Open Editor
          </button>
        </div>
      </div>

      {isCreating ? (
        <form
          onSubmit={(e) => void handleCreate(e)}
          className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-4"
        >
          <label className="block space-y-1 sm:col-span-2">
            <span className="text-[11px] font-medium text-slate-600">
              Resume Title (Internal Metadata)
            </span>
            <input
              type="text"
              required
              placeholder="e.g., Senior Backend Engineer (Munich)"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-[11px] font-medium text-slate-600">Template</span>
            <select
              value={newTemplate}
              onChange={(e) => setNewTemplate(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="classic">Classic (Tabular)</option>
              <option value="modern">Modern</option>
              <option value="minimal">Minimal</option>
              <option value="professional">Professional</option>
            </select>
          </label>
          <label className="block space-y-1">
            <span className="text-[11px] font-medium text-slate-600">Language</span>
            <div className="flex gap-2">
              <select
                value={newLanguage}
                onChange={(e) => setNewLanguage(e.target.value)}
                className="flex-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs"
              >
                <option value="de-DE">Deutsch (de-DE)</option>
                <option value="en-GB">English (en-GB)</option>
              </select>
              <button
                type="submit"
                disabled={isSubmittingCreate}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                {isSubmittingCreate ? "..." : "Create"}
              </button>
            </div>
          </label>
        </form>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {notice}
        </div>
      ) : null}

      <ExportSuccessBanner
        exportFeedback={exportFeedback}
        onDismiss={() => setExportFeedback(null)}
        onError={(msg) => setError(msg)}
      />

      {items.length === 0 ? (
        <EmptyState
          icon={<FileCheck2 className="h-5 w-5" />}
          title="No saved resumes in your local database"
          description="Create a structured resume from your Career Vault to edit templates, track version history, and export PDF or DOCX files."
          action={
            <button
              type="button"
              onClick={() => setIsCreating(true)}
              className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              Create First Resume
            </button>
          }
        />
      ) : (
        <div className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
          {items.map((item) => (
            <div
              key={item.resume_id}
              className="flex flex-col justify-between gap-4 px-5 py-4 lg:flex-row lg:items-center"
            >
              <div className="min-w-0 flex-1">
                {renamingId === item.resume_id ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={renameValue}
                      onChange={(e) => setRenameValue(e.target.value)}
                      className="w-64 rounded border border-slate-300 px-2.5 py-1 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => void handleRenameSubmit(item.resume_id)}
                      className="rounded bg-slate-900 px-2.5 py-1 text-xs font-medium text-white"
                    >
                      Save Name
                    </button>
                    <button
                      type="button"
                      onClick={() => setRenamingId(null)}
                      className="rounded border border-slate-200 px-2 py-1 text-xs text-slate-600"
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <h4 className="truncate text-sm font-semibold text-slate-900">
                    {item.title}
                  </h4>
                )}
                <p className="mt-0.5 text-xs text-slate-500">
                  Template: <span className="capitalize">{item.template}</span> ·{" "}
                  {item.language} · v{item.document_version} · {item.section_count}{" "}
                  sections · Updated {new Date(item.updated_at).toLocaleString()}
                </p>
              </div>

              <div className="flex flex-wrap shrink-0 items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => onOpenResume(item.resume_id)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  <span>Open</span>
                </button>
                <button
                  type="button"
                  disabled={exportingKey === `${item.resume_id}-pdf`}
                  onClick={() => void handleExport(item, "pdf")}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                >
                  <FileDown className="h-3.5 w-3.5" />
                  <span>
                    {exportingKey === `${item.resume_id}-pdf` ? "PDF..." : "PDF"}
                  </span>
                </button>
                <button
                  type="button"
                  disabled={exportingKey === `${item.resume_id}-docx`}
                  onClick={() => void handleExport(item, "docx")}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                >
                  <FileDown className="h-3.5 w-3.5" />
                  <span>
                    {exportingKey === `${item.resume_id}-docx` ? "DOCX..." : "DOCX"}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => void loadHistory(item)}
                  title="Version & Export History"
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"
                >
                  <History className="h-3.5 w-3.5" />
                  <span>History</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setRenamingId(item.resume_id);
                    setRenameValue(item.title);
                  }}
                  title="Rename"
                  className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
                >
                  <Edit3 className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => void handleDuplicate(item)}
                  title="Duplicate"
                  className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
                >
                  <Copy className="h-3.5 w-3.5" />
                </button>
                {confirmDeleteId === item.resume_id ? (
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => void handleDelete(item.resume_id)}
                      className="rounded bg-rose-600 px-2 py-1 text-[11px] font-medium text-white"
                    >
                      Delete
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(null)}
                      className="rounded border border-slate-200 px-2 py-1 text-[11px] text-slate-600"
                    >
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setConfirmDeleteId(item.resume_id)}
                    title="Delete"
                    className="rounded-lg border border-slate-200 p-1.5 text-slate-500 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Version & Export History Modal */}
      {historyTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  {historyTarget.title}
                </h2>
                <p className="text-[11px] text-slate-500">
                  Current version v{historyTarget.document_version}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setHistoryTarget(null)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex border-b border-slate-200 px-5 pt-2">
              <button
                type="button"
                onClick={() => setHistoryTab("versions")}
                className={`border-b-2 px-3 py-2 text-xs font-medium ${
                  historyTab === "versions"
                    ? "border-slate-900 text-slate-900"
                    : "border-transparent text-slate-500"
                }`}
              >
                Version History ({versions.length})
              </button>
              <button
                type="button"
                onClick={() => setHistoryTab("exports")}
                className={`border-b-2 px-3 py-2 text-xs font-medium ${
                  historyTab === "exports"
                    ? "border-slate-900 text-slate-900"
                    : "border-transparent text-slate-500"
                }`}
              >
                Export History ({exportsList.length})
              </button>
            </div>

            <div className="flex-1 overflow-auto p-5">
              {isLoadingHistory ? (
                <p className="text-center text-xs text-slate-500">Loading history...</p>
              ) : historyTab === "versions" ? (
                versions.length === 0 ? (
                  <p className="text-center text-xs text-slate-500">
                    No version snapshots recorded yet.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                    {versions.map((ver) => (
                      <div
                        key={ver.id}
                        className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs"
                      >
                        <div>
                          <p className="font-medium text-slate-900">
                            v{ver.version_number} · {ver.label || ver.save_kind}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            {ver.save_kind} · {new Date(ver.created_at).toLocaleString()}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => void handleRestoreVersion(ver)}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <RotateCcw className="h-3 w-3" />
                          Restore
                        </button>
                      </div>
                    ))}
                  </div>
                )
              ) : exportsList.length === 0 ? (
                <p className="text-center text-xs text-slate-500">
                  No PDF or DOCX exports recorded yet.
                </p>
              ) : (
                <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                  {exportsList.map((exp) => (
                    <div
                      key={exp.id}
                      className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-slate-900">{exp.filename}</p>
                        <p className="text-[11px] text-slate-500">
                          {exp.format.toUpperCase()} · {exp.template_id} · v
                          {exp.document_version} · {formatBytes(exp.file_size)} ·{" "}
                          {new Date(exp.created_at).toLocaleString()}
                        </p>
                        {exp.saved_path ? (
                          <p className="mt-0.5 truncate font-mono text-[10px] text-slate-500">
                            {exp.saved_path}
                          </p>
                        ) : null}
                      </div>
                      <div className="flex shrink-0 items-center gap-1.5">
                        {exp.folder_path ? (
                          <button
                            type="button"
                            onClick={() => {
                              void openExportFolder(exp.folder_path).catch((err) =>
                                setError(
                                  err instanceof Error
                                    ? err.message
                                    : "Failed to open export folder."
                                )
                              );
                            }}
                            className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <FolderOpen className="h-3 w-3" />
                            Folder
                          </button>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => {
                            void apiDownloadFile(
                              "GET",
                              `/api/exports/${encodeURIComponent(exp.id)}/file`,
                              exp.filename
                            ).catch((err) =>
                              setError(
                                err instanceof Error
                                  ? err.message
                                  : "Failed to download exported file."
                              )
                            );
                          }}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <Download className="h-3 w-3" />
                          Download
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
