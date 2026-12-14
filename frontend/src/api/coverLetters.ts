import {
  apiDelete,
  apiDownloadFile,
  apiGet,
  apiPatch,
  apiPost,
} from "./client";
import type {
  CoverLetterFormatting,
  CoverLetterRead,
  CoverLetterRenderedPreview,
  DeleteResponse,
  DownloadExportResult,
} from "./types";

export interface CoverLetterCreatePayload {
  title: string;
  language: string;
  company?: string;
  recipient?: string;
  position?: string;
  date?: string;
  subject?: string;
  greeting?: string;
  introduction?: string;
  body?: string;
  closing?: string;
  signature_name?: string;
  signature_place?: string;
  signature_asset_id?: string | null;
  linked_resume_id?: string | null;
  project_id?: string | null;
  formatting?: CoverLetterFormatting;
  sender_name?: string;
  sender_email?: string;
  sender_phone?: string;
  sender_address?: string;
  status?: "draft" | "ready";
  prefill_from_vault?: boolean;
}

export type CoverLetterUpdatePayload = Partial<
  Omit<CoverLetterCreatePayload, "prefill_from_vault">
>;

export function listCoverLetters(signal?: AbortSignal): Promise<CoverLetterRead[]> {
  return apiGet<CoverLetterRead[]>("/api/cover-letters", signal);
}

export function createCoverLetter(
  payload: CoverLetterCreatePayload
): Promise<CoverLetterRead> {
  return apiPost<CoverLetterRead>("/api/cover-letters", payload);
}

export function updateCoverLetter(
  id: string,
  payload: CoverLetterUpdatePayload
): Promise<CoverLetterRead> {
  return apiPatch<CoverLetterRead>(`/api/cover-letters/${encodeURIComponent(id)}`, payload);
}

export function deleteCoverLetter(id: string): Promise<DeleteResponse> {
  return apiDelete<DeleteResponse>(`/api/cover-letters/${encodeURIComponent(id)}`);
}

export function fetchCoverLetterPreview(
  id: string,
  signal?: AbortSignal
): Promise<CoverLetterRenderedPreview> {
  return apiGet<CoverLetterRenderedPreview>(
    `/api/cover-letters/${encodeURIComponent(id)}/preview`,
    signal
  );
}

export function downloadCoverLetterPdf(
  id: string,
  fallbackName = "cover-letter.pdf"
): Promise<DownloadExportResult> {
  return apiDownloadFile(
    "POST",
    `/api/cover-letters/${encodeURIComponent(id)}/export/pdf`,
    fallbackName
  );
}

export function downloadCoverLetterDocx(
  id: string,
  fallbackName = "cover-letter.docx"
): Promise<DownloadExportResult> {
  return apiDownloadFile(
    "POST",
    `/api/cover-letters/${encodeURIComponent(id)}/export/docx`,
    fallbackName
  );
}
