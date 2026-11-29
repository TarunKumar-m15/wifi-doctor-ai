import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchCloudHealth } from "../services/cloudBackendApi";
import {
  describeAxiosError,
  fetchAgentHealth,
  fetchCurrentNetwork,
  fetchNetworkInterfaces,
  runLiveDiagnostics,
  runSimulationDiagnostic,
} from "../services/localAgentApi";
import type {
  AgentHealthResponse,
  AppSettings,
  CloudHealthResponse,
  DiagnosticSession,
  InterfaceInventoryResponse,
  NetworkTelemetry,
  SimulationScenario,
} from "../types/diagnostics";
import {
  clearHistory,
  deleteHistorySession,
  detectLocalAnomalies,
  loadHistory,
  loadSettings,
  normalizeEndpointUrl,
  saveSessionToHistory,
  saveSettings,
} from "../utils/historyStorage";

export function useWifiDoctor() {
  const [settings, setSettings] = useState<AppSettings>(() => loadSettings());
  const [agentHealth, setAgentHealth] = useState<AgentHealthResponse | null>(null);
  const [agentOnline, setAgentOnline] = useState<boolean | null>(null);
  const [cloudHealth, setCloudHealth] = useState<CloudHealthResponse | null>(null);
  const [cloudOnline, setCloudOnline] = useState<boolean | null>(null);

  const [liveTelemetry, setLiveTelemetry] = useState<NetworkTelemetry | null>(null);
  const [inventory, setInventory] = useState<InterfaceInventoryResponse | null>(null);
  const [activeSession, setActiveSession] = useState<DiagnosticSession | null>(null);
  const [simulationOrigin, setSimulationOrigin] = useState<
    "local_agent" | "browser_fallback" | null
  >(null);

  const initialHistory = useMemo(() => loadHistory(), []);
  const [history, setHistory] = useState<DiagnosticSession[]>(initialHistory.sessions);
  const [historyCorrupted, setHistoryCorrupted] = useState<boolean>(
    initialHistory.recoveredFromCorruption,
  );

  const [isLoadingTelemetry, setIsLoadingTelemetry] = useState(false);
  const [isRunningDiagnosis, setIsRunningDiagnosis] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const refreshConnections = useCallback(
    async (cfg: AppSettings = settings) => {
      setIsLoadingTelemetry(true);
      setErrorMessage(null);
      try {
        const [health, telemetry, ifaceInv] = await Promise.all([
          fetchAgentHealth(cfg.localAgentUrl),
          fetchCurrentNetwork(cfg.localAgentUrl),
          fetchNetworkInterfaces(cfg.localAgentUrl),
        ]);
        setAgentHealth(health);
        setAgentOnline(true);
        setLiveTelemetry(telemetry);
        setInventory(ifaceInv);
      } catch (err) {
        setAgentHealth(null);
        setAgentOnline(false);
        setLiveTelemetry(null);
        setInventory(null);
        setErrorMessage(
          `Local diagnostic agent unreachable at ${cfg.localAgentUrl}: ${describeAxiosError(err)}`,
        );
      } finally {
        setIsLoadingTelemetry(false);
      }

      try {
        const cloud = await fetchCloudHealth(cfg.cloudApiUrl);
        setCloudHealth(cloud);
        setCloudOnline(true);
      } catch {
        setCloudHealth(null);
        setCloudOnline(false);
      }
    },
    [settings],
  );

  useEffect(() => {
    void refreshConnections(settings);
    // Run on initial mount and whenever URL settings change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings.localAgentUrl, settings.cloudApiUrl]);

  const startDiagnosis = useCallback(async () => {
    setIsRunningDiagnosis(true);
    setErrorMessage(null);
    try {
      const session = await runLiveDiagnostics(settings);
      setActiveSession(session);
      setLiveTelemetry(session.telemetry);
      setSimulationOrigin(null);
      setAgentOnline(true);
      setHistory(saveSessionToHistory(session));
    } catch (err) {
      setErrorMessage(`Diagnosis failed: ${describeAxiosError(err)}`);
    } finally {
      setIsRunningDiagnosis(false);
    }
  }, [settings]);

  const startSimulation = useCallback(
    async (scenario: SimulationScenario) => {
      setIsRunningDiagnosis(true);
      setErrorMessage(null);
      try {
        const { session, source } = await runSimulationDiagnostic(
          settings.localAgentUrl,
          scenario,
        );
        setActiveSession(session);
        setSimulationOrigin(source);
        setHistory(saveSessionToHistory(session));
      } catch (err) {
        setErrorMessage(`Simulation failed: ${describeAxiosError(err)}`);
      } finally {
        setIsRunningDiagnosis(false);
      }
    },
    [settings.localAgentUrl],
  );

  const updateSettings = useCallback((next: AppSettings) => {
    const normalized: AppSettings = {
      ...next,
      localAgentUrl: normalizeEndpointUrl(next.localAgentUrl, settings.localAgentUrl),
      cloudApiUrl: normalizeEndpointUrl(next.cloudApiUrl, settings.cloudApiUrl),
    };
    saveSettings(normalized);
    setSettings(normalized);
  }, [settings.cloudApiUrl, settings.localAgentUrl]);

  const removeHistoryItem = useCallback((sessionId: string) => {
    const updated = deleteHistorySession(sessionId);
    setHistory(updated);
  }, []);

  const clearAllHistory = useCallback(() => {
    setHistory(clearHistory());
  }, []);

  const anomalies = useMemo(() => {
    if (!activeSession) return [];
    return detectLocalAnomalies(activeSession, history);
  }, [activeSession, history]);

  const displayedTelemetry = activeSession ? activeSession.telemetry : liveTelemetry;

  return {
    settings,
    updateSettings,
    agentHealth,
    agentOnline,
    cloudHealth,
    cloudOnline,
    liveTelemetry,
    displayedTelemetry,
    inventory,
    activeSession,
    setActiveSession,
    simulationOrigin,
    history,
    historyCorrupted,
    dismissCorruptionNotice: () => setHistoryCorrupted(false),
    anomalies,
    isLoadingTelemetry,
    isRunningDiagnosis,
    errorMessage,
    refreshConnections,
    startDiagnosis,
    startSimulation,
    removeHistoryItem,
    clearAllHistory,
  };
}
