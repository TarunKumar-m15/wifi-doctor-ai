import { Bot, BookOpen, Send, ShieldCheck, Sparkles } from "lucide-react";
import { useState } from "react";

import { requestAIDiagnosis, requestAIExplanation } from "../services/cloudBackendApi";
import { describeAxiosError } from "../services/localAgentApi";
import type {
  AIDiagnosisResponse,
  AIExplainResponse,
  CloudHealthResponse,
  DiagnosticSession,
} from "../types/diagnostics";

const QUICK_TOPICS = [
  "Why does 2.4 GHz often have higher jitter than 5 GHz?",
  "How do gateway ping and external ping separate Wi-Fi vs ISP faults?",
  "Why can DNS fail even when ping to 1.1.1.1 works?",
  "Why is signal percentage not converted into dBm?",
];

interface AssistantPageProps {
  cloudApiUrl: string;
  cloudOnline: boolean | null;
  cloudHealth: CloudHealthResponse | null;
  activeSession: DiagnosticSession | null;
  aiDiagnosis: AIDiagnosisResponse | null;
  onAiDiagnosisChange: (resp: AIDiagnosisResponse) => void;
}

export function AssistantPage({
  cloudApiUrl,
  cloudOnline,
  cloudHealth,
  activeSession,
  aiDiagnosis,
  onAiDiagnosisChange,
}: AssistantPageProps) {
  const [question, setQuestion] = useState("");
  const [topic, setTopic] = useState("");
  const [explainResp, setExplainResp] = useState<AIExplainResponse | null>(null);
  const [isDiagnosing, setIsDiagnosing] = useState(false);
  const [isExplaining, setIsExplaining] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleAnalyzeSession = async () => {
    if (!activeSession) return;
    setIsDiagnosing(true);
    setErrorMsg(null);
    try {
      const result = await requestAIDiagnosis(cloudApiUrl, activeSession, question);
      onAiDiagnosisChange(result);
    } catch (err) {
      setErrorMsg(`Cloud AI request failed: ${describeAxiosError(err)}`);
    } finally {
      setIsDiagnosing(false);
    }
  };

  const handleExplainTopic = async (selectedTopic: string) => {
    const clean = selectedTopic.trim();
    if (!clean) return;
    setIsExplaining(true);
    setErrorMsg(null);
    try {
      const result = await requestAIExplanation(cloudApiUrl, clean, activeSession);
      setExplainResp(result);
    } catch (err) {
      setErrorMsg(`Concept explanation request failed: ${describeAxiosError(err)}`);
    } finally {
      setIsExplaining(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-border bg-surface p-5 md:flex-row md:items-center">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold text-slate-100">
            <Bot className="h-5 w-5 text-sky-400" />
            AI Troubleshooting Assistant
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Evidence-grounded explanation powered by the Render FastAPI backend (Groq LLM with
            deterministic rule-based fallback).
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span
            className={`rounded-full border px-3 py-1 font-mono text-[11px] ${
              cloudOnline
                ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                : "border-rose-500/40 bg-rose-500/15 text-rose-300"
            }`}
          >
            Cloud Backend: {cloudOnline ? "ONLINE" : cloudOnline === false ? "OFFLINE" : "CHECKING"}
          </span>
          {cloudHealth && (
            <span className="rounded border border-border bg-panel px-2.5 py-1 font-mono text-[11px] text-slate-300">
              {cloudHealth.groq_configured ? "Groq Ready" : "Fallback Mode"}
            </span>
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      {/* Session Diagnosis Request */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-200">Analyze Diagnostic Session</h2>
          {activeSession && (
            <span className="font-mono text-[11px] text-slate-400">
              Session: {activeSession.session_id} · Score {activeSession.health_score.score}/100
            </span>
          )}
        </div>

        {!activeSession ? (
          <p className="mt-3 text-xs text-slate-400">
            Run a live diagnosis or a simulation scenario first so the assistant has real diagnostic
            evidence to analyze.
          </p>
        ) : (
          <div className="mt-4 space-y-3">
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Optional question (e.g., 'Why are video calls stuttering?')"
                className="flex-1 rounded-lg border border-border bg-panel px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={handleAnalyzeSession}
                disabled={isDiagnosing}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {isDiagnosing ? "Analyzing..." : "Generate AI Diagnosis"}
              </button>
            </div>
          </div>
        )}

        {aiDiagnosis && (
          <div className="mt-5 space-y-4 border-t border-border pt-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span
                className={`rounded border px-2.5 py-0.5 font-mono text-[11px] font-semibold ${
                  aiDiagnosis.source === "groq"
                    ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                    : "border-amber-500/40 bg-amber-500/15 text-amber-200"
                }`}
              >
                Source: {aiDiagnosis.source === "groq" ? `Groq (${aiDiagnosis.model})` : "Deterministic Fallback"}
              </span>
              {aiDiagnosis.fallback_reason && (
                <span className="text-[11px] text-amber-300/80">{aiDiagnosis.fallback_reason}</span>
              )}
            </div>

            <div className="rounded-lg border border-border bg-panel/60 p-4">
              <div className="font-semibold text-slate-200">Executive Summary</div>
              <p className="mt-1 leading-relaxed text-slate-300">{aiDiagnosis.summary}</p>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-lg border border-border bg-panel/50 p-4">
                <div className="font-semibold text-emerald-300">Confirmed Observations</div>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                  {aiDiagnosis.confirmed_observations.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>
              <div className="rounded-lg border border-border bg-panel/50 p-4">
                <div className="font-semibold text-amber-300">Probable Hypotheses</div>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                  {aiDiagnosis.probable_hypotheses.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="rounded-lg border border-border bg-panel/50 p-4">
                <div className="font-semibold text-sky-300">Troubleshooting Steps</div>
                <ol className="mt-2 list-decimal space-y-1 pl-4 text-slate-300">
                  {aiDiagnosis.troubleshooting_steps.map((step, i) => (
                    <li key={i}>{step}</li>
                  ))}
                </ol>
              </div>
              <div className="rounded-lg border border-border bg-panel/50 p-4">
                <div className="font-semibold text-slate-200">Verification & Concept Note</div>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                  {aiDiagnosis.verification_steps.map((v, i) => (
                    <li key={i}>{v}</li>
                  ))}
                </ul>
                <p className="mt-3 border-t border-border pt-2 text-slate-400">
                  {aiDiagnosis.concept_note}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 text-[11px] text-slate-400">
              <ShieldCheck className="h-3.5 w-3.5 text-slate-500" />
              <span>{aiDiagnosis.disclaimer}</span>
            </div>
          </div>
        )}
      </div>

      {/* Wireless Concept Explainer */}
      <div className="rounded-xl border border-border bg-surface p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          <BookOpen className="h-4 w-4 text-sky-400" />
          Wireless Networking Concept Explainer
        </h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {QUICK_TOPICS.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => {
                setTopic(item);
                void handleExplainTopic(item);
              }}
              className="rounded-lg border border-border bg-panel/60 px-3 py-1.5 text-xs text-slate-300 transition hover:border-sky-500/50 hover:text-slate-100"
            >
              {item}
            </button>
          ))}
        </div>

        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Ask about a wireless networking concept (e.g., bufferbloat, 802.11ax, jitter)..."
            className="flex-1 rounded-lg border border-border bg-panel px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
          />
          <button
            type="button"
            disabled={isExplaining || !topic.trim()}
            onClick={() => handleExplainTopic(topic)}
            className="inline-flex items-center justify-center gap-2 rounded-lg border border-border bg-panel px-4 py-2 text-xs font-medium text-slate-100 hover:border-slate-500 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            {isExplaining ? "Explaining..." : "Explain"}
          </button>
        </div>

        {explainResp && (
          <div className="mt-4 space-y-3 rounded-lg border border-border bg-panel/60 p-4 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-100">{explainResp.topic}</span>
              <span className="font-mono text-[11px] text-slate-400">
                {explainResp.source}
                {explainResp.model ? ` (${explainResp.model})` : ""}
              </span>
            </div>
            <p className="leading-relaxed text-slate-300">{explainResp.explanation}</p>
            {explainResp.key_takeaways.length > 0 && (
              <ul className="list-disc space-y-1 pl-4 text-slate-300">
                {explainResp.key_takeaways.map((t, i) => (
                  <li key={i}>{t}</li>
                ))}
              </ul>
            )}
            <p className="text-[11px] text-slate-500">{explainResp.disclaimer}</p>
          </div>
        )}
      </div>
    </div>
  );
}
