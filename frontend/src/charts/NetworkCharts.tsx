import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type {
  DiagnosticSession,
  DiagnosticTestResult,
  HealthScoreComponent,
} from "../types/diagnostics";
import { getNumericProbe } from "../utils/historyStorage";

export function PingSamplesChart({ tests }: { tests: DiagnosticTestResult[] }) {
  const pingTest = tests.find((t) => t.test_name === "ping_latency");
  const rawRtts = pingTest?.details?.rtts_ms;
  const rtts = Array.isArray(rawRtts)
    ? rawRtts.filter((v): v is number => typeof v === "number")
    : [];

  if (rtts.length === 0) {
    return (
      <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-border bg-panel/30 text-xs text-slate-400">
        No per-packet ICMP RTT samples available for this session.
      </div>
    );
  }

  const data = rtts.map((rtt, idx) => ({
    probe: `#${idx + 1}`,
    rttMs: rtt,
  }));

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="probe" stroke="#94a3b8" fontSize={11} />
          <YAxis stroke="#94a3b8" fontSize={11} unit="ms" />
          <Tooltip
            contentStyle={{
              backgroundColor: "#0f172a",
              borderColor: "#334155",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
          <Bar dataKey="rttMs" name="ICMP RTT (ms)" fill="#38bdf8" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function ScoreWeightChart({ components }: { components: HealthScoreComponent[] }) {
  if (components.length === 0) {
    return (
      <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-border bg-panel/30 text-xs text-slate-400">
        Score component chart will appear once probes run.
      </div>
    );
  }

  const data = components.map((c) => ({
    name: c.component.replace("_", " "),
    earned: Number(c.earned_points.toFixed(1)),
    max: c.max_points,
  }));

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
          <YAxis stroke="#94a3b8" fontSize={11} />
          <Tooltip
            contentStyle={{
              backgroundColor: "#0f172a",
              borderColor: "#334155",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
          <Bar dataKey="max" name="Max Weight" fill="#1e293b" radius={[4, 4, 0, 0]} />
          <Bar dataKey="earned" name="Earned Pts" fill="#10b981" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function HistoryTrendChart({ sessions }: { sessions: DiagnosticSession[] }) {
  if (sessions.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center rounded-lg border border-dashed border-border bg-panel/30 text-xs text-slate-400">
        No matching sessions in browser history yet.
      </div>
    );
  }

  const ordered = [...sessions].reverse().map((s) => ({
    time: new Date(s.created_at).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    }),
    score: s.health_score.score,
    latency: getNumericProbe(s.tests, "ping_latency"),
    jitter: getNumericProbe(s.tests, "jitter_estimation"),
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={ordered} margin={{ top: 10, right: 16, left: -10, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="time" stroke="#94a3b8" fontSize={11} />
          <YAxis stroke="#94a3b8" fontSize={11} />
          <Tooltip
            contentStyle={{
              backgroundColor: "#0f172a",
              borderColor: "#334155",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
          <Line
            type="monotone"
            dataKey="score"
            name="Health Score"
            stroke="#10b981"
            strokeWidth={2}
            dot={{ r: 3 }}
          />
          <Line
            type="monotone"
            dataKey="latency"
            name="Latency (ms)"
            stroke="#38bdf8"
            strokeWidth={2}
            connectNulls
            dot={{ r: 3 }}
          />
          <Line
            type="monotone"
            dataKey="jitter"
            name="Jitter (ms)"
            stroke="#f59e0b"
            strokeWidth={2}
            connectNulls
            dot={{ r: 3 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
