import { AlertCircle, ArrowLeftRight, Database, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import { HistoryTrendChart } from "../charts/NetworkCharts";
import { SimulationBadge } from "../components/StatusBadges";
import type { DiagnosticSession } from "../types/diagnostics";
import { getNumericProbe, MAX_HISTORY_ENTRIES } from "../utils/historyStorage";

interface HistoryPageProps {
  history: DiagnosticSession[];
  historyCorrupted: boolean;
  onDismissCorruption: () => void;
  onSelectSession: (session: DiagnosticSession) => void;
  onDeleteSession: (sessionId: string) => void;
  onClearAll: () => void;
}

export function HistoryPage({
  history,
  historyCorrupted,
  onDismissCorruption,
  onSelectSession,
  onDeleteSession,
  onClearAll,
}: HistoryPageProps) {
  const [filterMode, setFilterMode] = useState<"real" | "simulated" | "all">("real");
  const [compareA, setCompareA] = useState<string>("");
  const [compareB, setCompareB] = useState<string>("");

  const filtered = useMemo(() => {
    if (filterMode === "real") return history.filter((s) => !s.is_simulated);
    if (filterMode === "simulated") return history.filter((s) => s.is_simulated);
    return history;
  }, [history, filterMode]);

  const sessionA = history.find((s) => s.session_id === compareA) ?? null;
  const sessionB = history.find((s) => s.session_id === compareB) ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-border bg-surface p-5 md:flex-row md:items-center">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Performance History & Comparison</h1>
          <p className="mt-1 text-xs text-slate-400">
            Stored strictly in this browser&apos;s <code className="font-mono">localStorage</code>{" "}
            (max {MAX_HISTORY_ENTRIES} entries). Not synced across devices or shared to a cloud
            database.
          </p>
        </div>

        <button
          type="button"
          onClick={onClearAll}
          disabled={history.length === 0}
          className="inline-flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2 text-xs font-medium text-rose-200 hover:bg-rose-500/20 disabled:opacity-40"
        >
          <Trash2 className="h-3.5 w-3.5" />
          Clear All History
        </button>
      </div>

      {historyCorrupted && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-amber-200">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              Corrupted entries were detected in browser localStorage and safely quarantined/cleared.
            </span>
          </div>
          <button
            type="button"
            onClick={onDismissCorruption}
            className="rounded border border-amber-400/40 px-2.5 py-1 text-[11px]"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Filter Tabs + Trend Chart */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs">
            <Database className="h-4 w-4 text-sky-400" />
            <span className="font-semibold text-slate-200">Trend Over Time</span>
          </div>
          <div className="inline-flex rounded-lg border border-border bg-panel p-0.5 text-xs">
            {(["real", "simulated", "all"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setFilterMode(mode)}
                className={`rounded-md px-3 py-1 font-medium capitalize transition ${
                  filterMode === mode
                    ? "bg-sky-500 text-slate-950"
                    : "text-slate-300 hover:text-slate-100"
                }`}
              >
                {mode === "real" ? "Real Only" : mode === "simulated" ? "Simulated Only" : "All"}
              </button>
            ))}
          </div>
        </div>
        <HistoryTrendChart sessions={filtered} />
      </div>

      {/* Side-by-side Performance Comparison */}
      {history.length >= 2 && (
        <div className="rounded-xl border border-border bg-surface p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
            <ArrowLeftRight className="h-4 w-4 text-sky-400" />
            Compare Two Diagnostic Sessions
          </h2>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <select
              aria-label="Session A"
              value={compareA}
              onChange={(e) => setCompareA(e.target.value)}
              className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-slate-200"
            >
              <option value="">Select baseline session A...</option>
              {history.map((s) => (
                <option key={s.session_id} value={s.session_id}>
                  {new Date(s.created_at).toLocaleString()} · {s.telemetry.ssid ?? "Disconnected"} ·{" "}
                  {s.is_simulated ? `[SIM:${s.simulation_scenario}]` : "[REAL]"} ({s.health_score.score}/100)
                </option>
              ))}
            </select>

            <select
              aria-label="Session B"
              value={compareB}
              onChange={(e) => setCompareB(e.target.value)}
              className="rounded-lg border border-border bg-panel px-3 py-2 text-xs text-slate-200"
            >
              <option value="">Select comparison session B...</option>
              {history.map((s) => (
                <option key={s.session_id} value={s.session_id}>
                  {new Date(s.created_at).toLocaleString()} · {s.telemetry.ssid ?? "Disconnected"} ·{" "}
                  {s.is_simulated ? `[SIM:${s.simulation_scenario}]` : "[REAL]"} ({s.health_score.score}/100)
                </option>
              ))}
            </select>
          </div>

          {sessionA && sessionB && (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-slate-400">
                    <th className="pb-2">Metric</th>
                    <th className="pb-2">Session A</th>
                    <th className="pb-2">Session B</th>
                    <th className="pb-2">Delta (B - A)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/60 font-mono">
                  {(
                    [
                      ["Health Score", sessionA.health_score.score, sessionB.health_score.score, "pts"],
                      ["Signal %", sessionA.telemetry.signal_percent, sessionB.telemetry.signal_percent, "%"],
                      [
                        "Latency",
                        getNumericProbe(sessionA.tests, "ping_latency"),
                        getNumericProbe(sessionB.tests, "ping_latency"),
                        "ms",
                      ],
                      [
                        "Jitter",
                        getNumericProbe(sessionA.tests, "jitter_estimation"),
                        getNumericProbe(sessionB.tests, "jitter_estimation"),
                        "ms",
                      ],
                      [
                        "Packet Loss",
                        getNumericProbe(sessionA.tests, "packet_loss"),
                        getNumericProbe(sessionB.tests, "packet_loss"),
                        "%",
                      ],
                    ] as const
                  ).map(([label, aVal, bVal, unit]) => {
                    const delta =
                      typeof aVal === "number" && typeof bVal === "number"
                        ? (bVal - aVal).toFixed(1)
                        : "—";
                    return (
                      <tr key={label}>
                        <td className="py-2 font-sans text-slate-300">{label}</td>
                        <td className="py-2 text-slate-200">{aVal ?? "—"} {aVal !== null ? unit : ""}</td>
                        <td className="py-2 text-slate-200">{bVal ?? "—"} {bVal !== null ? unit : ""}</td>
                        <td className="py-2 text-sky-300">
                          {delta !== "—" && Number(delta) > 0 ? `+${delta}` : delta} {delta !== "—" ? unit : ""}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Session List */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <h2 className="text-sm font-semibold text-slate-200">
          Saved Sessions ({filtered.length})
        </h2>
        {filtered.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400">
            No {filterMode === "all" ? "" : filterMode} sessions stored in browser history yet.
          </div>
        ) : (
          <div className="mt-4 space-y-2.5">
            {filtered.map((s) => (
              <div
                key={s.session_id}
                className="flex flex-col justify-between gap-3 rounded-lg border border-border bg-panel/50 p-3.5 text-xs sm:flex-row sm:items-center"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-semibold text-slate-100">
                      {s.health_score.score}/100 ({s.health_score.grade})
                    </span>
                    <span className="text-slate-300">{s.telemetry.ssid ?? "No SSID"}</span>
                    {s.is_simulated ? (
                      <SimulationBadge scenario={s.simulation_scenario} />
                    ) : (
                      <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
                        REAL
                      </span>
                    )}
                  </div>
                  <div className="font-mono text-[11px] text-slate-400">
                    {new Date(s.created_at).toLocaleString()} · RTT{" "}
                    {getNumericProbe(s.tests, "ping_latency") ?? "—"} ms · Loss{" "}
                    {getNumericProbe(s.tests, "packet_loss") ?? "—"}%
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onSelectSession(s)}
                    className="rounded border border-border bg-surface px-3 py-1.5 font-medium text-slate-200 hover:border-sky-500/60"
                  >
                    Inspect
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteSession(s.session_id)}
                    aria-label={`Delete ${s.session_id}`}
                    className="rounded border border-rose-500/30 p-1.5 text-rose-300 hover:bg-rose-500/15"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
