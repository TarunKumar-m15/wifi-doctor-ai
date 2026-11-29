import axios from "axios";

import type {
  AIDiagnosisResponse,
  AIExplainResponse,
  AIPacketExplainResponse,
  CloudHealthResponse,
  DiagnosticSession,
  PacketAnalysisReport,
  ReportGenerateResponse,
} from "../types/diagnostics";

export function createCloudBackendClient(baseURL: string) {
  return axios.create({
    baseURL: baseURL.replace(/\/+$/, ""),
    timeout: 20000,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
  });
}

export async function fetchCloudHealth(baseUrl: string): Promise<CloudHealthResponse> {
  const client = createCloudBackendClient(baseUrl);
  const { data } = await client.get<CloudHealthResponse>("/api/v1/health", { timeout: 5000 });
  return data;
}

export async function requestAIDiagnosis(
  baseUrl: string,
  session: DiagnosticSession,
  userQuestion?: string,
): Promise<AIDiagnosisResponse> {
  const client = createCloudBackendClient(baseUrl);
  const { data } = await client.post<AIDiagnosisResponse>("/api/v1/ai/diagnose", {
    session,
    user_question: userQuestion?.trim() || null,
  });
  return data;
}

export async function requestAIExplanation(
  baseUrl: string,
  topic: string,
  session?: DiagnosticSession | null,
): Promise<AIExplainResponse> {
  const client = createCloudBackendClient(baseUrl);
  const { data } = await client.post<AIExplainResponse>("/api/v1/ai/explain", {
    topic,
    session: session ?? null,
  });
  return data;
}

export async function requestCloudReport(
  baseUrl: string,
  session: DiagnosticSession,
  aiDiagnosis?: AIDiagnosisResponse | null,
): Promise<ReportGenerateResponse> {
  const client = createCloudBackendClient(baseUrl);
  const { data } = await client.post<ReportGenerateResponse>("/api/v1/reports/generate", {
    session,
    ai_diagnosis: aiDiagnosis ?? null,
  });
  return data;
}

export async function requestPacketAIExplanation(
  baseUrl: string,
  report: PacketAnalysisReport,
  userQuestion?: string,
): Promise<AIPacketExplainResponse> {
  const client = createCloudBackendClient(baseUrl);
  // Send ONLY aggregated packet statistics & findings, never raw capture files or payloads.
  const { data } = await client.post<AIPacketExplainResponse>("/api/v1/ai/packet-explain", {
    packet_analysis: {
      analysis_id: report.analysis_id,
      source_type: report.source_type,
      file_size_bytes: report.file_size_bytes,
      tshark_version: report.tshark_version,
      protocols: report.protocols,
      tcp: report.tcp,
      dns: report.dns,
      traffic: {
        total_packets: report.traffic.total_packets,
        total_bytes: report.traffic.total_bytes,
        average_packet_size_bytes: report.traffic.average_packet_size_bytes,
        capture_duration_seconds: report.traffic.capture_duration_seconds,
        ipv4_packets: report.traffic.ipv4_packets,
        ipv6_packets: report.traffic.ipv6_packets,
      },
      icmp: report.icmp,
      findings: report.findings,
      correlation: {
        wifi_connected: report.correlation.wifi_connected,
        ssid: report.correlation.ssid,
        frequency_band: report.correlation.frequency_band,
        channel: report.correlation.channel,
        signal_percent: report.correlation.signal_percent,
      },
    },
    user_question: userQuestion?.trim() || null,
  });
  return data;
}
