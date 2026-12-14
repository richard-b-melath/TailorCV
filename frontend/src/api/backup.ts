import { apiDownloadFile, apiUpload } from "./client";
import type { BackupRestoreSummary } from "./types";

export function downloadFullBackupZip(): Promise<{ filename: string; size: number }> {
  return apiDownloadFile("GET", "/api/backup/export", "tailorcv-backup.zip");
}

export function restoreFullBackupZip(file: File): Promise<BackupRestoreSummary> {
  const form = new FormData();
  form.append("file", file);
  return apiUpload<BackupRestoreSummary>("/api/backup/restore", form);
}
