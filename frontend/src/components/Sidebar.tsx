import {
  BriefcaseBusiness,
  FileCheck2,
  FilePlus2,
  FolderKanban,
  FolderOpen,
  LayoutDashboard,
  LayoutTemplate,
  Mail,
  Settings,
} from "lucide-react";
import type { ComponentType } from "react";
import type { HealthResponse } from "../api/types";
import { NAV_ITEMS, type NavSectionId } from "../types/navigation";

interface SidebarProps {
  activeSection: NavSectionId;
  onSelectSection: (section: NavSectionId) => void;
  health: HealthResponse | null;
  backendError: string | null;
}

const SECTION_ICONS: Record<NavSectionId, ComponentType<{ className?: string }>> = {
  dashboard: LayoutDashboard,
  "application-projects": FolderKanban,
  "resume-builder": FilePlus2,
  "my-resumes": FileCheck2,
  "career-vault": BriefcaseBusiness,
  "asset-library": FolderOpen,
  templates: LayoutTemplate,
  "cover-letter-studio": Mail,
  settings: Settings,
};

export function Sidebar({
  activeSection,
  onSelectSection,
  health,
  backendError,
}: SidebarProps) {
  const isHealthy = health?.status === "ok";

  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
      <div className="border-b border-slate-200 px-5 py-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-xs font-semibold tracking-tight text-white">
            TCV
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-slate-900">
              TailorCV
            </h1>
            <p className="text-[11px] text-slate-500">Local Career Workspace</p>
          </div>
        </div>
      </div>

      <nav aria-label="Primary Navigation" className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = SECTION_ICONS[item.id];
          const isActive = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectSection(item.id)}
              aria-current={isActive ? "page" : undefined}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                isActive
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <Icon
                className={`h-4 w-4 shrink-0 ${
                  isActive ? "text-slate-200" : "text-slate-400"
                }`}
              />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-200 p-4">
        <button
          type="button"
          onClick={() => onSelectSection("settings")}
          className="flex w-full items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-left transition-colors hover:bg-slate-100"
        >
          <div className="min-w-0">
            <p className="text-xs font-medium text-slate-700">Local Service</p>
            <p className="truncate text-[11px] text-slate-500">
              {isHealthy
                ? `SQLite ready (${health.database.revision ?? "migrated"})`
                : backendError
                  ? "Backend offline"
                  : "Connecting..."}
            </p>
          </div>
          <span
            className={`h-2 w-2 shrink-0 rounded-full ${
              isHealthy
                ? "bg-emerald-500"
                : backendError
                  ? "bg-amber-500"
                  : "bg-slate-300"
            }`}
            aria-hidden="true"
          />
        </button>
      </div>
    </aside>
  );
}
