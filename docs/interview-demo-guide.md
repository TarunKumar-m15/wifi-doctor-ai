# Wi-Fi Doctor AI — Interview Demonstration Guide

## 5-Minute Walkthrough Script

### Minute 1 — Problem & Architecture Integrity
- Explain why a pure cloud server **cannot** measure a user's laptop Wi-Fi adapter (`netsh`, `ipconfig`, LAN gateway RTT).
- Walk through the **3-part hybrid architecture** (`docs/architecture.md`):
  1. **Vercel React Dashboard** (public UI + local browser history in `localStorage`).
  2. **Windows Local Diagnostic Agent** (`127.0.0.1:8787`, read-only `netsh`/`ipconfig`/`psutil`/ICMP/DNS).
  3. **Render Cloud Backend** (stateless FastAPI + Groq LLM + rule-based fallback).

### Minute 2 — Live Windows Telemetry & Non-Fabrication Design
- Show the **Overview Dashboard** connected to the running local agent (`scripts/start-agent.ps1`).
- Highlight engineering rigor:
  - Per-field provenance (`netsh_wlan`, `ipconfig_all`, `psutil`).
  - `rssi_dbm` is shown **only** if Windows explicitly outputs `Rssi`, never synthesized from `Signal %`.
  - Throughput cleanly reports `Unavailable (iPerf3 not configured)` rather than faking speed tests.
  - Multi-adapter `ipconfig /all` correlation skips disconnected Wi-Fi Direct virtual adapters and parses multi-line IPv6/IPv4 gateways and DNS servers.

### Minute 3 — Diagnostic Probes, Rule Engine & Transparent Score
- Click **Start Diagnosis** and inspect the **Diagnostics** tab:
  - Show how comparing `gateway_reachability` (`~5 ms`) vs `internet_connectivity` (`1.1.1.1`) vs `dns_resolution` isolates local Wi-Fi link vs upstream WAN vs DNS faults.
  - Show how `HealthScoreCard` explains weights, coverage %, and critical outage caps (e.g., missing metrics are never silently rewarded 100%).

### Minute 4 — Simulation Mode, AI Assistant & Safety
- Trigger **DNS Failure** or **Weak Signal** on the **Diagnostics** tab (`SIMULATED` badge clearly shown; separated in History).
- Open **AI Assistant**, run **Generate AI Diagnosis**, and explain:
  - Prompt-injection sanitization and stripped PII (no MAC/local IP sent to Groq).
  - Strict JSON schema validation with automatic deterministic rule-based fallback when Groq is unavailable or returns invalid JSON.

### Minute 5 — History, Anomaly Detection, Testing & Scalability
- Open **Performance History** (`localStorage`, capped at 50 entries, corruption recovery, real vs simulated isolation, side-by-side comparison).
- Open **Diagnostic Reports** (JSON, Markdown, Print-to-PDF).
- Summarize QA & load-testing evidence: Pytest unit & integration suites (`local-agent` + `cloud-backend`), Vitest component tests, Playwright E2E, and `k6` cloud benchmark (`docs/performance-report.md`).
