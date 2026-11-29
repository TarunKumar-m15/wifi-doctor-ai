import type { ProbeStatus, SeverityLevel } from "../types/diagnostics";

export function ProbeStatusBadge({ status }: { status: ProbeStatus }) {
  const styles: Record<ProbeStatus, string> = {
    pass: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    warn: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    fail: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    unavailable: "bg-slate-700/40 text-slate-300 border-slate-600/50",
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wide ${styles[status]}`}
    >
      {status}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: SeverityLevel }) {
  const styles: Record<SeverityLevel, string> = {
    critical: "bg-rose-600/20 text-rose-300 border-rose-500/40",
    high: "bg-orange-500/20 text-orange-300 border-orange-500/40",
    medium: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    low: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    info: "bg-slate-700/40 text-slate-300 border-slate-600/50",
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wide ${styles[severity]}`}
    >
      {severity}
    </span>
  );
}

export function SimulationBadge({ scenario }: { scenario: string | null }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded border border-violet-500/40 bg-violet-500/15 px-2.5 py-0.5 font-mono text-xs font-medium text-violet-200">
      SIMULATED{scenario ? `: ${scenario}` : ""}
    </span>
  );
}
