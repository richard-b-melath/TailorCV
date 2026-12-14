import { Mail } from "lucide-react";
import type { NavSectionId } from "../types/navigation";
import { EmptyState } from "../components/EmptyState";

interface WorkspaceModulePageProps {
  sectionId: Exclude<
    NavSectionId,
    | "dashboard"
    | "application-projects"
    | "career-vault"
    | "resume-builder"
    | "my-resumes"
    | "asset-library"
    | "templates"
    | "settings"
  >;
  onNavigate: (section: NavSectionId) => void;
}

const MODULE_COPY: Record<
  WorkspaceModulePageProps["sectionId"],
  {
    title: string;
    emptyTitle: string;
    emptyDescription: string;
    stageNote: string;
    icon: typeof Mail;
  }
> = {
  "cover-letter-studio": {
    title: "Cover Letter Studio",
    emptyTitle: "No cover letters created yet",
    emptyDescription:
      "Draft DIN 5008-aligned Anschreiben and English European cover letters paired with your tailored resumes.",
    stageNote: "Cover letter authoring and export will be introduced in later stages.",
    icon: Mail,
  },
};

export function WorkspaceModulePage({
  sectionId,
  onNavigate,
}: WorkspaceModulePageProps) {
  const copy = MODULE_COPY[sectionId];
  const Icon = copy.icon;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <EmptyState
        icon={<Icon className="h-5 w-5" />}
        title={copy.emptyTitle}
        description={copy.emptyDescription}
        action={
          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => onNavigate("dashboard")}
              className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-slate-800"
            >
              Back to Dashboard
            </button>
            <button
              type="button"
              onClick={() => onNavigate("settings")}
              className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
            >
              View System & Storage
            </button>
          </div>
        }
      />

      <div className="rounded-xl border border-slate-200 bg-white px-5 py-3.5 text-xs text-slate-500">
        {copy.stageNote}
      </div>
    </div>
  );
}
