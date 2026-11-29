import type {
  AnomalyAlert,
  AppSettings,
  DiagnosticSession,
  DiagnosticTestResult,
} from "../types/diagnostics";

export const HISTORY_STORAGE_KEY = "wifi_doctor_history_v1";
export const SETTINGS_STORAGE_KEY = "wifi_doctor_settings_v1";
export const MAX_HISTORY_ENTRIES = 50;

export const DEFAULT_SETTINGS: AppSettings = {
  localAgentUrl: import.meta.env.VITE_LOCAL_AGENT_URL || "http://127.0.0.1:8787",
  cloudApiUrl: import.meta.env.VITE_CLOUD_API_URL || "http://127.0.0.1:8000",
  pingCount: 5,
  pingTarget: "1.1.1.1",
  dnsDomain: "example.com",
};

export interface HistoryLoadResult {
  sessions: DiagnosticSession[];
  recoveredFromCorruption: boolean;
}

function isValidSession(item: unknown): item is DiagnosticSession {
  if (!item || typeof item !== "object") return false;
  const obj = item as Record<string, unknown>;
  return (
    typeof obj.session_id === "string" &&
    typeof obj.created_at === "string" &&
    typeof obj.is_simulated === "boolean" &&
    typeof obj.telemetry === "object" &&
    obj.telemetry !== null &&
    Array.isArray(obj.tests) &&
    Array.isArray(obj.findings) &&
    typeof obj.health_score === "object" &&
    obj.health_score !== null &&
    typeof (obj.health_score as Record<string, unknown>).score === "number"
  );
}

export function loadHistory(): HistoryLoadResult {
  try {
    const raw = window.localStorage.getItem(HISTORY_STORAGE_KEY);
    if (!raw) return { sessions: [], recoveredFromCorruption: false };
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      window.localStorage.removeItem(HISTORY_STORAGE_KEY);
      return { sessions: [], recoveredFromCorruption: true };
    }
    const valid = parsed.filter(isValidSession).slice(0, MAX_HISTORY_ENTRIES);
    const corrupted = valid.length !== parsed.length;
    if (corrupted) {
      window.localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(valid));
    }
    return { sessions: valid, recoveredFromCorruption: corrupted };
  } catch {
    try {
      window.localStorage.removeItem(HISTORY_STORAGE_KEY);
    } catch {
      // Ignore storage write errors in restricted browser contexts.
    }
    return { sessions: [], recoveredFromCorruption: true };
  }
}

export function saveSessionToHistory(session: DiagnosticSession): DiagnosticSession[] {
  const { sessions } = loadHistory();
  const deduped = sessions.filter((s) => s.session_id !== session.session_id);
  const next = [session, ...deduped].slice(0, MAX_HISTORY_ENTRIES);
  window.localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(next));
  return next;
}

export function deleteHistorySession(sessionId: string): DiagnosticSession[] {
  const { sessions } = loadHistory();
  const next = sessions.filter((s) => s.session_id !== sessionId);
  window.localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(next));
  return next;
}

export function clearHistory(): DiagnosticSession[] {
  window.localStorage.removeItem(HISTORY_STORAGE_KEY);
  return [];
}

export function normalizeEndpointUrl(raw: unknown, fallback: string): string {
  if (typeof raw !== "string") return fallback;
  const trimmed = raw.trim().replace(/\/+$/, "");
  if (!trimmed) return fallback;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return trimmed;
    }
  } catch {
    // Reject relative paths like "/" or malformed URLs so baseURL never resolves to the SPA origin.
  }
  return fallback;
}

export function loadSettings(): AppSettings {
  try {
    const raw = window.localStorage.getItem(SETTINGS_STORAGE_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    const parsed = JSON.parse(raw) as Partial<AppSettings>;
    return {
      localAgentUrl: normalizeEndpointUrl(parsed.localAgentUrl, DEFAULT_SETTINGS.localAgentUrl),
      cloudApiUrl: normalizeEndpointUrl(parsed.cloudApiUrl, DEFAULT_SETTINGS.cloudApiUrl),
      pingCount:
        typeof parsed.pingCount === "number" && parsed.pingCount >= 1 && parsed.pingCount <= 10
          ? Math.round(parsed.pingCount)
          : DEFAULT_SETTINGS.pingCount,
      pingTarget:
        parsed.pingTarget === "1.1.1.1" ||
        parsed.pingTarget === "8.8.8.8" ||
        parsed.pingTarget === "9.9.9.9"
          ? parsed.pingTarget
          : DEFAULT_SETTINGS.pingTarget,
      dnsDomain:
        parsed.dnsDomain === "example.com" ||
        parsed.dnsDomain === "cloudflare.com" ||
        parsed.dnsDomain === "google.com"
          ? parsed.dnsDomain
          : DEFAULT_SETTINGS.dnsDomain,
    };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export function saveSettings(settings: AppSettings): void {
  window.localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
}

export function getNumericProbe(
  tests: DiagnosticTestResult[],
  testName: string,
): number | null {
  const found = tests.find((t) => t.test_name === testName);
  if (!found || typeof found.measured_value !== "number") return null;
  return found.measured_value;
}

/**
 * P6 Local Baseline Anomaly Detector:
 * Compares a real diagnostic session against prior real sessions in browser localStorage.
 * Never mixes simulated sessions into the baseline.
 */
export function detectLocalAnomalies(
  current: DiagnosticSession,
  history: DiagnosticSession[],
): AnomalyAlert[] {
  if (current.is_simulated) return [];

  const sameSsidReal = history.filter(
    (s) =>
      !s.is_simulated &&
      s.session_id !== current.session_id &&
      s.telemetry.collection_status === "connected" &&
      (!current.telemetry.ssid || s.telemetry.ssid === current.telemetry.ssid),
  );

  if (sameSsidReal.length < 3) return [];

  const alerts: AnomalyAlert[] = [];

  const evaluateHighAnomaly = (
    metric: string,
    label: string,
    unit: string,
    currentVal: number | null,
    pastVals: (number | null)[],
    minDelta: number,
  ) => {
    if (currentVal === null) return;
    const nums = pastVals.filter((v): v is number => v !== null);
    if (nums.length < 3) return;
    const mean = nums.reduce((a, b) => a + b, 0) / nums.length;
    const variance = nums.reduce((acc, v) => acc + (v - mean) ** 2, 0) / nums.length;
    const stddev = Math.sqrt(variance);
    const threshold = mean + Math.max(2 * stddev, minDelta);
    if (currentVal > threshold) {
      alerts.push({
        metric,
        label,
        current_value: Number(currentVal.toFixed(2)),
        unit,
        baseline_mean: Number(mean.toFixed(2)),
        baseline_stddev: Number(stddev.toFixed(2)),
        sample_count: nums.length,
        severity: currentVal > mean + Math.max(3 * stddev, minDelta * 1.8) ? "high" : "warn",
        summary: `${label} (${currentVal.toFixed(1)} ${unit}) is significantly above your local browser baseline (${mean.toFixed(1)} ${unit} across ${nums.length} prior real snapshots).`,
      });
    }
  };

  evaluateHighAnomaly(
    "ping_latency",
    "Ping Latency",
    "ms",
    getNumericProbe(current.tests, "ping_latency"),
    sameSsidReal.map((s) => getNumericProbe(s.tests, "ping_latency")),
    25,
  );
  evaluateHighAnomaly(
    "jitter_estimation",
    "Jitter",
    "ms",
    getNumericProbe(current.tests, "jitter_estimation"),
    sameSsidReal.map((s) => getNumericProbe(s.tests, "jitter_estimation")),
    12,
  );
  evaluateHighAnomaly(
    "packet_loss",
    "Packet Loss",
    "%",
    getNumericProbe(current.tests, "packet_loss"),
    sameSsidReal.map((s) => getNumericProbe(s.tests, "packet_loss")),
    2,
  );

  // Drop in signal quality
  const curSig = current.telemetry.signal_percent;
  const pastSigs = sameSsidReal
    .map((s) => s.telemetry.signal_percent)
    .filter((v): v is number => v !== null);
  if (curSig !== null && pastSigs.length >= 3) {
    const mean = pastSigs.reduce((a, b) => a + b, 0) / pastSigs.length;
    const variance = pastSigs.reduce((acc, v) => acc + (v - mean) ** 2, 0) / pastSigs.length;
    const stddev = Math.sqrt(variance);
    if (curSig < mean - Math.max(2 * stddev, 15)) {
      alerts.push({
        metric: "signal_percent",
        label: "Signal Strength Drop",
        current_value: curSig,
        unit: "%",
        baseline_mean: Number(mean.toFixed(1)),
        baseline_stddev: Number(stddev.toFixed(1)),
        sample_count: pastSigs.length,
        severity: curSig < 35 ? "high" : "warn",
        summary: `Signal strength (${curSig}%) dropped noticeably below your local baseline (${mean.toFixed(0)}% across ${pastSigs.length} prior real snapshots).`,
      });
    }
  }

  return alerts;
}

export function buildFallbackMarkdownReport(session: DiagnosticSession): string {
  const modeLabel = session.is_simulated
    ? `SIMULATED (${session.simulation_scenario})`
    : "LIVE LOCAL AGENT";
  const lines: string[] = [
    `# Wi-Fi Doctor AI — Diagnostic Report`,
    ``,
    `- **Session ID:** \`${session.session_id}\``,
    `- **Timestamp:** ${session.created_at}`,
    `- **Mode:** ${modeLabel}`,
    `- **Health Score:** ${session.health_score.score}/100 (${session.health_score.grade}) — *Application-defined composite score, non-IEEE-certified*`,
    ``,
    `## Wireless Telemetry`,
    `- **SSID:** ${session.telemetry.ssid ?? "Unavailable"}`,
    `- **Adapter:** ${session.telemetry.adapter_name ?? "Unavailable"} (${session.telemetry.adapter_status ?? "unknown"})`,
    `- **Signal:** ${session.telemetry.signal_percent !== null ? `${session.telemetry.signal_percent}%` : "Unavailable"}`,
    `- **Band / Channel / Radio:** ${session.telemetry.frequency_band ?? "—"} / Ch ${session.telemetry.channel ?? "—"} / ${session.telemetry.radio_type ?? "—"}`,
    `- **Local IP / Gateway:** ${session.telemetry.local_ip_address ?? "—"} / ${session.telemetry.default_gateway ?? "—"}`,
    `- **DNS Servers:** ${session.telemetry.dns_servers.join(", ") || "—"}`,
    ``,
    `## Probe Measurements`,
    ...session.tests.map(
      (t) =>
        `- **${t.test_name}** [${t.status.toUpperCase()}]: ${
          t.measured_value !== null ? `${t.measured_value}${t.unit ? ` ${t.unit}` : ""}` : "Unavailable"
        } (source: \`${t.measurement_source}\`)${t.error ? ` — ${t.error}` : ""}`,
    ),
    ``,
    `## Diagnostic Findings`,
    ...session.findings.flatMap((f) => [
      `### [${f.severity.toUpperCase()}] ${f.title}`,
      `- **Confirmed Observations:** ${f.confirmed_observations.join(" ")}`,
      `- **Probable Root Cause (Hypothesis):** ${f.probable_root_cause}`,
      `- **Confidence:** ${f.confidence}`,
      `- **Recommended Actions:**`,
      ...f.recommended_actions.map((a) => `  - ${a}`),
      `- **Verification:** ${f.verification_procedure}`,
      ``,
    ]),
  ];
  return lines.join("\n");
}
