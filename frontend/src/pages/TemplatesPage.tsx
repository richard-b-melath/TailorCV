import { Check, Copy, RotateCcw, Save, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { fetchCareerVaultProfile } from "../api/careerVault";
import { renderAdHocPreview } from "../api/resumes";
import {
  deleteCustomTemplate,
  duplicateTemplate,
  fetchTemplates,
  resetTemplateConfig,
  saveTemplateConfig,
} from "../api/templates";
import type {
  CareerVaultProfile,
  RenderedResumePreview,
  TemplateConfig,
  TemplateId,
} from "../api/types";
import { A4Preview } from "../components/preview/A4Preview";
import { PhotoSignaturePanel } from "../components/editor/PhotoSignaturePanel";
import { SaveStatusBadge, type SaveIndicatorState } from "../components/vault/FormFields";
import { buildTemplatePreviewDocument } from "../utils/templatePreviewDoc";

const FONT_PRESETS = [
  {
    label: "Inter / Sans-Serif (Clean EU)",
    value: "Inter, 'Segoe UI', Roboto, Arial, sans-serif",
  },
  {
    label: "Helvetica / Arial (Compact)",
    value: "Inter, 'Helvetica Neue', Arial, sans-serif",
  },
  {
    label: "Georgia / Serif (Executive)",
    value: "Georgia, 'Times New Roman', serif",
  },
];

export function TemplatesPage({ syncNonce = 0 }: { syncNonce?: number }) {
  const [templates, setTemplates] = useState<TemplateConfig[]>([]);
  const [selectedId, setSelectedId] = useState<TemplateId>("classic");
  const [draft, setDraft] = useState<TemplateConfig | null>(null);
  const [vault, setVault] = useState<CareerVaultProfile | null>(null);
  const [preview, setPreview] = useState<RenderedResumePreview | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [saveState, setSaveState] = useState<SaveIndicatorState>("idle");
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async (signal?: AbortSignal) => {
    setIsLoading(true);
    setError(null);
    try {
      const [tplList, vaultData] = await Promise.all([
        fetchTemplates(signal),
        fetchCareerVaultProfile(signal).catch(() => null),
      ]);
      setTemplates(tplList);
      setVault(vaultData);
      const first = tplList.find((t) => t.template_id === "classic") ?? tplList[0];
      if (first) {
        setSelectedId(first.template_id);
        setDraft(first);
      }
    } catch (err) {
      if (!signal?.aborted) {
        setError(
          err instanceof Error ? err.message : "Failed to load templates."
        );
      }
    } finally {
      if (!signal?.aborted) setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadAll(controller.signal);
    return () => controller.abort();
  }, [loadAll, syncNonce]);

  // Re-render live A4 preview whenever draft or vault changes
  useEffect(() => {
    if (!draft) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setIsPreviewLoading(true);
      try {
        const doc = buildTemplatePreviewDocument(draft, vault);
        const rendered = await renderAdHocPreview(doc, draft, controller.signal);
        setPreview(rendered);
      } catch {
        // Ignore cancelled/transient preview updates
      } finally {
        if (!controller.signal.aborted) {
          setIsPreviewLoading(false);
        }
      }
    }, 120);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [draft, vault]);

  const selectTemplate = (tpl: TemplateConfig) => {
    setSelectedId(tpl.template_id);
    setDraft(tpl);
    setSaveState("idle");
    setSaveMessage(null);
  };

  const updateDraft = (updater: (prev: TemplateConfig) => TemplateConfig) => {
    setDraft((prev) => (prev ? updater(prev) : prev));
    setSaveState("dirty");
    setSaveMessage(null);
  };

  const handleSave = async () => {
    if (!draft) return;
    setSaveState("saving");
    try {
      const saved = await saveTemplateConfig(draft.template_id, {
        default_margins: draft.default_margins,
        typography: draft.typography,
        spacing: draft.spacing,
        layout: draft.layout,
        element_spacing: draft.element_spacing,
      });
      setTemplates((prev) =>
        prev.map((t) => (t.template_id === saved.template_id ? saved : t))
      );
      setDraft(saved);
      setSaveState("saved");
      setSaveMessage("Configuration saved");
    } catch (err) {
      setSaveState("error");
      setSaveMessage(err instanceof Error ? err.message : "Save failed");
    }
  };

  const handleReset = async () => {
    if (!draft) return;
    setSaveState("saving");
    try {
      const reset = await resetTemplateConfig(draft.template_id);
      setTemplates((prev) =>
        prev.map((t) => (t.template_id === reset.template_id ? reset : t))
      );
      setDraft(reset);
      setSaveState("saved");
      setSaveMessage("Reset to defaults");
    } catch (err) {
      setSaveState("error");
      setSaveMessage(err instanceof Error ? err.message : "Reset failed");
    }
  };

  const handleDuplicate = async () => {
    if (!draft) return;
    const nextName = window.prompt(
      "Name for duplicated custom template:",
      `${draft.name} Custom`
    );
    if (!nextName || !nextName.trim()) return;
    setSaveState("saving");
    try {
      const created = await duplicateTemplate(draft.template_id, {
        name: nextName.trim(),
      });
      setTemplates((prev) => [...prev, created]);
      setSelectedId(created.template_id);
      setDraft(created);
      setSaveState("saved");
      setSaveMessage("Duplicated custom template");
    } catch (err) {
      setSaveState("error");
      setSaveMessage(err instanceof Error ? err.message : "Duplicate failed");
    }
  };

  const handleDeleteCustom = async () => {
    if (!draft || !draft.is_custom) return;
    if (!window.confirm(`Delete custom template "${draft.name}"?`)) return;
    setSaveState("saving");
    try {
      await deleteCustomTemplate(draft.template_id);
      const remaining = templates.filter(
        (t) => t.template_id !== draft.template_id
      );
      setTemplates(remaining);
      const fallback = remaining[0] ?? null;
      setSelectedId(fallback?.template_id ?? "classic");
      setDraft(fallback);
      setSaveState("saved");
      setSaveMessage("Custom template deleted");
    } catch (err) {
      setSaveState("error");
      setSaveMessage(err instanceof Error ? err.message : "Delete failed");
    }
  };

  if (isLoading) {
    return (
      <div className="mx-auto max-w-6xl rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading resume templates...
      </div>
    );
  }

  if (error || !draft) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-rose-200 bg-rose-50 p-6 text-xs text-rose-700">
        {error || "No templates available."}
      </div>
    );
  }

  return (
    <div className="mx-auto flex h-full max-w-[1440px] flex-col gap-5">
      {/* Template Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {templates.map((tpl) => {
          const active = tpl.template_id === selectedId;
          return (
            <button
              key={tpl.template_id}
              type="button"
              onClick={() => selectTemplate(tpl)}
              className={`flex flex-col justify-between rounded-xl border p-4 text-left transition-all ${
                active
                  ? "border-slate-900 bg-slate-900 text-white shadow-xs"
                  : "border-slate-200 bg-white text-slate-900 hover:border-slate-300"
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold">{tpl.name}</h3>
                  {tpl.is_customized ? (
                    <span
                      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium ${
                        active
                          ? "bg-slate-800 text-slate-200"
                          : "bg-emerald-50 text-emerald-700"
                      }`}
                    >
                      <Check className="h-2.5 w-2.5" />
                      Saved
                    </span>
                  ) : null}
                </div>
                <p
                  className={`mt-1.5 text-xs leading-relaxed ${
                    active ? "text-slate-300" : "text-slate-500"
                  }`}
                >
                  {tpl.description}
                </p>
              </div>
              <p
                className={`mt-3 text-[11px] ${
                  active ? "text-slate-400" : "text-slate-400"
                }`}
              >
                {tpl.ats_notes}
              </p>
            </button>
          );
        })}
      </div>

      {/* Customizer + Live A4 Preview */}
      <div className="grid min-h-[680px] flex-1 grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Customizer */}
        <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 lg:col-span-5 xl:col-span-4">
          <div className="space-y-5 overflow-y-auto pr-1">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h4 className="text-sm font-semibold text-slate-900">
                  Customize {draft.name}
                </h4>
                <p className="text-[11px] text-slate-500">
                  Independent of Career Vault profile data
                </p>
              </div>
              <SaveStatusBadge status={saveState} message={saveMessage} />
            </div>

            {/* Margins */}
            <div className="space-y-2">
              <p className="text-xs font-semibold text-slate-800">
                A4 Page Margins (mm)
              </p>
              <div className="grid grid-cols-2 gap-3 text-xs">
                {(
                  [
                    ["top_mm", "Top"],
                    ["right_mm", "Right"],
                    ["bottom_mm", "Bottom"],
                    ["left_mm", "Left"],
                  ] as const
                ).map(([key, label]) => (
                  <label key={key} className="space-y-1">
                    <span className="text-[11px] text-slate-600">{label}</span>
                    <input
                      type="number"
                      min={5}
                      max={45}
                      step={1}
                      value={draft.default_margins[key]}
                      onChange={(e) => {
                        const val = Math.max(
                          0,
                          Math.min(60, Number(e.target.value) || 0)
                        );
                        updateDraft((p) => ({
                          ...p,
                          default_margins: { ...p.default_margins, [key]: val },
                        }));
                      }}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                    />
                  </label>
                ))}
              </div>
            </div>

            {/* Typography */}
            <div className="space-y-2.5 border-t border-slate-100 pt-4">
              <p className="text-xs font-semibold text-slate-800">Typography</p>
              <label className="block space-y-1 text-xs">
                <span className="text-[11px] text-slate-600">Font Family</span>
                <select
                  value={draft.typography.font_family}
                  onChange={(e) =>
                    updateDraft((p) => ({
                      ...p,
                      typography: { ...p.typography, font_family: e.target.value },
                    }))
                  }
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                >
                  {FONT_PRESETS.map((f) => (
                    <option key={f.value} value={f.value}>
                      {f.label}
                    </option>
                  ))}
                </select>
              </label>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <label className="space-y-1">
                  <span className="text-[11px] text-slate-600">Font Size (pt)</span>
                  <input
                    type="number"
                    min={8}
                    max={14}
                    step={0.5}
                    value={draft.typography.base_font_size_pt}
                    onChange={(e) =>
                      updateDraft((p) => ({
                        ...p,
                        typography: {
                          ...p.typography,
                          base_font_size_pt: Math.max(
                            8,
                            Math.min(14, Number(e.target.value) || 10)
                          ),
                        },
                      }))
                    }
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                  />
                </label>

                <label className="space-y-1">
                  <span className="text-[11px] text-slate-600">Line Height</span>
                  <input
                    type="number"
                    min={1.1}
                    max={2.0}
                    step={0.05}
                    value={draft.typography.line_height}
                    onChange={(e) =>
                      updateDraft((p) => ({
                        ...p,
                        typography: {
                          ...p.typography,
                          line_height: Math.max(
                            1.1,
                            Math.min(2.0, Number(e.target.value) || 1.4)
                          ),
                        },
                      }))
                    }
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                  />
                </label>
              </div>

              {draft.template_id !== "minimal" ? (
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <label className="space-y-1">
                    <span className="text-[11px] text-slate-600">Accent Color</span>
                    <input
                      type="color"
                      value={draft.typography.accent_color}
                      onChange={(e) =>
                        updateDraft((p) => ({
                          ...p,
                          typography: {
                            ...p.typography,
                            accent_color: e.target.value,
                          },
                        }))
                      }
                      className="h-8 w-full cursor-pointer rounded border border-slate-200 p-0.5"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-[11px] text-slate-600">Text Color</span>
                    <input
                      type="color"
                      value={draft.typography.text_color}
                      onChange={(e) =>
                        updateDraft((p) => ({
                          ...p,
                          typography: {
                            ...p.typography,
                            text_color: e.target.value,
                          },
                        }))
                      }
                      className="h-8 w-full cursor-pointer rounded border border-slate-200 p-0.5"
                    />
                  </label>
                </div>
              ) : (
                <p className="text-[11px] text-slate-400">
                  Minimal enforces monochrome black-and-white colors.
                </p>
              )}
            </div>

            {/* Spacing */}
            <div className="space-y-2 border-t border-slate-100 pt-4">
              <p className="text-xs font-semibold text-slate-800">Layout Spacing (mm)</p>
              <div className="grid grid-cols-2 gap-2 text-xs">
                {(
                  [
                    ["header_gap_mm", "Header Gap"],
                    ["footer_spacing_mm", "Footer Space"],
                    ["section_gap_mm", "Section Gap"],
                    ["paragraph_spacing_mm", "Paragraph Gap"],
                    ["column_gap_mm", "Column Gap"],
                  ] as const
                ).map(([key, label]) => (
                  <label key={key} className="space-y-1">
                    <span className="text-[11px] text-slate-600">{label}</span>
                    <input
                      type="number"
                      min={0}
                      max={24}
                      step={0.5}
                      value={draft.spacing[key]}
                      onChange={(e) => {
                        const val = Math.max(0, Math.min(24, Number(e.target.value) || 0));
                        updateDraft((p) => ({
                          ...p,
                          spacing: {
                            ...p.spacing,
                            [key]: val,
                            ...(key === "paragraph_spacing_mm" ? { block_gap_mm: val } : {}),
                          },
                        }));
                      }}
                      className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
                    />
                  </label>
                ))}
                <label className="space-y-1">
                  <span className="text-[11px] text-slate-600">Content Width (mm)</span>
                  <input
                    type="number"
                    min={80}
                    max={200}
                    step={2}
                    placeholder="Full"
                    value={draft.spacing.content_width_mm ?? ""}
                    onChange={(e) =>
                      updateDraft((p) => ({
                        ...p,
                        spacing: {
                          ...p.spacing,
                          content_width_mm: e.target.value
                            ? Math.max(80, Math.min(200, Number(e.target.value)))
                            : null,
                        },
                      }))
                    }
                    className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
                  />
                </label>
              </div>
            </div>

            {/* Optional Photograph & Signature */}
            <div className="space-y-3 border-t border-slate-100 pt-4 text-xs">
              <PhotoSignaturePanel
                value={draft.layout}
                onChange={(updater) =>
                  updateDraft((p) => ({
                    ...p,
                    layout: updater(p.layout),
                  }))
                }
              />

              <label className="flex items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={draft.layout.show_page_numbers}
                  onChange={(e) =>
                    updateDraft((p) => ({
                      ...p,
                      layout: {
                        ...p.layout,
                        show_page_numbers: e.target.checked,
                      },
                    }))
                  }
                />
                <span>Show page numbers</span>
              </label>
            </div>
          </div>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-4">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleReset()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Reset</span>
              </button>
              <button
                type="button"
                onClick={() => void handleDuplicate()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Copy className="h-3.5 w-3.5" />
                <span>Duplicate</span>
              </button>
              {draft.is_custom ? (
                <button
                  type="button"
                  onClick={() => void handleDeleteCustom()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 px-3 py-2 text-xs font-medium text-rose-700 hover:bg-rose-50"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  <span>Delete</span>
                </button>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => void handleSave()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Save className="h-3.5 w-3.5" />
              <span>Save Template Config</span>
            </button>
          </div>
        </div>

        {/* Right Live A4 Preview */}
        <div className="min-h-[680px] lg:col-span-7 xl:col-span-8">
          <A4Preview preview={preview} isLoading={isPreviewLoading} />
        </div>
      </div>
    </div>
  );
}
