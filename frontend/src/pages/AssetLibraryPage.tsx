import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  Edit3,
  Eye,
  FileText,
  FolderOpen,
  Image as ImageIcon,
  PenTool,
  Search,
  Trash2,
  Upload,
  UserSquare2,
  X,
} from "lucide-react";
import {
  ASSET_CATEGORY_LABELS,
  deleteAsset,
  listAssets,
  updateAsset,
  uploadAsset,
} from "../api/assets";
import { ApiError } from "../api/client";
import type {
  AssetCategory,
  AssetDeleteConflict,
  AssetRead,
  AssetReferenceInfo,
} from "../api/types";
import { AuthenticatedAssetMedia } from "../components/AuthenticatedAssetMedia";
import { EmptyState } from "../components/EmptyState";

const CATEGORIES: Array<{ id: AssetCategory | "all"; label: string }> = [
  { id: "all", label: "All Assets" },
  { id: "profile_photo", label: ASSET_CATEGORY_LABELS.profile_photo },
  { id: "signature", label: ASSET_CATEGORY_LABELS.signature },
  { id: "certificate", label: ASSET_CATEGORY_LABELS.certificate },
  { id: "other_document", label: ASSET_CATEGORY_LABELS.other_document },
  { id: "additional_image", label: ASSET_CATEGORY_LABELS.additional_image },
];

function CategoryIcon({ category }: { category: AssetCategory }) {
  switch (category) {
    case "profile_photo":
      return <UserSquare2 className="h-4 w-4 text-slate-600" />;
    case "signature":
      return <PenTool className="h-4 w-4 text-slate-600" />;
    case "certificate":
      return <Award className="h-4 w-4 text-slate-600" />;
    case "other_document":
      return <FileText className="h-4 w-4 text-slate-600" />;
    case "additional_image":
      return <ImageIcon className="h-4 w-4 text-slate-600" />;
  }
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function AssetLibraryPage({ syncNonce = 0 }: { syncNonce?: number }) {
  const [assets, setAssets] = useState<AssetRead[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<AssetCategory | "all">("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  // Upload form state
  const [uploadCategory, setUploadCategory] = useState<AssetCategory>("profile_photo");
  const [uploadName, setUploadName] = useState("");
  const [uploadDescription, setUploadDescription] = useState("");
  const [isUploading, setIsUploading] = useState(false);

  // Preview / Edit / Delete modal state
  const [previewAsset, setPreviewAsset] = useState<AssetRead | null>(null);
  const [editingAsset, setEditingAsset] = useState<AssetRead | null>(null);
  const [editName, setEditName] = useState("");
  const [editCategory, setEditCategory] = useState<AssetCategory>("profile_photo");
  const [editDescription, setEditDescription] = useState("");
  const [isSavingEdit, setIsSavingEdit] = useState(false);

  const [pendingDelete, setPendingDelete] = useState<{
    asset: AssetRead;
    references: AssetReferenceInfo[];
    conflictWarning: boolean;
  } | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadAssets = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await listAssets({
        category: selectedCategory,
        q: searchQuery,
      });
      setAssets(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Asset Library.");
    } finally {
      setIsLoading(false);
    }
  }, [selectedCategory, searchQuery]);

  useEffect(() => {
    void loadAssets();
  }, [loadAssets, syncNonce]);

  const handleFileUpload = async (file: File) => {
    setIsUploading(true);
    setError(null);
    setStatusNotice(null);
    try {
      const created = await uploadAsset({
        file,
        category: uploadCategory,
        name: uploadName,
        description: uploadDescription,
      });
      setUploadName("");
      setUploadDescription("");
      setStatusNotice(`Uploaded "${created.name}" to ${ASSET_CATEGORY_LABELS[created.category]}.`);
      await loadAssets();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setIsUploading(false);
    }
  };

  const openEditModal = (asset: AssetRead) => {
    setEditingAsset(asset);
    setEditName(asset.name);
    setEditCategory(asset.category);
    setEditDescription(asset.description);
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingAsset) return;
    setIsSavingEdit(true);
    setError(null);
    try {
      await updateAsset(editingAsset.id, {
        name: editName,
        category: editCategory,
        description: editDescription,
      });
      setEditingAsset(null);
      setStatusNotice("Updated asset metadata.");
      await loadAssets();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update asset.");
    } finally {
      setIsSavingEdit(false);
    }
  };

  const requestDelete = async (asset: AssetRead) => {
    setError(null);
    if (asset.reference_count > 0) {
      setPendingDelete({
        asset,
        references: asset.references,
        conflictWarning: true,
      });
      return;
    }
    try {
      await deleteAsset(asset.id, false);
      setStatusNotice(`Deleted "${asset.name}".`);
      await loadAssets();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        const conflict = err.data as AssetDeleteConflict | undefined;
        setPendingDelete({
          asset,
          references: conflict?.references ?? [],
          conflictWarning: true,
        });
      } else {
        setError(err instanceof Error ? err.message : "Failed to delete asset.");
      }
    }
  };

  const confirmForceDelete = async () => {
    if (!pendingDelete) return;
    setIsDeleting(true);
    setError(null);
    try {
      await deleteAsset(pendingDelete.asset.id, true);
      setStatusNotice(
        `Deleted "${pendingDelete.asset.name}" and cleared its references cleanly.`
      );
      setPendingDelete(null);
      await loadAssets();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete asset.");
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Asset Library</h1>
          <p className="text-xs text-slate-500">
            Manage photographs, transparent PNG signatures, certificates, and supporting
            application files stored locally on disk.
          </p>
        </div>
        <div className="text-xs text-slate-500">{assets.length} asset(s) shown</div>
      </div>

      {/* Upload Bar */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid gap-3 md:grid-cols-4">
          <label className="block space-y-1">
            <span className="text-[11px] font-medium text-slate-600">Category</span>
            <select
              value={uploadCategory}
              onChange={(e) => setUploadCategory(e.target.value as AssetCategory)}
              className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
            >
              <option value="profile_photo">Profile photographs</option>
              <option value="signature">Signature images</option>
              <option value="certificate">Certificates</option>
              <option value="other_document">Other documents</option>
              <option value="additional_image">Additional images</option>
            </select>
          </label>

          <label className="block space-y-1">
            <span className="text-[11px] font-medium text-slate-600">
              Display Name (optional)
            </span>
            <input
              type="text"
              placeholder="e.g., Bewerbungsfoto 2026"
              value={uploadName}
              onChange={(e) => setUploadName(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            />
          </label>

          <label className="block space-y-1">
            <span className="text-[11px] font-medium text-slate-600">
              Description (optional)
            </span>
            <input
              type="text"
              placeholder="e.g., Studio portrait or transparent PNG"
              value={uploadDescription}
              onChange={(e) => setUploadDescription(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
            />
          </label>

          <div className="flex flex-col justify-end">
            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white transition-colors hover:bg-slate-800">
              <Upload className="h-3.5 w-3.5" />
              <span>{isUploading ? "Uploading..." : "Upload File"}</span>
              <input
                type="file"
                accept={
                  uploadCategory === "certificate" || uploadCategory === "other_document"
                    ? ".png,.jpg,.jpeg,.webp,.pdf"
                    : ".png,.jpg,.jpeg,.webp"
                }
                disabled={isUploading}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) void handleFileUpload(file);
                }}
                className="hidden"
              />
            </label>
          </div>
        </div>
        <p className="mt-2 text-[11px] text-slate-400">
          Supported formats: PNG, JPEG, WebP for images & signatures (transparent PNG supported);
          PDF also supported for Certificates and Other documents. Max 10 MB per file.
        </p>
      </div>

      {/* Category tabs & Search */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((cat) => {
            const active = selectedCategory === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setSelectedCategory(cat.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? "bg-slate-900 text-white"
                    : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                }`}
              >
                {cat.label}
              </button>
            );
          })}
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search name, filename, description..."
            className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-800"
          />
        </div>
      </div>

      {error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          {error}
        </div>
      ) : null}

      {statusNotice ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {statusNotice}
        </div>
      ) : null}

      {/* Content */}
      {isLoading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-xs text-slate-500">
          Loading local assets...
        </div>
      ) : assets.length === 0 ? (
        <EmptyState
          icon={<FolderOpen className="h-5 w-5" />}
          title="No assets found"
          description={
            searchQuery || selectedCategory !== "all"
              ? "No assets matched the selected category or search query."
              : "Upload profile photographs, transparent PNG signatures, certificates, or supporting documents to reuse them across resumes."
          }
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {assets.map((asset) => (
            <div
              key={asset.id}
              className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
            >
              <div
                onClick={() => setPreviewAsset(asset)}
                className="relative flex h-44 cursor-pointer items-center justify-center overflow-hidden border-b border-slate-100 bg-slate-50"
                style={
                  asset.category === "signature" && asset.is_image
                    ? {
                        backgroundImage:
                          "linear-gradient(45deg, #f1f5f9 25%, transparent 25%), linear-gradient(-45deg, #f1f5f9 25%, transparent 25%), linear-gradient(45deg, transparent 75%, #f1f5f9 75%), linear-gradient(-45deg, transparent 75%, #f1f5f9 75%)",
                        backgroundSize: "16px 16px",
                        backgroundPosition: "0 0, 0 8px, 8px -8px, -8px 0",
                      }
                    : undefined
                }
              >
                {asset.is_image ? (
                  <AuthenticatedAssetMedia
                    kind="image"
                    assetPath={`/api/assets/${encodeURIComponent(asset.id)}/file`}
                    cacheKey={asset.updated_at}
                    alt={asset.name}
                    className={`max-h-full max-w-full ${
                      asset.category === "signature"
                        ? "object-contain p-4"
                        : "h-full w-full object-contain"
                    }`}
                  />
                ) : (
                  <div className="flex flex-col items-center gap-1.5 text-slate-500">
                    <FileText className="h-9 w-9" />
                    <span className="text-[11px] font-medium uppercase">PDF Document</span>
                  </div>
                )}

                {asset.reference_count > 0 ? (
                  <span className="absolute right-2 top-2 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                    In use ({asset.reference_count})
                  </span>
                ) : null}
              </div>

              <div className="flex flex-1 flex-col justify-between p-3.5">
                <div className="space-y-1">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="truncate text-sm font-semibold text-slate-900">
                      {asset.name}
                    </h3>
                    <CategoryIcon category={asset.category} />
                  </div>
                  <p className="text-[11px] font-medium text-slate-500">
                    {ASSET_CATEGORY_LABELS[asset.category]}
                  </p>
                  <p className="truncate text-[11px] text-slate-400">
                    {asset.original_filename} · {formatBytes(asset.file_size)}
                    {asset.width_px && asset.height_px
                      ? ` · ${asset.width_px}×${asset.height_px}px`
                      : ""}
                  </p>
                  {asset.description ? (
                    <p className="line-clamp-2 pt-1 text-xs text-slate-600">
                      {asset.description}
                    </p>
                  ) : null}
                </div>

                <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-100 pt-2.5">
                  <button
                    type="button"
                    onClick={() => setPreviewAsset(asset)}
                    className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-slate-600 hover:bg-slate-100"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Preview
                  </button>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => openEditModal(asset)}
                      className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-slate-600 hover:bg-slate-100"
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => void requestDelete(asset)}
                      className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-red-600 hover:bg-red-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Preview Modal */}
      {previewAsset ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">{previewAsset.name}</h2>
                <p className="text-[11px] text-slate-500">
                  {previewAsset.original_filename} · {previewAsset.mime_type} ·{" "}
                  {formatBytes(previewAsset.file_size)}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPreviewAsset(null)}
                className="rounded p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-auto bg-slate-100 p-4">
              {previewAsset.is_image ? (
                <AuthenticatedAssetMedia
                  kind="image"
                  assetPath={`/api/assets/${encodeURIComponent(previewAsset.id)}/file`}
                  cacheKey={previewAsset.updated_at}
                  alt={previewAsset.name}
                  className="mx-auto max-h-[65vh] rounded border border-slate-200 bg-white object-contain"
                />
              ) : (
                <AuthenticatedAssetMedia
                  kind="iframe"
                  assetPath={`/api/assets/${encodeURIComponent(previewAsset.id)}/file`}
                  cacheKey={previewAsset.updated_at}
                  alt={previewAsset.name}
                  className="h-[65vh] w-full rounded border border-slate-200 bg-white"
                />
              )}
            </div>
          </div>
        </div>
      ) : null}

      {/* Edit Metadata Modal */}
      {editingAsset ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <form
            onSubmit={(e) => void handleSaveEdit(e)}
            className="w-full max-w-md space-y-4 rounded-xl bg-white p-5 shadow-xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Edit Asset Metadata</h2>
              <button
                type="button"
                onClick={() => setEditingAsset(null)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <label className="block space-y-1">
              <span className="text-xs font-medium text-slate-700">Name</span>
              <input
                type="text"
                required
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
              />
            </label>

            <label className="block space-y-1">
              <span className="text-xs font-medium text-slate-700">Category</span>
              <select
                value={editCategory}
                onChange={(e) => setEditCategory(e.target.value as AssetCategory)}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs"
              >
                <option value="profile_photo">Profile photographs</option>
                <option value="signature">Signature images</option>
                <option value="certificate">Certificates</option>
                <option value="other_document">Other documents</option>
                <option value="additional_image">Additional images</option>
              </select>
            </label>

            <label className="block space-y-1">
              <span className="text-xs font-medium text-slate-700">Description</span>
              <textarea
                rows={3}
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
              />
            </label>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingAsset(null)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSavingEdit}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                {isSavingEdit ? "Saving..." : "Save Changes"}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      {/* Referenced Asset Deletion Warning Modal */}
      {pendingDelete ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md space-y-4 rounded-xl bg-white p-5 shadow-xl">
            <div className="flex items-start gap-3">
              <div className="rounded-full bg-amber-100 p-2 text-amber-700">
                <AlertTriangle className="h-5 w-5" />
              </div>
              <div className="space-y-1">
                <h2 className="text-sm font-semibold text-slate-900">
                  Asset Is Currently In Use
                </h2>
                <p className="text-xs text-slate-600">
                  <strong>{pendingDelete.asset.name}</strong> is referenced by the following
                  resume(s) or template settings. Deleting it will remove this asset from disk
                  and clear its references:
                </p>
              </div>
            </div>

            <ul className="max-h-40 space-y-1.5 overflow-auto rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs text-slate-700">
              {pendingDelete.references.map((ref, idx) => (
                <li
                  key={`${ref.source_type}-${ref.source_id}-${ref.usage}-${idx}`}
                  className="flex items-center justify-between gap-2"
                >
                  <span className="truncate font-medium">{ref.title}</span>
                  <span className="shrink-0 rounded bg-white px-1.5 py-0.5 text-[10px] text-slate-500">
                    {ref.source_type === "resume" ? "Resume" : "Template"} · {ref.usage}
                  </span>
                </li>
              ))}
            </ul>

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPendingDelete(null)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Keep Asset
              </button>
              <button
                type="button"
                disabled={isDeleting}
                onClick={() => void confirmForceDelete()}
                className="rounded-lg bg-red-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-700"
              >
                {isDeleting ? "Deleting..." : "Remove References & Delete"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
