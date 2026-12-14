import {
  ArrowRight,
  BriefcaseBusiness,
  FileCheck2,
  FilePlus2,
  FileText,
  FolderOpen,
  LayoutTemplate,
  Mail,
  Plus,
  Settings,
} from "lucide-react";
import type {
  CareerVaultSummary,
  DocumentSummary,
  HealthResponse,
} from "../api/types";
import type { NavSectionId } from "../types/navigation";
import { EmptyState } from "../components/EmptyState";

interface DashboardPageProps {
  health: HealthResponse | null;
  backendError: string | null;
  recentDocuments: DocumentSummary[];
  vaultSummary: CareerVaultSummary | null;
  isLoadingDocuments: boolean;
  onNavigate: (section: NavSectionId) => void;
}

const QUICK_LINKS: Array<{
  id: NavSectionId;
  title: string;
  subtitle: string;
  icon: typeof FilePlus2;
}> = [
  {
    id: "resume-builder",
    title: "Resume Builder",
    subtitle: "Compose structured CVs for DACH & EU applications",
    icon: FilePlus2,
  },
  {
    id: "career-vault",
    title: "Career Vault",
    subtitle: "Store work history, education, and verified skills",
    icon: BriefcaseBusiness,
  },
  {
    id: "asset-library",
    title: "Asset Library",
    subtitle: "Manage application photos, Zeugnisse, and certificates",
    icon: FolderOpen,
  },
  {
    id: "templates",
    title: "Templates",
    subtitle: "Browse clean German and European layout presets",
    icon: LayoutTemplate,
  },
  {
    id: "cover-letter-studio",
    title: "Cover Letter Studio",
    subtitle: "Prepare tailored Anschreiben and motivation letters",
    icon: Mail,
  },
  {
    id: "settings",
    title: "Settings",
    subtitle: "Inspect local storage paths and backend health",
    icon: Settings,
  },
];

export function DashboardPage({
  health,
  backendError,
  recentDocuments,
  vaultSummary,
  isLoadingDocuments,
  onNavigate,
}: DashboardPageProps) {
  return (
    <div className="mx-auto max-w-5xl space-y-8">
      {/* Welcome Section */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
          <div className="space-y-2">
            <span className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-600">
              Local-first workspace
            </span>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              Welcome to TailorCV
            </h1>
            <p className="text-sm font-medium text-slate-700">
              One career profile. Every opportunity.
            </p>
            <p className="max-w-2xl text-sm text-slate-500">
              Build structured, privacy-preserving resumes and cover letters tailored
              for German and European hiring standards. All data remains locally on
              your machine.
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => onNavigate("resume-builder")}
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-slate-800"
            >
              <Plus className="h-4 w-4" />
              <span>Create Resume</span>
            </button>
            <button
              type="button"
              onClick={() => onNavigate("career-vault")}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
            >
              <span>Open Career Vault</span>
            </button>
          </div>
        </div>
      </section>

      {backendError ? (
        <section className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Local backend service is not reachable ({backendError}). Start the FastAPI
          service to sync your local SQLite workspace.
        </section>
      ) : null}

      {/* Recent Documents */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Recent Documents</h2>
            <p className="text-xs text-slate-500">
              Resumes and cover letters indexed in your local SQLite database
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("my-resumes")}
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 transition-colors hover:text-slate-900"
          >
            <span>View My Resumes</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>

        {isLoadingDocuments ? (
          <div className="rounded-xl border border-slate-200 bg-white px-6 py-10 text-center text-sm text-slate-500">
            Checking local document index...
          </div>
        ) : recentDocuments.length === 0 ? (
          <EmptyState
            icon={<FileCheck2 className="h-5 w-5" />}
            title="No documents yet"
            description="Your local workspace is initialized and ready. Once resume authoring is enabled in upcoming stages, your saved CVs and cover letters will appear here."
            action={
              <button
                type="button"
                onClick={() => onNavigate("resume-builder")}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                <FilePlus2 className="h-3.5 w-3.5" />
                <span>Go to Resume Builder</span>
              </button>
            }
          />
        ) : (
          <div className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
            {recentDocuments.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between px-5 py-3.5"
              >
                <div className="flex items-center gap-3">
                  <FileText className="h-4 w-4 text-slate-400" />
                  <div>
                    <p className="text-sm font-medium text-slate-900">{doc.title}</p>
                    <p className="text-xs text-slate-500">
                      {doc.doc_type} · {doc.locale} · {doc.status}
                    </p>
                  </div>
                </div>
                <span className="text-xs text-slate-400">
                  {new Date(doc.updated_at).toLocaleDateString()}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Quick Navigation */}
      <section className="space-y-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Quick Navigation</h2>
          <p className="text-xs text-slate-500">
            Jump directly to any area of your TailorCV workspace
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {QUICK_LINKS.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onNavigate(item.id)}
                className="group flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 text-left transition-all hover:border-slate-300 hover:shadow-xs"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-100 text-slate-600 transition-colors group-hover:bg-slate-900 group-hover:text-white">
                    <Icon className="h-4 w-4" />
                  </div>
                  <ArrowRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-slate-600" />
                </div>
                <div className="mt-4">
                  <h3 className="text-sm font-semibold text-slate-900">{item.title}</h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-500">
                    {item.subtitle}
                  </p>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Career Vault & Local Storage Summary */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="flex flex-col justify-between gap-2 rounded-xl border border-slate-200 bg-white px-5 py-4">
          <div>
            <p className="text-xs font-medium text-slate-700">Career Vault</p>
            <p className="mt-0.5 text-xs text-slate-500">
              {vaultSummary
                ? `${vaultSummary.populated_sections} of ${vaultSummary.total_sections} profile sections populated`
                : "Connect to the local backend to inspect Career Vault progress."}
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("career-vault")}
            className="self-start text-xs font-medium text-slate-700 underline underline-offset-4 hover:text-slate-900"
          >
            {vaultSummary && vaultSummary.populated_sections > 0
              ? "Manage Career Vault"
              : "Set up Career Vault"}
          </button>
        </div>

        <div className="flex flex-col justify-between gap-2 rounded-xl border border-slate-200 bg-white px-5 py-4">
          <div>
            <p className="text-xs font-medium text-slate-700">
              Local Storage & Service
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              {health?.status === "ok"
                ? `SQLite connected · Schema ${health.database.revision ?? "initialized"} · Directories ready`
                : "Waiting for local FastAPI backend connection."}
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("settings")}
            className="self-start text-xs font-medium text-slate-700 underline underline-offset-4 hover:text-slate-900"
          >
            Inspect local paths
          </button>
        </div>
      </section>
    </div>
  );
}
