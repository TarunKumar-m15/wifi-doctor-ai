import {
  Activity,
  Bot,
  FileText,
  History,
  LayoutDashboard,
  Menu,
  Network,
  Settings,
  Wifi,
  X,
} from "lucide-react";
import { useState } from "react";

import { useWifiDoctor } from "./hooks/useWifiDoctor";
import { AssistantPage } from "./pages/AssistantPage";
import { DiagnosticsPage } from "./pages/DiagnosticsPage";
import { HistoryPage } from "./pages/HistoryPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PacketAnalysisPage } from "./pages/PacketAnalysisPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import type { AIDiagnosisResponse } from "./types/diagnostics";

type TabId =
  | "overview"
  | "diagnostics"
  | "packet"
  | "assistant"
  | "history"
  | "reports"
  | "settings";

const NAV_ITEMS: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "diagnostics", label: "Diagnostics", icon: Activity },
  { id: "packet", label: "Packet Analysis", icon: Network },
  { id: "assistant", label: "AI Assistant", icon: Bot },
  { id: "history", label: "History", icon: History },
  { id: "reports", label: "Reports", icon: FileText },
  { id: "settings", label: "Settings & About", icon: Settings },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [aiDiagnosis, setAiDiagnosis] = useState<AIDiagnosisResponse | null>(null);

  const doctor = useWifiDoctor();

  const navigate = (tab: string) => {
    if (NAV_ITEMS.some((item) => item.id === tab)) {
      setActiveTab(tab as TabId);
    }
    setMobileMenuOpen(false);
  };

  return (
    <div className="min-h-screen bg-canvas text-slate-100 lg:flex">
      {/* Mobile Header */}
      <header className="no-print flex items-center justify-between border-b border-border bg-surface px-4 py-3 lg:hidden">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400">
            <Wifi className="h-4 w-4" />
          </div>
          <span className="text-sm font-semibold tracking-tight">Wi-Fi Doctor AI</span>
        </div>
        <button
          type="button"
          onClick={() => setMobileMenuOpen((v) => !v)}
          aria-label="Toggle navigation"
          className="rounded-lg border border-border p-1.5 text-slate-300"
        >
          {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      {/* Sidebar */}
      <aside
        className={`no-print fixed inset-y-0 left-0 z-40 w-64 shrink-0 border-r border-border bg-surface p-4 transition-transform lg:static lg:translate-x-0 ${
          mobileMenuOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="hidden items-center gap-2.5 px-2 pb-5 lg:flex">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-sky-500/30 bg-sky-500/15 text-sky-400">
            <Wifi className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-slate-100">
              Wi-Fi Doctor AI
            </div>
            <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
              Observability NOC
            </div>
          </div>
        </div>

        <nav className="space-y-1" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => navigate(item.id)}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-xs font-medium transition ${
                  active
                    ? "border border-sky-500/30 bg-sky-500/15 text-sky-200"
                    : "border border-transparent text-slate-400 hover:bg-panel/60 hover:text-slate-100"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="mt-6 space-y-2 rounded-xl border border-border bg-panel/50 p-3.5 text-[11px]">
          <div className="font-semibold uppercase tracking-wider text-slate-400">
            Service Links
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-300">Local Agent</span>
            <span
              className={`font-mono ${
                doctor.agentOnline
                  ? "text-emerald-400"
                  : doctor.agentOnline === false
                    ? "text-amber-400"
                    : "text-slate-400"
              }`}
            >
              {doctor.agentOnline ? "ONLINE" : doctor.agentOnline === false ? "OFFLINE" : "..."}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-300">Cloud AI API</span>
            <span
              className={`font-mono ${
                doctor.cloudOnline
                  ? "text-emerald-400"
                  : doctor.cloudOnline === false
                    ? "text-rose-400"
                    : "text-slate-400"
              }`}
            >
              {doctor.cloudOnline ? "ONLINE" : doctor.cloudOnline === false ? "OFFLINE" : "..."}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
        <div className="mx-auto max-w-6xl">
          {activeTab === "overview" && (
            <OverviewPage
              agentOnline={doctor.agentOnline}
              telemetry={doctor.displayedTelemetry}
              activeSession={doctor.activeSession}
              anomalies={doctor.anomalies}
              isLoadingTelemetry={doctor.isLoadingTelemetry}
              isRunningDiagnosis={doctor.isRunningDiagnosis}
              errorMessage={doctor.errorMessage}
              onStartDiagnosis={doctor.startDiagnosis}
              onRefresh={() => doctor.refreshConnections()}
              onRunSimulation={doctor.startSimulation}
              onNavigate={navigate}
            />
          )}

          {activeTab === "diagnostics" && (
            <DiagnosticsPage
              agentOnline={doctor.agentOnline}
              activeSession={doctor.activeSession}
              inventory={doctor.inventory}
              simulationOrigin={doctor.simulationOrigin}
              isRunningDiagnosis={doctor.isRunningDiagnosis}
              onStartDiagnosis={doctor.startDiagnosis}
              onRunSimulation={doctor.startSimulation}
            />
          )}

          {activeTab === "packet" && (
            <PacketAnalysisPage
              localAgentUrl={doctor.settings.localAgentUrl}
              cloudApiUrl={doctor.settings.cloudApiUrl}
              agentOnline={doctor.agentOnline}
            />
          )}

          {activeTab === "assistant" && (
            <AssistantPage
              cloudApiUrl={doctor.settings.cloudApiUrl}
              cloudOnline={doctor.cloudOnline}
              cloudHealth={doctor.cloudHealth}
              activeSession={doctor.activeSession}
              aiDiagnosis={aiDiagnosis}
              onAiDiagnosisChange={setAiDiagnosis}
            />
          )}

          {activeTab === "history" && (
            <HistoryPage
              history={doctor.history}
              historyCorrupted={doctor.historyCorrupted}
              onDismissCorruption={doctor.dismissCorruptionNotice}
              onSelectSession={(session) => {
                doctor.setActiveSession(session);
                navigate("overview");
              }}
              onDeleteSession={doctor.removeHistoryItem}
              onClearAll={doctor.clearAllHistory}
            />
          )}

          {activeTab === "reports" && (
            <ReportsPage
              cloudApiUrl={doctor.settings.cloudApiUrl}
              activeSession={doctor.activeSession}
              aiDiagnosis={aiDiagnosis}
            />
          )}

          {activeTab === "settings" && (
            <SettingsPage
              settings={doctor.settings}
              agentOnline={doctor.agentOnline}
              cloudOnline={doctor.cloudOnline}
              onSaveSettings={doctor.updateSettings}
              onTestConnections={(cfg) => void doctor.refreshConnections(cfg)}
            />
          )}
        </div>
      </main>
    </div>
  );
}
