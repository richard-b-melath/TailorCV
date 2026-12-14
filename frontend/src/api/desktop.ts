import { invoke, isTauri } from "@tauri-apps/api/core";
import { getApiBaseUrl, setApiBaseUrl, setIpcToken } from "./client";
import type { DesktopRuntimeInfo } from "./types";

export async function getDesktopRuntimeInfo(): Promise<DesktopRuntimeInfo> {
  if (!isTauri()) {
    return {
      is_tauri: false,
      os: "web",
      arch: "browser",
      app_data_dir: null,
      api_base_url: getApiBaseUrl(),
      backend_status: "external",
      backend_pid: null,
      restart_count: 0,
      last_error: null,
    };
  }

  try {
    const info = await invoke<DesktopRuntimeInfo>("get_runtime_info");
    if (info.api_base_url) {
      setApiBaseUrl(info.api_base_url);
    }
    setIpcToken(info.ipc_token ?? null);
    return info;
  } catch {
    return {
      is_tauri: true,
      os: "desktop",
      arch: "unknown",
      app_data_dir: null,
      api_base_url: getApiBaseUrl(),
      backend_status: "unknown",
      backend_pid: null,
      restart_count: 0,
      last_error: null,
    };
  }
}

export async function restartDesktopBackend(): Promise<DesktopRuntimeInfo> {
  if (!isTauri()) {
    return getDesktopRuntimeInfo();
  }
  const info = await invoke<DesktopRuntimeInfo>("restart_backend");
  if (info.api_base_url) {
    setApiBaseUrl(info.api_base_url);
  }
  setIpcToken(info.ipc_token ?? null);
  return info;
}

export async function pickExportDirectory(
  initialDir?: string | null
): Promise<string | null> {
  if (!isTauri()) {
    return null;
  }
  return invoke<string | null>("pick_export_directory", {
    initialDir: initialDir ?? null,
  });
}
