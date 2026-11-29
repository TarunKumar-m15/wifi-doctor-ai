import { ShieldAlert, Info } from "lucide-react";

import type { HealthScoreResult } from "../types/diagnostics";
import { ProbeStatusBadge } from "./StatusBadges";

function scoreColor(score: number): string {
  if (score >= 85) return "text-emerald-400";
  if (score >= 70) return "text-sky-400";
  if (score >= 50) return "text-amber-400";
  return "text-rose-400";
}

function ringStroke(score: number): string {
  if (score >= 85) return "stroke-emerald-400";
  if (score >= 70) return "stroke-sky-400";
  if (score >= 50) return "stroke-amber-400";
  return "stroke-rose-400";
}

export function HealthScoreCard({ scoreResult }: { scoreResult: HealthScoreResult | null }) {
  if (!scoreResult) {
    return (
      <div className="rounded-xl border border-border bg-surface p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Network Health Score
          </h2>
          <span className="font-mono text-xs text-slate-500">0–100 scale</span>
        </div>
        <div className="mt-6 flex flex-col items-center justify-center py-6 text-center">
          <div className="font-mono text-4xl font-bold text-slate-600">--</div>
          <p className="mt-2 max-w-xs text-xs text-slate-400">
            Run a live diagnosis or select a simulation scenario to calculate an evidence-based
            composite health score.
          </p>
        </div>
      </div>
    );
  }

  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (scoreResult.score / 100) * circumference;

  return (
    <div className="rounded-xl border border-border bg-surface p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
          Network Health Score
        </h2>
        <span className="rounded border border-slate-700 bg-panel px-2 py-0.5 font-mono text-[11px] text-slate-300">
          Coverage: {scoreResult.measured_weight_coverage_percent.toFixed(0)}%
        </span>
      </div>

      <div className="mt-4 flex flex-col items-center gap-4 sm:flex-row">
        <div className="relative flex h-28 w-28 shrink-0 items-center justify-center">
          <svg className="h-28 w-28 -rotate-90" viewBox="0 0 100 100" aria-hidden="true">
            <circle
              cx="50"
              cy="50"
              r={radius}
              className="fill-none stroke-slate-800"
              strokeWidth="8"
            />
            <circle
              cx="50"
              cy="50"
              r={radius}
              className={`fill-none transition-all duration-500 ${ringStroke(scoreResult.score)}`}
              strokeWidth="8"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={offset}
            />
          </svg>
          <div className="absolute flex flex-col items-center">
            <span className={`font-mono text-2xl font-bold ${scoreColor(scoreResult.score)}`}>
              {scoreResult.score}
            </span>
            <span className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
              {scoreResult.grade}
            </span>
          </div>
        </div>

        <div className="flex-1 space-y-2 text-xs text-slate-300">
          <p className="leading-relaxed">{scoreResult.explanation}</p>
          {scoreResult.cap_reason && (
            <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 p-2 text-rose-200">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <span>{scoreResult.cap_reason}</span>
            </div>
          )}
          <div className="flex items-start gap-1.5 text-[11px] text-slate-400">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
            <span>{scoreResult.certification_note}</span>
          </div>
        </div>
      </div>

      {scoreResult.components.length > 0 && (
        <div className="mt-5 space-y-2 border-t border-border pt-4">
          <div className="text-xs font-medium text-slate-400">Score Attribution</div>
          <div className="grid gap-2">
            {scoreResult.components.map((c) => (
              <div
                key={c.component}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/70 bg-panel/60 px-3 py-2 text-xs"
              >
                <div className="flex items-center gap-2">
                  <ProbeStatusBadge status={c.status} />
                  <span className="font-medium text-slate-200">{c.label}</span>
                </div>
                <div className="flex items-center gap-3 font-mono text-slate-300">
                  <span className="text-slate-400">
                    {c.raw_value !== null && c.raw_value !== undefined
                      ? `${String(c.raw_value)}${c.unit ? ` ${c.unit}` : ""}`
                      : "Unavailable"}
                  </span>
                  <span className="font-semibold text-slate-100">
                    {c.included_in_denominator
                      ? `${c.earned_points.toFixed(1)} / ${c.max_points.toFixed(0)} pts`
                      : "Excluded"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
