import {
  apiDelete,
  apiGet,
  apiPatch,
  apiUpload,
  getApiBaseUrl,
} from "./client";
import type {
  AssetCategory,
  AssetListResponse,
  AssetRead,
  AssetReferencesResponse,
  AssetUpdateRequest,
  DeleteResponse,
} from "./types";

export const ASSET_CATEGORY_LABELS: Record<AssetCategory, string> = {
  profile_photo: "Profile Photographs",
  signature: "Signature Images",
  certificate: "Certificates",
  other_document: "Other Documents",
  additional_image: "Additional Images",
};

export function assetFileUrl(assetId: string, cacheBust?: string): string {
  const base = `${getApiBaseUrl()}/api/assets/${encodeURIComponent(assetId)}/file`;
  return cacheBust ? `${base}?t=${encodeURIComponent(cacheBust)}` : base;
}

export function listAssets(
  params: { category?: AssetCategory | "all"; q?: string } = {},
  signal?: AbortSignal
): Promise<AssetListResponse> {
  const search = new URLSearchParams();
  if (params.category && params.category !== "all") {
    search.set("category", params.category);
  }
  if (params.q && params.q.trim()) {
    search.set("q", params.q.trim());
  }
  const qs = search.toString();
  return apiGet<AssetListResponse>(`/api/assets${qs ? `?${qs}` : ""}`, signal);
}

export function uploadAsset(
  input: {
    file: File;
    category: AssetCategory;
    name?: string;
    description?: string;
  },
  signal?: AbortSignal
): Promise<AssetRead> {
  const form = new FormData();
  form.append("file", input.file);
  form.append("category", input.category);
  if (input.name && input.name.trim()) {
    form.append("name", input.name.trim());
  }
  if (input.description && input.description.trim()) {
    form.append("description", input.description.trim());
  }
  return apiUpload<AssetRead>("/api/assets", form, signal);
}

export function updateAsset(
  assetId: string,
  payload: AssetUpdateRequest
): Promise<AssetRead> {
  return apiPatch<AssetRead>(`/api/assets/${encodeURIComponent(assetId)}`, payload);
}

export function fetchAssetReferences(
  assetId: string
): Promise<AssetReferencesResponse> {
  return apiGet<AssetReferencesResponse>(
    `/api/assets/${encodeURIComponent(assetId)}/references`
  );
}

export function deleteAsset(
  assetId: string,
  force = false
): Promise<DeleteResponse> {
  return apiDelete<DeleteResponse>(
    `/api/assets/${encodeURIComponent(assetId)}${force ? "?force=true" : ""}`
  );
}
