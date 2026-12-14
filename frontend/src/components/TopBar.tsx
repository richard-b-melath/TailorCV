import { Plus, RefreshCw } from "lucide-react";
import type { HealthResponse } from "../api/types";
import type { NavItem, NavSectionId } from "../types/navigation";

interface TopBarProps {
  currentNav: NavItem;
  health: HealthResponse | null;
  isLoadingStatus: boolean;
  onRefreshStatus: () => void;
  onNavigate: (section: NavSectionId) => void;
  isTauriRuntime: boolean;
}

export function TopBar({
  currentNav,
  health,
  isLoadingStatus,
  onRefreshStatus,
  onNavigate,
  isTauriRuntime,
}: TopBarProps) {
  return (
    <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-6">
      <div className="min-w-0">
        <h2 className="truncate text-base font-semibold text-slate-900">
          {currentNav.label}
        </h2>
        <p className="truncate text-xs text-slate-500">{currentNav.description}</p>
      </div>

      <div className="flex items-center gap-3">
        <span className="hidden rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600 sm:inline-flex">
          {isTauriRuntime ? "Desktop Runtime" : "Web Mode"}
        </span>

        <button
          type="button"
          onClick={onRefreshStatus}
          disabled={isLoadingStatus}
          title="Refresh local backend connection"
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-60"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${isLoadingStatus ? "animate-spin" : ""}`}
          />
          <span>{health?.status === "ok" ? "Connected" : "Check Service"}</span>
        </button>

        {currentNav.id !== "resume-builder" && (
          <button
            type="button"
            onClick={() => onNavigate("resume-builder")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-slate-800"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Create Resume</span>
          </button>
        )}
      </div>
    </header>
  );
}
