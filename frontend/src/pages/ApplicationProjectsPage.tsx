import { useCallback, useEffect, useRef, useState } from "react";
import {
  Archive,
  Briefcase,
  Check,
  ExternalLink,
  FileDown,
  FileText,
  FolderKanban,
  Link2,
  Mail,
  Plus,
  Save,
  Trash2,
  Unlink,
} from "lucide-react";
import { listCoverLetters } from "../api/coverLetters";
import {
  archiveProject,
  associateCoverLetterWithProject,
  associateResumeWithProject,
  createProject,
  deleteProject,
  detachCoverLetterFromProject,
  detachResumeFromProject,
  exportProjectPackage,
  listProjectDocuments,
  listProjectExports,
  listProjects,
  renameProject,
  updateProject,
} from "../api/projects";
import { listResumes } from "../api/resumes";
import { openExportFolder } from "../api/settings";
import type {
  ApplicationProjectDocumentsResponse,
  ApplicationProjectRead,
  CoverLetterRead,
  ExportHistoryItem,
  ResumeSummaryItem,
} from "../api/types";
import { EmptyState } from "../components/EmptyState";
import {
  ExportSuccessBanner,
  type ExportSuccessBannerData,
} from "../components/ExportSuccessBanner";
import type { NavSectionId } from "../types/navigation";

interface ApplicationProjectsPageProps {
  onOpenResume: (resumeId: string) => void;
  onNavigate: (section: NavSectionId) => void;
  syncNonce?: number;
}

export function ApplicationProjectsPage({
  onOpenResume,
  onNavigate,
  syncNonce = 0,
}: ApplicationProjectsPageProps) {
  const [projects, setProjects] = useState<ApplicationProjectRead[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showArchived, setShowArchived] = useState(true);
  const [docsBundle, setDocsBundle] =
    useState<ApplicationProjectDocumentsResponse | null>(null);
  const [exportsList, setExportsList] = useState<ExportHistoryItem[]>([]);
  const [allResumes, setAllResumes] = useState<ResumeSummaryItem[]>([]);
  const [allCoverLetters, setAllCoverLetters] = useState<CoverLetterRead[]>([]);

  const [editForm, setEditForm] = useState<{
    name: string;
    folder_slug: string;
    company: string;
    role_title: string;
    job_url: string;
    job_description: string;
    notes: string;
    tagsText: string;
  } | null>(null);
  const [isDirty, setIsDirty] = useState(false);
  const isDirtyRef = useRef(false);
  isDirtyRef.current = isDirty;
  const lastSyncNonceRef = useRef(syncNonce);
  const [pendingExternalSync, setPendingExternalSync] = useState(false);

  const [isCreating, setIsCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [newRoleTitle, setNewRoleTitle] = useState("");
  const [newJobUrl, setNewJobUrl] = useState("");

  const [linkResumeId, setLinkResumeId] = useState("");
  const [linkCoverLetterId, setLinkCoverLetterId] = useState("");

  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [exportBanner, setExportBanner] = useState<ExportSuccessBannerData | null>(
    null
  );

  const syncFormFromProject = useCallback((project: ApplicationProjectRead | null) => {
    if (!project) {
      setEditForm(null);
      setIsDirty(false);
      return;
    }
    setEditForm({
      name: project.name,
      folder_slug: project.folder_slug,
      company: project.company,
      role_title: project.role_title,
      job_url: project.job_url,
      job_description: project.job_description,
      notes: project.notes,
      tagsText: project.tags.join(", "),
    });
    setIsDirty(false);
  }, []);

  const loadProjectDetails = useCallback(
    async (projectId: string, signal?: AbortSignal) => {
      try {
        const [bundle, exps, resumesData, clData] = await Promise.all([
          listProjectDocuments(projectId, signal),
          listProjectExports(projectId, signal),
          listResumes(signal),
          listCoverLetters(signal),
        ]);
        if (signal?.aborted) return;
        setDocsBundle(bundle);
        setExportsList(exps);
        setAllResumes(resumesData);
        setAllCoverLetters(clData);
        if (!isDirtyRef.current) {
          syncFormFromProject(bundle.project);
        }
      } catch (err) {
        if (!signal?.aborted) {
          setError(
            err instanceof Error ? err.message : "Failed to load project details."
          );
        }
      }
    },
    [syncFormFromProject]
  );

  const loadAll = useCallback(
    async (signal?: AbortSignal, options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setIsLoading(true);
      }
      setError(null);
      try {
        const [projList, resumesData, clData] = await Promise.all([
          listProjects({ includeArchived: showArchived }, signal),
          listResumes(signal),
          listCoverLetters(signal),
        ]);
        if (signal?.aborted) return;
        setProjects(projList);
        setAllResumes(resumesData);
        setAllCoverLetters(clData);
        setPendingExternalSync(false);

        const nextSelected =
          selectedId && projList.some((p) => p.id === selectedId)
            ? selectedId
            : (projList[0]?.id ?? null);
        setSelectedId(nextSelected);
        if (nextSelected) {
          await loadProjectDetails(nextSelected, signal);
        } else {
          setDocsBundle(null);
          setExportsList([]);
          syncFormFromProject(null);
        }
      } catch (err) {
        if (!signal?.aborted) {
          setError(
            err instanceof Error ? err.message : "Failed to load application projects."
          );
        }
      } finally {
        if (!signal?.aborted && !options?.silent) {
          setIsLoading(false);
        }
      }
    },
    [showArchived, selectedId, loadProjectDetails, syncFormFromProject]
  );

  useEffect(() => {
    const controller = new AbortController();
    if (syncNonce !== lastSyncNonceRef.current) {
      lastSyncNonceRef.current = syncNonce;
      if (isDirtyRef.current) {
        setPendingExternalSync(true);
        return () => controller.abort();
      }
      void loadAll(controller.signal, { silent: true });
      return () => controller.abort();
    }
    void loadAll(controller.signal, { silent: false });
    return () => controller.abort();
  }, [loadAll, syncNonce]);

  const handleSelectProject = async (project: ApplicationProjectRead) => {
    setSelectedId(project.id);
    setNotice(null);
    setError(null);
    setIsDirty(false);
    isDirtyRef.current = false;
    syncFormFromProject(project);
    await loadProjectDetails(project.id);
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      const created = await createProject({
        name: newName.trim(),
        company: newCompany.trim(),
        role_title: newRoleTitle.trim(),
        job_url: newJobUrl.trim(),
      });
      setIsCreating(false);
      setNewName("");
      setNewCompany("");
      setNewRoleTitle("");
      setNewJobUrl("");
      setSelectedId(created.id);
      await loadAll(undefined, { silent: true });
      setNotice(`Created Application Project "${created.name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleSave = async () => {
    if (!selectedId || !editForm) return;
    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      const tags = editForm.tagsText
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      const updated = await updateProject(selectedId, {
        name: editForm.name.trim(),
        folder_slug: editForm.folder_slug.trim() || undefined,
        company: editForm.company,
        role_title: editForm.role_title,
        job_url: editForm.job_url,
        job_description: editForm.job_description,
        notes: editForm.notes,
        tags,
      });
      setIsDirty(false);
      isDirtyRef.current = false;
      await loadAll(undefined, { silent: true });
      syncFormFromProject(updated);
      setNotice("Application Project saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save project.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleQuickRename = async () => {
    if (!docsBundle) return;
    const nextName = window.prompt(
      "Rename Application Project:",
      docsBundle.project.name
    );
    if (!nextName || !nextName.trim()) return;
    setIsSaving(true);
    setError(null);
    try {
      const renamed = await renameProject(docsBundle.project.id, nextName.trim(), true);
      setIsDirty(false);
      isDirtyRef.current = false;
      await loadAll(undefined, { silent: true });
      syncFormFromProject(renamed);
      setNotice(`Renamed to "${renamed.name}" (folder: ${renamed.folder_slug}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename project.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleArchive = async () => {
    if (!docsBundle) return;
    setIsSaving(true);
    setError(null);
    try {
      if (docsBundle.project.status === "archived") {
        await updateProject(docsBundle.project.id, { status: "active" });
        setNotice("Project restored to Active.");
      } else {
        await archiveProject(docsBundle.project.id);
        setNotice("Project archived.");
      }
      await loadAll(undefined, { silent: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update project status.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!docsBundle) return;
    const confirmed = window.confirm(
      `Delete Application Project "${docsBundle.project.name}"?\n\nLinked resumes, cover letters, Career Vault records, and exported files on disk will NOT be deleted.`
    );
    if (!confirmed) return;
    setIsSaving(true);
    setError(null);
    try {
      await deleteProject(docsBundle.project.id);
      setSelectedId(null);
      setIsDirty(false);
      isDirtyRef.current = false;
      await loadAll(undefined, { silent: false });
      setNotice("Application Project deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete project.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleAssociateResume = async () => {
    if (!selectedId || !linkResumeId) return;
    setError(null);
    try {
      const bundle = await associateResumeWithProject(selectedId, linkResumeId);
      setDocsBundle(bundle);
      setLinkResumeId("");
      await loadAll(undefined, { silent: true });
      setNotice("Resume linked to Application Project.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to associate resume.");
    }
  };

  const handleAssociateCoverLetter = async () => {
    if (!selectedId || !linkCoverLetterId) return;
    setError(null);
    try {
      const bundle = await associateCoverLetterWithProject(
        selectedId,
        linkCoverLetterId
      );
      setDocsBundle(bundle);
      setLinkCoverLetterId("");
      await loadAll(undefined, { silent: true });
      setNotice("Cover letter linked to Application Project.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to associate cover letter."
      );
    }
  };

  const handleExportPackage = async () => {
    if (!selectedId) return;
    setIsExporting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await exportProjectPackage(selectedId, {
        include_pdf: true,
        include_docx: true,
      });
      const firstExp = res.exports[0];
      setExportBanner({
        format: firstExp?.format ?? "pdf",
        result: {
          filename: `${res.exports.length} file(s) in ${res.folder_slug}`,
          size: res.exports.reduce((sum, item) => sum + item.file_size, 0),
          exportId: firstExp?.id ?? null,
          savedPath: firstExp?.saved_path ?? res.session_folder,
          folderPath: res.session_folder,
        },
      });
      await loadProjectDetails(selectedId);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to export project application package."
      );
    } finally {
      setIsExporting(false);
    }
  };

  const activeProject = docsBundle?.project ?? null;
  const linkedResumeIds = new Set((docsBundle?.resumes ?? []).map((r) => r.resume_id));
  const linkedCoverLetterIds = new Set(
    (docsBundle?.cover_letters ?? []).map((c) => c.id)
  );
  const availableResumes = allResumes.filter((r) => !linkedResumeIds.has(r.resume_id));
  const availableCoverLetters = allCoverLetters.filter(
    (c) => !linkedCoverLetterIds.has(c.id)
  );

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            Application Projects
          </h2>
          <p className="text-xs text-slate-500">
            Organize target applications separately from your Career Vault, link CVs and
            cover letters, store notes, and export cleanly per application folder.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={showArchived}
              onChange={(e) => setShowArchived(e.target.checked)}
              className="rounded border-slate-300"
            />
            Show archived
          </label>
          <button
            type="button"
            onClick={() => setIsCreating((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            <Plus className="h-3.5 w-3.5" />
            New Project
          </button>
        </div>
      </div>

      {isCreating ? (
        <form
          onSubmit={(e) => void handleCreate(e)}
          className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-white p-5 sm:grid-cols-2 lg:grid-cols-5"
        >
          <input
            type="text"
            required
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Project Name (e.g. BMW Werkstudent Data Analyst)"
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs lg:col-span-2"
          />
          <input
            type="text"
            value={newCompany}
            onChange={(e) => setNewCompany(e.target.value)}
            placeholder="Company"
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <input
            type="text"
            value={newRoleTitle}
            onChange={(e) => setNewRoleTitle(e.target.value)}
            placeholder="Target Role"
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <div className="flex items-center gap-2">
            <button
              type="submit"
              disabled={isSaving}
              className="flex-1 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-60"
            >
              Create
            </button>
            <button
              type="button"
              onClick={() => setIsCreating(false)}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-600 hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>
          <input
            type="url"
            value={newJobUrl}
            onChange={(e) => setNewJobUrl(e.target.value)}
            placeholder="Job URL (optional reference saved in project)"
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs sm:col-span-2 lg:col-span-5"
          />
        </form>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-800">
          {notice}
        </div>
      ) : null}
      {pendingExternalSync ? (
        <div
          role="alert"
          className="flex flex-col justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 sm:flex-row sm:items-center"
        >
          <div>
            <span className="font-semibold">External update detected.</span> Save or
            reload to view changes made in the background.
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setIsDirty(false);
                isDirtyRef.current = false;
                void loadAll(undefined, { silent: true });
              }}
              className="rounded-md bg-amber-700 px-3 py-1.5 font-medium text-white hover:bg-amber-800"
            >
              Reload External Changes
            </button>
            <button
              type="button"
              onClick={() => setPendingExternalSync(false)}
              className="rounded-md border border-amber-300 bg-white px-2.5 py-1.5 font-medium text-amber-800 hover:bg-amber-100"
            >
              Dismiss
            </button>
          </div>
        </div>
      ) : null}
      {exportBanner ? (
        <ExportSuccessBanner
          exportFeedback={exportBanner}
          onError={(msg) => setError(msg)}
          onDismiss={() => setExportBanner(null)}
        />
      ) : null}

      {isLoading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
          Loading application projects...
        </div>
      ) : projects.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10">
          <EmptyState
            icon={<FolderKanban className="h-5 w-5" />}
            title="No application projects yet"
            description="Create an Application Project for each company or role (e.g. BMW Werkstudent Data Analyst) to keep targeted CVs, cover letters, notes, and exports grouped cleanly."
            action={
              <button
                type="button"
                onClick={() => setIsCreating(true)}
                className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
              >
                Create Application Project
              </button>
            }
          />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Project List */}
          <aside className="space-y-2 lg:col-span-4">
            {projects.map((proj) => {
              const active = proj.id === selectedId;
              return (
                <button
                  key={proj.id}
                  type="button"
                  onClick={() => void handleSelectProject(proj)}
                  className={`flex w-full flex-col gap-1.5 rounded-xl border p-3.5 text-left transition-colors ${
                    active
                      ? "border-slate-900 bg-slate-900 text-white"
                      : "border-slate-200 bg-white text-slate-900 hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs font-semibold leading-snug">
                      {proj.name}
                    </span>
                    <span
                      className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium uppercase ${
                        proj.status === "archived"
                          ? active
                            ? "bg-slate-800 text-slate-300"
                            : "bg-slate-100 text-slate-500"
                          : active
                            ? "bg-emerald-500/20 text-emerald-200"
                            : "bg-emerald-50 text-emerald-700"
                      }`}
                    >
                      {proj.status}
                    </span>
                  </div>
                  {(proj.company || proj.role_title) && (
                    <p
                      className={`text-[11px] ${
                        active ? "text-slate-300" : "text-slate-600"
                      }`}
                    >
                      {[proj.company, proj.role_title].filter(Boolean).join(" · ")}
                    </p>
                  )}
                  <div
                    className={`flex items-center gap-3 text-[10px] ${
                      active ? "text-slate-400" : "text-slate-400"
                    }`}
                  >
                    <span>{proj.resume_count} CV</span>
                    <span>{proj.cover_letter_count} Cover Letter</span>
                    <span>{proj.export_count} Exports</span>
                  </div>
                </button>
              );
            })}
          </aside>

          {/* Right Project Workspace */}
          {activeProject && editForm ? (
            <section className="space-y-6 lg:col-span-8">
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-4">
                  <div className="min-w-0">
                    <h3 className="text-sm font-semibold text-slate-900 truncate">
                      {activeProject.name}
                    </h3>
                    <p className="font-mono text-[11px] text-slate-500">
                      Exports/{activeProject.folder_slug}/&lt;timestamp&gt;/
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleQuickRename()}
                      className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Rename
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleArchive()}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Archive className="h-3.5 w-3.5" />
                      {activeProject.status === "archived" ? "Unarchive" : "Archive"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDelete()}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </button>
                    <button
                      type="button"
                      disabled={isSaving}
                      onClick={() => void handleSave()}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-60"
                    >
                      {isDirty ? (
                        <Save className="h-3.5 w-3.5" />
                      ) : (
                        <Check className="h-3.5 w-3.5" />
                      )}
                      {isSaving ? "Saving..." : isDirty ? "Save Changes" : "Saved"}
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="space-y-1 text-xs">
                    <span className="font-medium text-slate-700">Project Name</span>
                    <input
                      type="text"
                      value={editForm.name}
                      onChange={(e) => {
                        setEditForm({ ...editForm, name: e.target.value });
                        setIsDirty(true);
                      }}
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5"
                    />
                  </label>
                  <label className="space-y-1 text-xs">
                    <span className="font-medium text-slate-700">Export Folder Slug</span>
                    <input
                      type="text"
                      value={editForm.folder_slug}
                      onChange={(e) => {
                        setEditForm({ ...editForm, folder_slug: e.target.value });
                        setIsDirty(true);
                      }}
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5 font-mono"
                    />
                  </label>
                  <label className="space-y-1 text-xs">
                    <span className="font-medium text-slate-700">Company</span>
                    <input
                      type="text"
                      value={editForm.company}
                      onChange={(e) => {
                        setEditForm({ ...editForm, company: e.target.value });
                        setIsDirty(true);
                      }}
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5"
                    />
                  </label>
                  <label className="space-y-1 text-xs">
                    <span className="font-medium text-slate-700">Target Role</span>
                    <input
                      type="text"
                      value={editForm.role_title}
                      onChange={(e) => {
                        setEditForm({ ...editForm, role_title: e.target.value });
                        setIsDirty(true);
                      }}
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5"
                    />
                  </label>
                  <label className="space-y-1 text-xs sm:col-span-2">
                    <span className="font-medium text-slate-700">
                      Job Posting URL (user-provided reference)
                    </span>
                    <input
                      type="url"
                      value={editForm.job_url}
                      onChange={(e) => {
                        setEditForm({ ...editForm, job_url: e.target.value });
                        setIsDirty(true);
                      }}
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5"
                    />
                  </label>
                  <label className="space-y-1 text-xs sm:col-span-2">
                    <span className="font-medium text-slate-700">
                      Stored Job Information / Requirements
                    </span>
                    <textarea
                      rows={4}
                      value={editForm.job_description}
                      onChange={(e) => {
                        setEditForm({
                          ...editForm,
                          job_description: e.target.value,
                        });
                        setIsDirty(true);
                      }}
                      placeholder="Paste verified job details or Claude analysis stored for this application..."
                      className="w-full rounded-lg border border-slate-200 px-3 py-2"
                    />
                  </label>
                  <label className="space-y-1 text-xs sm:col-span-2">
                    <span className="font-medium text-slate-700">Application Notes</span>
                    <textarea
                      rows={3}
                      value={editForm.notes}
                      onChange={(e) => {
                        setEditForm({ ...editForm, notes: e.target.value });
                        setIsDirty(true);
                      }}
                      placeholder="Strategy notes, interview dates, tailoring notes..."
                      className="w-full rounded-lg border border-slate-200 px-3 py-2"
                    />
                  </label>
                  <label className="space-y-1 text-xs sm:col-span-2">
                    <span className="font-medium text-slate-700">
                      Tags (comma-separated)
                    </span>
                    <input
                      type="text"
                      value={editForm.tagsText}
                      onChange={(e) => {
                        setEditForm({ ...editForm, tagsText: e.target.value });
                        setIsDirty(true);
                      }}
                      placeholder="werkstudent, munich, data-analytics"
                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5"
                    />
                  </label>
                </div>
              </div>

              {/* Associated Resumes & Cover Letters */}
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div className="flex items-center gap-2">
                    <Briefcase className="h-4 w-4 text-slate-500" />
                    <h4 className="text-sm font-semibold text-slate-900">
                      Associated Documents
                    </h4>
                  </div>
                  <button
                    type="button"
                    disabled={
                      isExporting ||
                      ((docsBundle?.resumes.length ?? 0) === 0 &&
                        (docsBundle?.cover_letters.length ?? 0) === 0)
                    }
                    onClick={() => void handleExportPackage()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    <FileDown className="h-3.5 w-3.5" />
                    {isExporting
                      ? "Exporting Package..."
                      : "Export Package (PDF + DOCX)"}
                  </button>
                </div>

                {/* Linked Resumes */}
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-800">
                      Resumes ({docsBundle?.resumes.length ?? 0})
                    </span>
                    {availableResumes.length > 0 ? (
                      <div className="flex items-center gap-1.5">
                        <select
                          value={linkResumeId}
                          onChange={(e) => setLinkResumeId(e.target.value)}
                          className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs"
                        >
                          <option value="">Link existing resume...</option>
                          {availableResumes.map((r) => (
                            <option key={r.resume_id} value={r.resume_id}>
                              {r.title} (v{r.document_version})
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          disabled={!linkResumeId}
                          onClick={() => void handleAssociateResume()}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          <Link2 className="h-3 w-3" />
                          Link
                        </button>
                      </div>
                    ) : null}
                  </div>
                  {(docsBundle?.resumes ?? []).length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No resumes linked to this project yet.
                    </p>
                  ) : (
                    <div className="space-y-1.5">
                      {(docsBundle?.resumes ?? []).map((r) => (
                        <div
                          key={r.resume_id}
                          className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <FileText className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                            <span className="font-medium text-slate-900 truncate">
                              {r.title}
                            </span>
                            <span className="text-slate-500">
                              {r.template} · v{r.document_version}
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => onOpenResume(r.resume_id)}
                              className="inline-flex items-center gap-1 text-slate-700 hover:text-slate-900 font-medium"
                            >
                              <ExternalLink className="h-3 w-3" />
                              Open
                            </button>
                            <button
                              type="button"
                              onClick={async () => {
                                await detachResumeFromProject(
                                  activeProject.id,
                                  r.resume_id
                                );
                                await loadAll(undefined, { silent: true });
                              }}
                              title="Unlink resume"
                              className="text-slate-400 hover:text-rose-600"
                            >
                              <Unlink className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Linked Cover Letters */}
                <div className="space-y-2 border-t border-slate-100 pt-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-800">
                      Cover Letters ({docsBundle?.cover_letters.length ?? 0})
                    </span>
                    {availableCoverLetters.length > 0 ? (
                      <div className="flex items-center gap-1.5">
                        <select
                          value={linkCoverLetterId}
                          onChange={(e) => setLinkCoverLetterId(e.target.value)}
                          className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs"
                        >
                          <option value="">Link existing cover letter...</option>
                          {availableCoverLetters.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.title} ({c.language})
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          disabled={!linkCoverLetterId}
                          onClick={() => void handleAssociateCoverLetter()}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          <Link2 className="h-3 w-3" />
                          Link
                        </button>
                      </div>
                    ) : null}
                  </div>
                  {(docsBundle?.cover_letters ?? []).length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No cover letters linked to this project yet.
                    </p>
                  ) : (
                    <div className="space-y-1.5">
                      {(docsBundle?.cover_letters ?? []).map((cl) => (
                        <div
                          key={cl.id}
                          className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <Mail className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                            <span className="font-medium text-slate-900 truncate">
                              {cl.title}
                            </span>
                            <span className="text-slate-500">{cl.language}</span>
                          </div>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => onNavigate("cover-letter-studio")}
                              className="inline-flex items-center gap-1 text-slate-700 hover:text-slate-900 font-medium"
                            >
                              <ExternalLink className="h-3 w-3" />
                              Studio
                            </button>
                            <button
                              type="button"
                              onClick={async () => {
                                await detachCoverLetterFromProject(
                                  activeProject.id,
                                  cl.id
                                );
                                await loadAll(undefined, { silent: true });
                              }}
                              title="Unlink cover letter"
                              className="text-slate-400 hover:text-rose-600"
                            >
                              <Unlink className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Project Export History */}
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-semibold text-slate-900">
                    Project Export History ({exportsList.length})
                  </h4>
                  <button
                    type="button"
                    onClick={() => {
                      const folder = exportsList[0]?.folder_path;
                      void openExportFolder(folder);
                    }}
                    className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Open Folder
                  </button>
                </div>
                {exportsList.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No exports recorded for this Application Project yet.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                    {exportsList.map((ex) => (
                      <div
                        key={ex.id}
                        className="flex flex-col justify-between gap-1 px-3 py-2 text-xs sm:flex-row sm:items-center"
                      >
                        <div className="min-w-0">
                          <p className="font-medium text-slate-900">{ex.filename}</p>
                          <p className="truncate font-mono text-[10px] text-slate-500">
                            {ex.saved_path}
                          </p>
                        </div>
                        <span className="shrink-0 text-[11px] uppercase text-slate-500">
                          {ex.document_type} · {ex.format}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          ) : null}
        </div>
      )}
    </div>
  );
}
