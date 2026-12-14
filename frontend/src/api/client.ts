import { isTauri } from "@tauri-apps/api/core";
import type { DownloadExportResult } from "./types";

const defaultBaseUrl = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

let activeApiBaseUrl = defaultBaseUrl;
let activeIpcToken: string | null =
  (import.meta.env.VITE_IPC_TOKEN || "").trim() || null;

export function getApiBaseUrl(): string {
  return activeApiBaseUrl;
}

export function setApiBaseUrl(url: string): void {
  const cleaned = url.trim().replace(/\/+$/, "");
  if (cleaned) {
    activeApiBaseUrl = cleaned;
  }
}

export function getIpcToken(): string | null {
  return activeIpcToken;
}

export function setIpcToken(token: string | null | undefined): void {
  const cleaned = token?.trim();
  activeIpcToken = cleaned ? cleaned : null;
}

export function buildAuthHeaders(): Record<string, string> {
  const headers: Record<string, string> = {
    "X-TailorCV-Client": "ui",
  };
  if (activeIpcToken) {
    headers["X-TailorCV-Token"] = activeIpcToken;
  }
  return headers;
}

export type FieldErrors = Record<string, string>;

export class ApiError extends Error {
  status: number;
  fieldErrors: FieldErrors;
  data?: unknown;

  constructor(
    message: string,
    status: number,
    fieldErrors: FieldErrors = {},
    data?: unknown
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fieldErrors = fieldErrors;
    this.data = data;
  }
}

interface ValidationDetailItem {
  loc?: Array<string | number>;
  msg?: string;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let message = `Request failed with status ${response.status}`;
  const fieldErrors: FieldErrors = {};
  let parsedBody: unknown = undefined;

  try {
    const body = (await response.json()) as {
      detail?: string | ValidationDetailItem[];
    };
    parsedBody = body;
    if (typeof body.detail === "string") {
      message = body.detail;
    } else if (Array.isArray(body.detail)) {
      const messages: string[] = [];
      for (const item of body.detail) {
        const cleanMsg = (item.msg || "Invalid value").replace(/^Value error,\s*/i, "");
        messages.push(cleanMsg);
        if (Array.isArray(item.loc) && item.loc.length > 0) {
          const fieldKey = String(item.loc[item.loc.length - 1]);
          if (fieldKey !== "body") {
            fieldErrors[fieldKey] = cleanMsg;
          }
        }
      }
      if (messages.length > 0) {
        message = messages.join(" ");
      }
    }
  } catch {
    // Non-JSON response; keep default status message.
  }

  return new ApiError(message, response.status, fieldErrors, parsedBody);
}

async function apiRequest<T>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
  signal?: AbortSignal
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...buildAuthHeaders(),
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${activeApiBaseUrl}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  return (await response.json()) as T;
}

export function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return apiRequest<T>("GET", path, undefined, signal);
}

export function apiPost<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return apiRequest<T>("POST", path, body, signal);
}

export function apiPut<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return apiRequest<T>("PUT", path, body, signal);
}

export function apiPatch<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return apiRequest<T>("PATCH", path, body, signal);
}

export function apiDelete<T>(path: string, signal?: AbortSignal): Promise<T> {
  return apiRequest<T>("DELETE", path, undefined, signal);
}

export async function apiUpload<T>(
  path: string,
  formData: FormData,
  signal?: AbortSignal
): Promise<T> {
  const response = await fetch(`${activeApiBaseUrl}${path}`, {
    method: "POST",
    headers: { Accept: "application/json", ...buildAuthHeaders() },
    body: formData,
    signal,
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  return (await response.json()) as T;
}

function decodeExportHeader(value: string | null): string | null {
  if (!value) return null;
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

export async function apiDownloadFile(
  method: "GET" | "POST",
  path: string,
  fallbackFilename: string
): Promise<DownloadExportResult> {
  const response = await fetch(`${activeApiBaseUrl}${path}`, {
    method,
    headers: buildAuthHeaders(),
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = /filename="([^"]+)"/i.exec(disposition);
  const filename = match?.[1] || fallbackFilename;
  const exportId = response.headers.get("X-TailorCV-Export-Id");
  const savedPath = decodeExportHeader(
    response.headers.get("X-TailorCV-Export-Path")
  );
  const folderPath = decodeExportHeader(
    response.headers.get("X-TailorCV-Export-Folder")
  );

  // In the desktop runtime, document exports are written directly into the
  // configured timestamped folder; skip browser download prompt when savedPath is present.
  if (!isTauri() || !savedPath) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  }

  return { filename, size: blob.size, exportId, savedPath, folderPath };
}

export async function fetchAuthenticatedBlobUrl(
  path: string,
  signal?: AbortSignal
): Promise<string> {
  const response = await fetch(`${activeApiBaseUrl}${path}`, {
    method: "GET",
    headers: buildAuthHeaders(),
    signal,
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}
