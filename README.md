# Wi-Fi Doctor AI

**AI-Powered Wireless Network Observability, Diagnostics & Intelligent Troubleshooting Platform**

Wi-Fi Doctor AI collects real wireless and IP telemetry from a user's Windows laptop, runs bounded connectivity/DNS/ICMP/jitter probes, evaluates deterministic diagnostic rules, computes a transparent 0–100 health score, and pairs the evidence with a stateless Cloud AI assistant (Groq LLM + rule-based fallback).

---

## Architecture Overview

Wi-Fi Doctor AI uses a **three-tier hybrid local-agent + cloud architecture**:

1. **Frontend Dashboard (`frontend/`)** — React 18, TypeScript, Vite, Tailwind CSS, Recharts, Axios, Lucide React (deployable to **Vercel**).
2. **Windows Local Diagnostic Agent (`local-agent/`)** — Python 3.12 + FastAPI running locally on `127.0.0.1:8787` only when started by the user. Collects real Windows telemetry (`netsh wlan show interfaces`, `ipconfig /all`, `psutil`) and runs bounded ICMP/DNS probes.
3. **Cloud AI & Reporting Backend (`cloud-backend/`)** — Stateless Python 3.12 + FastAPI service (deployable to **Render**), integrating with **Groq** for structured JSON explanations and automatic deterministic fallback.

> **Architectural Honesty & Privacy Boundaries**
> - The cloud backend **never** claims direct visibility into a user's laptop Wi-Fi adapter.
> - Browser history and preferences live strictly in browser `localStorage` (`wifi_doctor_history_v1`, max 50 entries) with **no** external database or cross-device sync.
> - Missing values are never fabricated (e.g., `rssi_dbm` is populated only when Windows explicitly prints `Rssi`; throughput reports `Unavailable` unless `iperf3` is installed and configured).
> - Simulated scenarios (`is_simulated: true`) are explicitly labelled and separated from real monitoring history.

See [docs/architecture.md](docs/architecture.md), [docs/api-reference.md](docs/api-reference.md), [docs/performance-report.md](docs/performance-report.md), and [docs/interview-demo-guide.md](docs/interview-demo-guide.md).

---

## Repository Structure

```text
wi-fi Doctor AI/
├── frontend/                   # React + Vite + TypeScript + Tailwind dashboard (Vercel)
├── local-agent/                # Windows telemetry, probes, rule engine, health scorer (127.0.0.1:8787)
├── cloud-backend/              # Stateless Groq AI + deterministic fallback + report generator (Render)
├── load-tests/                 # k6 load test script (cloud_load_test.js)
├── docs/                       # Architecture diagrams, API reference, performance & demo guides
├── scripts/                    # PowerShell startup, verification, E2E, and k6 scripts
├── render.yaml                 # Render deployment blueprint for cloud-backend
├── .env.example                # Environment variable template (no real secrets)
└── .gitignore
```

---

## Local Setup & Running Everything

### Prerequisites
- **Windows 10/11** (for live wireless telemetry via `netsh` / `ipconfig`)
- **Wireshark + Npcap** (optional, required for live packet capture & PCAPNG analysis via `tshark.exe` at `C:\Program Files\Wireshark\tshark.exe` or `LOCAL_AGENT_TSHARK_PATH`)
- **Python 3.11+** (`py -3.12` / `uv`)
- **Node.js 20+** and `npm`
- Optional: `k6` for load benchmarking

> Note: On Windows systems where bare `python` points to the Microsoft Store stub, invoke `.venv\Scripts\python.exe` or `uv` / `py`.

### 1. Start the Windows Local Diagnostic Agent (`127.0.0.1:8787`)
```powershell
cd local-agent
uv sync --python 3.12
cd ..
powershell -ExecutionPolicy Bypass -File .\scripts\start-agent.ps1 -AllowedOrigins "http://localhost:5173,http://127.0.0.1:5173"
```

### 2. Start the Cloud Backend Locally (`127.0.0.1:8000`)
```powershell
cd cloud-backend
uv sync --python 3.12
# Optional: set $env:GROQ_API_KEY="gsk_..." (runs deterministic fallback if omitted)
$env:CLOUD_ALLOWED_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Start the Frontend Dashboard (`http://localhost:5173`)
```powershell
cd frontend
npm install
npm run dev
```

---

## Security & Local Agent Limitations

- **Loopback-Only Binding & DNS Rebinding Guard:** `local-agent` binds strictly to `127.0.0.1:8787` and rejects requests with non-allowlisted `Host` headers (`403`).
- **Explicit CORS & Private Network Access (PNA):** Only origins listed in `LOCAL_AGENT_ALLOWED_ORIGINS` are permitted, with Chromium PNA preflight headers (`Access-Control-Allow-Private-Network: true`) enabled so an HTTPS Vercel dashboard can securely reach `http://127.0.0.1:8787`.
- **Read-Only Subprocess Allowlist:** Executes only fixed OS commands (`netsh wlan show interfaces`, `ipconfig /all`, bounded `ping -n`, optional `iperf3`) with `shell=False`. Never reads Wi-Fi passwords (`key=clear`) or modifies router/adapter settings.
- **Locale Assumption:** Windows `netsh` and `ipconfig` parsing targets English Windows command labels; `psutil` provides partial OS fallback for interface state and IPv4 addresses.
- **Cloud AI Protections:** Bounded payload limit (`128 KB`), per-IP sliding-window rate limiting (`60/min` general, `15/min` AI), stripped PII (MAC/local IP omitted from LLM prompts), prompt-injection delimiter isolation, and strict Pydantic validation of Groq JSON responses.
- **Packet Analysis & Windows Capture Limitations:**
  - TShark executes strictly on the local Windows agent; raw PCAP/PCAPNG files are never automatically uploaded to Render or Groq (only aggregated metrics/findings go to `/api/v1/ai/packet-explain`).
  - Capture requires explicit user consent, enforces bounded duration (`5–60s`), packet (`50–10,000`), and size (`25 MB`) limits, validates PCAP/PCAPNG magic bytes, and prevents path traversal via UUID-scoped storage.
  - Standard Windows Npcap captures inspect OS IP/transport frames, **not** raw 802.11 management/RF monitor-mode frames (no RSSI, SNR, MCS, or physical RF interference confirmation from packet traces alone).
  - Manual Windows setup: install [Wireshark](https://www.wireshark.org/) including **Npcap** (enable WinPcap API-compatible mode if prompted, and grant non-admin capture access or run under appropriate Npcap permissions). If Wireshark is installed in a non-standard directory, set `LOCAL_AGENT_TSHARK_PATH`.

---

## Deployment Guide (Vercel + Render)

### A. Deploy Cloud Backend to Render
1. Push this repository to GitHub.
2. In Render, create a new **Blueprint** (using `render.yaml`) or **Web Service** rooted at `cloud-backend`:
   - Build Command: `pip install .`
   - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Health Check Path: `/api/v1/health`
3. Set Render environment variables:
   - `GROQ_API_KEY` = your Groq API key (secret)
   - `CLOUD_ALLOWED_ORIGINS` = `https://<your-vercel-app>.vercel.app`

### B. Deploy Frontend to Vercel
1. Import the GitHub repository in Vercel with Root Directory set to `frontend` (`frontend/vercel.json` is preconfigured).
2. Configure Vercel environment variables:
   - `VITE_CLOUD_API_URL` = `https://<your-render-service>.onrender.com`
   - `VITE_LOCAL_AGENT_URL` = `http://127.0.0.1:8787`
3. When running the local Windows agent alongside the deployed Vercel site, pass your Vercel origin:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\start-agent.ps1 -AllowedOrigins "http://localhost:5173,https://<your-vercel-app>.vercel.app"
   ```

---

## Automated Testing & Verification

Run all unit, integration, lint, and build checks:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify-all.ps1
```

Run live Playwright E2E tests (boots `local-agent`, `cloud-backend`, and `vite preview` + Chromium):
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-e2e.ps1
```

Run `k6` load test against `cloud-backend`:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-load-test.ps1
```
