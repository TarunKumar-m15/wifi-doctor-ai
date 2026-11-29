import {
  Activity,
  AlertTriangle,
  Bot,
  Download,
  FileJson,
  FileUp,
  Info,
  Network,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Square,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import {
  DnsBreakdownChart,
  ProtocolDistributionChart,
  TrafficTimelineChart,
} from "../charts/PacketCharts";
import { SeverityBadge } from "../components/StatusBadges";
import { requestPacketAIExplanation } from "../services/cloudBackendApi";
import {
  analyzeCaptureById,
  describeAxiosError,
  fetchPacketCaptureStatus,
  fetchPacketInterfaces,
  startPacketCapture,
  stopPacketCapture,
  uploadPcapForAnalysis,
} from "../services/localAgentApi";
import type {
  AIPacketExplainResponse,
  CaptureInterfaceInfo,
  PacketAnalysisReport,
  PacketCaptureStatusResponse,
  TSharkStatusInfo,
} from "../types/diagnostics";

interface PacketAnalysisPageProps {
  localAgentUrl: string;
  cloudApiUrl: string;
  agentOnline: boolean | null;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function downloadBlob(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function buildPacketMarkdownReport(report: PacketAnalysisReport): string {
  const lines = [
    "# Wi-Fi Doctor AI — Packet Analysis Report",
    "",
    `- **Analysis ID:** \`${report.analysis_id}\``,
    `- **Analyzed At:** ${report.analyzed_at}`,
    `- **Source:** ${report.source_type} (\`${report.filename}\`, ${formatBytes(report.file_size_bytes)})`,
    `- **TShark Version:** ${report.tshark_version ?? "Unknown"}`,
    "",
    "## Traffic & Protocol Summary",
    `- **Total Packets:** ${report.traffic.total_packets} (IPv4: ${report.traffic.ipv4_packets}, IPv6: ${report.traffic.ipv6_packets})`,
    `- **Total Bytes:** ${report.traffic.total_bytes} (Avg size: ${report.traffic.average_packet_size_bytes} B, Duration: ${report.traffic.capture_duration_seconds}s)`,
    `- **Protocols:** TCP=${report.protocols.tcp_packets}, UDP=${report.protocols.udp_packets}, QUIC=${report.protocols.quic_packets}, TLS=${report.protocols.tls_packets}, DNS=${report.protocols.dns_packets}, HTTP=${report.protocols.http_packets}, ICMP=${report.protocols.icmp_packets}, ICMPv6=${report.protocols.icmpv6_packets}, ARP=${report.protocols.arp_packets}, DHCP=${report.protocols.dhcp_packets}`,
    "",
    "## TCP & DNS Health",
    `- **TCP:** ${report.tcp.total_tcp_packets} pkts | Retransmissions: ${report.tcp.retransmissions} (${report.tcp.retransmission_ratio_percent ?? 0}%) | Dup ACKs: ${report.tcp.duplicate_acks} | Out-of-order: ${report.tcp.out_of_order} | RSTs: ${report.tcp.resets}`,
    `- **DNS:** Queries=${report.dns.queries}, Responses=${report.dns.responses}, Unanswered=${report.dns.unanswered_queries}, Avg RTT=${report.dns.avg_response_time_ms ?? "N/A"} ms`,
    `- **ICMP:** Echo Req=${report.icmp.echo_requests + report.icmp.icmpv6_echo_requests}, Replies=${report.icmp.echo_replies + report.icmp.icmpv6_echo_replies}, Avg RTT=${report.icmp.avg_rtt_ms ?? "N/A"} ms`,
    "",
    "## Diagnostic Findings",
    ...report.findings.flatMap((f) => [
      `### [${f.severity.toUpperCase()}] ${f.title} (${f.metric_value})`,
      `- **Evidence:** ${f.evidence.join(" ")}`,
      `- **Possible Causes:** ${f.possible_causes.join("; ")}`,
      `- **Recommended Action:** ${f.recommended_action}`,
      `- **Confidence:** ${f.confidence} | **Limitations:** ${f.limitations}`,
      "",
    ]),
  ];
  return lines.join("\n");
}

export function PacketAnalysisPage({
  localAgentUrl,
  cloudApiUrl,
  agentOnline,
}: PacketAnalysisPageProps) {
  const [tsharkStatus, setTsharkStatus] = useState<TSharkStatusInfo | null>(null);
  const [interfaces, setInterfaces] = useState<CaptureInterfaceInfo[]>([]);
  const [selectedInterface, setSelectedInterface] = useState<string>("");
  const [durationSeconds, setDurationSeconds] = useState<number>(15);
  const [maxPackets, setMaxPackets] = useState<number>(2000);
  const [userConsent, setUserConsent] = useState<boolean>(false);

  const [captureStatus, setCaptureStatus] = useState<PacketCaptureStatusResponse | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [analysisReport, setAnalysisReport] = useState<PacketAnalysisReport | null>(null);
  const [aiExplanation, setAiExplanation] = useState<AIPacketExplainResponse | null>(null);
  const [aiQuestion, setAiQuestion] = useState<string>("");

  const [isLoadingMeta, setIsLoadingMeta] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isExplaining, setIsExplaining] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadEnvironment = useCallback(async () => {
    setIsLoadingMeta(true);
    setErrorMsg(null);
    try {
      const [ifaceRes, statusRes] = await Promise.all([
        fetchPacketInterfaces(localAgentUrl),
        fetchPacketCaptureStatus(localAgentUrl),
      ]);
      setTsharkStatus(ifaceRes.tshark);
      setInterfaces(ifaceRes.interfaces);
      setCaptureStatus(statusRes);
      if (ifaceRes.recommended_interface) {
        setSelectedInterface((prev) => prev || ifaceRes.recommended_interface || "");
      } else {
        const firstCapturable = ifaceRes.interfaces.find((i) => i.is_capturable);
        if (firstCapturable) {
          setSelectedInterface((prev) => prev || firstCapturable.device_name);
        }
      }
    } catch (err) {
      setErrorMsg(`Failed to query local TShark agent: ${describeAxiosError(err)}`);
    } finally {
      setIsLoadingMeta(false);
    }
  }, [localAgentUrl]);

  useEffect(() => {
    if (agentOnline !== false) {
      void loadEnvironment();
    }
  }, [agentOnline, loadEnvironment]);

  const isCapturing =
    captureStatus?.state === "STARTING" ||
    captureStatus?.state === "CAPTURING" ||
    captureStatus?.state === "STOPPING";

  useEffect(() => {
    if (!isCapturing) return;
    const timer = window.setInterval(async () => {
      try {
        const nextStatus = await fetchPacketCaptureStatus(localAgentUrl);
        setCaptureStatus(nextStatus);
      } catch {
        // Keep last visible state on transient poll timeout.
      }
    }, 750);
    return () => window.clearInterval(timer);
  }, [isCapturing, localAgentUrl]);

  const handleStartCapture = async () => {
    if (!userConsent || !selectedInterface) return;
    setErrorMsg(null);
    setAiExplanation(null);
    try {
      const started = await startPacketCapture(localAgentUrl, {
        interface_id: selectedInterface,
        duration_seconds: durationSeconds,
        max_packets: maxPackets,
        user_consent: true,
      });
      setCaptureStatus(started);
    } catch (err) {
      setErrorMsg(`Capture start failed: ${describeAxiosError(err)}`);
    }
  };

  const handleStopCapture = async () => {
    setErrorMsg(null);
    try {
      const stopped = await stopPacketCapture(localAgentUrl);
      setCaptureStatus(stopped);
    } catch (err) {
      setErrorMsg(`Stop capture failed: ${describeAxiosError(err)}`);
    }
  };

  const handleAnalyzeCapture = async () => {
    if (!captureStatus?.capture_id) return;
    setIsAnalyzing(true);
    setErrorMsg(null);
    setAiExplanation(null);
    try {
      const report = await analyzeCaptureById(localAgentUrl, captureStatus.capture_id);
      setAnalysisReport(report);
    } catch (err) {
      setErrorMsg(`Capture analysis failed: ${describeAxiosError(err)}`);
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleAnalyzeUpload = async () => {
    if (!selectedFile) return;
    setIsAnalyzing(true);
    setErrorMsg(null);
    setAiExplanation(null);
    try {
      const report = await uploadPcapForAnalysis(localAgentUrl, selectedFile);
      setAnalysisReport(report);
    } catch (err) {
      setErrorMsg(`Uploaded file analysis failed: ${describeAxiosError(err)}`);
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleExplainPacket = async () => {
    if (!analysisReport) return;
    setIsExplaining(true);
    setErrorMsg(null);
    try {
      const resp = await requestPacketAIExplanation(cloudApiUrl, analysisReport, aiQuestion);
      setAiExplanation(resp);
    } catch (err) {
      setErrorMsg(`AI packet explanation failed: ${describeAxiosError(err)}`);
    } finally {
      setIsExplaining(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-border bg-surface p-5 md:flex-row md:items-center">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-100">
            <Network className="h-5 w-5 text-sky-400" />
            Packet Analysis (Wireshark TShark)
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Local Windows packet capture & PCAPNG dissection with protocol, TCP retransmission, DNS,
            and ICMP diagnostics. Raw packet captures stay strictly on your device.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadEnvironment()}
          disabled={isLoadingMeta || agentOnline === false}
          className="inline-flex items-center gap-2 rounded-lg border border-border bg-panel px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-slate-500 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isLoadingMeta ? "animate-spin" : ""}`} />
          Refresh TShark & Interfaces
        </button>
      </div>

      {agentOnline === false && (
        <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-4 text-xs text-amber-100">
          <div className="font-semibold text-amber-200">Local Windows Agent Required</div>
          <p className="mt-1">
            TShark executes strictly on the local Windows agent (<code className="font-mono">{localAgentUrl}</code>).
            Cloud servers cannot capture packets from your physical Wi-Fi adapter.
          </p>
        </div>
      )}

      {errorMsg && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      {/* TShark Installation & Monitor Mode Disclaimer */}
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="rounded-xl border border-border bg-surface p-5 lg:col-span-5">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            TShark & Npcap Status
          </h2>
          {!tsharkStatus ? (
            <p className="mt-3 text-xs text-slate-400">
              {agentOnline === false ? "Waiting for local agent..." : "Checking TShark status..."}
            </p>
          ) : (
            <div className="mt-3 space-y-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${
                    tsharkStatus.installed && tsharkStatus.npcap_available !== false
                      ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                      : "border-rose-500/40 bg-rose-500/15 text-rose-300"
                  }`}
                >
                  {tsharkStatus.installed
                    ? `TShark ${tsharkStatus.version ?? "Installed"}`
                    : "TShark Not Installed"}
                </span>
                {tsharkStatus.npcap_available !== null && (
                  <span
                    className={`rounded border px-2 py-0.5 font-mono text-[11px] ${
                      tsharkStatus.npcap_available
                        ? "border-sky-500/40 bg-sky-500/15 text-sky-300"
                        : "border-rose-500/40 bg-rose-500/15 text-rose-300"
                    }`}
                  >
                    Npcap {tsharkStatus.npcap_available ? tsharkStatus.npcap_version ?? "Ready" : "Missing"}
                  </span>
                )}
              </div>
              <p className="text-slate-300">{tsharkStatus.status_message}</p>
              {tsharkStatus.executable_path && (
                <div className="truncate font-mono text-[11px] text-slate-400">
                  {tsharkStatus.executable_path}
                </div>
              )}
              {tsharkStatus.warnings.map((w, idx) => (
                <div
                  key={idx}
                  className="flex items-start gap-2 rounded border border-amber-500/30 bg-amber-500/10 p-2 text-amber-200"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{w}</span>
                </div>
              ))}
              <div className="flex items-start gap-2 rounded border border-border bg-panel/60 p-2.5 text-[11px] text-slate-400">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-400" />
                <span>{tsharkStatus.monitor_mode_note}</span>
              </div>
            </div>
          )}
        </div>

        {/* Live Capture Control + PCAP Upload */}
        <div className="space-y-4 rounded-xl border border-border bg-surface p-5 lg:col-span-7">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Capture Controls & PCAP Upload
          </h2>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block text-xs sm:col-span-3">
              <span className="font-medium text-slate-300">Capture Interface</span>
              <select
                aria-label="Capture Interface"
                value={selectedInterface}
                onChange={(e) => setSelectedInterface(e.target.value)}
                disabled={isCapturing || interfaces.length === 0}
                className="mt-1 w-full rounded-lg border border-border bg-panel px-3 py-2 font-mono text-xs text-slate-100"
              >
                {interfaces.length === 0 ? (
                  <option value="">No capture interfaces available</option>
                ) : (
                  interfaces.map((iface) => (
                    <option
                      key={`${iface.index}-${iface.device_name}`}
                      value={iface.device_name}
                      disabled={!iface.is_capturable}
                    >
                      {iface.index}. {iface.friendly_name} [{iface.category.toUpperCase()}]
                      {iface.is_active_wifi ? " ★ ACTIVE WI-FI" : ""}
                      {!iface.is_capturable ? " (Unsupported)" : ""}
                    </option>
                  ))
                )}
              </select>
            </label>

            <label className="block text-xs">
              <span className="font-medium text-slate-300">Duration (5–60s)</span>
              <input
                type="number"
                min={5}
                max={60}
                value={durationSeconds}
                disabled={isCapturing}
                onChange={(e) =>
                  setDurationSeconds(Math.max(5, Math.min(60, Number(e.target.value) || 15)))
                }
                className="mt-1 w-full rounded-lg border border-border bg-panel px-3 py-2 font-mono text-xs text-slate-100"
              />
            </label>

            <label className="block text-xs">
              <span className="font-medium text-slate-300">Max Packets</span>
              <input
                type="number"
                min={50}
                max={10000}
                value={maxPackets}
                disabled={isCapturing}
                onChange={(e) =>
                  setMaxPackets(Math.max(50, Math.min(10000, Number(e.target.value) || 2000)))
                }
                className="mt-1 w-full rounded-lg border border-border bg-panel px-3 py-2 font-mono text-xs text-slate-100"
              />
            </label>

            <div className="flex items-end gap-2">
              <button
                type="button"
                onClick={() => void handleStartCapture()}
                disabled={
                  !userConsent ||
                  !selectedInterface ||
                  isCapturing ||
                  !tsharkStatus?.installed ||
                  tsharkStatus?.npcap_available === false
                }
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-sky-500 px-3 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:bg-slate-700 disabled:text-slate-400"
              >
                <Play className="h-3.5 w-3.5" />
                Start Capture
              </button>
              <button
                type="button"
                onClick={() => void handleStopCapture()}
                disabled={!isCapturing}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/25 disabled:opacity-40"
              >
                <Square className="h-3.5 w-3.5" />
                Stop
              </button>
            </div>
          </div>

          <label className="flex items-start gap-2.5 rounded-lg border border-border bg-panel/50 p-3 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={userConsent}
              onChange={(e) => setUserConsent(e.target.checked)}
              className="mt-0.5 rounded border-slate-600 bg-panel"
            />
            <span>
              I consent to starting a bounded local packet capture on the selected interface. Raw
              PCAPNG files remain on this computer and are never uploaded to Render or Groq.
            </span>
          </label>

          {/* Live Capture Status Bar */}
          {captureStatus && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-panel/60 px-3.5 py-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-3 font-mono">
                <span className="rounded bg-slate-800 px-2 py-0.5 font-semibold text-sky-300">
                  {captureStatus.state}
                </span>
                <span>Packets: {captureStatus.packet_count}</span>
                <span>Size: {formatBytes(captureStatus.file_size_bytes)}</span>
                {captureStatus.elapsed_seconds !== null && (
                  <span>Elapsed: {captureStatus.elapsed_seconds}s</span>
                )}
              </div>

              <button
                type="button"
                onClick={() => void handleAnalyzeCapture()}
                disabled={!captureStatus.file_ready || isAnalyzing}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400 disabled:cursor-not-allowed disabled:bg-slate-700 disabled:text-slate-400"
              >
                <Activity className="h-3.5 w-3.5" />
                {isAnalyzing ? "Analyzing..." : "Analyse Capture"}
              </button>
            </div>
          )}

          {/* Upload Existing PCAP / PCAPNG */}
          <div className="flex flex-col gap-2 border-t border-border pt-3 sm:flex-row sm:items-center">
            <label className="flex flex-1 items-center gap-2 rounded-lg border border-dashed border-border bg-panel/40 px-3 py-2 text-xs text-slate-300">
              <FileUp className="h-4 w-4 shrink-0 text-sky-400" />
              <input
                type="file"
                accept=".pcap,.pcapng"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                className="w-full text-xs file:mr-2 file:rounded file:border-0 file:bg-slate-800 file:px-2.5 file:py-1 file:text-xs file:text-slate-200"
              />
            </label>
            <button
              type="button"
              onClick={() => void handleAnalyzeUpload()}
              disabled={!selectedFile || isAnalyzing || agentOnline === false}
              className="rounded-lg border border-border bg-panel px-3.5 py-2 text-xs font-medium text-slate-100 hover:border-sky-500/60 disabled:opacity-40"
            >
              {isAnalyzing ? "Parsing..." : "Analyse Uploaded PCAP"}
            </button>
          </div>
        </div>
      </div>

      {/* Analysis Output */}
      {!analysisReport ? (
        <div className="rounded-xl border border-dashed border-border bg-surface/60 p-8 text-center text-xs text-slate-400">
          Capture live packets above or upload an existing <code className="font-mono">.pcap</code> /{" "}
          <code className="font-mono">.pcapng</code> file to view protocol breakdowns, TCP
          retransmissions, DNS latency, conversations, and AI troubleshooting insights.
        </div>
      ) : (
        <div className="space-y-6">
          {/* Summary KPI Row & Exports */}
          <div className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-surface p-4 sm:flex-row sm:items-center">
            <div className="space-y-1 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-100">
                  Analysis: {analysisReport.filename}
                </span>
                <span className="rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 font-mono text-[10px] uppercase text-sky-300">
                  {analysisReport.source_type.replace("_", " ")}
                </span>
              </div>
              <div className="font-mono text-[11px] text-slate-400">
                {analysisReport.traffic.total_packets} packets ·{" "}
                {formatBytes(analysisReport.traffic.total_bytes)} dissected ·{" "}
                {analysisReport.traffic.capture_duration_seconds}s · IPv4:{" "}
                {analysisReport.traffic.ipv4_packets} / IPv6: {analysisReport.traffic.ipv6_packets}
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() =>
                  downloadBlob(
                    `packet-${analysisReport.analysis_id}.json`,
                    JSON.stringify(analysisReport, null, 2),
                    "application/json",
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500"
              >
                <FileJson className="h-3.5 w-3.5" />
                Export JSON
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadBlob(
                    `packet-${analysisReport.analysis_id}.md`,
                    buildPacketMarkdownReport(analysisReport),
                    "text/markdown",
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500"
              >
                <Download className="h-3.5 w-3.5" />
                Export Markdown
              </button>
            </div>
          </div>

          {/* Protocol + Traffic Charts */}
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-border bg-surface p-5">
              <h3 className="mb-3 text-sm font-semibold text-slate-200">Protocol Distribution</h3>
              <ProtocolDistributionChart protocols={analysisReport.traffic.top_protocols} />
              <div className="mt-3 grid grid-cols-5 gap-2 border-t border-border pt-3 text-center font-mono text-[11px]">
                <div>
                  <div className="text-slate-400">TCP</div>
                  <div className="text-slate-100">{analysisReport.protocols.tcp_packets}</div>
                </div>
                <div>
                  <div className="text-slate-400">UDP</div>
                  <div className="text-slate-100">{analysisReport.protocols.udp_packets}</div>
                </div>
                <div>
                  <div className="text-slate-400">QUIC</div>
                  <div className="text-slate-100">{analysisReport.protocols.quic_packets}</div>
                </div>
                <div>
                  <div className="text-slate-400">TLS</div>
                  <div className="text-slate-100">{analysisReport.protocols.tls_packets}</div>
                </div>
                <div>
                  <div className="text-slate-400">DNS</div>
                  <div className="text-slate-100">{analysisReport.protocols.dns_packets}</div>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-border bg-surface p-5">
              <h3 className="mb-3 text-sm font-semibold text-slate-200">
                Traffic Volume Timeline
              </h3>
              <TrafficTimelineChart timeline={analysisReport.traffic.traffic_timeline} />
            </div>
          </div>

          {/* TCP + DNS + ICMP Detail Cards */}
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-xl border border-border bg-surface p-5 text-xs">
              <h3 className="text-sm font-semibold text-slate-200">TCP Analysis</h3>
              <dl className="mt-3 space-y-2 font-mono">
                <div className="flex justify-between">
                  <dt className="text-slate-400">Total TCP Packets</dt>
                  <dd>{analysisReport.tcp.total_tcp_packets}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-400">Retransmissions</dt>
                  <dd className="text-amber-300">
                    {analysisReport.tcp.retransmissions} (
                    {analysisReport.tcp.retransmission_ratio_percent ?? 0}%)
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-400">Fast Retransmissions</dt>
                  <dd>{analysisReport.tcp.fast_retransmissions}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-400">Duplicate ACKs</dt>
                  <dd>{analysisReport.tcp.duplicate_acks}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-400">Out-of-Order</dt>
                  <dd>{analysisReport.tcp.out_of_order}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-400">TCP Resets (RST)</dt>
                  <dd>{analysisReport.tcp.resets}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-400">SYN / SYN-ACK / FIN</dt>
                  <dd>
                    {analysisReport.tcp.syn_packets} / {analysisReport.tcp.syn_ack_packets} /{" "}
                    {analysisReport.tcp.fin_packets}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="rounded-xl border border-border bg-surface p-5 text-xs">
              <h3 className="mb-2 text-sm font-semibold text-slate-200">DNS Performance</h3>
              <DnsBreakdownChart dns={analysisReport.dns} />
              <div className="mt-2 flex flex-wrap justify-between gap-2 font-mono text-[11px] text-slate-300">
                <span>Avg: {analysisReport.dns.avg_response_time_ms ?? "—"} ms</span>
                <span>P95: {analysisReport.dns.p95_response_time_ms ?? "—"} ms</span>
                <span>Unanswered: {analysisReport.dns.unanswered_queries}</span>
              </div>
            </div>

            <div className="rounded-xl border border-border bg-surface p-5 text-xs">
              <h3 className="text-sm font-semibold text-slate-200">ICMP & Wi-Fi Correlation</h3>
              <dl className="mt-3 space-y-2 font-mono">
                <div className="flex justify-between">
                  <dt className="text-slate-400">ICMPv4 Echo Req/Rep</dt>
                  <dd>
                    {analysisReport.icmp.echo_requests} / {analysisReport.icmp.echo_replies}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-400">ICMPv6 Echo Req/Rep</dt>
                  <dd>
                    {analysisReport.icmp.icmpv6_echo_requests} /{" "}
                    {analysisReport.icmp.icmpv6_echo_replies}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-400">ICMP Avg RTT</dt>
                  <dd>
                    {analysisReport.icmp.avg_rtt_ms !== null
                      ? `${analysisReport.icmp.avg_rtt_ms} ms`
                      : "Unavailable"}
                  </dd>
                </div>
              </dl>
              <div className="mt-4 rounded border border-border bg-panel/50 p-2.5 text-[11px] text-slate-300">
                <div className="font-semibold text-sky-300">Wi-Fi Telemetry Context</div>
                <p className="mt-1">
                  {analysisReport.correlation.correlation_notes[0] ??
                    analysisReport.correlation.capture_layer_note}
                </p>
              </div>
            </div>
          </div>

          {/* Top Conversations */}
          <div className="rounded-xl border border-border bg-surface p-5">
            <h3 className="text-sm font-semibold text-slate-200">Top Network Conversations</h3>
            {analysisReport.traffic.top_conversations.length === 0 ? (
              <p className="mt-3 text-xs text-slate-400">No IP conversations recorded.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[560px] text-left text-xs">
                  <thead>
                    <tr className="border-b border-border text-slate-400">
                      <th className="pb-2">Endpoint A</th>
                      <th className="pb-2">Endpoint B</th>
                      <th className="pb-2">Packets</th>
                      <th className="pb-2">Bytes</th>
                      <th className="pb-2">Protocols</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60 font-mono">
                    {analysisReport.traffic.top_conversations.map((c, idx) => (
                      <tr key={idx}>
                        <td className="py-2 pr-3">{c.source_ip}</td>
                        <td className="py-2 pr-3">{c.destination_ip}</td>
                        <td className="py-2 pr-3">{c.packets}</td>
                        <td className="py-2 pr-3">{formatBytes(c.bytes)}</td>
                        <td className="py-2 text-slate-400">{c.protocols.join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Diagnostic Findings */}
          <div className="rounded-xl border border-border bg-surface p-5">
            <h3 className="text-sm font-semibold text-slate-200">Packet Diagnostic Findings</h3>
            <div className="mt-4 space-y-3">
              {analysisReport.findings.map((f) => (
                <div key={f.id} className="rounded-lg border border-border bg-panel/60 p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <SeverityBadge severity={f.severity} />
                      <span className="text-sm font-semibold text-slate-100">{f.title}</span>
                    </div>
                    <span className="font-mono text-sky-300">
                      {f.metric_value} · confidence: {f.confidence}
                    </span>
                  </div>
                  <div className="mt-2 grid gap-3 md:grid-cols-2">
                    <div>
                      <div className="font-semibold text-slate-300">Evidence</div>
                      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-300">
                        {f.evidence.map((e, i) => (
                          <li key={i}>{e}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <div className="font-semibold text-slate-300">
                        Possible Causes & Recommended Action
                      </div>
                      <p className="mt-1 text-slate-300">{f.possible_causes.join(" ")}</p>
                      <p className="mt-1.5 text-emerald-300">{f.recommended_action}</p>
                    </div>
                  </div>
                  <div className="mt-2 border-t border-border/70 pt-2 text-[11px] text-slate-400">
                    <strong>Limitations:</strong> {f.limitations}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* AI Packet Explanation */}
          <div className="rounded-xl border border-border bg-surface p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
                <Bot className="h-4 w-4 text-sky-400" />
                AI Packet Explanation (Aggregated Metrics Only)
              </h3>
              <span className="font-mono text-[11px] text-slate-400">
                Groq / Rule Fallback
              </span>
            </div>

            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <input
                type="text"
                value={aiQuestion}
                onChange={(e) => setAiQuestion(e.target.value)}
                placeholder="Ask about this capture (e.g., 'Are these TCP retransmissions serious?')"
                className="flex-1 rounded-lg border border-border bg-panel px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500"
              />
              <button
                type="button"
                onClick={() => void handleExplainPacket()}
                disabled={isExplaining}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {isExplaining ? "Explaining..." : "Explain with AI"}
              </button>
            </div>

            {aiExplanation && (
              <div className="mt-4 space-y-3 rounded-lg border border-border bg-panel/60 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="rounded border border-sky-500/40 bg-sky-500/15 px-2.5 py-0.5 font-mono text-[11px] text-sky-200">
                    Source:{" "}
                    {aiExplanation.source === "groq"
                      ? `Groq (${aiExplanation.model})`
                      : "Deterministic Fallback"}
                  </span>
                  <span className="font-semibold text-amber-200">
                    {aiExplanation.severity_assessment}
                  </span>
                </div>
                <p className="leading-relaxed text-slate-200">{aiExplanation.what_happened}</p>
                <div className="grid gap-3 md:grid-cols-3">
                  <div>
                    <div className="font-semibold text-amber-300">Concerning Metrics</div>
                    <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-300">
                      {aiExplanation.concerning_metrics.map((m, i) => (
                        <li key={i}>{m}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div className="font-semibold text-slate-200">Possible Causes</div>
                    <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-300">
                      {aiExplanation.possible_causes.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div className="font-semibold text-emerald-300">Investigate Next</div>
                    <ol className="mt-1 list-decimal space-y-1 pl-4 text-slate-300">
                      {aiExplanation.next_steps.map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ol>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
                  <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
                  <span>{aiExplanation.disclaimer}</span>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
