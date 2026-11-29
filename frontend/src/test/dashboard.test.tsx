import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { AssistantPage } from "../pages/AssistantPage";
import { HistoryPage } from "../pages/HistoryPage";
import { PacketAnalysisPage } from "../pages/PacketAnalysisPage";
import { ReportsPage } from "../pages/ReportsPage";
import { runBrowserSimulationFixture } from "../services/simulationFallback";
import * as cloudApi from "../services/cloudBackendApi";
import {
  clearHistory,
  DEFAULT_SETTINGS,
  detectLocalAnomalies,
  HISTORY_STORAGE_KEY,
  loadHistory,
  loadSettings,
  saveSessionToHistory,
  SETTINGS_STORAGE_KEY,
} from "../utils/historyStorage";
import { assertJsonObject } from "../services/localAgentApi";

vi.mock("../services/localAgentApi", async () => {
  const actual = await vi.importActual<typeof import("../services/localAgentApi")>(
    "../services/localAgentApi",
  );
  return {
    ...actual,
    fetchAgentHealth: vi.fn().mockRejectedValue(new Error("Connection refused")),
    fetchCurrentNetwork: vi.fn().mockRejectedValue(new Error("Connection refused")),
    fetchNetworkInterfaces: vi.fn().mockRejectedValue(new Error("Connection refused")),
    fetchPacketInterfaces: vi.fn().mockResolvedValue({
      tshark: {
        installed: true,
        executable_path: "C:\\Program Files\\Wireshark\\tshark.exe",
        version: "4.6.10",
        npcap_available: true,
        npcap_version: "1.89",
        permission_issue: false,
        monitor_mode_supported: false,
        monitor_mode_note: "Ordinary IP capture mode.",
        status_message: "TShark 4.6.10 ready.",
        warnings: [],
      },
      interfaces: [
        {
          index: 5,
          device_name: "\\Device\\NPF_{WIFI}",
          friendly_name: "Wi-Fi",
          category: "wifi",
          is_active_wifi: true,
          is_capturable: true,
          matched_adapter_description: "MediaTek Wi-Fi 6",
        },
      ],
      recommended_interface: "\\Device\\NPF_{WIFI}",
    }),
    fetchPacketCaptureStatus: vi.fn().mockResolvedValue({
      capture_id: "cap-123",
      state: "COMPLETED",
      interface_id: "\\Device\\NPF_{WIFI}",
      interface_name: "Wi-Fi",
      started_at: "2026-11-28T12:00:00Z",
      completed_at: "2026-11-28T12:00:05Z",
      duration_limit_seconds: 15,
      max_packets: 2000,
      elapsed_seconds: 5.0,
      packet_count: 50,
      file_size_bytes: 12000,
      file_ready: true,
      error: null,
    }),
    analyzeCaptureById: vi.fn().mockResolvedValue({
      analysis_id: "pan-test",
      analyzed_at: "2026-11-28T12:00:06Z",
      source_type: "live_capture",
      capture_id: "cap-123",
      filename: "cap-123.pcapng",
      file_size_bytes: 12000,
      tshark_version: "4.6.10",
      protocols: {
        tcp_packets: 30,
        udp_packets: 18,
        quic_packets: 2,
        dns_packets: 4,
        icmp_packets: 2,
        icmpv6_packets: 0,
        tls_packets: 15,
        http_packets: 0,
        arp_packets: 0,
        dhcp_packets: 0,
        other_packets: 0,
      },
      tcp: {
        total_tcp_packets: 30,
        retransmissions: 2,
        fast_retransmissions: 1,
        duplicate_acks: 1,
        out_of_order: 0,
        resets: 0,
        syn_packets: 2,
        syn_ack_packets: 2,
        fin_packets: 2,
        retransmission_ratio_percent: 6.67,
        reset_ratio_percent: 0.0,
      },
      dns: {
        total_dns_packets: 4,
        queries: 2,
        responses: 2,
        unanswered_queries: 0,
        avg_response_time_ms: 28.0,
        min_response_time_ms: 18.0,
        max_response_time_ms: 38.0,
        p95_response_time_ms: 38.0,
        query_types: { A: 2 },
        response_codes: { NOERROR: 2 },
        failed_responses: 0,
      },
      traffic: {
        total_packets: 50,
        total_bytes: 24000,
        average_packet_size_bytes: 480,
        capture_duration_seconds: 5.0,
        ipv4_packets: 40,
        ipv6_packets: 10,
        top_protocols: [{ protocol: "TCP", packets: 30, share_percent: 60 }],
        top_conversations: [
          {
            source_ip: "192.168.1.10",
            destination_ip: "1.1.1.1",
            packets: 30,
            bytes: 16000,
            protocols: ["TCP"],
          },
        ],
        top_source_ips: [],
        top_destination_ips: [],
        traffic_timeline: [{ second_offset: 0, timestamp_label: "+0s", packets: 50, bytes: 24000 }],
      },
      icmp: {
        echo_requests: 1,
        echo_replies: 1,
        icmpv6_echo_requests: 0,
        icmpv6_echo_replies: 0,
        unanswered_echo_requests: 0,
        response_rate_percent: 100.0,
        avg_rtt_ms: 19.5,
        min_rtt_ms: 19.5,
        max_rtt_ms: 19.5,
        rtt_samples: 1,
      },
      findings: [
        {
          id: "high_tcp_retransmissions",
          title: "Elevated TCP Retransmission Ratio",
          severity: "high",
          metric_value: "6.67% (2/30)",
          evidence: ["2 retransmissions out of 30 TCP packets."],
          possible_causes: ["Packet loss or queue congestion."],
          recommended_action: "Check gateway vs external latency.",
          confidence: "medium",
          limitations: "Does not prove Wi-Fi RF interference.",
        },
      ],
      correlation: {
        wifi_connected: true,
        ssid: "Office-5G",
        adapter_name: "Wi-Fi",
        frequency_band: "5 GHz",
        channel: 36,
        signal_percent: 82,
        capture_layer_note: "IP layer only.",
        correlation_notes: ["Active Wi-Fi SSID Office-5G."],
      },
      limitations: ["Ordinary IP capture only."],
    }),
  };
});

vi.mock("../services/cloudBackendApi", async () => {
  const actual = await vi.importActual<typeof import("../services/cloudBackendApi")>(
    "../services/cloudBackendApi",
  );
  return {
    ...actual,
    fetchCloudHealth: vi.fn().mockRejectedValue(new Error("Cloud offline")),
    requestAIDiagnosis: vi.fn().mockResolvedValue({
      source: "deterministic_fallback",
      model: null,
      fallback_reason: "GROQ_API_KEY not configured",
      summary: "Simulated DNS resolution failure detected.",
      confirmed_observations: ["DNS timed out while IP ping succeeded."],
      probable_hypotheses: ["Hypothesis: Router DNS relay unresponsive."],
      troubleshooting_steps: ["Run ipconfig /flushdns."],
      verification_steps: ["Verify DNS probe passes."],
      concept_note: "DNS maps names to IP addresses.",
      disclaimer: "Grounded in supplied evidence.",
    }),
    requestAIExplanation: vi.fn().mockResolvedValue({
      source: "deterministic_fallback",
      model: null,
      fallback_reason: null,
      topic: "2.4 GHz vs 5 GHz",
      explanation: "5 GHz offers wider non-overlapping channels.",
      grounded_context: [],
      key_takeaways: ["Lower contention on 5 GHz."],
      disclaimer: "Grounded.",
    }),
  };
});

describe("Wi-Fi Doctor AI Frontend", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
  });

  it("renders offline agent banner cleanly without fake live readings and supports simulation demo", async () => {
    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Local Windows Diagnostic Agent Unavailable/i)).toBeInTheDocument();
    });

    const startBtn = screen.getByRole("button", { name: /Start Diagnosis/i });
    expect(startBtn).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /Try Weak-Signal Demo/i }));
    await waitFor(() => {
      expect(screen.getByText(/Simulation Mode Active:/i)).toBeInTheDocument();
      expect(screen.getByText(/Weak Wireless Signal Strength/i)).toBeInTheDocument();
    });
  });

  it("recovers safely from corrupted localStorage history", () => {
    window.localStorage.setItem(HISTORY_STORAGE_KEY, "{not-valid-json");
    const result = loadHistory();
    expect(result.recoveredFromCorruption).toBe(true);
    expect(result.sessions).toEqual([]);
  });

  it("separates simulated baselines and detects real latency anomalies", () => {
    clearHistory();
    const sim = runBrowserSimulationFixture("high_latency");
    saveSessionToHistory(sim);

    const makeReal = (id: string, rtt: number) => ({
      ...runBrowserSimulationFixture("healthy"),
      session_id: id,
      is_simulated: false,
      simulation_scenario: null,
      telemetry: {
        ...runBrowserSimulationFixture("healthy").telemetry,
        is_simulated: false,
        ssid: "HomeWiFi-5G",
      },
      tests: runBrowserSimulationFixture("healthy").tests.map((t) =>
        t.test_name === "ping_latency" ? { ...t, measured_value: rtt } : t,
      ),
    });

    const h1 = makeReal("r1", 22);
    const h2 = makeReal("r2", 25);
    const h3 = makeReal("r3", 24);
    const spike = makeReal("r4", 185);
    const alerts = detectLocalAnomalies(spike, [h1, h2, h3]);

    expect(alerts.some((a) => a.metric === "ping_latency")).toBe(true);
  });

  it("renders AI Assistant diagnosis and fallback attribution cleanly", async () => {
    const sim = runBrowserSimulationFixture("dns_failure");
    const onChange = vi.fn();

    render(
      <AssistantPage
        cloudApiUrl="http://127.0.0.1:8000"
        cloudOnline={true}
        cloudHealth={{
          status: "ok",
          service: "wifi-doctor-cloud-backend",
          version: "0.1.0",
          ai_provider: "groq",
          groq_configured: false,
          rate_limit_general_per_min: 60,
          rate_limit_ai_per_min: 15,
        }}
        activeSession={sim}
        aiDiagnosis={null}
        onAiDiagnosisChange={onChange}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Generate AI Diagnosis/i }));
    await waitFor(() => {
      expect(cloudApi.requestAIDiagnosis).toHaveBeenCalledTimes(1);
      expect(onChange).toHaveBeenCalled();
    });
  });

  it("renders History filters, delete callbacks, and Reports print trigger", () => {
    const sim = runBrowserSimulationFixture("packet_loss");
    const onDelete = vi.fn();
    const onClear = vi.fn();

    render(
      <HistoryPage
        history={[sim]}
        historyCorrupted={false}
        onDismissCorruption={vi.fn()}
        onSelectSession={vi.fn()}
        onDeleteSession={onDelete}
        onClearAll={onClear}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Simulated Only/i }));
    expect(screen.getByText(/SIMULATED: packet_loss/i)).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText(`Delete ${sim.session_id}`));
    expect(onDelete).toHaveBeenCalledWith(sim.session_id);

    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
    render(<ReportsPage cloudApiUrl="http://127.0.0.1:8000" activeSession={sim} aiDiagnosis={null} />);
    fireEvent.click(screen.getByRole("button", { name: /Print \/ Save PDF/i }));
    expect(printSpy).toHaveBeenCalledTimes(1);
    printSpy.mockRestore();
  });

  it("renders Packet Analysis page with consent guard, capture analysis, and findings", async () => {
    render(
      <PacketAnalysisPage
        localAgentUrl="http://127.0.0.1:8787"
        cloudApiUrl="http://127.0.0.1:8000"
        agentOnline={true}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText(/^TShark 4\.6\.10$/i)).toBeInTheDocument();
    });

    const startBtn = screen.getByRole("button", { name: /Start Capture/i });
    expect(startBtn).toBeDisabled();

    fireEvent.click(screen.getByRole("checkbox"));
    expect(startBtn).toBeEnabled();

    fireEvent.click(screen.getByRole("button", { name: /Analyse Capture/i }));
    await waitFor(() => {
      expect(screen.getByText(/Elevated TCP Retransmission Ratio/i)).toBeInTheDocument();
      expect(screen.getByText(/192\.168\.1\.10/)).toBeInTheDocument();
    });
  });

  it("rejects malformed endpoint URLs and HTML fallback responses safely", () => {
    window.localStorage.setItem(
      SETTINGS_STORAGE_KEY,
      JSON.stringify({ localAgentUrl: "/", cloudApiUrl: "not-a-url" }),
    );
    const recovered = loadSettings();
    expect(recovered.localAgentUrl).toBe(DEFAULT_SETTINGS.localAgentUrl);
    expect(recovered.cloudApiUrl).toBe(DEFAULT_SETTINGS.cloudApiUrl);

    expect(() =>
      assertJsonObject("<!doctype html><html></html>", "collection_status", "/api/v1/network/current"),
    ).toThrow(/Invalid JSON payload/i);
  });
});
