# Wi-Fi Doctor AI — System Architecture

## 1. Architectural Overview

Wi-Fi Doctor AI uses a **three-part hybrid local-agent and cloud architecture** so that real hardware-level Windows wireless telemetry stays truthful and local while AI reasoning and report formatting scale statelessly in the cloud:

1. **Frontend Dashboard (`frontend/`)** — React + Vite + TypeScript + Tailwind CSS, deployed to **Vercel**.
2. **Local Diagnostic Agent (`local-agent/`)** — Python 3.12 + FastAPI service running locally on the user's Windows laptop (`127.0.0.1:8787`) only when started by the user.
3. **Cloud AI & Reporting Backend (`cloud-backend/`)** — Stateless Python 3.12 + FastAPI service deployed to **Render**, integrating with **Groq** (with a deterministic rule-based fallback).

> **Boundary invariant:** The Render cloud backend never claims to inspect the user's laptop Wi-Fi adapter directly. All real device measurements originate from the user's local diagnostic agent (or from explicitly labelled deterministic simulation fixtures when exploring without the agent).

```mermaid
flowchart LR
    User["User Browser (Vercel HTTPS)"]
    LS["Browser localStorage (Local History & Settings)"]
    Agent["Local Diagnostic Agent (Windows 127.0.0.1:8787)"]
    OS["Windows Networking Stack (netsh, ipconfig, ICMP, DNS, psutil)"]
    Cloud["Cloud FastAPI Backend (Render HTTPS)"]
    LLM["Groq LLM API (Backend-Only Key)"]

    User <-->|"Read/Write Sessions (Local Only)"| LS
    User -->|"GET telemetry / POST run or simulate"| Agent
    Agent -->|"Allowlisted read-only commands & probes"| OS
    Agent -->|"Normalized JSON + Rule Findings + Score"| User
    User -->|"POST validated diagnostic snapshot"| Cloud
    Cloud -->|"Structured JSON prompt (bounded)"| LLM
    LLM -->|"Validated JSON or Fallback"| Cloud
    Cloud -->|"AI Diagnosis / Report Payload"| User
```

## 2. Diagnostic Request Data Flow

```mermaid
sequenceDiagram
    participant U as User / React UI
    participant A as Local Agent (127.0.0.1:8787)
    participant W as Windows OS Stack
    participant C as Cloud Backend (Render)
    participant G as Groq API

    U->>A: GET /api/v1/health
    A-->>U: 200 OK (agent status, platform, version)
    U->>A: POST /api/v1/diagnostics/run
    A->>W: netsh wlan show interfaces (subprocess, timeout)
    A->>W: ipconfig /all (subprocess, timeout)
    A->>W: psutil.net_if_stats / net_if_addrs
    A->>W: Gateway ping, External ping, DNS lookup
    A->>A: Rule-based Diagnostic Engine + Health Scorer
    A-->>U: Normalized Telemetry + Probes + Findings + Score
    U->>U: Save session to localStorage (real mode)
    U->>C: POST /api/v1/ai/diagnose (sanitized evidence)
    C->>C: Validate schema, rate limit, sanitize text
    C->>G: Structured JSON completion request
    alt Groq succeeds and passes schema validation
        G-->>C: Validated JSON insights
        C-->>U: AI Diagnosis (source="groq")
    else Groq unavailable / rate-limited / invalid JSON
        C->>C: Generate deterministic rule-based explanation
        C-->>U: AI Diagnosis (source="deterministic_fallback")
    end
```

## 3. Environment Findings & Key Technical Decisions

### 3.1 Verified Local Runtime Environment
Inspected on the target Windows development machine (`2026-11-28`):
- **Python**: Python 3.12.10 (`py -3.12` and `uv 0.11.17` available; note that bare `python` on `PATH` points to the Microsoft Store App Execution Alias, so project docs and helper scripts will invoke `py` / `uv` / `.venv\Scripts\python.exe`).
- **Node.js / npm**: Node `v24.16.0`, npm `11.13.0`.
- **Load testing**: `k6 v2.2.0` installed locally (`C:\Program Files\k6\k6.exe`).
- **Git**: `git 2.52.0.windows.1`.
- **Optional tools not installed globally**: `iperf3`, `docker`, `vercel`, `gh`, `locust`. Throughput probing will cleanly report `unavailable` unless `iperf3` is installed and explicitly configured by the user.

### 3.2 Real Windows Output Characteristics Observed
Inspecting `netsh wlan show interfaces` and `ipconfig /all` on this machine revealed critical parsing requirements for Phase 2:
1. **Unicode SSIDs**: SSIDs can contain smart quotes/non-ASCII characters (e.g. `Tarun’s iPhone`). Subprocess output decoding must handle UTF-8 / Windows OEM code pages safely without crashing.
2. **Explicit vs Absent RSSI**: Newer Windows 11 builds may report an `Rssi` field alongside `Signal : XX%`, whereas older Windows builds report only `Signal : XX%`. Our collector will populate `rssi_dbm` **only** when Windows explicitly outputs `Rssi`, and will **never** convert `Signal %` into fabricated dBm values.
3. **Multiple Virtual Adapters in `ipconfig /all`**: `Microsoft Wi-Fi Direct Virtual Adapter` entries appear before the active `Wireless LAN adapter Wi-Fi` section, and `Default Gateway` / `DNS Servers` span multiple indented lines (mixing IPv6 link-local and IPv4 addresses). The collector must correlate adapters by interface name, description, and MAC address rather than picking the first wireless section.

### 3.3 Browser-to-Localhost Connectivity (HTTPS Vercel -> HTTP `127.0.0.1`)
- Browsers treat `http://127.0.0.1` as a potentially trustworthy loopback origin from HTTPS pages, **but** Chromium enforces **Private Network Access (PNA)** preflights (`Access-Control-Request-Private-Network: true`).
- The local agent will bind strictly to `127.0.0.1:8787`, restrict CORS to an explicit origin allowlist (`ALLOWED_ORIGINS`), validate the `Host` header against DNS rebinding, and emit `Access-Control-Allow-Private-Network: true` only on preflights from allowed origins.

### 3.4 Storage & Privacy Boundaries
- **No external database**: History, user preferences, and pinned baselines live exclusively in browser `localStorage` (`wifi_doctor_history_v1`), bounded to a fixed maximum (50 sessions), resilient to corrupted JSON, and never synchronized across devices.
- **No sensitive credential collection**: The local agent never invokes `key=clear`, never reads Wi-Fi passwords, and never mutates router or OS network configurations.
- **Real vs Simulated isolation**: Simulated sessions carry `is_simulated: true` and `simulation_scenario` metadata end-to-end and are visibly badged and separable in history and charts.

### 3.5 Transparent Health Score Model (0–100, Application-Defined)
Weighted across six components (explicitly non-IEEE-certified):
- Connectivity (Gateway + Internet reachability): **25 pts**
- Packet Loss: **25 pts**
- Latency (Avg RTT): **15 pts**
- Jitter: **15 pts**
- DNS Resolution: **10 pts**
- Wi-Fi Signal Quality: **10 pts**

**Missing/Failed Handling:**
- Missing metrics are **never** silently treated as 100% healthy.
- Metrics that are unavailable due to a hard failure (e.g., jitter cannot be computed at 100% packet loss) score `0` points with failure attribution.
- Metrics unavailable due to environment type (e.g., optional/absent signal on non-WLAN context) are excluded from the active denominator with coverage percentage reported (`measured_weight_coverage`), and critical outage states (disconnected, gateway unreachable, internet unreachable) apply explicit score caps.
