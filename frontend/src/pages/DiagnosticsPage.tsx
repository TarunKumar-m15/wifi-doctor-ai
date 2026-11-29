import { FlaskConical, Network, Play, Server } from "lucide-react";

import { ProbeStatusBadge, SeverityBadge, SimulationBadge } from "../components/StatusBadges";
import type {
  DiagnosticSession,
  InterfaceInventoryResponse,
  SimulationScenario,
} from "../types/diagnostics";

const SCENARIOS: { id: SimulationScenario; label: string; description: string }[] = [
  { id: "healthy", label: "Healthy Network", description: "Strong 5 GHz link, low RTT, 0% loss" },
  { id: "weak_signal", label: "Weak Signal", description: "27% signal attenuation scenario" },
  { id: "high_latency", label: "High Latency", description: "235 ms external RTT vs 4 ms gateway" },
  { id: "packet_loss", label: "Packet Loss", description: "20% ICMP packet loss on 2.4 GHz" },
  { id: "high_jitter", label: "High Jitter", description: "64.5 ms jitter on shared 2.4 GHz channel" },
  { id: "dns_failure", label: "DNS Failure", description: "IP connectivity works; DNS queries time out" },
  { id: "gateway_failure", label: "Gateway Failure", description: "Local L2/L3 default gateway unreachable" },
];

interface DiagnosticsPageProps {
  agentOnline: boolean | null;
  activeSession: DiagnosticSession | null;
  inventory: InterfaceInventoryResponse | null;
  simulationOrigin: "local_agent" | "browser_fallback" | null;
  isRunningDiagnosis: boolean;
  onStartDiagnosis: () => void;
  onRunSimulation: (scenario: SimulationScenario) => void;
}

export function DiagnosticsPage({
  agentOnline,
  activeSession,
  inventory,
  simulationOrigin,
  isRunningDiagnosis,
  onStartDiagnosis,
  onRunSimulation,
}: DiagnosticsPageProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-border bg-surface p-5 md:flex-row md:items-center">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Network Diagnostics & Simulation</h1>
          <p className="mt-1 text-xs text-slate-400">
            Inspect individual probe results, Windows interface inventory, or test deterministic
            failure scenarios through the diagnostic engine.
          </p>
        </div>
        <button
          type="button"
          onClick={onStartDiagnosis}
          disabled={!agentOnline || isRunningDiagnosis}
          className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:bg-slate-700 disabled:text-slate-400"
        >
          <Play className="h-3.5 w-3.5" />
          {isRunningDiagnosis ? "Running..." : "Run Live Probes"}
        </button>
      </div>

      {/* Controlled Simulation Panel */}
      <div className="rounded-xl border border-violet-500/30 bg-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-violet-400" />
            <h2 className="text-sm font-semibold text-slate-100">
              Controlled Simulation Mode (Deterministic Fixtures)
            </h2>
          </div>
          {activeSession?.is_simulated && (
            <div className="flex items-center gap-2">
              <SimulationBadge scenario={activeSession.simulation_scenario} />
              {simulationOrigin && (
                <span className="font-mono text-[11px] text-slate-400">
                  ({simulationOrigin === "local_agent" ? "Python Engine" : "Browser Demo Fixture"})
                </span>
              )}
            </div>
          )}
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Simulated readings are explicitly labelled and stored separately from live measurements.
        </p>

        <div className="mt-4 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          {SCENARIOS.map((sc) => {
            const active =
              activeSession?.is_simulated && activeSession.simulation_scenario === sc.id;
            return (
              <button
                key={sc.id}
                type="button"
                disabled={isRunningDiagnosis}
                onClick={() => onRunSimulation(sc.id)}
                className={`rounded-lg border p-3 text-left transition ${
                  active
                    ? "border-violet-400 bg-violet-500/15"
                    : "border-border bg-panel/60 hover:border-slate-500"
                }`}
              >
                <div className="text-xs font-semibold text-slate-100">{sc.label}</div>
                <div className="mt-1 text-[11px] text-slate-400">{sc.description}</div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Probe-by-Probe Results */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          <Network className="h-4 w-4 text-sky-400" />
          Independent Diagnostic Probes
        </h2>

        {!activeSession ? (
          <div className="py-8 text-center text-xs text-slate-400">
            Run live diagnostics or trigger any simulation scenario above to inspect probe details.
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-xs">
              <thead>
                <tr className="border-b border-border text-slate-400">
                  <th className="pb-2.5 font-medium">Probe</th>
                  <th className="pb-2.5 font-medium">Status</th>
                  <th className="pb-2.5 font-medium">Measured Value</th>
                  <th className="pb-2.5 font-medium">Source</th>
                  <th className="pb-2.5 font-medium">Notes / Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {activeSession.tests.map((test) => (
                  <tr key={test.test_name} className="align-top">
                    <td className="py-3 pr-3 font-mono font-medium text-slate-100">
                      {test.test_name}
                    </td>
                    <td className="py-3 pr-3">
                      <ProbeStatusBadge status={test.status} />
                    </td>
                    <td className="py-3 pr-3 font-mono text-slate-200">
                      {test.measured_value !== null && test.measured_value !== undefined
                        ? `${String(test.measured_value)}${test.unit ? ` ${test.unit}` : ""}`
                        : "Unavailable"}
                    </td>
                    <td className="py-3 pr-3 font-mono text-[11px] text-slate-400">
                      {test.measurement_source}
                    </td>
                    <td className="py-3 text-slate-300">
                      {test.error ? (
                        <span className="text-amber-200">{test.error}</span>
                      ) : (
                        <span className="font-mono text-[11px] text-slate-400">
                          {JSON.stringify(test.details)}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Detailed Findings + Recommended Actions */}
      {activeSession && (
        <div className="rounded-xl border border-border bg-surface p-5">
          <h2 className="text-sm font-semibold text-slate-200">
            Rule Engine Findings & Verification Steps
          </h2>
          <div className="mt-4 space-y-4">
            {activeSession.findings.map((finding) => (
              <div key={finding.id} className="rounded-lg border border-border bg-panel/50 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <SeverityBadge severity={finding.severity} />
                    <h3 className="text-sm font-semibold text-slate-100">{finding.title}</h3>
                  </div>
                  <span className="font-mono text-[11px] text-slate-400">
                    {finding.category} · confidence: {finding.confidence}
                  </span>
                </div>

                <div className="mt-3 grid gap-4 text-xs md:grid-cols-2">
                  <div className="space-y-2">
                    <div>
                      <div className="font-semibold text-slate-300">Confirmed Observations</div>
                      <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-300">
                        {finding.confirmed_observations.map((obs, i) => (
                          <li key={i}>{obs}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <div className="font-semibold text-slate-300">Probable Root Cause (Hypothesis)</div>
                      <p className="mt-1 text-slate-300">{finding.probable_root_cause}</p>
                    </div>
                    {finding.possible_explanations.length > 0 && (
                      <div>
                        <div className="font-semibold text-slate-300">Possible Explanations</div>
                        <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-400">
                          {finding.possible_explanations.map((exp, i) => (
                            <li key={i}>{exp}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  <div className="space-y-2">
                    <div>
                      <div className="font-semibold text-slate-300">Recommended Actions</div>
                      <ol className="mt-1 list-decimal space-y-1 pl-4 text-slate-300">
                        {finding.recommended_actions.map((act, i) => (
                          <li key={i}>{act}</li>
                        ))}
                      </ol>
                    </div>
                    <div className="rounded border border-emerald-500/20 bg-emerald-500/5 p-2.5">
                      <div className="font-semibold text-emerald-300">Verification Procedure</div>
                      <p className="mt-0.5 text-slate-300">{finding.verification_procedure}</p>
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* OS Adapter Inventory */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          <Server className="h-4 w-4 text-slate-400" />
          Local Adapter Inventory
        </h2>
        {!inventory ? (
          <p className="mt-3 text-xs text-slate-400">
            Adapter inventory requires the local Windows diagnostic agent to be online.
          </p>
        ) : (
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {inventory.system_interfaces.map((iface) => (
              <div
                key={iface.name}
                className="flex items-center justify-between rounded-lg border border-border bg-panel/40 px-3.5 py-2.5 text-xs"
              >
                <div>
                  <div className="font-medium text-slate-200">{iface.name}</div>
                  <div className="font-mono text-[11px] text-slate-400">
                    {iface.ipv4_addresses.join(", ") || "No IPv4"} · MTU {iface.mtu ?? "—"}
                  </div>
                </div>
                <span
                  className={`rounded px-2 py-0.5 font-mono text-[11px] ${
                    iface.is_up
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-slate-700/50 text-slate-400"
                  }`}
                >
                  {iface.is_up ? "UP" : "DOWN"}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
