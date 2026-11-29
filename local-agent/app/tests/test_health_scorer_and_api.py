from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.routes import get_collector, get_probe_runner_factory
from app.core.config import LocalAgentSettings
from app.diagnostics.health_scorer import compute_health_score
from app.diagnostics.probe_runner import DiagnosticProbeRunner
from app.diagnostics.simulator import run_simulation_scenario
from app.main import create_app
from app.models.diagnostics import DiagnosticTestResult
from app.models.telemetry import (
    InterfaceInventoryResponse,
    NetworkTelemetry,
    WifiInterfaceSummary,
)


def _sample_telemetry(**overrides) -> NetworkTelemetry:
    base = {
        "collected_at": datetime.now(UTC),
        "platform": "Windows",
        "collection_status": "connected",
        "status_message": "Connected to 'Office-5G' via Wi-Fi",
        "adapter_name": "Wi-Fi",
        "adapter_status": "connected",
        "interface_status": "up",
        "ssid": "Office-5G",
        "signal_percent": 82,
        "frequency_band": "5 GHz",
        "channel": 36,
        "local_ip_address": "192.168.1.25",
        "default_gateway": "192.168.1.1",
        "dns_servers": ["192.168.1.1"],
    }
    base.update(overrides)
    return NetworkTelemetry(**base)


def _passing_tests() -> list[DiagnosticTestResult]:
    now = datetime.now(UTC)
    return [
        DiagnosticTestResult(
            test_name="gateway_reachability",
            measured_value=True,
            unit="bool",
            status="pass",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="internet_connectivity",
            measured_value=True,
            unit="bool",
            status="pass",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="dns_resolution",
            measured_value=22.0,
            unit="ms",
            status="pass",
            timestamp=now,
            measurement_source="dnspython",
        ),
        DiagnosticTestResult(
            test_name="ping_latency",
            measured_value=26.0,
            unit="ms",
            status="pass",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="packet_loss",
            measured_value=0.0,
            unit="%",
            status="pass",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="jitter_estimation",
            measured_value=3.2,
            unit="ms",
            status="pass",
            timestamp=now,
            measurement_source="windows_ping",
        ),
    ]


def test_health_score_healthy_full_coverage():
    res = compute_health_score(_sample_telemetry(), _passing_tests())
    assert res.score == 100
    assert res.grade == "Excellent"
    assert res.certified is False
    assert res.is_partial is False
    assert res.measured_weight_coverage_percent == 100.0


def test_health_score_excludes_missing_signal_from_denominator():
    # If signal is unavailable and latency is mediocre, score must NOT get free 10/10 signal points.
    telemetry = _sample_telemetry(signal_percent=None)
    tests = _passing_tests()
    tests[3] = DiagnosticTestResult(
        test_name="ping_latency",
        measured_value=180.0,
        unit="ms",
        status="warn",
        timestamp=datetime.now(UTC),
        measurement_source="windows_ping",
    )
    res = compute_health_score(telemetry, tests)
    assert res.is_partial is True
    assert res.measured_weight_coverage_percent == 90.0
    sig_comp = next(c for c in res.components if c.component == "signal_quality")
    assert sig_comp.included_in_denominator is False
    assert sig_comp.earned_points == 0.0
    # 79/90 * 100 = 88 (rather than awarding 10 free signal points -> 89/100)
    assert res.score == 88


def test_health_score_caps_critical_failures_and_penalizes_missing_jitter_on_loss():
    telemetry = _sample_telemetry()
    now = datetime.now(UTC)
    tests = [
        DiagnosticTestResult(
            test_name="gateway_reachability",
            measured_value=False,
            unit="bool",
            status="fail",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="internet_connectivity",
            measured_value=False,
            unit="bool",
            status="fail",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="dns_resolution",
            measured_value=None,
            unit="ms",
            status="fail",
            timestamp=now,
            measurement_source="dnspython",
        ),
        DiagnosticTestResult(
            test_name="ping_latency",
            measured_value=None,
            unit="ms",
            status="unavailable",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="packet_loss",
            measured_value=100.0,
            unit="%",
            status="fail",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="jitter_estimation",
            measured_value=None,
            unit="ms",
            status="unavailable",
            timestamp=now,
            measurement_source="unavailable",
        ),
    ]
    gw_fail = compute_health_score(telemetry, tests)
    assert gw_fail.score <= 15
    assert gw_fail.applied_cap == 15
    jit_comp = next(c for c in gw_fail.components if c.component == "jitter_estimation")
    assert jit_comp.included_in_denominator is True
    assert jit_comp.earned_points == 0.0

    # Internet failure cap <= 25
    tests[0] = DiagnosticTestResult(
        test_name="gateway_reachability",
        measured_value=True,
        unit="bool",
        status="pass",
        timestamp=now,
        measurement_source="windows_ping",
    )
    inet_fail = compute_health_score(telemetry, tests)
    assert inet_fail.score <= 25
    assert inet_fail.applied_cap == 25

    # Disconnected -> 0
    disconnected = compute_health_score(
        _sample_telemetry(collection_status="disconnected", signal_percent=None),
        [],
    )
    assert disconnected.score == 0
    assert disconnected.grade == "Critical"


def test_all_seven_simulation_scenarios():
    scenarios = [
        "healthy",
        "weak_signal",
        "high_latency",
        "packet_loss",
        "high_jitter",
        "dns_failure",
        "gateway_failure",
    ]
    scores = {}
    for scenario in scenarios:
        session = run_simulation_scenario(scenario)  # type: ignore[arg-type]
        assert session.is_simulated is True
        assert session.simulation_scenario == scenario
        assert session.telemetry.is_simulated is True
        assert len(session.tests) == 7
        assert len(session.findings) >= 1
        scores[scenario] = session.health_score.score

    assert scores["healthy"] >= 90
    assert scores["gateway_failure"] <= 15
    assert scores["dns_failure"] <= 45
    assert scores["packet_loss"] < scores["healthy"]
    assert scores["high_latency"] < scores["healthy"]
    assert scores["high_jitter"] < scores["healthy"]
    assert scores["weak_signal"] < scores["healthy"]


class _StubCollector:
    def collect(self) -> NetworkTelemetry:
        return _sample_telemetry()

    def collect_inventory(self) -> InterfaceInventoryResponse:
        t = _sample_telemetry()
        return InterfaceInventoryResponse(
            collected_at=t.collected_at,
            platform=t.platform,
            status=t.collection_status,
            status_message=t.status_message,
            wifi_interfaces=[WifiInterfaceSummary(name="Wi-Fi", state="connected", ssid="Office-5G")],
            system_interfaces=[],
        )


def test_local_agent_api_endpoints_and_security():
    settings = LocalAgentSettings(
        allowed_origins="http://localhost:5173,https://wifi-doctor.vercel.app"
    )
    app = create_app(settings)
    app.dependency_overrides[get_collector] = lambda: _StubCollector()
    client = TestClient(app)

    # 1. Health & telemetry endpoints
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    current = client.get("/api/v1/network/current")
    assert current.status_code == 200
    assert current.json()["ssid"] == "Office-5G"

    interfaces = client.get("/api/v1/network/interfaces")
    assert interfaces.status_code == 200
    assert len(interfaces.json()["wifi_interfaces"]) == 1

    # 2. Simulation endpoint + status tracking
    sim = client.post("/api/v1/diagnostics/simulate", json={"scenario": "dns_failure"})
    assert sim.status_code == 200
    sim_body = sim.json()
    assert sim_body["is_simulated"] is True
    assert sim_body["simulation_scenario"] == "dns_failure"
    assert any(f["id"] == "dns_resolution_failure" for f in sim_body["findings"])

    status_res = client.get("/api/v1/diagnostics/status")
    assert status_res.status_code == 200
    assert status_res.json()["last_is_simulated"] is True

    # 3. Live diagnostic run with injected deterministic probe runner + validation guards
    class _StubRunner(DiagnosticProbeRunner):
        def run_all(self, _telemetry):
            return _passing_tests()

    app.dependency_overrides[get_probe_runner_factory] = lambda: (lambda _req, _cfg: _StubRunner())
    live_run = client.post("/api/v1/diagnostics/run", json={"ping_count": 5})
    assert live_run.status_code == 200
    assert live_run.json()["is_simulated"] is False
    assert live_run.json()["health_score"]["score"] == 100

    bad_count = client.post("/api/v1/diagnostics/run", json={"ping_count": 99})
    assert bad_count.status_code == 422

    bad_target = client.post("/api/v1/diagnostics/run", json={"ping_target": "192.168.1.99"})
    assert bad_target.status_code == 422

    # 4. Host header rebinding guard
    evil_host = client.get("/api/v1/health", headers={"Host": "evil.attacker.com:8787"})
    assert evil_host.status_code == 403

    # 5. Private Network Access CORS preflight for allowed vs disallowed origins
    pna_ok = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://wifi-doctor.vercel.app",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Private-Network": "true",
        },
    )
    assert pna_ok.status_code == 200
    assert pna_ok.headers.get("access-control-allow-origin") == "https://wifi-doctor.vercel.app"
    assert pna_ok.headers.get("access-control-allow-private-network") == "true"

    pna_blocked = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Private-Network": "true",
        },
    )
    assert pna_blocked.status_code == 400
    assert pna_blocked.headers.get("access-control-allow-origin") is None
