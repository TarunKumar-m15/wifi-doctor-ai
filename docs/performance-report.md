# Wi-Fi Doctor AI — Performance & Load Testing Report

## 1. Test Objective & Capacity Distinction

This benchmark measures single-instance request throughput, response latency, and error rate of the stateless `cloud-backend` FastAPI service using `k6`.

> **Terminology distinction:**
> - **2,000+ architectural target:** Refers to potential visiting/registered users over time (no mandatory user registration or database accounts exist in the MVP).
> - **Concurrent virtual users (VUs):** Simulated simultaneous active HTTP clients (`20` VUs in this benchmark).
> - **Requests per second (RPS):** Measured completed HTTP requests handled per second (`307.78 req/s` observed locally).

---

## 2. Test Environment & Configuration

- **Tool:** `k6 v2.2.0` (`load-tests/cloud_load_test.js`)
- **Host Hardware / OS:** Local Windows 11 laptop (`LAPTOP-8U46JCMH`)
- **Target Server:** `uvicorn app.main:app --host 127.0.0.1 --port 8000` (1 worker process)
- **Workload Mix per VU iteration** (`20` VUs, `15s` duration, `100 ms` think time):
  1. `GET /api/v1/health`
  2. `POST /api/v1/ai/diagnose`
  3. `POST /api/v1/reports/generate`
- **Benchmark Mode Notes:**
  - `GROQ_API_KEY=""` — Exercises the deterministic rule-based fallback path inside `cloud-backend` so results reflect FastAPI serialization, Pydantic validation, sanitizer, rate-limiter, and report-builder overhead without external Groq API network latency or upstream quota limits.
  - Rate-limit caps were raised via environment variables (`CLOUD_RATE_LIMIT_GENERAL_PER_MIN=50000`, `CLOUD_RATE_LIMIT_AI_PER_MIN=50000`) for benchmarking; production defaults remain `60/min` (general) and `15/min` (AI) per client IP, verified separately in `app/tests/test_cloud_backend.py`.

---

## 3. Observed Benchmark Results

| Metric | Observed Result | Threshold | Status |
| :--- | :--- | :--- | :--- |
| **Total Requests (`http_reqs`)** | `4,656` (across `1,552` iterations) | — | — |
| **Requests per Second (RPS)** | **`307.78 req/s`** | — | Measured |
| **Average Response Time** | **`31.00 ms`** | — | Measured |
| **Median Response Time** | `29.76 ms` | — | Measured |
| **P90 Response Time** | `46.69 ms` | — | Measured |
| **P95 Response Time** | **`53.34 ms`** | `< 500 ms` | **PASS** |
| **Max Response Time** | `99.02 ms` | — | Measured |
| **Error Rate (`http_req_failed`)** | **`0.00%`** (`0 / 4,656`) | `< 1.00%` | **PASS** |
| **Data Sent / Received** | `4.7 MB` (`311 kB/s`) / `7.5 MB` (`498 kB/s`) | — | Measured |

---

## 4. Production Bottlenecks & Scaling Notes

1. **External LLM Latency:** When `GROQ_API_KEY` is configured in production on Render, `/api/v1/ai/diagnose` and `/api/v1/ai/explain` latency is dominated by Groq's upstream completion latency (typically hundreds of milliseconds to ~2s, bounded by `AI_TIMEOUT_SECONDS=15.0`).
2. **In-Memory Rate Limiter Scope:** The `SlidingWindowRateLimiter` operates per Uvicorn process using bounded in-memory deques (capped at 10,000 tracked `(client_ip, bucket)` keys). On a single Render free/starter instance this avoids Redis infrastructure; multi-instance horizontal scaling would require shared rate-limit state or edge WAF rate limiting.
3. **Render Free Tier Cold Starts:** Render free-tier web services spin down after inactivity; initial `/api/v1/health` wakeups can take several seconds before warm steady-state performance applies.
