import { CheckCircle2, FolderOpen, X } from "lucide-react";
import { useState } from "react";
import { openExportFolder } from "../api/settings";
import type { DownloadExportResult, ExportFormat } from "../api/types";

export interface ExportSuccessBannerData {
  format: ExportFormat;
  result: DownloadExportResult;
}

interface ExportSuccessBannerProps {
  exportFeedback: ExportSuccessBannerData | null;
  onDismiss: () => void;
  onError: (message: string) => void;
}

export function ExportSuccessBanner({
  exportFeedback,
  onDismiss,
  onError,
}: ExportSuccessBannerProps) {
  const [isOpening, setIsOpening] = useState(false);

  if (!exportFeedback) return null;

  const { format, result } = exportFeedback;
  const displayPath = result.savedPath || result.filename;
  const targetFolder = result.folderPath;

  const handleOpenFolder = async () => {
    setIsOpening(true);
    try {
      await openExportFolder(targetFolder);
    } catch (err) {
      onError(
        err instanceof Error ? err.message : "Failed to open export folder."
      );
    } finally {
      setIsOpening(false);
    }
  };

  return (
    <div
      role="status"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900"
    >
      <div className="flex min-w-0 flex-1 items-start gap-2">
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
        <div className="min-w-0">
          <p className="font-medium">
            Exported {format.toUpperCase()}: {result.filename}
          </p>
          <p className="mt-0.5 break-all font-mono text-[11px] text-emerald-800">
            Saved to: {displayPath}
          </p>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          disabled={isOpening}
          onClick={() => void handleOpenFolder()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-white px-2.5 py-1.5 text-xs font-medium text-emerald-900 hover:bg-emerald-100 disabled:opacity-50"
        >
          <FolderOpen className="h-3.5 w-3.5" />
          <span>{isOpening ? "Opening..." : "Open Folder"}</span>
        </button>
        <button
          type="button"
          aria-label="Dismiss export notification"
          onClick={onDismiss}
          className="rounded p-1 text-emerald-700 hover:bg-emerald-100"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
