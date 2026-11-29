import { Download, FileJson, FileText, Printer } from "lucide-react";
import { useState } from "react";

import { SimulationBadge } from "../components/StatusBadges";
import { requestCloudReport } from "../services/cloudBackendApi";
import { describeAxiosError } from "../services/localAgentApi";
import type { AIDiagnosisResponse, DiagnosticSession } from "../types/diagnostics";
import { buildFallbackMarkdownReport } from "../utils/historyStorage";

interface ReportsPageProps {
  cloudApiUrl: string;
  activeSession: DiagnosticSession | null;
  aiDiagnosis: AIDiagnosisResponse | null;
}

function downloadFile(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function ReportsPage({ cloudApiUrl, activeSession, aiDiagnosis }: ReportsPageProps) {
  const [cloudMarkdown, setCloudMarkdown] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [reportNotice, setReportNotice] = useState<string | null>(null);

  if (!activeSession) {
    return (
      <div className="rounded-xl border border-border bg-surface p-8 text-center">
        <FileText className="mx-auto h-8 w-8 text-slate-500" />
        <h1 className="mt-3 text-lg font-semibold text-slate-200">Diagnostic Reports</h1>
        <p className="mt-1 text-xs text-slate-400">
          Run a diagnostic session or select one from Performance History to preview and export JSON,
          Markdown, or PDF reports.
        </p>
      </div>
    );
  }

  const markdownPreview = cloudMarkdown ?? buildFallbackMarkdownReport(activeSession);

  const handleCloudReport = async () => {
    setIsGenerating(true);
    setReportNotice(null);
    try {
      const resp = await requestCloudReport(cloudApiUrl, activeSession, aiDiagnosis);
      setCloudMarkdown(resp.markdown_report);
      setReportNotice("Generated structured report via Cloud Backend.");
    } catch (err) {
      setReportNotice(
        `Cloud backend unreachable (${describeAxiosError(err)}); using local deterministic report export.`,
      );
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-col justify-between gap-4 rounded-xl border border-border bg-surface p-5 lg:flex-row lg:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold text-slate-100">Diagnostic Report Export</h1>
            {activeSession.is_simulated && (
              <SimulationBadge scenario={activeSession.simulation_scenario} />
            )}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Export raw session JSON, structured Markdown, or print-ready PDF via browser print.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleCloudReport}
            disabled={isGenerating}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-500 disabled:opacity-50"
          >
            <FileText className="h-3.5 w-3.5" />
            {isGenerating ? "Formatting..." : "Format via Cloud API"}
          </button>

          <button
            type="button"
            onClick={() =>
              downloadFile(
                `wifi-doctor-${activeSession.session_id}.json`,
                JSON.stringify(activeSession, null, 2),
                "application/json",
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-500"
          >
            <FileJson className="h-3.5 w-3.5" />
            Export JSON
          </button>

          <button
            type="button"
            onClick={() =>
              downloadFile(
                `wifi-doctor-${activeSession.session_id}.md`,
                markdownPreview,
                "text/markdown",
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-panel px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-500"
          >
            <Download className="h-3.5 w-3.5" />
            Export Markdown
          </button>

          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            <Printer className="h-3.5 w-3.5" />
            Print / Save PDF
          </button>
        </div>
      </div>

      {reportNotice && (
        <div className="no-print rounded-lg border border-border bg-panel px-4 py-2.5 text-xs text-slate-300">
          {reportNotice}
        </div>
      )}

      {/* Printable Report Surface */}
      <div className="print-surface rounded-xl border border-border bg-surface p-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
          <div>
            <h2 className="text-lg font-bold">Wi-Fi Doctor AI — Diagnostic Report</h2>
            <div className="mt-1 font-mono text-xs text-slate-400">
              Session {activeSession.session_id} · {new Date(activeSession.created_at).toLocaleString()}
            </div>
          </div>
          <div className="text-right">
            <div className="font-mono text-2xl font-bold">
              {activeSession.health_score.score}/100 ({activeSession.health_score.grade})
            </div>
            <div className="text-[11px] text-slate-400">
              {activeSession.is_simulated ? "SIMULATED FIXTURE" : "LIVE LOCAL AGENT"}
            </div>
          </div>
        </div>

        <pre className="mt-4 whitespace-pre-wrap font-mono text-xs leading-relaxed text-slate-200 print:text-slate-900">
          {markdownPreview}
        </pre>
      </div>
    </div>
  );
}
