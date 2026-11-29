import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  vus: 20,
  duration: "15s",
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<500"],
  },
};

const BASE_URL = __ENV.CLOUD_BASE_URL || "http://127.0.0.1:8000";

const SAMPLE_PAYLOAD = JSON.stringify({
  session: {
    session_id: "k6-bench-session",
    created_at: "2026-11-28T11:30:00Z",
    is_simulated: true,
    simulation_scenario: "dns_failure",
    telemetry: {
      platform: "Windows",
      collection_status: "connected",
      status_message: "Connected",
      is_simulated: true,
      adapter_name: "Wi-Fi",
      ssid: "BenchNet-5G",
      signal_percent: 82,
      frequency_band: "5 GHz",
      channel: 36,
      radio_type: "802.11ax",
      dns_servers: ["192.168.1.1"],
    },
    tests: [
      {
        test_name: "gateway_reachability",
        measured_value: true,
        unit: "bool",
        status: "pass",
        measurement_source: "simulation_fixture",
      },
      {
        test_name: "dns_resolution",
        measured_value: null,
        unit: "ms",
        status: "fail",
        measurement_source: "simulation_fixture",
        error: "DNS timeout",
      },
    ],
    findings: [
      {
        id: "dns_resolution_failure",
        title: "DNS Resolution Failure",
        severity: "high",
        category: "dns",
        confirmed_observations: ["DNS timed out while IP reachability succeeded."],
        probable_root_cause: "Hypothesis: Configured DNS server is unreachable.",
        confidence: "high",
        recommended_actions: ["Flush DNS cache and test 1.1.1.1."],
        verification_procedure: "Confirm DNS passes under 120 ms.",
      },
    ],
    health_score: {
      score: 45,
      grade: "Poor",
      is_partial: false,
      measured_weight_coverage_percent: 100.0,
      cap_reason: "Score capped at 45 because DNS resolution failed.",
      explanation: "DNS failure cap applied.",
    },
  },
  user_question: "Summarize the probable cause.",
});

export default function () {
  const healthRes = http.get(`${BASE_URL}/api/v1/health`);
  check(healthRes, { "health 200": (r) => r.status === 200 });

  const diagRes = http.post(`${BASE_URL}/api/v1/ai/diagnose`, SAMPLE_PAYLOAD, {
    headers: { "Content-Type": "application/json" },
  });
  check(diagRes, { "diagnose 200": (r) => r.status === 200 });

  const reportRes = http.post(
    `${BASE_URL}/api/v1/reports/generate`,
    JSON.stringify({ session: JSON.parse(SAMPLE_PAYLOAD).session }),
    { headers: { "Content-Type": "application/json" } },
  );
  check(reportRes, { "report 200": (r) => r.status === 200 });

  sleep(0.1);
}
