import { CheckCircle2, Lock, Server, Settings as SettingsIcon, Terminal } from "lucide-react";
import { useState } from "react";

import type { AppSettings } from "../types/diagnostics";

interface SettingsPageProps {
  settings: AppSettings;
  agentOnline: boolean | null;
  cloudOnline: boolean | null;
  onSaveSettings: (next: AppSettings) => void;
  onTestConnections: (cfg?: AppSettings) => void;
}

export function SettingsPage({
  settings,
  agentOnline,
  cloudOnline,
  onSaveSettings,
  onTestConnections,
}: SettingsPageProps) {
  const [form, setForm] = useState<AppSettings>(settings);
  const [savedNotice, setSavedNotice] = useState(false);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    onSaveSettings(form);
    onTestConnections(form);
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 3000);
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-border bg-surface p-5">
        <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-100">
          <SettingsIcon className="h-5 w-5 text-sky-400" />
          Settings & Architecture Reference
        </h1>
        <p className="mt-1 text-xs text-slate-400">
          Configure local diagnostic agent endpoints, bounded probe counts, and review scoring &
          security guarantees.
        </p>
      </div>

      {/* Configuration Form */}
      <form onSubmit={handleSave} className="rounded-xl border border-border bg-surface p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          <Server className="h-4 w-4 text-sky-400" />
          Endpoint & Probe Settings
        </h2>

        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <label className="block text-xs">
            <span className="font-medium text-slate-300">
              Local Agent URL ({agentOnline ? "Online" : "Offline"})
            </span>
            <input
              type="url"
              value={form.localAgentUrl}
              onChange={(e) => setForm({ ...form, localAgentUrl: e.target.value })}
              className="mt-1.5 w-full rounded-lg border border-border bg-panel px-3 py-2 font-mono text-xs text-slate-100"
            />
          </label>

          <label className="block text-xs">
            <span className="font-medium text-slate-300">
              Cloud Backend URL ({cloudOnline ? "Online" : "Offline"})
            </span>
            <input
              type="url"
              value={form.cloudApiUrl}
              onChange={(e) => setForm({ ...form, cloudApiUrl: e.target.value })}
              className="mt-1.5 w-full rounded-lg border border-border bg-panel px-3 py-2 font-mono text-xs text-slate-100"
            />
          </label>

          <label className="block text-xs">
            <span className="font-medium text-slate-300">ICMP Probe Count (1–10)</span>
            <input
              type="number"
              min={1}
              max={10}
              value={form.pingCount}
              onChange={(e) =>
                setForm({ ...form, pingCount: Math.max(1, Math.min(10, Number(e.target.value) || 5)) })
              }
              className="mt-1.5 w-full rounded-lg border border-border bg-panel px-3 py-2 font-mono text-xs text-slate-100"
            />
          </label>

          <div className="grid grid-cols-2 gap-3">
            <label className="block text-xs">
              <span className="font-medium text-slate-300">Ping Target</span>
              <select
                value={form.pingTarget}
                onChange={(e) =>
                  setForm({
                    ...form,
                    pingTarget: e.target.value as AppSettings["pingTarget"],
                  })
                }
                className="mt-1.5 w-full rounded-lg border border-border bg-panel px-3 py-2 font-mono text-xs text-slate-100"
              >
                <option value="1.1.1.1">1.1.1.1</option>
                <option value="8.8.8.8">8.8.8.8</option>
                <option value="9.9.9.9">9.9.9.9</option>
              </select>
            </label>

            <label className="block text-xs">
              <span className="font-medium text-slate-300">DNS Domain</span>
              <select
                value={form.dnsDomain}
                onChange={(e) =>
                  setForm({
                    ...form,
                    dnsDomain: e.target.value as AppSettings["dnsDomain"],
                  })
                }
                className="mt-1.5 w-full rounded-lg border border-border bg-panel px-3 py-2 font-mono text-xs text-slate-100"
              >
                <option value="example.com">example.com</option>
                <option value="cloudflare.com">cloudflare.com</option>
                <option value="google.com">google.com</option>
              </select>
            </label>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="submit"
            className="rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            Save & Test Connections
          </button>
          {savedNotice && (
            <span className="inline-flex items-center gap-1.5 text-xs text-emerald-300">
              <CheckCircle2 className="h-4 w-4" /> Settings saved to browser localStorage.
            </span>
          )}
        </div>
      </form>

      {/* Local Agent Startup Guide */}
      <div className="rounded-xl border border-border bg-surface p-5 text-xs">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          <Terminal className="h-4 w-4 text-emerald-400" />
          Windows Local Diagnostic Agent Setup
        </h2>
        <p className="mt-2 text-slate-300">
          Run the local agent on your Windows laptop whenever you want live Wi-Fi telemetry and real
          ICMP/DNS probing:
        </p>
        <pre className="mt-3 overflow-x-auto rounded-lg border border-border bg-panel p-3.5 font-mono text-[11px] text-slate-200">
{`cd local-agent
uv sync --python 3.12
$env:LOCAL_AGENT_ALLOWED_ORIGINS="http://localhost:5173,https://your-vercel-app.vercel.app"
.venv\\Scripts\\python.exe run_agent.py`}
        </pre>
      </div>

      {/* Scoring & Security Transparency */}
      <div className="grid gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-border bg-surface p-5 text-xs">
          <h2 className="text-sm font-semibold text-slate-200">
            Transparent Health Score Weights
          </h2>
          <p className="mt-1 text-slate-400">
            Application-defined composite score (0–100), not an IEEE-certified measurement.
          </p>
          <ul className="mt-3 space-y-1.5 font-mono text-slate-300">
            <li>• Connectivity (Gateway + Internet): 25 pts (critical outage caps apply)</li>
            <li>• Packet Loss: 25 pts (0% = 25, ≥20% = 0)</li>
            <li>• Ping Latency (Avg RTT): 15 pts (≤35 ms = 15)</li>
            <li>• Jitter (Sequential Delta): 15 pts (≤5 ms = 15)</li>
            <li>• DNS Resolution: 10 pts (≤40 ms = 10, fail caps at 45)</li>
            <li>• Wi-Fi Signal Quality: 10 pts (≥75% = 10, excluded if unavailable)</li>
          </ul>
        </div>

        <div className="rounded-xl border border-border bg-surface p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
            <Lock className="h-4 w-4 text-amber-400" />
            Privacy & Security Boundaries
          </h2>
          <ul className="mt-3 space-y-1.5 text-slate-300">
            <li>• Local agent binds strictly to loopback 127.0.0.1 with Host-header & CORS checks.</li>
            <li>• Read-only diagnostics only: never reads Wi-Fi passwords (`key=clear`) or alters router settings.</li>
            <li>• History is saved only in this browser&apos;s localStorage (no external DB or cross-device sync).</li>
            <li>• Groq API key resides exclusively on the cloud backend (never exposed to browser code).</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
