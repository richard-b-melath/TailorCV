import { apiDelete, apiGet, apiPost, apiPut } from "./client";
import type {
  CareerVaultProfile,
  CareerVaultSummary,
  DeleteResponse,
} from "./types";

export type VaultSingletonSlug =
  | "personal-info"
  | "professional-summary"
  | "additional-info";

export type VaultListSlug =
  | "employments"
  | "educations"
  | "technical-skills"
  | "soft-skills"
  | "projects"
  | "certifications"
  | "languages"
  | "achievements";

export function fetchCareerVaultProfile(
  signal?: AbortSignal
): Promise<CareerVaultProfile> {
  return apiGet<CareerVaultProfile>("/api/career-vault", signal);
}

export function fetchCareerVaultSummary(
  signal?: AbortSignal
): Promise<CareerVaultSummary> {
  return apiGet<CareerVaultSummary>("/api/career-vault/summary", signal);
}

export function saveVaultSingleton<TPayload, TRead>(
  slug: VaultSingletonSlug,
  payload: TPayload
): Promise<TRead> {
  return apiPut<TRead>(`/api/career-vault/${slug}`, payload);
}

export function deleteVaultSingleton(
  slug: VaultSingletonSlug
): Promise<DeleteResponse> {
  return apiDelete<DeleteResponse>(`/api/career-vault/${slug}`);
}

export function createVaultEntry<TPayload, TRead>(
  slug: VaultListSlug,
  payload: TPayload
): Promise<TRead> {
  return apiPost<TRead>(`/api/career-vault/${slug}`, payload);
}

export function updateVaultEntry<TPayload, TRead>(
  slug: VaultListSlug,
  id: string,
  payload: TPayload
): Promise<TRead> {
  return apiPut<TRead>(`/api/career-vault/${slug}/${id}`, payload);
}

export function deleteVaultEntry(
  slug: VaultListSlug,
  id: string
): Promise<DeleteResponse> {
  return apiDelete<DeleteResponse>(`/api/career-vault/${slug}/${id}`);
}

export function reorderVaultEntries<TRead>(
  slug: VaultListSlug,
  ids: string[]
): Promise<TRead[]> {
  return apiPut<TRead[]>(`/api/career-vault/${slug}/reorder`, { ids });
}
