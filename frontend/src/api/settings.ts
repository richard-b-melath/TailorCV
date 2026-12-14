import { isTauri, invoke } from "@tauri-apps/api/core";
import { apiGet, apiPost, apiPut } from "./client";
import type { ExportLocationRead, OpenExportFolderResponse } from "./types";

export function fetchExportLocation(
  signal?: AbortSignal
): Promise<ExportLocationRead> {
  return apiGet<ExportLocationRead>("/api/settings/export-location", signal);
}

export function updateExportLocation(
  exportDir: string
): Promise<ExportLocationRead> {
  return apiPut<ExportLocationRead>("/api/settings/export-location", {
    export_dir: exportDir,
  });
}

export function resetExportLocation(): Promise<ExportLocationRead> {
  return apiPost<ExportLocationRead>("/api/settings/export-location/reset", {});
}

export async function openExportFolder(
  path?: string | null
): Promise<OpenExportFolderResponse> {
  const trimmed = path?.trim();
  if (isTauri() && trimmed) {
    try {
      await invoke("open_export_folder", { path: trimmed });
      return { opened: true, path: trimmed };
    } catch {
      // Fall back to backend handler (which also creates missing default root).
    }
  }
  return apiPost<OpenExportFolderResponse>("/api/settings/export-location/open", {
    path: trimmed || null,
  });
}
