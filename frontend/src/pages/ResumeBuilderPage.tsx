import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Copy,
  Eye,
  EyeOff,
  FileDown,
  FilePlus2,
  History,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  Trash2,
  Undo2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "../api/client";
import { fetchCareerVaultSummary } from "../api/careerVault";
import {
  createResume,
  downloadResumeDocx,
  downloadResumePdf,
  getResume,
  listResumeVersions,
  listResumes,
  renderAdHocPreview,
  replaceResumeDocument,
  restoreResumeVersion,
} from "../api/resumes";
import {
  fetchTemplates,
  saveTemplateConfig,
} from "../api/templates";
import type {
  CareerVaultSummary,
  ChangeEventPayload,
  DocumentConflictErrorData,
  RenderedResumePreview,
  ResumeDocument,
  ResumeElement,
  ResumeSection,
  ResumeSummaryItem,
  ResumeVersionSummary,
  TemplateConfig,
  TemplateId,
} from "../api/types";
import {
  ExportSuccessBanner,
  type ExportSuccessBannerData,
} from "../components/ExportSuccessBanner";
import { EmptyState } from "../components/EmptyState";
import { ContextualStylePanel } from "../components/editor/ContextualStylePanel";
import { ElementContentEditor } from "../components/editor/ElementContentEditor";
import { PhotoSignaturePanel } from "../components/editor/PhotoSignaturePanel";
import { LayoutControlsPanel } from "../components/layout/LayoutControlsPanel";
import { A4Preview } from "../components/preview/A4Preview";
import { SaveStatusBadge, type SaveIndicatorState } from "../components/vault/FormFields";
import { useDocumentHistory } from "../hooks/useDocumentHistory";
import type { NavSectionId } from "../types/navigation";
import { defaultElementStyle } from "../utils/templatePreviewDoc";

interface ResumeBuilderPageProps {
  selectedResumeId: string | null;
  onSelectResumeId: (id: string | null) => void;
  onDocumentsChanged: () => void;
  onNavigate: (section: NavSectionId) => void;
  lastChangeEvent?: ChangeEventPayload | null;
}

const SECTION_TYPE_OPTIONS: Array<{ value: string; label: string; defaultElement: string }> = [
  { value: "custom", label: "Custom Section", defaultElement: "paragraph" },
  { value: "summary", label: "Summary / Profil", defaultElement: "paragraph" },
  { value: "experience", label: "Experience", defaultElement: "experience_item" },
  { value: "education", label: "Education", defaultElement: "education_item" },
  { value: "technical_skills", label: "Technical Skills", defaultElement: "skill_group" },
  { value: "soft_skills", label: "Soft Skills", defaultElement: "skill_group" },
  { value: "projects", label: "Projects", defaultElement: "project_item" },
  { value: "certifications", label: "Certifications", defaultElement: "certification_item" },
  { value: "languages", label: "Languages", defaultElement: "language_item" },
  { value: "achievements", label: "Achievements", defaultElement: "achievement_item" },
  { value: "additional", label: "Additional Info", defaultElement: "key_value" },
];

const ELEMENT_TYPE_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "paragraph", label: "Paragraph" },
  { value: "bullet_list", label: "Bullet List" },
  { value: "heading", label: "Subheading" },
  { value: "experience_item", label: "Experience Entry" },
  { value: "education_item", label: "Education Entry" },
  { value: "skill_group", label: "Skill Group" },
  { value: "project_item", label: "Project Entry" },
  { value: "certification_item", label: "Certification Entry" },
  { value: "language_item", label: "Language Entry" },
  { value: "achievement_item", label: "Achievement Entry" },
  { value: "key_value", label: "Key / Value" },
  { value: "divider", label: "Divider" },
  { value: "spacer", label: "Spacer" },
];

function createEmptyElement(sectionId: string, elementType: string, order: number): ResumeElement {
  const id = crypto.randomUUID();
  const baseFields: Record<string, unknown> =
    elementType === "experience_item"
      ? {
          employer: "New Employer",
          position: "Position Title",
          location: "",
          start_date: "2024-01",
          end_date: null,
          is_current: true,
          technologies: [],
        }
      : elementType === "education_item"
        ? {
            institution: "University",
            degree: "B.Sc.",
            field_of_study: "Field of Study",
            start_date: "2020-10",
            end_date: "2023-09",
            is_current: false,
            grade: "",
          }
        : elementType === "project_item"
          ? { name: "New Project", role: "", url: "", technologies: [] }
          : elementType === "certification_item"
            ? { name: "Certification Name", issuer: "Issuer", issue_date: "" }
            : elementType === "language_item"
              ? { language: "English", proficiency_level: "C1", notes: "" }
              : elementType === "achievement_item"
                ? { title: "Achievement", issuer: "", date: "" }
                : elementType === "spacer"
                  ? { height_mm: 4 }
                  : {};

  return {
    id,
    element_type: elementType,
    parent_section_id: sectionId,
    order,
    visible: true,
    content: {
      text:
        elementType === "paragraph"
          ? "Enter text here..."
          : elementType === "heading"
            ? "New Heading"
            : elementType === "key_value"
              ? "Value"
              : null,
      label:
        elementType === "skill_group"
          ? "Category"
          : elementType === "key_value"
            ? "Label"
            : null,
      items:
        elementType === "bullet_list"
          ? ["First bullet point"]
          : elementType === "skill_group"
            ? ["Skill A", "Skill B"]
            : [],
      fields: baseFields,
    },
    source_ref: null,
    asset_ref: null,
    style: defaultElementStyle(),
    page_break: {
      break_before: false,
      break_after: false,
      keep_with_next: false,
      avoid_split: true,
    },
  };
}

function summarizeElement(el: ResumeElement): string {
  const f = el.content.fields;
  if (el.element_type === "experience_item") {
    return `${String(f.position || el.content.label || "Position")} · ${String(f.employer || "")}`;
  }
  if (el.element_type === "education_item") {
    return `${String(f.degree || "")} ${String(f.field_of_study || "")}`.trim() || "Education";
  }
  if (el.element_type === "language_item") {
    return `${String(f.language || el.content.label || "Language")} (${String(f.proficiency_level || el.content.text || "")})`;
  }
  return (
    el.content.label ||
    (el.content.text ? el.content.text.slice(0, 48) : "") ||
    String(f.name || f.title || el.element_type)
  );
}

export function ResumeBuilderPage({
  selectedResumeId,
  onSelectResumeId,
  onDocumentsChanged,
  onNavigate,
  lastChangeEvent = null,
}: ResumeBuilderPageProps) {
  const [resumes, setResumes] = useState<ResumeSummaryItem[]>([]);
  const [templates, setTemplates] = useState<TemplateConfig[]>([]);
  const [vaultSummary, setVaultSummary] = useState<CareerVaultSummary | null>(null);
  const [preview, setPreview] = useState<RenderedResumePreview | null>(null);

  const {
    document: activeDoc,
    canUndo,
    canRedo,
    isDirty,
    loadDocument,
    applyEdit,
    undo,
    redo,
    markSaved,
  } = useDocumentHistory();

  const [selectedSectionId, setSelectedSectionId] = useState<string | null>(null);
  const [selectedElementId, setSelectedElementId] = useState<string | null>(null);
  const [leftTab, setLeftTab] = useState<"editor" | "page">("editor");

  const [isCreating, setIsCreating] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newTemplate, setNewTemplate] = useState("classic");
  const [newLanguage, setNewLanguage] = useState("de-DE");
  const [seedFromVault, setSeedFromVault] = useState(true);

  const [isAddingSection, setIsAddingSection] = useState(false);
  const [newSectionType, setNewSectionType] = useState("custom");
  const [newSectionTitle, setNewSectionTitle] = useState("");
  const [newBlockTypeBySection, setNewBlockTypeBySection] = useState<Record<string, string>>({});

  const [isLoadingList, setIsLoadingList] = useState(true);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [saveState, setSaveState] = useState<SaveIndicatorState>("idle");
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<"pdf" | "docx" | null>(null);
  const [exportFeedback, setExportFeedback] = useState<ExportSuccessBannerData | null>(null);
  const [showVersionsModal, setShowVersionsModal] = useState(false);
  const [versionList, setVersionList] = useState<ResumeVersionSummary[]>([]);
  const [isLoadingVersions, setIsLoadingVersions] = useState(false);
  const [conflictState, setConflictState] = useState<{
    resumeId: string;
    currentVersion: number | null;
    origin: string;
    message: string;
  } | null>(null);

  const autosaveTimerRef = useRef<number | null>(null);
  const lastHandledEventSeqRef = useRef<number>(0);

  const loadResumeById = useCallback(
    async (resumeId: string) => {
      try {
        const doc = await getResume(resumeId);
        loadDocument(doc);
        setSelectedSectionId(doc.sections[0]?.id ?? null);
        setSelectedElementId(doc.sections[0]?.blocks[0]?.id ?? null);
        setSaveState("idle");
        setSaveMsg(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load resume.");
      }
    },
    [loadDocument]
  );

  const initWorkspace = useCallback(
    async (signal?: AbortSignal) => {
      setIsLoadingList(true);
      setError(null);
      try {
        const [resumeList, tplList, vaultSum] = await Promise.all([
          listResumes(signal),
          fetchTemplates(signal),
          fetchCareerVaultSummary(signal).catch(() => null),
        ]);
        setResumes(resumeList);
        setTemplates(tplList);
        setVaultSummary(vaultSum);
        setSeedFromVault(Boolean(vaultSum && vaultSum.populated_sections > 0));

        const targetId =
          selectedResumeId && resumeList.some((r) => r.resume_id === selectedResumeId)
            ? selectedResumeId
            : resumeList[0]?.resume_id ?? null;

        if (targetId) {
          onSelectResumeId(targetId);
          await loadResumeById(targetId);
        } else {
          loadDocument(null);
          setPreview(null);
        }
      } catch (err) {
        if (!signal?.aborted) {
          setError(
            err instanceof Error ? err.message : "Failed to load Resume Builder."
          );
        }
      } finally {
        if (!signal?.aborted) setIsLoadingList(false);
      }
    },
    [loadDocument, loadResumeById, onSelectResumeId, selectedResumeId]
  );

  useEffect(() => {
    const controller = new AbortController();
    void initWorkspace(controller.signal);
    return () => controller.abort();
  }, [initWorkspace]);

  // Real-time live A4 preview synced from activeDoc via backend ResumeHtmlRenderer
  useEffect(() => {
    if (!activeDoc) {
      setPreview(null);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setIsPreviewLoading(true);
      try {
        const rendered = await renderAdHocPreview(
          activeDoc,
          undefined,
          controller.signal
        );
        setPreview(rendered);
      } catch {
        // Ignore cancelled preview refreshes
      } finally {
        if (!controller.signal.aborted) {
          setIsPreviewLoading(false);
        }
      }
    }, 90);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [activeDoc]);

  const persistNow = useCallback(
    async (
      docToSave: ResumeDocument,
      saveMode: "manual" | "autosave" = "manual",
      forceOverwrite = false
    ) => {
      setSaveState("saving");
      setError(null);
      try {
        const expectedVersion = forceOverwrite ? null : docToSave.document_version;
        const saved = await replaceResumeDocument(
          docToSave.resume_id,
          docToSave,
          saveMode,
          expectedVersion
        );
        markSaved(saved);
        setConflictState(null);
        setResumes((prev) =>
          prev.map((r) =>
            r.resume_id === saved.resume_id
              ? {
                  ...r,
                  title: saved.metadata.title,
                  template: saved.template,
                  language: saved.language,
                  document_version: saved.document_version,
                  section_count: saved.sections.length,
                }
              : r
          )
        );
        onDocumentsChanged();
        setSaveState("saved");
        setSaveMsg(
          saveMode === "autosave"
            ? `Autosaved (v${saved.document_version})`
            : `Saved draft (v${saved.document_version})`
        );
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          const conflictData = (err.data ?? {}) as DocumentConflictErrorData;
          const serverVer =
            typeof conflictData.current_version === "number"
              ? conflictData.current_version
              : null;
          setConflictState({
            resumeId: docToSave.resume_id,
            currentVersion: serverVer,
            origin: "external",
            message:
              serverVer !== null
                ? `This resume was modified externally (server is now v${serverVer}, your draft started from v${docToSave.document_version}). Unsaved local edits are preserved.`
                : err.message,
          });
          setSaveState("error");
          setSaveMsg("Version conflict");
          return;
        }
        setSaveState("error");
        setError(err instanceof Error ? err.message : "Autosave failed.");
      }
    },
    [markSaved, onDocumentsChanged]
  );

  // Debounced autosave whenever isDirty (paused while a version conflict is unresolved)
  useEffect(() => {
    if (!isDirty || !activeDoc || conflictState) return;
    setSaveState("dirty");
    if (autosaveTimerRef.current) {
      window.clearTimeout(autosaveTimerRef.current);
    }
    const snapshot = activeDoc;
    autosaveTimerRef.current = window.setTimeout(() => {
      void persistNow(snapshot, "autosave");
    }, 850);

    return () => {
      if (autosaveTimerRef.current) {
        window.clearTimeout(autosaveTimerRef.current);
      }
    };
  }, [isDirty, activeDoc, conflictState, persistNow]);

  // Synchronize external SSE changes cleanly without overwriting unsaved edits
  useEffect(() => {
    if (!lastChangeEvent || lastChangeEvent.seq <= lastHandledEventSeqRef.current) {
      return;
    }
    lastHandledEventSeqRef.current = lastChangeEvent.seq;

    if (lastChangeEvent.topic !== "resume") return;

    void listResumes()
      .then((rows) => setResumes(rows))
      .catch(() => undefined);

    if (!activeDoc || lastChangeEvent.record_id !== activeDoc.resume_id) {
      return;
    }

    if (lastChangeEvent.action === "deleted") {
      setConflictState({
        resumeId: activeDoc.resume_id,
        currentVersion: null,
        origin: lastChangeEvent.origin,
        message:
          "This resume was deleted in another process. Your local copy remains open so you can inspect or copy it.",
      });
      return;
    }

    if (
      lastChangeEvent.version !== null &&
      lastChangeEvent.version <= activeDoc.document_version
    ) {
      return;
    }

    if (isDirty) {
      if (autosaveTimerRef.current) {
        window.clearTimeout(autosaveTimerRef.current);
      }
      setConflictState({
        resumeId: activeDoc.resume_id,
        currentVersion: lastChangeEvent.version,
        origin: lastChangeEvent.origin,
        message:
          lastChangeEvent.version !== null
            ? `This resume was updated externally (${lastChangeEvent.origin.toUpperCase()}, now v${lastChangeEvent.version}). Choose whether to reload the external update or keep your unsaved edits.`
            : "This resume was updated externally while you have unsaved edits.",
      });
      return;
    }

    void getResume(activeDoc.resume_id)
      .then((latest) => {
        if (latest.document_version > activeDoc.document_version) {
          loadDocument(latest);
          setConflictState(null);
          setSaveState("saved");
          setSaveMsg(`Synced external update (v${latest.document_version})`);
        }
      })
      .catch(() => undefined);
  }, [activeDoc, isDirty, lastChangeEvent, loadDocument]);

  // Keyboard shortcuts: Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z / Ctrl+S
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTextField =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable);

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (activeDoc) void persistNow(activeDoc);
        return;
      }
      if (isTextField) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
        e.preventDefault();
        redo();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeDoc, persistNow, undo, redo]);

  const selectedSection = useMemo(
    () => activeDoc?.sections.find((s) => s.id === selectedSectionId) ?? null,
    [activeDoc, selectedSectionId]
  );

  const selectedElement = useMemo(() => {
    if (!activeDoc || !selectedElementId) return null;
    for (const sec of activeDoc.sections) {
      const found = sec.blocks.find((b) => b.id === selectedElementId);
      if (found) return { section: sec, element: found };
    }
    return null;
  }, [activeDoc, selectedElementId]);

  const handleCreateResume = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) {
      setError("Please enter a resume title.");
      return;
    }
    setSaveState("saving");
    setError(null);
    try {
      const created = await createResume({
        title: newTitle.trim(),
        template: newTemplate,
        language: newLanguage,
        seed_from_vault: seedFromVault,
      });
      setNewTitle("");
      setIsCreating(false);
      const updatedList = await listResumes();
      setResumes(updatedList);
      onSelectResumeId(created.resume_id);
      loadDocument(created);
      setSelectedSectionId(created.sections[0]?.id ?? null);
      setSelectedElementId(created.sections[0]?.blocks[0]?.id ?? null);
      onDocumentsChanged();
      setSaveState("saved");
      setSaveMsg("Resume created");
    } catch (err) {
      setSaveState("error");
      setError(err instanceof Error ? err.message : "Could not create resume.");
    }
  };

  const handleAddSection = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeDoc || !newSectionTitle.trim()) return;
    const secId = crypto.randomUUID();
    const spec = SECTION_TYPE_OPTIONS.find((s) => s.value === newSectionType);
    const defaultEl = createEmptyElement(
      secId,
      spec?.defaultElement || "paragraph",
      0
    );
    const newSec: ResumeSection = {
      id: secId,
      section_type: newSectionType,
      title: newSectionTitle.trim(),
      order: activeDoc.sections.length,
      visible: true,
      source_ref: null,
      spacing: { top_mm: 0, right_mm: 0, bottom_mm: 0, left_mm: 0 },
      page_break: { break_before: false, break_after: false, keep_together: false },
      blocks: [defaultEl],
    };
    applyEdit((doc) => ({ ...doc, sections: [...doc.sections, newSec] }));
    setSelectedSectionId(secId);
    setSelectedElementId(defaultEl.id);
    setNewSectionTitle("");
    setIsAddingSection(false);
  };

  const handleInlineEditElement = useCallback(
    (
      sectionId: string,
      elementId: string,
      field: string,
      value: string,
      bulletIndex?: number
    ) => {
      applyEdit((doc) => ({
        ...doc,
        sections: doc.sections.map((sec) => {
          if (sec.id !== sectionId) return sec;
          return {
            ...sec,
            blocks: sec.blocks.map((blk) => {
              if (blk.id !== elementId) return blk;
              if (field === "bullet" && bulletIndex !== undefined) {
                const nextItems = [...blk.content.items];
                nextItems[bulletIndex] = value;
                return { ...blk, content: { ...blk.content, items: nextItems } };
              }
              if (field.startsWith("fields.")) {
                const key = field.slice("fields.".length);
                return {
                  ...blk,
                  content: {
                    ...blk.content,
                    fields: { ...blk.content.fields, [key]: value },
                  },
                };
              }
              if (field === "label") {
                return { ...blk, content: { ...blk.content, label: value } };
              }
              return { ...blk, content: { ...blk.content, text: value } };
            }),
          };
        }),
      }));
    },
    [applyEdit]
  );

  const handleInlineEditSectionTitle = useCallback(
    (sectionId: string, title: string) => {
      if (!title.trim()) return;
      applyEdit((doc) => ({
        ...doc,
        sections: doc.sections.map((sec) =>
          sec.id === sectionId ? { ...sec, title: title.trim() } : sec
        ),
      }));
    },
    [applyEdit]
  );

  if (isLoadingList) {
    return (
      <div className="mx-auto max-w-6xl rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading Visual Resume Editor...
      </div>
    );
  }

  return (
    <div className="mx-auto flex h-full max-w-[1520px] flex-col gap-4">
      {/* Top Editor Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2.5">
          {resumes.length > 0 ? (
            <select
              aria-label="Active resume"
              value={activeDoc?.resume_id ?? ""}
              onChange={(e) => {
                const nextId = e.target.value;
                onSelectResumeId(nextId);
                void loadResumeById(nextId);
              }}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-800"
            >
              {resumes.map((r) => (
                <option key={r.resume_id} value={r.resume_id}>
                  {r.title} (v{r.document_version})
                </option>
              ))}
            </select>
          ) : (
            <span className="text-xs text-slate-500">No saved resumes yet</span>
          )}

          {activeDoc ? (
            <select
              aria-label="Template switcher"
              value={activeDoc.template}
              onChange={(e) =>
                applyEdit((doc) => ({ ...doc, template: e.target.value }))
              }
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              {templates.map((t) => (
                <option key={t.template_id} value={t.template_id}>
                  Template: {t.name}
                </option>
              ))}
            </select>
          ) : null}

          <button
            type="button"
            onClick={() => setIsCreating((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>New Resume</span>
          </button>
        </div>

        {/* History, Save Status & Manual Save */}
        <div className="flex flex-wrap items-center gap-2">
          {activeDoc ? (
            <>
              <button
                type="button"
                disabled={!canUndo}
                onClick={undo}
                title="Undo (Ctrl+Z)"
                aria-label="Undo"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <Undo2 className="h-3.5 w-3.5" />
                <span>Undo</span>
              </button>
              <button
                type="button"
                disabled={!canRedo}
                onClick={redo}
                title="Redo (Ctrl+Y)"
                aria-label="Redo"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <Redo2 className="h-3.5 w-3.5" />
                <span>Redo</span>
              </button>
              <SaveStatusBadge status={saveState} message={saveMsg} />
              <button
                type="button"
                onClick={() => void persistNow(activeDoc, "manual")}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                <Save className="h-3.5 w-3.5" />
                <span>Save Draft</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowVersionsModal(true);
                  setIsLoadingVersions(true);
                  void listResumeVersions(activeDoc.resume_id)
                    .then((rows) => setVersionList(rows))
                    .catch((err) =>
                      setError(
                        err instanceof Error ? err.message : "Failed to load versions."
                      )
                    )
                    .finally(() => setIsLoadingVersions(false));
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <History className="h-3.5 w-3.5" />
                <span>Versions</span>
              </button>
              <button
                type="button"
                disabled={exportingFormat !== null}
                onClick={async () => {
                  setExportingFormat("pdf");
                  setError(null);
                  setExportFeedback(null);
                  try {
                    if (isDirty) await persistNow(activeDoc, "manual");
                    const res = await downloadResumePdf(
                      activeDoc.resume_id,
                      `${activeDoc.metadata.title}.pdf`,
                      activeDoc.template
                    );
                    setSaveMsg("Exported PDF");
                    setExportFeedback({ format: "pdf", result: res });
                  } catch (err) {
                    setError(
                      err instanceof Error ? err.message : "PDF export failed."
                    );
                  } finally {
                    setExportingFormat(null);
                  }
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <FileDown className="h-3.5 w-3.5" />
                <span>{exportingFormat === "pdf" ? "PDF..." : "PDF"}</span>
              </button>
              <button
                type="button"
                disabled={exportingFormat !== null}
                onClick={async () => {
                  setExportingFormat("docx");
                  setError(null);
                  setExportFeedback(null);
                  try {
                    if (isDirty) await persistNow(activeDoc, "manual");
                    const res = await downloadResumeDocx(
                      activeDoc.resume_id,
                      `${activeDoc.metadata.title}.docx`,
                      activeDoc.template
                    );
                    setSaveMsg("Exported DOCX");
                    setExportFeedback({ format: "docx", result: res });
                  } catch (err) {
                    setError(
                      err instanceof Error ? err.message : "DOCX export failed."
                    );
                  } finally {
                    setExportingFormat(null);
                  }
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <FileDown className="h-3.5 w-3.5" />
                <span>{exportingFormat === "docx" ? "DOCX..." : "DOCX"}</span>
              </button>
            </>
          ) : null}
        </div>
      </div>

      {showVersionsModal && activeDoc ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[80vh] w-full max-w-lg flex-col overflow-hidden rounded-xl bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Version History — {activeDoc.metadata.title}
                </h2>
                <p className="text-[11px] text-slate-500">
                  Current version v{activeDoc.document_version}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowVersionsModal(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-auto p-4">
              {isLoadingVersions ? (
                <p className="text-center text-xs text-slate-500">Loading versions...</p>
              ) : versionList.length === 0 ? (
                <p className="text-center text-xs text-slate-500">
                  No snapshots recorded yet.
                </p>
              ) : (
                <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                  {versionList.map((ver) => (
                    <div
                      key={ver.id}
                      className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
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
                        onClick={async () => {
                          try {
                            const restored = await restoreResumeVersion(
                              activeDoc.resume_id,
                              ver.id
                            );
                            loadDocument(restored.document);
                            setSelectedSectionId(
                              restored.document.sections[0]?.id ?? null
                            );
                            setSelectedElementId(
                              restored.document.sections[0]?.blocks[0]?.id ?? null
                            );
                            setSaveState("saved");
                            setSaveMsg(
                              `Restored v${restored.restored_from_version} (v${restored.document.document_version})`
                            );
                            setShowVersionsModal(false);
                            onDocumentsChanged();
                          } catch (err) {
                            setError(
                              err instanceof Error ? err.message : "Restore failed."
                            );
                          }
                        }}
                        className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <RotateCcw className="h-3 w-3" />
                        Restore
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      ) : null}

      {conflictState && activeDoc && conflictState.resumeId === activeDoc.resume_id ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950"
        >
          <div className="flex min-w-0 flex-1 items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div className="min-w-0">
              <p className="font-semibold">Concurrent Edit Conflict Detected</p>
              <p className="mt-0.5 text-amber-900">{conflictState.message}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {conflictState.currentVersion !== null ? (
              <button
                type="button"
                onClick={() => {
                  void getResume(activeDoc.resume_id)
                    .then((latest) => {
                      loadDocument(latest);
                      setConflictState(null);
                      setSaveState("saved");
                      setSaveMsg(`Loaded v${latest.document_version}`);
                    })
                    .catch((err) =>
                      setError(
                        err instanceof Error
                          ? err.message
                          : "Failed to reload latest version."
                      )
                    );
                }}
                className="rounded-lg border border-amber-400 bg-white px-3 py-1.5 font-medium text-amber-900 hover:bg-amber-100"
              >
                Reload Latest (Discard Local)
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => void persistNow(activeDoc, "manual", true)}
              className="rounded-lg bg-amber-900 px-3 py-1.5 font-medium text-white hover:bg-amber-800"
            >
              Keep Local &amp; Overwrite
            </button>
          </div>
        </div>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      <ExportSuccessBanner
        exportFeedback={exportFeedback}
        onDismiss={() => setExportFeedback(null)}
        onError={(msg) => setError(msg)}
      />

      {isCreating ? (
        <form
          onSubmit={handleCreateResume}
          className="rounded-xl border border-slate-300 bg-white p-5 shadow-xs"
        >
          <h3 className="text-sm font-semibold text-slate-900">
            Create Structured Resume
          </h3>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-4">
            <input
              type="text"
              placeholder="Title (e.g., Lebenslauf — Backend Engineer)"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs sm:col-span-2"
            />
            <select
              value={newTemplate}
              onChange={(e) => setNewTemplate(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
            >
              {templates.map((t) => (
                <option key={t.template_id} value={t.template_id}>
                  {t.name}
                </option>
              ))}
            </select>
            <select
              value={newLanguage}
              onChange={(e) => setNewLanguage(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
            >
              <option value="de-DE">Deutsch (de-DE)</option>
              <option value="en-GB">English (en-GB)</option>
              <option value="en-US">English (en-US)</option>
            </select>
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={seedFromVault}
                disabled={!vaultSummary || vaultSummary.populated_sections === 0}
                onChange={(e) => setSeedFromVault(e.target.checked)}
              />
              <span>
                Import verified sections from Career Vault (
                {vaultSummary?.populated_sections ?? 0}/11 populated)
              </span>
            </label>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setIsCreating(false)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-slate-900 px-4 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                Create Resume
              </button>
            </div>
          </div>
        </form>
      ) : null}

      {!activeDoc ? (
        <EmptyState
          icon={<FilePlus2 className="h-5 w-5" />}
          title="No resume selected"
          description="Create a structured resume (optionally importing your verified Career Vault sections) to open the split-screen visual editor."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <button
                type="button"
                onClick={() => setIsCreating(true)}
                className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
              >
                Create Resume
              </button>
              <button
                type="button"
                onClick={() => onNavigate("career-vault")}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Open Career Vault
              </button>
            </div>
          }
        />
      ) : (
        /* Split-Screen Visual Editor */
        <div className="grid min-h-[700px] flex-1 grid-cols-1 gap-5 lg:grid-cols-12">
          {/* LEFT: Content Sections, Entry Management, Section Nav & Contextual Formatting */}
          <div className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white lg:col-span-5 xl:col-span-5">
            <div className="flex items-center justify-between border-b border-slate-200 px-3 pt-2">
              <div className="flex">
                <button
                  type="button"
                  onClick={() => setLeftTab("editor")}
                  className={`border-b-2 px-3 py-2 text-xs font-medium ${
                    leftTab === "editor"
                      ? "border-slate-900 text-slate-900"
                      : "border-transparent text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Content & Elements
                </button>
                <button
                  type="button"
                  onClick={() => setLeftTab("page")}
                  className={`border-b-2 px-3 py-2 text-xs font-medium ${
                    leftTab === "page"
                      ? "border-slate-900 text-slate-900"
                      : "border-transparent text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Layout & Spacing
                </button>
              </div>
              <span className="pr-1 text-[11px] text-slate-400">
                Click preview text to edit
              </span>
            </div>

            {leftTab === "editor" ? (
              <div className="flex-1 space-y-5 overflow-y-auto p-4">
                {!activeDoc.sections.some(
                  (s) =>
                    s.section_type === "header" &&
                    s.visible &&
                    s.blocks.some((b) => b.visible && Boolean(b.content.text?.trim()))
                ) && !preview?.header_html?.includes("tcv-name") ? (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs text-amber-900">
                    <p className="font-medium">No candidate name set yet.</p>
                    <p className="mt-0.5 text-[11px] text-amber-800">
                      Your displayed name comes from Career Vault → Personal Information. The
                      resume title is internal metadata only.
                    </p>
                    <button
                      type="button"
                      onClick={() => onNavigate("career-vault")}
                      className="mt-2 rounded bg-amber-900 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-amber-800"
                    >
                      Add Personal Information
                    </button>
                  </div>
                ) : null}

                {/* Section Navigation Pills + Add Custom Section */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      Sections ({activeDoc.sections.length})
                    </span>
                    <button
                      type="button"
                      onClick={() => setIsAddingSection((v) => !v)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Plus className="h-3 w-3" />
                      <span>Add Section</span>
                    </button>
                  </div>

                  {isAddingSection ? (
                    <form
                      onSubmit={handleAddSection}
                      className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs"
                    >
                      <div className="grid grid-cols-2 gap-2">
                        <select
                          value={newSectionType}
                          onChange={(e) => setNewSectionType(e.target.value)}
                          className="rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                        >
                          {SECTION_TYPE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                        <input
                          type="text"
                          placeholder="Section Heading"
                          value={newSectionTitle}
                          onChange={(e) => setNewSectionTitle(e.target.value)}
                          className="rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                        />
                      </div>
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setIsAddingSection(false)}
                          className="rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] text-slate-600"
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          className="rounded bg-slate-900 px-3 py-1 text-[11px] font-medium text-white"
                        >
                          Add
                        </button>
                      </div>
                    </form>
                  ) : null}

                  <div className="flex flex-wrap gap-1.5">
                    {activeDoc.sections.map((sec) => {
                      const active = sec.id === selectedSectionId;
                      return (
                        <button
                          key={sec.id}
                          type="button"
                          onClick={() => {
                            setSelectedSectionId(sec.id);
                            setSelectedElementId(sec.blocks[0]?.id ?? null);
                          }}
                          className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                            active
                              ? "border-slate-900 bg-slate-900 text-white"
                              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                          } ${!sec.visible ? "opacity-55" : ""}`}
                        >
                          <span>{sec.title}</span>
                          {!sec.visible ? <EyeOff className="h-3 w-3" /> : null}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Selected Section Management */}
                {selectedSection ? (
                  <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/60 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <input
                        type="text"
                        aria-label="Section heading"
                        value={selectedSection.title}
                        onChange={(e) =>
                          applyEdit(
                            (doc) => ({
                              ...doc,
                              sections: doc.sections.map((s) =>
                                s.id === selectedSection.id
                                  ? { ...s, title: e.target.value }
                                  : s
                              ),
                            }),
                            { coalesceKey: `sec-title-${selectedSection.id}` }
                          )
                        }
                        className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-900"
                      />

                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          disabled={selectedSection.order === 0}
                          onClick={() =>
                            applyEdit((doc) => {
                              const idx = doc.sections.findIndex(
                                (s) => s.id === selectedSection.id
                              );
                              if (idx <= 0) return doc;
                              const next = [...doc.sections];
                              [next[idx - 1], next[idx]] = [next[idx], next[idx - 1]];
                              return { ...doc, sections: next };
                            })
                          }
                          aria-label="Move section up"
                          className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-35"
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={
                            selectedSection.order === activeDoc.sections.length - 1
                          }
                          onClick={() =>
                            applyEdit((doc) => {
                              const idx = doc.sections.findIndex(
                                (s) => s.id === selectedSection.id
                              );
                              if (idx < 0 || idx >= doc.sections.length - 1) return doc;
                              const next = [...doc.sections];
                              [next[idx + 1], next[idx]] = [next[idx], next[idx + 1]];
                              return { ...doc, sections: next };
                            })
                          }
                          aria-label="Move section down"
                          className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-35"
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            applyEdit((doc) => ({
                              ...doc,
                              sections: doc.sections.map((s) =>
                                s.id === selectedSection.id
                                  ? { ...s, visible: !s.visible }
                                  : s
                              ),
                            }))
                          }
                          aria-label={
                            selectedSection.visible ? "Hide section" : "Show section"
                          }
                          className={`rounded border p-1 ${
                            selectedSection.visible
                              ? "border-slate-200 bg-white text-slate-700"
                              : "border-amber-300 bg-amber-50 text-amber-800"
                          }`}
                        >
                          {selectedSection.visible ? (
                            <Eye className="h-3.5 w-3.5" />
                          ) : (
                            <EyeOff className="h-3.5 w-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            const removedId = selectedSection.id;
                            applyEdit((doc) => ({
                              ...doc,
                              sections: doc.sections.filter((s) => s.id !== removedId),
                            }));
                            setSelectedSectionId(null);
                            setSelectedElementId(null);
                          }}
                          aria-label="Delete section"
                          className="rounded border border-slate-200 bg-white p-1 text-slate-500 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    {/* Entries in Section */}
                    <div className="space-y-1.5">
                      {selectedSection.blocks.map((blk) => {
                        const isSel = blk.id === selectedElementId;
                        return (
                          <div
                            key={blk.id}
                            className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs ${
                              isSel
                                ? "border-blue-500 bg-white ring-1 ring-blue-200"
                                : "border-slate-200 bg-white hover:border-slate-300"
                            } ${!blk.visible ? "opacity-60" : ""}`}
                          >
                            <button
                              type="button"
                              onClick={() => setSelectedElementId(blk.id)}
                              className="min-w-0 flex-1 text-left"
                            >
                              <p className="truncate font-medium text-slate-800">
                                {summarizeElement(blk)}
                              </p>
                              <p className="text-[10px] text-slate-400">
                                {blk.element_type}
                                {!blk.visible ? " · hidden" : ""}
                              </p>
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                const clonedId = crypto.randomUUID();
                                applyEdit((doc) => ({
                                  ...doc,
                                  sections: doc.sections.map((s) => {
                                    if (s.id !== selectedSection.id) return s;
                                    const idx = s.blocks.findIndex(
                                      (b) => b.id === blk.id
                                    );
                                    const clone: ResumeElement = {
                                      ...structuredClone(blk),
                                      id: clonedId,
                                    };
                                    const nextBlocks = [...s.blocks];
                                    nextBlocks.splice(idx + 1, 0, clone);
                                    return { ...s, blocks: nextBlocks };
                                  }),
                                }));
                                setSelectedElementId(clonedId);
                              }}
                              title="Duplicate entry"
                              aria-label="Duplicate entry"
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                            >
                              <Copy className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        );
                      })}
                    </div>

                    {/* Add Entry to Section */}
                    <div className="flex items-center gap-2 pt-1">
                      <select
                        value={
                          newBlockTypeBySection[selectedSection.id] ||
                          SECTION_TYPE_OPTIONS.find(
                            (o) => o.value === selectedSection.section_type
                          )?.defaultElement ||
                          "paragraph"
                        }
                        onChange={(e) =>
                          setNewBlockTypeBySection((prev) => ({
                            ...prev,
                            [selectedSection.id]: e.target.value,
                          }))
                        }
                        className="flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                      >
                        {ELEMENT_TYPE_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => {
                          const elType =
                            newBlockTypeBySection[selectedSection.id] ||
                            SECTION_TYPE_OPTIONS.find(
                              (o) => o.value === selectedSection.section_type
                            )?.defaultElement ||
                            "paragraph";
                          const created = createEmptyElement(
                            selectedSection.id,
                            elType,
                            selectedSection.blocks.length
                          );
                          applyEdit((doc) => ({
                            ...doc,
                            sections: doc.sections.map((s) =>
                              s.id === selectedSection.id
                                ? { ...s, blocks: [...s.blocks, created] }
                                : s
                            ),
                          }));
                          setSelectedElementId(created.id);
                        }}
                        className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                      >
                        <Plus className="h-3.5 w-3.5" />
                        <span>Add Entry</span>
                      </button>
                    </div>
                  </div>
                ) : null}

                {/* Contextual Formatting & Content Editor for Selected Element */}
                {selectedElement ? (
                  <div className="space-y-4 border-t border-slate-200 pt-4">
                    <ContextualStylePanel
                      element={selectedElement.element}
                      canMoveUp={selectedElement.element.order > 0}
                      canMoveDown={
                        selectedElement.element.order <
                        selectedElement.section.blocks.length - 1
                      }
                      onMove={(delta) =>
                        applyEdit((doc) => ({
                          ...doc,
                          sections: doc.sections.map((s) => {
                            if (s.id !== selectedElement.section.id) return s;
                            const idx = s.blocks.findIndex(
                              (b) => b.id === selectedElement.element.id
                            );
                            const target = idx + delta;
                            if (target < 0 || target >= s.blocks.length) return s;
                            const next = [...s.blocks];
                            [next[idx], next[target]] = [next[target], next[idx]];
                            return { ...s, blocks: next };
                          }),
                        }))
                      }
                      onDuplicate={() => {
                        const clonedId = crypto.randomUUID();
                        applyEdit((doc) => ({
                          ...doc,
                          sections: doc.sections.map((s) => {
                            if (s.id !== selectedElement.section.id) return s;
                            const idx = s.blocks.findIndex(
                              (b) => b.id === selectedElement.element.id
                            );
                            const next = [...s.blocks];
                            next.splice(idx + 1, 0, {
                              ...structuredClone(selectedElement.element),
                              id: clonedId,
                            });
                            return { ...s, blocks: next };
                          }),
                        }));
                        setSelectedElementId(clonedId);
                      }}
                      onDelete={() => {
                        const targetId = selectedElement.element.id;
                        const secId = selectedElement.section.id;
                        applyEdit((doc) => ({
                          ...doc,
                          sections: doc.sections.map((s) =>
                            s.id === secId
                              ? {
                                  ...s,
                                  blocks: s.blocks.filter((b) => b.id !== targetId),
                                }
                              : s
                          ),
                        }));
                        setSelectedElementId(null);
                      }}
                      onToggleVisible={() =>
                        applyEdit((doc) => ({
                          ...doc,
                          sections: doc.sections.map((s) =>
                            s.id !== selectedElement.section.id
                              ? s
                              : {
                                  ...s,
                                  blocks: s.blocks.map((b) =>
                                    b.id === selectedElement.element.id
                                      ? { ...b, visible: !b.visible }
                                      : b
                                  ),
                                }
                          ),
                        }))
                      }
                      onUpdateStyle={(nextStyle, cKey) =>
                        applyEdit(
                          (doc) => ({
                            ...doc,
                            sections: doc.sections.map((s) =>
                              s.id !== selectedElement.section.id
                                ? s
                                : {
                                    ...s,
                                    blocks: s.blocks.map((b) =>
                                      b.id === selectedElement.element.id
                                        ? { ...b, style: nextStyle }
                                        : b
                                    ),
                                  }
                            ),
                          }),
                          { coalesceKey: cKey }
                        )
                      }
                    />

                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                      <h4 className="mb-3 text-xs font-semibold text-slate-900">
                        Element Content
                      </h4>
                      <ElementContentEditor
                        element={selectedElement.element}
                        onChange={(updatedEl, cKey) =>
                          applyEdit(
                            (doc) => ({
                              ...doc,
                              sections: doc.sections.map((s) =>
                                s.id !== selectedElement.section.id
                                  ? s
                                  : {
                                      ...s,
                                      blocks: s.blocks.map((b) =>
                                        b.id === updatedEl.id ? updatedEl : b
                                      ),
                                    }
                              ),
                            }),
                            { coalesceKey: cKey }
                          )
                        }
                      />
                    </div>
                  </div>
                ) : (
                  <p className="rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
                    Select an element in the list or click directly on the A4 preview
                    to edit its content and formatting.
                  </p>
                )}
              </div>
            ) : (
              /* Layout, Spacing & Media Settings Tab */
              <div className="flex-1 space-y-5 overflow-y-auto p-4 text-xs">
                <label className="block space-y-1">
                  <span className="text-[11px] font-medium text-slate-700">
                    Resume Title (Internal Metadata)
                  </span>
                  <input
                    type="text"
                    value={activeDoc.metadata.title}
                    onChange={(e) =>
                      applyEdit(
                        (doc) => ({
                          ...doc,
                          metadata: { ...doc.metadata, title: e.target.value },
                        }),
                        { coalesceKey: "doc-title" }
                      )
                    }
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                  />
                </label>

                <LayoutControlsPanel
                  pageConfig={activeDoc.page_config}
                  layoutConfig={activeDoc.layout_config}
                  onChangePageConfig={(nextPage, cKey) =>
                    applyEdit(
                      (doc) => ({ ...doc, page_config: nextPage }),
                      { coalesceKey: cKey }
                    )
                  }
                  onChangeLayoutConfig={(nextLayout, cKey) =>
                    applyEdit(
                      (doc) => ({ ...doc, layout_config: nextLayout }),
                      { coalesceKey: cKey }
                    )
                  }
                  saveLayoutLabel="Save Layout to Template"
                  onSaveCustomLayout={async () => {
                    const tplId = (
                      activeDoc.template === "classic-dach"
                        ? "classic"
                        : activeDoc.template === "minimal-eu"
                          ? "minimal"
                          : activeDoc.template
                    ) as TemplateId;
                    const baseTpl = templates.find((t) => t.template_id === tplId);
                    if (!baseTpl) return;
                    const g = activeDoc.layout_config.global_settings;
                    setSaveState("saving");
                    try {
                      const savedTpl = await saveTemplateConfig(tplId, {
                        default_margins: activeDoc.page_config.margins,
                        typography: {
                          ...baseTpl.typography,
                          font_family: g.font_family ?? baseTpl.typography.font_family,
                          base_font_size_pt: g.font_size_pt ?? baseTpl.typography.base_font_size_pt,
                          heading_scale: g.heading_scale ?? baseTpl.typography.heading_scale,
                          line_height: g.line_height ?? baseTpl.typography.line_height,
                          text_color: g.text_color ?? baseTpl.typography.text_color,
                          muted_color: g.muted_color ?? baseTpl.typography.muted_color,
                          accent_color: g.accent_color ?? baseTpl.typography.accent_color,
                        },
                        spacing: {
                          section_gap_mm: g.section_spacing_mm ?? baseTpl.spacing.section_gap_mm,
                          block_gap_mm: g.paragraph_spacing_mm ?? baseTpl.spacing.block_gap_mm,
                          header_gap_mm: g.header_spacing_mm ?? baseTpl.spacing.header_gap_mm,
                          footer_spacing_mm: g.footer_spacing_mm ?? baseTpl.spacing.footer_spacing_mm,
                          paragraph_spacing_mm: g.paragraph_spacing_mm ?? baseTpl.spacing.paragraph_spacing_mm,
                          column_gap_mm: g.column_gap_mm ?? baseTpl.spacing.column_gap_mm,
                          content_width_mm: g.content_width_mm ?? baseTpl.spacing.content_width_mm,
                        },
                        element_spacing: activeDoc.layout_config.elements,
                      });
                      setTemplates((prev) =>
                        prev.map((t) =>
                          t.template_id === savedTpl.template_id ? savedTpl : t
                        )
                      );
                      setSaveState("saved");
                      setSaveMsg(`Saved layout to ${savedTpl.name}`);
                    } catch (err) {
                      setSaveState("error");
                      setError(
                        err instanceof Error ? err.message : "Failed to save template layout."
                      );
                    }
                  }}
                />

                <div className="border-t border-slate-100 pt-4">
                  <PhotoSignaturePanel
                    value={activeDoc.template_options}
                    onNavigateToAssets={() => onNavigate("asset-library")}
                    onChange={(updater, coalesceKey) =>
                      applyEdit(
                        (doc) => ({
                          ...doc,
                          template_options: {
                            ...doc.template_options,
                            ...updater(doc.template_options),
                          },
                        }),
                        coalesceKey ? { coalesceKey } : undefined
                      )
                    }
                  />
                </div>
              </div>
            )}
          </div>

          {/* RIGHT: Interactive Live A4 Preview */}
          <div className="min-h-[700px] lg:col-span-7 xl:col-span-7">
            <A4Preview
              preview={preview}
              isLoading={isPreviewLoading}
              interactive
              selectedSectionId={selectedSectionId}
              selectedElementId={selectedElementId}
              onSelectSection={(secId) => {
                setSelectedSectionId(secId);
                setSelectedElementId(null);
                setLeftTab("editor");
              }}
              onSelectElement={(secId, elemId) => {
                setSelectedSectionId(secId);
                setSelectedElementId(elemId);
                setLeftTab("editor");
              }}
              onInlineEditElement={handleInlineEditElement}
              onInlineEditSectionTitle={handleInlineEditSectionTitle}
            />
          </div>
        </div>
      )}
    </div>
  );
}
