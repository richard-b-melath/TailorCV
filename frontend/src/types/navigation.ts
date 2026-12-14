export type NavSectionId =
  | "dashboard"
  | "application-projects"
  | "resume-builder"
  | "my-resumes"
  | "career-vault"
  | "asset-library"
  | "templates"
  | "cover-letter-studio"
  | "settings";

export interface NavItem {
  id: NavSectionId;
  label: string;
  description: string;
}

export const NAV_ITEMS: NavItem[] = [
  {
    id: "dashboard",
    label: "Dashboard",
    description: "Workspace overview and recent activity",
  },
  {
    id: "application-projects",
    label: "Application Projects",
    description: "Target job folders, notes, linked resumes, cover letters, and exports",
  },
  {
    id: "resume-builder",
    label: "Resume Builder",
    description: "Structured German and European CV workspace",
  },
  {
    id: "my-resumes",
    label: "My Resumes",
    description: "Saved resumes and version history",
  },
  {
    id: "career-vault",
    label: "Career Vault",
    description: "Master career profile, roles, and credentials",
  },
  {
    id: "asset-library",
    label: "Asset Library",
    description: "Photos, certificates, and supporting files",
  },
  {
    id: "templates",
    label: "Templates",
    description: "DIN-inspired and European layout presets",
  },
  {
    id: "cover-letter-studio",
    label: "Cover Letter Studio",
    description: "Targeted Anschreiben and motivation letters",
  },
  {
    id: "settings",
    label: "Settings",
    description: "Local storage, service status, and preferences",
  },
];
