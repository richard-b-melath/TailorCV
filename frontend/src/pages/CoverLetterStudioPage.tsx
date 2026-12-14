import { useCallback, useEffect, useState } from "react";
import { FileDown, Mail, Plus, Save, Trash2 } from "lucide-react";
import { listAssets } from "../api/assets";
import {
  createCoverLetter,
  deleteCoverLetter,
  downloadCoverLetterDocx,
  downloadCoverLetterPdf,
  fetchCoverLetterPreview,
  listCoverLetters,
  updateCoverLetter,
} from "../api/coverLetters";
import type { AssetRead, CoverLetterRead } from "../api/types";
import { EmptyState } from "../components/EmptyState";
import {
  ExportSuccessBanner,
  type ExportSuccessBannerData,
} from "../components/ExportSuccessBanner";

export function CoverLetterStudioPage({ syncNonce = 0 }: { syncNonce?: number }) {
  const [letters, setLetters] = useState<CoverLetterRead[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<CoverLetterRead | null>(null);
  const [previewHtml, setPreviewHtml] = useState<string>("");
  const [signatures, setSignatures] = useState<AssetRead[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isExporting, setIsExporting] = useState<"pdf" | "docx" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [exportFeedback, setExportFeedback] = useState<ExportSuccessBannerData | null>(null);

  const [isCreating, setIsCreating] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newLang, setNewLang] = useState<"de-DE" | "en-GB">("de-DE");
  const [newCompany, setNewCompany] = useState("");
  const [newPosition, setNewPosition] = useState("");

  const loadLetters = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [listData, sigAssets] = await Promise.all([
        listCoverLetters(),
        listAssets({ category: "signature" }).catch(() => ({ items: [], total: 0 })),
      ]);
      setLetters(listData);
      setSignatures(sigAssets.items);
      if (listData.length > 0) {
        const target =
          selectedId && listData.find((l) => l.id === selectedId)
            ? listData.find((l) => l.id === selectedId)!
            : listData[0];
        setSelectedId(target.id);
        setDraft(target);
      } else {
        setSelectedId(null);
        setDraft(null);
        setPreviewHtml("");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cover letters.");
    } finally {
      setIsLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    void loadLetters();
  }, [loadLetters, syncNonce]);

  const refreshPreview = useCallback(async (id: string) => {
    try {
      const prev = await fetchCoverLetterPreview(id);
      setPreviewHtml(prev.full_html);
    } catch {
      // ignore transient preview failures
    }
  }, []);

  useEffect(() => {
    if (selectedId) {
      void refreshPreview(selectedId);
    }
  }, [selectedId, refreshPreview]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setError(null);
    setIsSaving(true);
    try {
      const created = await createCoverLetter({
        title: newTitle.trim(),
        language: newLang,
        company: newCompany.trim(),
        position: newPosition.trim(),
        prefill_from_vault: true,
      });
      setIsCreating(false);
      setNewTitle("");
      setNewCompany("");
      setNewPosition("");
      setLetters((prev) => [created, ...prev]);
      setSelectedId(created.id);
      setDraft(created);
      await refreshPreview(created.id);
      setNotice(`Created "${created.title}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create cover letter.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleSave = async () => {
    if (!draft) return;
    setIsSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateCoverLetter(draft.id, {
        title: draft.title,
        language: draft.language,
        company: draft.company,
        recipient: draft.recipient,
        position: draft.position,
        date: draft.date,
        subject: draft.subject,
        greeting: draft.greeting,
        introduction: draft.introduction,
        body: draft.body,
        closing: draft.closing,
        signature_name: draft.signature_name,
        signature_place: draft.signature_place,
        signature_asset_id: draft.signature_asset_id,
        sender_name: draft.sender_name,
        sender_email: draft.sender_email,
        sender_phone: draft.sender_phone,
        sender_address: draft.sender_address,
        status: draft.status,
      });
      setDraft(updated);
      setLetters((prev) => prev.map((l) => (l.id === updated.id ? updated : l)));
      await refreshPreview(updated.id);
      setNotice("Saved cover letter.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed.");
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await deleteCoverLetter(id);
      const remaining = letters.filter((l) => l.id !== id);
      setLetters(remaining);
      if (remaining.length > 0) {
        setSelectedId(remaining[0].id);
        setDraft(remaining[0]);
      } else {
        setSelectedId(null);
        setDraft(null);
        setPreviewHtml("");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  const handleExport = async (format: "pdf" | "docx") => {
    if (!draft) return;
    setIsExporting(format);
    setError(null);
    setNotice(null);
    setExportFeedback(null);
    try {
      await handleSave();
      const res =
        format === "pdf"
          ? await downloadCoverLetterPdf(draft.id, `${draft.title}.pdf`)
          : await downloadCoverLetterDocx(draft.id, `${draft.title}.docx`);
      setExportFeedback({ format, result: res });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    } finally {
      setIsExporting(null);
    }
  };

  if (isLoading) {
    return (
      <div className="mx-auto max-w-6xl rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading Cover Letter Studio...
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[1440px] space-y-4">
      {/* Top bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2.5">
          {letters.length > 0 ? (
            <select
              value={selectedId ?? ""}
              onChange={(e) => {
                const found = letters.find((l) => l.id === e.target.value) || null;
                setSelectedId(found?.id ?? null);
                setDraft(found);
              }}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-800"
            >
              {letters.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.title} ({l.language})
                </option>
              ))}
            </select>
          ) : (
            <span className="text-xs text-slate-500">No cover letters yet</span>
          )}
          <button
            type="button"
            onClick={() => setIsCreating((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>New Cover Letter</span>
          </button>
        </div>

        {draft ? (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={isSaving}
              onClick={() => void handleSave()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Save className="h-3.5 w-3.5" />
              <span>{isSaving ? "Saving..." : "Save"}</span>
            </button>
            <button
              type="button"
              disabled={isExporting !== null}
              onClick={() => void handleExport("pdf")}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <FileDown className="h-3.5 w-3.5" />
              <span>{isExporting === "pdf" ? "PDF..." : "Export PDF"}</span>
            </button>
            <button
              type="button"
              disabled={isExporting !== null}
              onClick={() => void handleExport("docx")}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <FileDown className="h-3.5 w-3.5" />
              <span>{isExporting === "docx" ? "DOCX..." : "Export DOCX"}</span>
            </button>
            <button
              type="button"
              onClick={() => void handleDelete(draft.id)}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ) : null}
      </div>

      {isCreating ? (
        <form
          onSubmit={(e) => void handleCreate(e)}
          className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-5"
        >
          <input
            type="text"
            required
            placeholder="Title (e.g., Anschreiben AlpenTech)"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs sm:col-span-2"
          />
          <input
            type="text"
            placeholder="Company"
            value={newCompany}
            onChange={(e) => setNewCompany(e.target.value)}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
          />
          <input
            type="text"
            placeholder="Position"
            value={newPosition}
            onChange={(e) => setNewPosition(e.target.value)}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
          />
          <div className="flex gap-2">
            <select
              value={newLang}
              onChange={(e) => setNewLang(e.target.value as "de-DE" | "en-GB")}
              className="flex-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs"
            >
              <option value="de-DE">Deutsch</option>
              <option value="en-GB">English</option>
            </select>
            <button
              type="submit"
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white"
            >
              Create
            </button>
          </div>
        </form>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
          {notice}
        </div>
      ) : null}

      <ExportSuccessBanner
        exportFeedback={exportFeedback}
        onDismiss={() => setExportFeedback(null)}
        onError={(msg) => setError(msg)}
      />

      {!draft ? (
        <EmptyState
          icon={<Mail className="h-5 w-5" />}
          title="No cover letters created yet"
          description="Create DIN 5008 German or European English cover letters paired with your Career Vault contact info and saved signatures."
          action={
            <button
              type="button"
              onClick={() => setIsCreating(true)}
              className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              Create First Cover Letter
            </button>
          }
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Editor */}
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 lg:col-span-6">
            <div className="grid grid-cols-2 gap-3">
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">Title</span>
                <input
                  type="text"
                  value={draft.title}
                  onChange={(e) => setDraft({ ...draft, title: e.target.value })}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">Language</span>
                <select
                  value={draft.language}
                  onChange={(e) => setDraft({ ...draft, language: e.target.value })}
                  className="w-full rounded border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                >
                  <option value="de-DE">German (de-DE)</option>
                  <option value="en-GB">English (en-GB)</option>
                </select>
              </label>

              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">Company</span>
                <input
                  type="text"
                  value={draft.company}
                  onChange={(e) => setDraft({ ...draft, company: e.target.value })}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">Recipient</span>
                <input
                  type="text"
                  placeholder="e.g., Frau Anna Müller"
                  value={draft.recipient}
                  onChange={(e) => setDraft({ ...draft, recipient: e.target.value })}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
                />
              </label>

              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">Position</span>
                <input
                  type="text"
                  value={draft.position}
                  onChange={(e) => setDraft({ ...draft, position: e.target.value })}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">Date</span>
                <input
                  type="text"
                  value={draft.date}
                  onChange={(e) => setDraft({ ...draft, date: e.target.value })}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
                />
              </label>
            </div>

            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-slate-600">Subject</span>
              <input
                type="text"
                value={draft.subject}
                onChange={(e) => setDraft({ ...draft, subject: e.target.value })}
                className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
              />
            </label>

            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-slate-600">Greeting</span>
              <input
                type="text"
                value={draft.greeting}
                onChange={(e) => setDraft({ ...draft, greeting: e.target.value })}
                className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
              />
            </label>

            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-slate-600">Introduction</span>
              <textarea
                rows={3}
                value={draft.introduction}
                onChange={(e) => setDraft({ ...draft, introduction: e.target.value })}
                className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
              />
            </label>

            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-slate-600">Body</span>
              <textarea
                rows={7}
                value={draft.body}
                onChange={(e) => setDraft({ ...draft, body: e.target.value })}
                className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
              />
            </label>

            <div className="grid grid-cols-2 gap-3">
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">Closing</span>
                <input
                  type="text"
                  value={draft.closing}
                  onChange={(e) => setDraft({ ...draft, closing: e.target.value })}
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">
                  Signature (Typed Name)
                </span>
                <input
                  type="text"
                  value={draft.signature_name}
                  onChange={(e) =>
                    setDraft({ ...draft, signature_name: e.target.value })
                  }
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">
                  Signature Place (optional)
                </span>
                <input
                  type="text"
                  value={draft.signature_place}
                  onChange={(e) =>
                    setDraft({ ...draft, signature_place: e.target.value })
                  }
                  className="w-full rounded border border-slate-200 px-2.5 py-1.5 text-xs"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] font-medium text-slate-600">
                  Saved Signature Image (optional)
                </span>
                <select
                  value={draft.signature_asset_id ?? ""}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      signature_asset_id: e.target.value || null,
                    })
                  }
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
                >
                  <option value="">-- None --</option>
                  {signatures.map((sig) => (
                    <option key={sig.id} value={sig.id}>
                      {sig.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </div>

          {/* Live A4 Preview */}
          <div className="flex flex-col rounded-xl border border-slate-200 bg-slate-100 p-4 lg:col-span-6">
            <div className="mb-2 flex items-center justify-between text-xs text-slate-500">
              <span>Live A4 Preview ({draft.language})</span>
              <span>Click Save to refresh rendered letter</span>
            </div>
            <iframe
              title="Cover Letter Preview"
              srcDoc={previewHtml}
              className="min-h-[760px] w-full flex-1 rounded-lg border border-slate-200 bg-white shadow-sm"
            />
          </div>
        </div>
      )}
    </div>
  );
}
