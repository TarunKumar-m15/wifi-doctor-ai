# Wi-Fi Doctor AI — Implementation Plan

## Repository Layout

```text
wi-fi Doctor AI/
├── frontend/                   # React + Vite + TypeScript + Tailwind (Vercel)
├── local-agent/                # Windows Telemetry & Diagnostics FastAPI Agent
├── cloud-backend/              # Cloud AI & Reporting FastAPI Service (Render)
├── load-tests/                 # k6 load tests & performance benchmark report
├── docs/                       # Architecture, API reference, demo & deployment docs
├── scripts/                    # Windows local startup and verification scripts
├── .env.example
├── .gitignore
└── README.md
```

## Phased Execution Plan

### Phase 1: Environment Inspection, Architecture & Plan (Current)
- Inspect local Windows toolchain (`py`, `uv`, `node`, `npm`, `k6`, `git`) and actual `netsh`/`ipconfig` formatting.
- Document architecture, data flow, security boundaries, and phased roadmap in `docs/architecture.md` and `docs/implementation-plan.md`.
- **Gate:** Confirm architecture and proceed to Phase 2.

### Phase 2: Windows Telemetry Collection (`local-agent`)
- Initialize `local-agent/` with `uv` (`Python 3.12`), FastAPI, Pydantic v2, `psutil`, and `pytest`.
- Implement normalized Pydantic telemetry models (`NetworkTelemetry`, `WifiInterfaceInfo`, `IpConfigurationInfo`, `FieldSource`).
- Implement safe subprocess execution (`shell=False`, strict timeout, safe decoding) for `netsh wlan show interfaces` and `ipconfig /all`, cross-referenced with `psutil`.
- Handle missing adapters, disconnected Wi-Fi, WLAN AutoConfig disabled, multi-line IPv4/IPv6 fields, Unicode SSIDs, and non-Windows platforms without fabricating missing fields.
- **Verification:** Pytest unit tests with real/edge-case Windows fixture outputs + live execution smoke test against the local machine.

### Phase 3: Diagnostic Probes & Rule-Based Engine (`local-agent`)
- Implement bounded, independent probes (`DiagnosticTestResult`):
  1. Gateway reachability
  2. Internet connectivity
  3. DNS resolution (using `dnspython` / system DNS servers)
  4. Ping latency (min/avg/max RTT)
  5. Packet loss (%)
  6. Jitter estimation (mean sequential RTT delta)
  7. Optional throughput (explicitly `unavailable` unless `iperf3` is installed and configured)
- Build deterministic rule-based diagnostic engine distinguishing **confirmed observations** from **possible root-cause hypotheses** (never claiming RF interference from signal percentage alone).
- **Verification:** Pytest unit tests covering healthy, weak signal, latency, loss, jitter, DNS failure, gateway failure, and internet failure cases.

### Phase 4: Transparent Health Scoring & Local Agent API (`local-agent`)
- Implement 0–100 health scorer with documented thresholds, critical outage caps, and breakdown attribution per metric.
- Expose versioned FastAPI endpoints:
  - `GET /api/v1/health`
  - `GET /api/v1/network/interfaces`
  - `GET /api/v1/network/current`
  - `POST /api/v1/diagnostics/run`
  - `POST /api/v1/diagnostics/simulate`
  - `GET /api/v1/diagnostics/status`
- Add Host-header validation, explicit CORS allowlist, Private Network Access header support, single-flight/rate guards on probes, and probe bounds.
- **Verification:** FastAPI `TestClient` integration tests + live local HTTP verification.

### Phase 5: React Dashboard & Local Agent Integration (`frontend`)
- Initialize `frontend/` with Vite, React, TypeScript, Tailwind CSS, Recharts, Axios, and Lucide React.
- Build dark-first NOC/observability UI shell and all 6 pages:
  1. Overview Dashboard
  2. Network Diagnostics
  3. AI Troubleshooting Assistant
  4. Performance History
  5. Diagnostic Reports
  6. Settings & About
- Connect Overview & Diagnostics pages to the local agent with explicit loading, empty, error, and local-agent-disconnected states.

### Phase 6: Simulation Mode, Anomaly Detection & Local History (`local-agent` + `frontend`)
- Implement all 7 deterministic simulation scenarios (`healthy`, `weak_signal`, `high_latency`, `packet_loss`, `high_jitter`, `dns_failure`, `gateway_failure`) running through the exact same diagnostic engine and scorer, clearly flagged `is_simulated=true`.
- Implement `localStorage` persistence with corrupted-data recovery, 50-entry cap, real/simulated separation, session comparison, local baseline anomaly detection, and JSON/Markdown/Print-PDF report export.

### Phase 7: Cloud Backend & Groq LLM Integration (`cloud-backend`)
- Initialize `cloud-backend/` with FastAPI, Pydantic v2, HTTPX, structured JSON logging, and in-memory IP rate limiting.
- Implement `AIProvider` interface + `GroqProvider` + deterministic rule-based fallback.
- Implement prompt-injection sanitization, bounded payload validation, strict LLM JSON schema validation, and endpoints:
  - `GET /api/v1/health`
  - `POST /api/v1/ai/diagnose`
  - `POST /api/v1/ai/explain`
  - `POST /api/v1/reports/generate`
- Wire Frontend AI Troubleshooting Assistant and Diagnostic Reports pages to Cloud Backend.

### Phase 8: Automated Testing, Security Checks & Load Testing
- Backend Pytest suites (`local-agent` + `cloud-backend`) including failure modes, security/injection tests, and AI validation tests.
- Frontend component tests (Vitest + React Testing Library) + Playwright E2E tests (including mocked disconnected/corrupted/error states).
- `k6` load test script against Cloud Backend (`/api/v1/health`, `/api/v1/ai/diagnose` in fallback/mocked mode) measuring RPS, average latency, P95 latency, and error rate, documented in `docs/performance-report.md`.

### Phase 9: Deployment (Vercel + Render)
- Configure `vercel.json` / frontend env vars (`VITE_CLOUD_API_URL`, `VITE_LOCAL_AGENT_URL`) and `render.yaml` / `cloud-backend` startup config.
- Deploy Cloud Backend to Render (with `GROQ_API_KEY` and `ALLOWED_ORIGINS` set via environment variables) and Frontend to Vercel.
- Verify CORS and Private Network Access between deployed Vercel URL, Render backend, and local Windows agent.

### Phase 10: End-to-End Verification & Interview Readiness
- Verify full live flow: Deployed Vercel UI -> Local Windows Agent (`127.0.0.1:8787`) -> Deployed Render AI Backend -> Local History & Report Export.
- Finalize `README.md`, `docs/api-reference.md`, `docs/performance-report.md`, and `docs/interview-demo-guide.md`.
