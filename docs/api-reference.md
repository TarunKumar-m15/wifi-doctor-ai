# Wi-Fi Doctor AI — API Reference

All endpoints are versioned under `/api/v1` and documented interactively via FastAPI Swagger (`/docs`) and OpenAPI (`/openapi.json`) when running locally or on Render.

---

## 1. Local Diagnostic Agent (`http://127.0.0.1:8787`)

**Security guards:** Loopback-only binding (`127.0.0.1`), `Host` header DNS-rebinding allowlist, explicit `LOCAL_AGENT_ALLOWED_ORIGINS` CORS policy, and Chromium Private Network Access (`Access-Control-Allow-Private-Network: true`) support.

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service readiness, host platform, `iperf3_configured`, and uptime. |
| `GET` | `/api/v1/network/interfaces` | Wireless adapter details (`netsh` + `ipconfig`) and OS interface inventory (`psutil`). |
| `GET` | `/api/v1/network/current` | Live normalized `NetworkTelemetry` snapshot with `field_sources` provenance. |
| `GET` | `/api/v1/diagnostics/status` | Active run lock status (`running`), `total_runs`, and last run summary. |
| `POST` | `/api/v1/diagnostics/run` | Executes bounded live probes (`ping_count` 1–10, allowlisted targets), rules, and scoring. Returns `429` if a run is already in progress. |
| `POST` | `/api/v1/diagnostics/simulate` | Evaluates one of 7 deterministic fixtures through the real rule engine & health scorer (`is_simulated: true`). |
| `GET` | `/api/v1/packet/tshark/version` | Detects TShark installation, version, Npcap availability, and permission status. |
| `GET` | `/api/v1/packet/interfaces` | Lists capture interfaces from `tshark -D` and correlates the active Wi-Fi adapter. |
| `GET` | `/api/v1/packet/status` | Reports live capture state (`IDLE`, `STARTING`, `CAPTURING`, `STOPPING`, `COMPLETED`, `FAILED`), packet count, and file size. |
| `POST` | `/api/v1/packet/capture/start` | Starts bounded capture (`user_consent: true`, duration 5–60s, max packets 50–10,000). Returns `409` if busy. |
| `POST` | `/api/v1/packet/capture/stop` | Gracefully stops an active capture and flushes the PCAPNG file. |
| `GET` | `/api/v1/packet/capture/result/{capture_id}` | Returns capture status and cached packet analysis report for a managed `capture_id`. |
| `POST` | `/api/v1/packet/analyze` | Parses a managed completed PCAPNG capture via TShark and returns aggregated metrics + diagnostic findings. |
| `POST` | `/api/v1/packet/analyze/upload` | Validates uploaded `.pcap`/`.pcapng` magic bytes & size (<= 25 MB), dissects via TShark, and deletes temp upload. |

### `POST /api/v1/diagnostics/run` Request Body (Optional)
```json
{
  "ping_count": 5,
  "ping_target": "1.1.1.1",
  "dns_domain": "example.com"
}
```
Allowed `ping_target` values: `"1.1.1.1"`, `"8.8.8.8"`, `"9.9.9.9"`.  
Allowed `dns_domain` values: `"example.com"`, `"cloudflare.com"`, `"google.com"`.

### `POST /api/v1/diagnostics/simulate` Request Body
```json
{
  "scenario": "dns_failure"
}
```
Allowed `scenario` values: `"healthy"`, `"weak_signal"`, `"high_latency"`, `"packet_loss"`, `"high_jitter"`, `"dns_failure"`, `"gateway_failure"`.

---

## 2. Cloud AI & Reporting Backend (`Render FastAPI`)

**Security guards:** 128 KB max payload middleware (`413`), sliding-window per-IP rate limiting (`429` + `Retry-After`), input length bounds, control-char/delimiter sanitization, redacted LLM evidence, and strict JSON schema validation with deterministic fallback.

| Method | Path | Rate Bucket | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Unlimited | Returns status, `groq_configured` boolean (never exposes key), and rate-limit settings. |
| `POST` | `/api/v1/ai/diagnose` | `ai` (15/min default) | Generates structured summary, confirmed observations, hypotheses, troubleshooting & verification steps via Groq or deterministic fallback. |
| `POST` | `/api/v1/ai/explain` | `ai` (15/min default) | Explains a wireless networking concept grounded in optional supplied diagnostic context. |
| `POST` | `/api/v1/ai/packet-explain` | `ai` (15/min default) | Explains aggregated packet-analysis metrics and findings via Groq or deterministic fallback (no raw payloads). |
| `POST` | `/api/v1/reports/generate` | `general` (60/min default) | Produces executive summary, structured JSON report, and formatted Markdown report. |
