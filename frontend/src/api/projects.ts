import { apiDelete, apiGet, apiPatch, apiPost } from "./client";
import type {
  ApplicationProjectCreate,
  ApplicationProjectDocumentsResponse,
  ApplicationProjectExportPackageResponse,
  ApplicationProjectRead,
  ApplicationProjectStatus,
  ApplicationProjectUpdate,
  DeleteResponse,
  ExportHistoryItem,
} from "./types";

export function listProjects(
  options?: { includeArchived?: boolean; status?: ApplicationProjectStatus },
  signal?: AbortSignal
): Promise<ApplicationProjectRead[]> {
  const params = new URLSearchParams();
  if (options?.includeArchived === false) {
    params.set("include_archived", "false");
  }
  if (options?.status) {
    params.set("status", options.status);
  }
  const qs = params.toString();
  return apiGet<ApplicationProjectRead[]>(
    qs ? `/api/projects?${qs}` : "/api/projects",
    signal
  );
}

export function getProject(
  projectId: string,
  signal?: AbortSignal
): Promise<ApplicationProjectRead> {
  return apiGet<ApplicationProjectRead>(`/api/projects/${projectId}`, signal);
}

export function createProject(
  payload: ApplicationProjectCreate
): Promise<ApplicationProjectRead> {
  return apiPost<ApplicationProjectRead>("/api/projects", payload);
}

export function updateProject(
  projectId: string,
  payload: ApplicationProjectUpdate
): Promise<ApplicationProjectRead> {
  return apiPatch<ApplicationProjectRead>(`/api/projects/${projectId}`, payload);
}

export function renameProject(
  projectId: string,
  name: string,
  updateFolderSlug = true
): Promise<ApplicationProjectRead> {
  return apiPost<ApplicationProjectRead>(`/api/projects/${projectId}/rename`, {
    name,
    update_folder_slug: updateFolderSlug,
  });
}

export function archiveProject(projectId: string): Promise<ApplicationProjectRead> {
  return apiPost<ApplicationProjectRead>(`/api/projects/${projectId}/archive`, {});
}

export function deleteProject(projectId: string): Promise<DeleteResponse> {
  return apiDelete<DeleteResponse>(`/api/projects/${projectId}`);
}

export function listProjectDocuments(
  projectId: string,
  signal?: AbortSignal
): Promise<ApplicationProjectDocumentsResponse> {
  return apiGet<ApplicationProjectDocumentsResponse>(
    `/api/projects/${projectId}/documents`,
    signal
  );
}

export function associateResumeWithProject(
  projectId: string,
  resumeId: string
): Promise<ApplicationProjectDocumentsResponse> {
  return apiPost<ApplicationProjectDocumentsResponse>(
    `/api/projects/${projectId}/resumes`,
    { document_id: resumeId }
  );
}

export function detachResumeFromProject(
  projectId: string,
  resumeId: string
): Promise<ApplicationProjectDocumentsResponse> {
  return apiDelete<ApplicationProjectDocumentsResponse>(
    `/api/projects/${projectId}/resumes/${resumeId}`
  );
}

export function associateCoverLetterWithProject(
  projectId: string,
  coverLetterId: string
): Promise<ApplicationProjectDocumentsResponse> {
  return apiPost<ApplicationProjectDocumentsResponse>(
    `/api/projects/${projectId}/cover-letters`,
    { document_id: coverLetterId }
  );
}

export function detachCoverLetterFromProject(
  projectId: string,
  coverLetterId: string
): Promise<ApplicationProjectDocumentsResponse> {
  return apiDelete<ApplicationProjectDocumentsResponse>(
    `/api/projects/${projectId}/cover-letters/${coverLetterId}`
  );
}

export function listProjectExports(
  projectId: string,
  signal?: AbortSignal
): Promise<ExportHistoryItem[]> {
  return apiGet<ExportHistoryItem[]>(`/api/projects/${projectId}/exports`, signal);
}

export function exportProjectPackage(
  projectId: string,
  payload?: {
    resume_id?: string | null;
    cover_letter_id?: string | null;
    include_pdf?: boolean;
    include_docx?: boolean;
    template_override?: string | null;
  }
): Promise<ApplicationProjectExportPackageResponse> {
  return apiPost<ApplicationProjectExportPackageResponse>(
    `/api/projects/${projectId}/export-package`,
    payload ?? {}
  );
}
