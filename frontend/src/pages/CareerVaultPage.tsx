import {
  Award,
  Briefcase,
  Check,
  Code2,
  FileText,
  FolderGit2,
  GraduationCap,
  Info,
  Languages,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  User,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ComponentType } from "react";
import { fetchCareerVaultProfile } from "../api/careerVault";
import type { CareerVaultProfile, CareerVaultSummary } from "../api/types";
import { SaveStatusBadge, type SaveIndicatorState } from "../components/vault/FormFields";
import {
  AchievementsSection,
  CertificationsSection,
  EducationSection,
  EmploymentSection,
  LanguagesSection,
  ProjectsSection,
  SoftSkillsSection,
  TechnicalSkillsSection,
} from "../components/vault/ListSectionEditors";
import {
  AdditionalInfoEditor,
  PersonalInfoEditor,
  ProfessionalSummaryEditor,
} from "../components/vault/SingletonEditors";

export type VaultSectionId =
  | "personal_info"
  | "professional_summary"
  | "employment_history"
  | "education"
  | "technical_skills"
  | "soft_skills"
  | "projects"
  | "certifications"
  | "languages"
  | "achievements"
  | "additional_info";

interface VaultSectionMeta {
  id: VaultSectionId;
  label: string;
  description: string;
  icon: ComponentType<{ className?: string }>;
}

const VAULT_SECTIONS: VaultSectionMeta[] = [
  {
    id: "personal_info",
    label: "Personal Information",
    description: "Verified name, contact details, location, and links",
    icon: User,
  },
  {
    id: "professional_summary",
    label: "Professional Summary",
    description: "Core positioning statement, years of experience, and strengths",
    icon: FileText,
  },
  {
    id: "employment_history",
    label: "Employment History",
    description: "Roles, responsibilities, measurable impact, and tech stack",
    icon: Briefcase,
  },
  {
    id: "education",
    label: "Education",
    description: "Degrees, institutions, grades, and relevant coursework",
    icon: GraduationCap,
  },
  {
    id: "technical_skills",
    label: "Technical Skills",
    description: "Languages, frameworks, infrastructure, and proficiency",
    icon: Code2,
  },
  {
    id: "soft_skills",
    label: "Soft Skills",
    description: "Interpersonal, leadership, and communication strengths",
    icon: Sparkles,
  },
  {
    id: "projects",
    label: "Projects",
    description: "Key technical projects, roles, achievements, and links",
    icon: FolderGit2,
  },
  {
    id: "certifications",
    label: "Certifications",
    description: "Professional certifications, licenses, and credentials",
    icon: ShieldCheck,
  },
  {
    id: "languages",
    label: "Languages",
    description: "Spoken languages and CEFR proficiency levels",
    icon: Languages,
  },
  {
    id: "achievements",
    label: "Achievements",
    description: "Awards, publications, talks, and scholarships",
    icon: Award,
  },
  {
    id: "additional_info",
    label: "Additional Information",
    description: "Notice period, work authorization, driving license, and notes",
    icon: Info,
  },
];

function computeSummary(profile: CareerVaultProfile): CareerVaultSummary {
  const counts: Record<string, number> = {
    employments: profile.employment_history.length,
    educations: profile.education.length,
    "technical-skills": profile.technical_skills.length,
    "soft-skills": profile.soft_skills.length,
    projects: profile.projects.length,
    certifications: profile.certifications.length,
    languages: profile.languages.length,
    achievements: profile.achievements.length,
  };
  const personal = Boolean(profile.personal_info);
  const summary = Boolean(profile.professional_summary);
  const additional = Boolean(profile.additional_info);
  const populated =
    Number(personal) +
    Number(summary) +
    Number(additional) +
    Object.values(counts).filter((n) => n > 0).length;

  return {
    personal_info_present: personal,
    professional_summary_present: summary,
    additional_info_present: additional,
    counts,
    populated_sections: populated,
    total_sections: 11,
  };
}

export function CareerVaultPage({
  onSummaryChange,
  syncNonce = 0,
}: {
  onSummaryChange?: (summary: CareerVaultSummary) => void;
  syncNonce?: number;
}) {
  const [activeSection, setActiveSection] = useState<VaultSectionId>("personal_info");
  const [profile, setProfile] = useState<CareerVaultProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveStatus, setSaveStatus] = useState<SaveIndicatorState>("idle");
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [pendingExternalSync, setPendingExternalSync] = useState(false);
  const saveStatusRef = useRef<SaveIndicatorState>("idle");
  saveStatusRef.current = saveStatus;
  const lastHandledSyncNonceRef = useRef<number>(syncNonce);

  const loadProfile = useCallback(
    async (signal?: AbortSignal, options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setIsLoading(true);
      }
      setLoadError(null);
      try {
        const data = await fetchCareerVaultProfile(signal);
        setProfile(data);
        setPendingExternalSync(false);
        onSummaryChange?.(data.summary);
      } catch (err) {
        if (signal?.aborted) return;
        setLoadError(
          err instanceof Error ? err.message : "Failed to load Career Vault."
        );
      } finally {
        if (!signal?.aborted && !options?.silent) {
          setIsLoading(false);
        }
      }
    },
    [onSummaryChange]
  );

  useEffect(() => {
    const controller = new AbortController();
    if (syncNonce !== lastHandledSyncNonceRef.current) {
      lastHandledSyncNonceRef.current = syncNonce;
      if (saveStatusRef.current === "dirty" || saveStatusRef.current === "saving") {
        setPendingExternalSync(true);
        return () => controller.abort();
      }
      void loadProfile(controller.signal, { silent: true });
      return () => controller.abort();
    }
    void loadProfile(controller.signal, { silent: false });
    return () => controller.abort();
  }, [loadProfile, syncNonce]);

  const handleStatusChange = useCallback(
    (status: SaveIndicatorState, message?: string | null) => {
      setSaveStatus(status);
      setSaveMessage(message ?? null);
    },
    []
  );

  const updateProfileSlice = useCallback(
    (updater: (prev: CareerVaultProfile) => CareerVaultProfile) => {
      setProfile((prev) => {
        if (!prev) return prev;
        const updated = updater(prev);
        const summary = computeSummary(updated);
        const withSummary = { ...updated, summary };
        onSummaryChange?.(summary);
        return withSummary;
      });
    },
    [onSummaryChange]
  );

  const selectSection = (sectionId: VaultSectionId) => {
    setActiveSection(sectionId);
    setSaveStatus("idle");
    setSaveMessage(null);
  };

  const currentMeta =
    VAULT_SECTIONS.find((s) => s.id === activeSection) ?? VAULT_SECTIONS[0];

  const getBadgeContent = (id: VaultSectionId): { label: string; filled: boolean } => {
    if (!profile) return { label: "—", filled: false };
    if (id === "personal_info") {
      return {
        label: profile.personal_info ? "Saved" : "Empty",
        filled: Boolean(profile.personal_info),
      };
    }
    if (id === "professional_summary") {
      return {
        label: profile.professional_summary ? "Saved" : "Empty",
        filled: Boolean(profile.professional_summary),
      };
    }
    if (id === "additional_info") {
      return {
        label: profile.additional_info ? "Saved" : "Empty",
        filled: Boolean(profile.additional_info),
      };
    }
    const listMap: Record<
      Exclude<
        VaultSectionId,
        "personal_info" | "professional_summary" | "additional_info"
      >,
      number
    > = {
      employment_history: profile.employment_history.length,
      education: profile.education.length,
      technical_skills: profile.technical_skills.length,
      soft_skills: profile.soft_skills.length,
      projects: profile.projects.length,
      certifications: profile.certifications.length,
      languages: profile.languages.length,
      achievements: profile.achievements.length,
    };
    const count = listMap[id];
    return { label: String(count), filled: count > 0 };
  };

  if (isLoading) {
    return (
      <div className="mx-auto max-w-6xl rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading your Career Vault from local SQLite storage...
      </div>
    );
  }

  if (loadError || !profile) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-rose-200 bg-rose-50 p-6">
        <h3 className="text-sm font-semibold text-rose-900">
          Could not load Career Vault
        </h3>
        <p className="mt-1 text-xs text-rose-700">
          {loadError || "Local backend service is unreachable."}
        </p>
        <button
          type="button"
          onClick={() => void loadProfile()}
          className="mt-4 inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          <span>Retry</span>
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {/* Vault Overview Strip */}
      <div className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 bg-white px-5 py-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Verified Master Career Profile
          </h2>
          <p className="text-xs text-slate-500">
            Independent of individual resumes · {profile.summary.populated_sections} of{" "}
            {profile.summary.total_sections} sections populated
          </p>
        </div>

        <div className="flex items-center gap-3">
          <SaveStatusBadge status={saveStatus} message={saveMessage} />
          <button
            type="button"
            onClick={() => void loadProfile()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Reload</span>
          </button>
        </div>
      </div>

      {/* Left-Side Section Navigation + Right-Side Structured Editor */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <aside className="lg:col-span-4 xl:col-span-3">
          <nav
            aria-label="Career Vault Sections"
            className="space-y-1 rounded-xl border border-slate-200 bg-white p-2"
          >
            {VAULT_SECTIONS.map((sec) => {
              const Icon = sec.icon;
              const isActive = sec.id === activeSection;
              const badge = getBadgeContent(sec.id);
              return (
                <button
                  key={sec.id}
                  type="button"
                  onClick={() => selectSection(sec.id)}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium transition-colors ${
                    isActive
                      ? "bg-slate-900 text-white"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive ? "text-slate-200" : "text-slate-400"
                      }`}
                    />
                    <span className="truncate">{sec.label}</span>
                  </span>

                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium ${
                      isActive
                        ? "bg-slate-800 text-slate-200"
                        : badge.filled
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-slate-100 text-slate-500"
                    }`}
                  >
                    {badge.filled && badge.label === "Saved" ? (
                      <Check className="h-2.5 w-2.5" />
                    ) : null}
                    <span>{badge.label}</span>
                  </span>
                </button>
              );
            })}
          </nav>
        </aside>

        <section className="lg:col-span-8 xl:col-span-9">
          <div className="rounded-xl border border-slate-200 bg-white p-6">
            {pendingExternalSync ? (
              <div
                role="alert"
                className="mb-4 flex flex-col justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 sm:flex-row sm:items-center"
              >
                <div>
                  <span className="font-semibold">External update available.</span>{" "}
                  Career Vault was updated in the background while you have unsaved edits.
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      void loadProfile(undefined, { silent: true });
                    }}
                    className="rounded-md bg-amber-700 px-3 py-1.5 font-medium text-white hover:bg-amber-800"
                  >
                    Reload External Changes
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingExternalSync(false)}
                    className="rounded-md border border-amber-300 bg-white px-2.5 py-1.5 font-medium text-amber-800 hover:bg-amber-100"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            ) : null}
            <div className="mb-6 flex flex-col justify-between gap-2 border-b border-slate-100 pb-4 sm:flex-row sm:items-center">
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  {currentMeta.label}
                </h3>
                <p className="text-xs text-slate-500">{currentMeta.description}</p>
              </div>
              <SaveStatusBadge status={saveStatus} message={saveMessage} />
            </div>

            {activeSection === "personal_info" ? (
              <PersonalInfoEditor
                value={profile.personal_info}
                onSaved={(record) =>
                  updateProfileSlice((prev) => ({ ...prev, personal_info: record }))
                }
                onDeleted={() =>
                  updateProfileSlice((prev) => ({ ...prev, personal_info: null }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "professional_summary" ? (
              <ProfessionalSummaryEditor
                value={profile.professional_summary}
                onSaved={(record) =>
                  updateProfileSlice((prev) => ({
                    ...prev,
                    professional_summary: record,
                  }))
                }
                onDeleted={() =>
                  updateProfileSlice((prev) => ({
                    ...prev,
                    professional_summary: null,
                  }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "employment_history" ? (
              <EmploymentSection
                items={profile.employment_history}
                onChange={(items) =>
                  updateProfileSlice((prev) => ({
                    ...prev,
                    employment_history: items,
                  }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "education" ? (
              <EducationSection
                items={profile.education}
                onChange={(items) =>
                  updateProfileSlice((prev) => ({ ...prev, education: items }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "technical_skills" ? (
              <TechnicalSkillsSection
                items={profile.technical_skills}
                onChange={(items) =>
                  updateProfileSlice((prev) => ({ ...prev, technical_skills: items }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "soft_skills" ? (
              <SoftSkillsSection
                items={profile.soft_skills}
                onChange={(items) =>
                  updateProfileSlice((prev) => ({ ...prev, soft_skills: items }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "projects" ? (
              <ProjectsSection
                items={profile.projects}
                onChange={(items) =>
                  updateProfileSlice((prev) => ({ ...prev, projects: items }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "certifications" ? (
              <CertificationsSection
                items={profile.certifications}
                onChange={(items) =>
                  updateProfileSlice((prev) => ({ ...prev, certifications: items }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "languages" ? (
              <LanguagesSection
                items={profile.languages}
                onChange={(items) =>
                  updateProfileSlice((prev) => ({ ...prev, languages: items }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : activeSection === "achievements" ? (
              <AchievementsSection
                items={profile.achievements}
                onChange={(items) =>
                  updateProfileSlice((prev) => ({ ...prev, achievements: items }))
                }
                onStatusChange={handleStatusChange}
              />
            ) : (
              <AdditionalInfoEditor
                value={profile.additional_info}
                onSaved={(record) =>
                  updateProfileSlice((prev) => ({ ...prev, additional_info: record }))
                }
                onDeleted={() =>
                  updateProfileSlice((prev) => ({ ...prev, additional_info: null }))
                }
                onStatusChange={handleStatusChange}
              />
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
