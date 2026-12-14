import {
  apiDelete,
  apiDownloadFile,
  apiGet,
  apiPatch,
  apiPost,
  apiPut,
  getApiBaseUrl,
} from "./client";
import type {
  DeleteResponse,
  ExportHistoryItem,
  PageConfiguration,
  RenderedResumePreview,
  RestoreVersionResponse,
  ResumeDocument,
  ResumeSummaryItem,
  ResumeTemplateOptions,
  ResumeVersionSummary,
  TemplateConfig,
} from "./types";

export interface CreateResumePayload {
  title: string;
  template: string;
  language: string;
  target_role?: string;
  target_company?: string;
  seed_from_vault?: boolean;
}

export interface UpdateResumePayload {
  title?: string;
  template?: string;
  language?: string;
  target_role?: string;
  target_company?: string;
  status?: "draft" | "ready" | "archived";
  notes?: string;
}

export function listResumes(signal?: AbortSignal): Promise<ResumeSummaryItem[]> {
  return apiGet<ResumeSummaryItem[]>("/api/resumes", signal);
}

export function createResume(
  payload: CreateResumePayload
): Promise<ResumeDocument> {
  return apiPost<ResumeDocument>("/api/resumes", payload);
}

export function getResume(
  resumeId: string,
  signal?: AbortSignal
): Promise<ResumeDocument> {
  return apiGet<ResumeDocument>(`/api/resumes/${resumeId}`, signal);
}

export function updateResume(
  resumeId: string,
  payload: UpdateResumePayload
): Promise<ResumeDocument> {
  return apiPatch<ResumeDocument>(`/api/resumes/${resumeId}`, payload);
}

export function deleteResume(resumeId: string): Promise<DeleteResponse> {
  return apiDelete<DeleteResponse>(`/api/resumes/${resumeId}`);
}

export function duplicateResume(
  resumeId: string,
  title?: string
): Promise<ResumeDocument> {
  return apiPost<ResumeDocument>(
    `/api/resumes/${resumeId}/duplicate`,
    title ? { title } : {}
  );
}

export function updateResumePageConfig(
  resumeId: string,
  pageConfig: PageConfiguration
): Promise<ResumeDocument> {
  return apiPut<ResumeDocument>(`/api/resumes/${resumeId}/page-config`, pageConfig);
}

export function updateResumeTemplateOptions(
  resumeId: string,
  options: ResumeTemplateOptions
): Promise<ResumeDocument> {
  return apiPut<ResumeDocument>(`/api/resumes/${resumeId}/template-options`, options);
}

export function updateResumeSection(
  resumeId: string,
  sectionId: string,
  patch: { title?: string; visible?: boolean }
): Promise<ResumeDocument> {
  return apiPatch<ResumeDocument>(
    `/api/resumes/${resumeId}/sections/${sectionId}`,
    patch
  );
}

export function reorderResumeSections(
  resumeId: string,
  sectionIds: string[]
): Promise<ResumeDocument> {
  return apiPut<ResumeDocument>(`/api/resumes/${resumeId}/sections/reorder`, {
    section_ids: sectionIds,
  });
}

export function replaceResumeDocument(
  resumeId: string,
  document: ResumeDocument,
  saveMode: "manual" | "autosave" = "manual",
  expectedVersion: number | null = document.document_version
): Promise<ResumeDocument> {
  const params = new URLSearchParams({ save_mode: saveMode });
  if (expectedVersion !== null) {
    params.set("expected_version", String(expectedVersion));
  }
  return apiPut<ResumeDocument>(
    `/api/resumes/${resumeId}/document?${params.toString()}`,
    document
  );
}

export function listResumeVersions(
  resumeId: string,
  signal?: AbortSignal
): Promise<ResumeVersionSummary[]> {
  return apiGet<ResumeVersionSummary[]>(`/api/resumes/${resumeId}/versions`, signal);
}

export function restoreResumeVersion(
  resumeId: string,
  versionId: string
): Promise<RestoreVersionResponse> {
  return apiPost<RestoreVersionResponse>(
    `/api/resumes/${resumeId}/versions/${versionId}/restore`,
    {}
  );
}

export function listResumeExports(
  resumeId: string,
  signal?: AbortSignal
): Promise<ExportHistoryItem[]> {
  return apiGet<ExportHistoryItem[]>(`/api/resumes/${resumeId}/exports`, signal);
}

export function downloadResumePdf(
  resumeId: string,
  fallbackName = "resume.pdf",
  templateOverride?: string
): Promise<import("./types").DownloadExportResult> {
  const qs = templateOverride ? `?template=${encodeURIComponent(templateOverride)}` : "";
  return apiDownloadFile(
    "POST",
    `/api/resumes/${resumeId}/export/pdf${qs}`,
    fallbackName
  );
}

export function downloadResumeDocx(
  resumeId: string,
  fallbackName = "resume.docx",
  templateOverride?: string
): Promise<import("./types").DownloadExportResult> {
  const qs = templateOverride ? `?template=${encodeURIComponent(templateOverride)}` : "";
  return apiDownloadFile(
    "POST",
    `/api/resumes/${resumeId}/export/docx${qs}`,
    fallbackName
  );
}

export function exportDownloadUrl(exportId: string): string {
  return `${getApiBaseUrl()}/api/exports/${encodeURIComponent(exportId)}/file`;
}

export function duplicateResumeBlock(
  resumeId: string,
  sectionId: string,
  elementId: string
): Promise<ResumeDocument> {
  return apiPost<ResumeDocument>(
    `/api/resumes/${resumeId}/sections/${sectionId}/blocks/${elementId}/duplicate`,
    {}
  );
}

export function fetchResumePreview(
  resumeId: string,
  templateOverride?: string,
  signal?: AbortSignal
): Promise<RenderedResumePreview> {
  const query = templateOverride
    ? `?template=${encodeURIComponent(templateOverride)}`
    : "";
  return apiGet<RenderedResumePreview>(
    `/api/resumes/${resumeId}/preview${query}`,
    signal
  );
}

export function renderAdHocPreview(
  document: ResumeDocument,
  templateConfig?: TemplateConfig,
  signal?: AbortSignal
): Promise<RenderedResumePreview> {
  return apiPost<RenderedResumePreview>(
    "/api/resumes/render-preview",
    {
      document,
      template_config: templateConfig ?? null,
    },
    signal
  );
}
