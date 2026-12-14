import { apiDelete, apiGet, apiPost, apiPut } from "./client";
import type {
  DeleteResponse,
  TemplateConfig,
  TemplateCustomizationUpdate,
  TemplateDuplicatePayload,
  TemplateId,
} from "./types";

export function fetchTemplates(signal?: AbortSignal): Promise<TemplateConfig[]> {
  return apiGet<TemplateConfig[]>("/api/templates", signal);
}

export function fetchTemplate(
  templateId: TemplateId,
  signal?: AbortSignal
): Promise<TemplateConfig> {
  return apiGet<TemplateConfig>(`/api/templates/${templateId}`, signal);
}

export function saveTemplateConfig(
  templateId: TemplateId,
  update: TemplateCustomizationUpdate
): Promise<TemplateConfig> {
  return apiPut<TemplateConfig>(`/api/templates/${templateId}`, update);
}

export function duplicateTemplate(
  sourceTemplateId: TemplateId,
  payload: TemplateDuplicatePayload
): Promise<TemplateConfig> {
  return apiPost<TemplateConfig>(`/api/templates/${sourceTemplateId}/duplicate`, payload);
}

export function resetTemplateConfig(
  templateId: TemplateId
): Promise<TemplateConfig> {
  return apiPost<TemplateConfig>(`/api/templates/${templateId}/reset`, {});
}

export function deleteCustomTemplate(
  templateId: TemplateId
): Promise<DeleteResponse> {
  return apiDelete<DeleteResponse>(`/api/templates/${templateId}`);
}
