import {
  Activity,
  AlertTriangle,
  Cpu,
  FlaskConical,
  Gauge,
  Play,
  Radio,
  RefreshCw,
  Wifi,
  WifiOff,
} from "lucide-react";

import { PingSamplesChart, ScoreWeightChart } from "../charts/NetworkCharts";
import { HealthScoreCard } from "../components/HealthScoreCard";
import { ProbeStatusBadge, SeverityBadge, SimulationBadge } from "../components/StatusBadges";
import type {
  AnomalyAlert,
  DiagnosticSession,
  DiagnosticTestResult,
  NetworkTelemetry,
  SimulationScenario,
} from "../types/diagnostics";
import { getNumericProbe } from "../utils/historyStorage";

interface OverviewPageProps {
  agentOnline: boolean | null;
  telemetry: NetworkTelemetry | null;
  activeSession: DiagnosticSession | null;
  anomalies: AnomalyAlert[];
  isLoadingTelemetry: boolean;
  isRunningDiagnosis: boolean;
  errorMessage: string | null;
  onStartDiagnosis: () => void;
  onRefresh: () => void;
  onRunSimulation: (scenario: SimulationScenario) => void;
  onNavigate: (tab: string) => void;
}

function MetricTile({
  label,
  value,
  sublabel,
  test,
}: {
  label: string;
  value: string;
  sublabel?: string;
  test?: DiagnosticTestResult;
}) {
  return (
    <div className="rounded-xl border border-border bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</span>
        {test && <ProbeStatusBadge status={test.status} />}
      </div>
      <div className="mt-2 font-mono text-2xl font-semibold text-slate-100">{value}</div>
      {sublabel && <div className="mt-1 text-[11px] text-slate-400">{sublabel}</div>}
    </div>
  );
}

export function OverviewPage({
  agentOnline,
  telemetry,
  activeSession,
  anomalies,
  isLoadingTelemetry,
  isRunningDiagnosis,
  errorMessage,
  onStartDiagnosis,
  onRefresh,
  onRunSimulation,
  onNavigate,
}: OverviewPageProps) {
  const tests = activeSession?.tests ?? [];
  const findTest = (name: string) => tests.find((t) => t.test_name === name);

  const latVal = getNumericProbe(tests, "ping_latency");
  const lossVal = getNumericProbe(tests, "packet_loss");
  const jitVal = getNumericProbe(tests, "jitter_estimation");
  const tpVal = getNumericProbe(tests, "throughput");

  return (
    <div className="space-y-6">
      {/* Top Action Header */}
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-border bg-surface p-5 lg:flex-row lg:items-center">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-slate-100">
              Wireless Observability Overview
            </h1>
            {activeSession?.is_simulated && (
              <SimulationBadge scenario={activeSession.simulation_scenario} />
            )}
          </div>
          <p className="text-xs text-slate-400">
            Real-time Windows telemetry via local loopback agent, deterministic diagnostics, and
            transparent scoring.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={onRefresh}
            disabled={isLoadingTelemetry || isRunningDiagnosis}
            className="inline-flex items-center gap-2 rounded-lg border border-border bg-panel px-3.5 py-2 text-xs font-medium text-slate-200 transition hover:border-slate-500 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoadingTelemetry ? "animate-spin" : ""}`} />
            Refresh Telemetry
          </button>

          <button
            type="button"
            onClick={onStartDiagnosis}
            disabled={!agentOnline || isRunningDiagnosis}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:bg-slate-700 disabled:text-slate-400"
          >
            <Play className="h-3.5 w-3.5" />
            {isRunningDiagnosis ? "Running Diagnostics..." : "Start Diagnosis"}
          </button>
        </div>
      </div>

      {/* Disconnected / Offline Agent Notice */}
      {agentOnline === false && !activeSession?.is_simulated && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-100">
          <div className="flex flex-col justify-between gap-3 md:flex-row md:items-center">
            <div className="flex items-start gap-3">
              <WifiOff className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
              <div className="space-y-1">
                <div className="font-semibold text-amber-200">
                  Local Windows Diagnostic Agent Unavailable
                </div>
                <p className="text-amber-100/90">
                  Real laptop Wi-Fi inspection requires running the local diagnostic agent on your
                  Windows device (<code className="font-mono">http://127.0.0.1:8787</code>). Cloud
                  servers cannot inspect your local adapter directly.
                </p>
                {errorMessage && <p className="font-mono text-[11px] text-amber-300/80">{errorMessage}</p>}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => onRunSimulation("weak_signal")}
                className="inline-flex items-center gap-1.5 rounded-lg border border-violet-400/40 bg-violet-500/20 px-3 py-1.5 font-medium text-violet-100 hover:bg-violet-500/30"
              >
                <FlaskConical className="h-3.5 w-3.5" />
                Try Weak-Signal Demo
              </button>
              <button
                type="button"
                onClick={() => onNavigate("settings")}
                className="rounded-lg border border-amber-400/40 px-3 py-1.5 font-medium text-amber-100 hover:bg-amber-500/20"
              >
                Agent Setup Guide
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Simulation Mode Banner */}
      {activeSession?.is_simulated && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-violet-500/40 bg-violet-500/10 p-4 text-xs text-violet-100">
          <div className="flex items-center gap-2.5">
            <FlaskConical className="h-4 w-4 shrink-0 text-violet-300" />
            <span>
              <strong>Simulation Mode Active:</strong> Displaying deterministic fixture{" "}
              <code className="font-mono">{activeSession.simulation_scenario}</code>. These readings
              are synthetic and separated from live device diagnostics.
            </span>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("diagnostics")}
            className="rounded border border-violet-400/40 px-2.5 py-1 font-medium hover:bg-violet-500/20"
          >
            Switch Scenario
          </button>
        </div>
      )}

      {/* Local Baseline Anomaly Alerts */}
      {anomalies.length > 0 && (
        <div className="rounded-xl border border-orange-500/35 bg-orange-500/10 p-4 text-xs text-orange-100">
          <div className="flex items-center gap-2 font-semibold text-orange-200">
            <AlertTriangle className="h-4 w-4 text-orange-400" />
            Local Baseline Deviation Detected
          </div>
          <ul className="mt-2 space-y-1">
            {anomalies.map((a) => (
              <li key={a.metric}>{a.summary}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <MetricTile
          label="Connection"
          value={
            telemetry
              ? (telemetry.collection_status ?? "unavailable").replace("_", " ").toUpperCase()
              : agentOnline === false
                ? "AGENT OFFLINE"
                : "CHECKING..."
          }
          sublabel={telemetry?.ssid ? `SSID: ${telemetry.ssid}` : telemetry?.status_message}
        />
        <MetricTile
          label="Signal Quality"
          value={
            telemetry?.signal_percent !== null && telemetry?.signal_percent !== undefined
              ? `${telemetry.signal_percent}%`
              : "Unavailable"
          }
          sublabel={
            telemetry?.rssi_dbm !== null && telemetry?.rssi_dbm !== undefined
              ? `RSSI: ${telemetry.rssi_dbm} dBm (OS reported)`
              : telemetry?.frequency_band
                ? `${telemetry.frequency_band}${telemetry.channel ? ` · Ch ${telemetry.channel}` : ""}`
                : "OS RSSI not reported"
          }
        />
        <MetricTile
          label="Ping Latency"
          value={latVal !== null ? `${latVal.toFixed(1)} ms` : "Unavailable"}
          sublabel={
            findTest("ping_latency")?.details?.target
              ? `Target: ${String(findTest("ping_latency")?.details?.target)}`
              : "Run diagnosis to probe"
          }
          test={findTest("ping_latency")}
        />
        <MetricTile
          label="Packet Loss"
          value={lossVal !== null ? `${lossVal.toFixed(1)}%` : "Unavailable"}
          sublabel={
            jitVal !== null ? `Jitter: ${jitVal.toFixed(1)} ms` : "Jitter: Unavailable"
          }
          test={findTest("packet_loss")}
        />
      </div>

      {/* Health Score + Radio/Adapter Specs */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-6">
          <HealthScoreCard scoreResult={activeSession?.health_score ?? null} />
        </div>

        <div className="space-y-4 lg:col-span-6">
          <div className="rounded-xl border border-border bg-surface p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-400">
                <Wifi className="h-4 w-4 text-sky-400" />
                Wireless & IP Telemetry
              </h2>
              {telemetry && (
                <span className="font-mono text-[11px] text-slate-400">{telemetry.platform}</span>
              )}
            </div>

            {!telemetry ? (
              <div className="py-10 text-center text-xs text-slate-400">
                No telemetry loaded yet. Start the local agent or launch a simulation scenario.
              </div>
            ) : (
              <dl className="mt-4 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
                <div className="rounded-lg border border-border/70 bg-panel/50 p-3">
                  <dt className="text-slate-400">Adapter</dt>
                  <dd className="mt-0.5 font-medium text-slate-100">
                    {telemetry.adapter_name ?? "Unavailable"}
                  </dd>
                  <dd className="mt-0.5 truncate text-[11px] text-slate-400">
                    {telemetry.adapter_description ?? "—"}
                  </dd>
                </div>

                <div className="rounded-lg border border-border/70 bg-panel/50 p-3">
                  <dt className="text-slate-400">Band / Channel / Radio</dt>
                  <dd className="mt-0.5 font-mono text-slate-100">
                    {telemetry.frequency_band ?? "—"} · Ch {telemetry.channel ?? "—"}
                  </dd>
                  <dd className="mt-0.5 font-mono text-[11px] text-slate-400">
                    {telemetry.radio_type ?? "Radio unavailable"}
                  </dd>
                </div>

                <div className="rounded-lg border border-border/70 bg-panel/50 p-3">
                  <dt className="text-slate-400">Local IP / Default Gateway</dt>
                  <dd className="mt-0.5 font-mono text-slate-100">
                    {telemetry.local_ip_address ?? "Unavailable"}
                  </dd>
                  <dd className="mt-0.5 font-mono text-[11px] text-slate-400">
                    GW: {telemetry.default_gateway ?? "Unavailable"}
                  </dd>
                </div>

                <div className="rounded-lg border border-border/70 bg-panel/50 p-3">
                  <dt className="text-slate-400">DNS Servers</dt>
                  <dd className="mt-0.5 truncate font-mono text-slate-100">
                    {telemetry.dns_servers.length > 0 ? telemetry.dns_servers.join(", ") : "Unavailable"}
                  </dd>
                  <dd className="mt-0.5 font-mono text-[11px] text-slate-400">
                    Link RX/TX:{" "}
                    {telemetry.receive_rate_mbps !== null
                      ? `${telemetry.receive_rate_mbps} / ${telemetry.transmit_rate_mbps ?? "—"} Mbps`
                      : "Unavailable"}
                  </dd>
                </div>
              </dl>
            )}
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="rounded-xl border border-border bg-surface p-4">
              <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                <Activity className="h-3.5 w-3.5 text-amber-400" />
                Jitter
              </div>
              <div className="mt-1.5 font-mono text-xl font-semibold text-slate-100">
                {jitVal !== null ? `${jitVal.toFixed(2)} ms` : "Unavailable"}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-400">Sequential RTT delta</div>
            </div>

            <div className="rounded-xl border border-border bg-surface p-4">
              <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                <Gauge className="h-3.5 w-3.5 text-emerald-400" />
                Throughput
              </div>
              <div className="mt-1.5 font-mono text-xl font-semibold text-slate-100">
                {tpVal !== null ? `${tpVal.toFixed(1)} Mbps` : "Unavailable"}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-400">
                {tpVal !== null ? "Measured via iPerf3" : "iPerf3 not configured"}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-border bg-surface p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Radio className="h-4 w-4 text-sky-400" />
              Per-Probe ICMP RTT Samples
            </h2>
            <span className="font-mono text-[11px] text-slate-400">Live Ping Batch</span>
          </div>
          <PingSamplesChart tests={tests} />
        </div>

        <div className="rounded-xl border border-border bg-surface p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Cpu className="h-4 w-4 text-emerald-400" />
              Health Score Component Weights
            </h2>
            <span className="font-mono text-[11px] text-slate-400">Earned vs Max</span>
          </div>
          <ScoreWeightChart components={activeSession?.health_score.components ?? []} />
        </div>
      </div>

      {/* Recent Diagnostic Findings */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Diagnostic Findings
          </h2>
          {activeSession && (
            <button
              type="button"
              onClick={() => onNavigate("assistant")}
              className="text-xs font-medium text-sky-400 hover:text-sky-300"
            >
              Explain with AI Assistant →
            </button>
          )}
        </div>

        {!activeSession ? (
          <div className="py-8 text-center text-xs text-slate-400">
            No diagnostic session run yet. Click <strong>Start Diagnosis</strong> (when local agent is
            online) or launch a simulation scenario.
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            {activeSession.findings.map((f) => (
              <div key={f.id} className="rounded-lg border border-border bg-panel/60 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <SeverityBadge severity={f.severity} />
                    <h3 className="text-sm font-semibold text-slate-100">{f.title}</h3>
                  </div>
                  <span className="font-mono text-[11px] text-slate-400">
                    Confidence: {f.confidence}
                  </span>
                </div>
                <div className="mt-2 grid gap-3 text-xs md:grid-cols-2">
                  <div>
                    <div className="font-semibold text-slate-300">Confirmed Observations</div>
                    <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-300">
                      {f.confirmed_observations.map((obs, idx) => (
                        <li key={idx}>{obs}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div className="font-semibold text-slate-300">Probable Root Cause</div>
                    <p className="mt-1 text-slate-300">{f.probable_root_cause}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
