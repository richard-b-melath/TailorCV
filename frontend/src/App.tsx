import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchCareerVaultSummary } from "./api/careerVault";
import { getDesktopRuntimeInfo, restartDesktopBackend } from "./api/desktop";
import { subscribeToChangeEvents } from "./api/events";
import { fetchHealth, fetchRecentDocuments, fetchSystemInfo } from "./api/system";
import type {
  CareerVaultSummary,
  ChangeEventPayload,
  DesktopRuntimeInfo,
  DocumentSummary,
  HealthResponse,
  SystemInfoResponse,
} from "./api/types";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { ApplicationProjectsPage } from "./pages/ApplicationProjectsPage";
import { AssetLibraryPage } from "./pages/AssetLibraryPage";
import { CareerVaultPage } from "./pages/CareerVaultPage";
import { CoverLetterStudioPage } from "./pages/CoverLetterStudioPage";
import { DashboardPage } from "./pages/DashboardPage";
import { MyResumesPage } from "./pages/MyResumesPage";
import { ResumeBuilderPage } from "./pages/ResumeBuilderPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TemplatesPage } from "./pages/TemplatesPage";
import { NAV_ITEMS, type NavSectionId } from "./types/navigation";

export function App() {
  const [activeSection, setActiveSection] = useState<NavSectionId>("dashboard");
  const [selectedResumeId, setSelectedResumeId] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [systemInfo, setSystemInfo] = useState<SystemInfoResponse | null>(null);
  const [recentDocuments, setRecentDocuments] = useState<DocumentSummary[]>([]);
  const [vaultSummary, setVaultSummary] = useState<CareerVaultSummary | null>(null);
  const [desktopInfo, setDesktopInfo] = useState<DesktopRuntimeInfo | null>(null);
  const [isLoadingStatus, setIsLoadingStatus] = useState<boolean>(true);
  const [isLoadingDocuments, setIsLoadingDocuments] = useState<boolean>(true);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [lastChangeEvent, setLastChangeEvent] = useState<ChangeEventPayload | null>(null);
  const [syncNonces, setSyncNonces] = useState({
    career_vault: 0,
    application_project: 0,
    resume: 0,
    cover_letter: 0,
    template: 0,
    asset: 0,
  });

  const loadWorkspaceData = useCallback(async (signal?: AbortSignal) => {
    setIsLoadingStatus(true);
    setIsLoadingDocuments(true);
    setBackendError(null);

    try {
      const runtime = await getDesktopRuntimeInfo();
      if (signal?.aborted) return;
      setDesktopInfo(runtime);

      let lastErr: unknown = null;
      const maxAttempts = runtime.is_tauri ? 12 : 2;
      for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
        if (signal?.aborted) return;
        try {
          const [healthData, infoData, docsData, vaultSummaryData] = await Promise.all([
            fetchHealth(signal),
            fetchSystemInfo(signal),
            fetchRecentDocuments(10, signal),
            fetchCareerVaultSummary(signal),
          ]);
          if (signal?.aborted) return;
          setHealth(healthData);
          setSystemInfo(infoData);
          setRecentDocuments(docsData.items);
          setVaultSummary(vaultSummaryData);
          const refreshedRuntime = await getDesktopRuntimeInfo();
          if (!signal?.aborted) setDesktopInfo(refreshedRuntime);
          return;
        } catch (err) {
          lastErr = err;
          if (!runtime.is_tauri || attempt === maxAttempts - 1) break;
          await new Promise((resolve) => window.setTimeout(resolve, 600));
        }
      }
      throw lastErr instanceof Error
        ? lastErr
        : new Error("Failed to connect to local service");
    } catch (err) {
      if (signal?.aborted) return;
      const message =
        err instanceof Error ? err.message : "Failed to connect to local service";
      setBackendError(message);
      setHealth(null);
      setSystemInfo(null);
      setRecentDocuments([]);
      setVaultSummary(null);
    } finally {
      if (!signal?.aborted) {
        setIsLoadingStatus(false);
        setIsLoadingDocuments(false);
      }
    }
  }, []);

  const handleRestartBackend = useCallback(async () => {
    setIsLoadingStatus(true);
    setBackendError(null);
    try {
      const runtime = await restartDesktopBackend();
      setDesktopInfo(runtime);
      await loadWorkspaceData();
    } catch (err) {
      setBackendError(
        err instanceof Error ? err.message : "Failed to restart local service"
      );
      setIsLoadingStatus(false);
    }
  }, [loadWorkspaceData]);

  const refreshRecentDocuments = useCallback(() => {
    void fetchRecentDocuments(10)
      .then((res) => setRecentDocuments(res.items))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadWorkspaceData(controller.signal);
    return () => controller.abort();
  }, [loadWorkspaceData]);

  // Authenticated SSE subscription for external/MCP modifications
  useEffect(() => {
    if (!health) return;
    const controller = new AbortController();
    void subscribeToChangeEvents({
      signal: controller.signal,
      onEvent: (event) => {
        setLastChangeEvent(event);
        if (event.topic in syncNonces) {
          setSyncNonces((prev) => ({
            ...prev,
            [event.topic]: prev[event.topic as keyof typeof prev] + 1,
          }));
        }
        if (event.topic === "resume" || event.topic === "cover_letter") {
          refreshRecentDocuments();
        }
        if (event.topic === "career_vault") {
          void fetchCareerVaultSummary()
            .then((summary) => setVaultSummary(summary))
            .catch(() => undefined);
        }
      },
    });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [health?.status, desktopInfo?.api_base_url, refreshRecentDocuments]);

  const currentNav = useMemo(
    () => NAV_ITEMS.find((item) => item.id === activeSection) ?? NAV_ITEMS[0],
    [activeSection]
  );

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-slate-50 text-slate-900">
      <Sidebar
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        health={health}
        backendError={backendError}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          currentNav={currentNav}
          health={health}
          isLoadingStatus={isLoadingStatus}
          onRefreshStatus={() => void loadWorkspaceData()}
          onNavigate={setActiveSection}
          isTauriRuntime={Boolean(desktopInfo?.is_tauri)}
        />

        <main className="flex-1 overflow-y-auto px-6 py-8">
          {activeSection === "dashboard" ? (
            <DashboardPage
              health={health}
              backendError={backendError}
              recentDocuments={recentDocuments}
              vaultSummary={vaultSummary}
              isLoadingDocuments={isLoadingDocuments}
              onNavigate={setActiveSection}
            />
          ) : activeSection === "application-projects" ? (
            <ApplicationProjectsPage
              onOpenResume={(id) => {
                setSelectedResumeId(id);
                setActiveSection("resume-builder");
              }}
              onNavigate={setActiveSection}
              syncNonce={syncNonces.application_project}
            />
          ) : activeSection === "resume-builder" ? (
            <ResumeBuilderPage
              selectedResumeId={selectedResumeId}
              onSelectResumeId={setSelectedResumeId}
              onDocumentsChanged={refreshRecentDocuments}
              onNavigate={setActiveSection}
              lastChangeEvent={lastChangeEvent}
            />
          ) : activeSection === "my-resumes" ? (
            <MyResumesPage
              onOpenResume={(id) => {
                setSelectedResumeId(id);
                setActiveSection("resume-builder");
              }}
              onDocumentsChanged={refreshRecentDocuments}
              onNavigate={setActiveSection}
              syncNonce={syncNonces.resume}
            />
          ) : activeSection === "career-vault" ? (
            <CareerVaultPage
              onSummaryChange={setVaultSummary}
              syncNonce={syncNonces.career_vault}
            />
          ) : activeSection === "asset-library" ? (
            <AssetLibraryPage syncNonce={syncNonces.asset} />
          ) : activeSection === "cover-letter-studio" ? (
            <CoverLetterStudioPage syncNonce={syncNonces.cover_letter} />
          ) : activeSection === "templates" ? (
            <TemplatesPage syncNonce={syncNonces.template} />
          ) : (
            <SettingsPage
              health={health}
              systemInfo={systemInfo}
              desktopInfo={desktopInfo}
              backendError={backendError}
              onRefresh={() => void loadWorkspaceData()}
              onRestartBackend={() => void handleRestartBackend()}
            />
          )}
        </main>
      </div>
    </div>
  );
}

export default App;
