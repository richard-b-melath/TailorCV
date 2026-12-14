import { apiGet } from "./client";
import type {
  HealthResponse,
  RecentDocumentsResponse,
  SystemInfoResponse,
} from "./types";

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiGet<HealthResponse>("/api/health", signal);
}

export function fetchSystemInfo(signal?: AbortSignal): Promise<SystemInfoResponse> {
  return apiGet<SystemInfoResponse>("/api/system/info", signal);
}

export function fetchRecentDocuments(
  limit = 10,
  signal?: AbortSignal
): Promise<RecentDocumentsResponse> {
  return apiGet<RecentDocumentsResponse>(`/api/documents/recent?limit=${limit}`, signal);
}
