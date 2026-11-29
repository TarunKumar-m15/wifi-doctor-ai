import axios from "axios";

import type {
  AgentHealthResponse,
  AppSettings,
  DiagnosticSession,
  InterfaceInventoryResponse,
  NetworkTelemetry,
  PacketAnalysisReport,
  PacketCaptureStatusResponse,
  PacketInterfacesResponse,
  SimulationScenario,
  TSharkStatusInfo,
} from "../types/diagnostics";
import { runBrowserSimulationFixture } from "./simulationFallback";

/**
 * Reject HTML SPA fallback documents or malformed non-JSON payloads before updating React state.
 */
export function assertJsonObject<T extends object>(
  data: unknown,
  requiredField: keyof T & string,
  endpoint: string,
): T {
  if (!data || typeof data !== "object" || Array.isArray(data) || !(requiredField in data)) {
    throw new Error(`Invalid JSON payload returned from ${endpoint}.`);
  }
  return data as T;
}

export function createLocalAgentClient(baseURL: string) {
  return axios.create({
    baseURL: baseURL.replace(/\/+$/, ""),
    timeout: 22000,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
  });
}

export async function fetchAgentHealth(baseUrl: string): Promise<AgentHealthResponse> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.get<AgentHealthResponse>("/api/v1/health", { timeout: 3500 });
  return assertJsonObject<AgentHealthResponse>(data, "status", "/api/v1/health");
}

export async function fetchCurrentNetwork(baseUrl: string): Promise<NetworkTelemetry> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.get<NetworkTelemetry>("/api/v1/network/current", { timeout: 8000 });
  return assertJsonObject<NetworkTelemetry>(data, "collection_status", "/api/v1/network/current");
}

export async function fetchNetworkInterfaces(
  baseUrl: string,
): Promise<InterfaceInventoryResponse> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.get<InterfaceInventoryResponse>("/api/v1/network/interfaces", {
    timeout: 8000,
  });
  return assertJsonObject<InterfaceInventoryResponse>(
    data,
    "wifi_interfaces",
    "/api/v1/network/interfaces",
  );
}

export async function runLiveDiagnostics(settings: AppSettings): Promise<DiagnosticSession> {
  const client = createLocalAgentClient(settings.localAgentUrl);
  const { data } = await client.post<DiagnosticSession>("/api/v1/diagnostics/run", {
    ping_count: settings.pingCount,
    ping_target: settings.pingTarget,
    dns_domain: settings.dnsDomain,
  });
  return assertJsonObject<DiagnosticSession>(data, "session_id", "/api/v1/diagnostics/run");
}

export async function runSimulationDiagnostic(
  baseUrl: string,
  scenario: SimulationScenario,
): Promise<{ session: DiagnosticSession; source: "local_agent" | "browser_fallback" }> {
  try {
    const client = createLocalAgentClient(baseUrl);
    const { data } = await client.post<DiagnosticSession>(
      "/api/v1/diagnostics/simulate",
      { scenario },
      { timeout: 4000 },
    );
    return {
      session: assertJsonObject<DiagnosticSession>(
        data,
        "session_id",
        "/api/v1/diagnostics/simulate",
      ),
      source: "local_agent",
    };
  } catch {
    return {
      session: runBrowserSimulationFixture(scenario),
      source: "browser_fallback",
    };
  }
}

export function describeAxiosError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    if (err.response?.data && typeof err.response.data === "object") {
      const detail = (err.response.data as { detail?: unknown }).detail;
      if (typeof detail === "string") return detail;
    }
    if (err.code === "ECONNABORTED") {
      return "Request timed out while waiting for response.";
    }
    if (!err.response) {
      return "Connection refused or blocked by browser CORS/Private Network policy.";
    }
    return `HTTP ${err.response.status}: ${err.message}`;
  }
  if (err instanceof Error) return err.message;
  return "Unexpected network error.";
}

export async function fetchTSharkVersion(baseUrl: string): Promise<TSharkStatusInfo> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.get<TSharkStatusInfo>("/api/v1/packet/tshark/version", {
    timeout: 8000,
  });
  return data;
}

export async function fetchPacketInterfaces(
  baseUrl: string,
): Promise<PacketInterfacesResponse> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.get<PacketInterfacesResponse>("/api/v1/packet/interfaces", {
    timeout: 8000,
  });
  return data;
}

export async function fetchPacketCaptureStatus(
  baseUrl: string,
): Promise<PacketCaptureStatusResponse> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.get<PacketCaptureStatusResponse>("/api/v1/packet/status", {
    timeout: 5000,
  });
  return data;
}

export async function startPacketCapture(
  baseUrl: string,
  payload: {
    interface_id: string;
    duration_seconds: number;
    max_packets: number;
    user_consent: boolean;
  },
): Promise<PacketCaptureStatusResponse> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.post<PacketCaptureStatusResponse>(
    "/api/v1/packet/capture/start",
    payload,
    { timeout: 10000 },
  );
  return data;
}

export async function stopPacketCapture(
  baseUrl: string,
): Promise<PacketCaptureStatusResponse> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.post<PacketCaptureStatusResponse>(
    "/api/v1/packet/capture/stop",
    {},
    { timeout: 10000 },
  );
  return data;
}

export async function analyzeCaptureById(
  baseUrl: string,
  captureId: string,
): Promise<PacketAnalysisReport> {
  const client = createLocalAgentClient(baseUrl);
  const { data } = await client.post<PacketAnalysisReport>(
    "/api/v1/packet/analyze",
    { capture_id: captureId },
    { timeout: 30000 },
  );
  return data;
}

export async function uploadPcapForAnalysis(
  baseUrl: string,
  file: File,
): Promise<PacketAnalysisReport> {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await axios.post<PacketAnalysisReport>(
    `${baseUrl.replace(/\/+$/, "")}/api/v1/packet/analyze/upload`,
    formData,
    { timeout: 30000 },
  );
  return data;
}
