from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from app.diagnostics.health_scorer import compute_health_score
from app.diagnostics.rule_engine import evaluate_diagnostics
from app.models.diagnostics import (
    DiagnosticSession,
    DiagnosticTestResult,
    ProbeStatus,
    SimulationScenario,
)
from app.models.telemetry import MeasurementSource, NetworkTelemetry


@dataclass(frozen=True, slots=True)
class _ScenarioFixture:
    ssid: str
    signal_percent: int
    frequency_band: str
    channel: int
    radio_type: str
    gateway_ok: bool
    gateway_rtt_ms: float | None
    internet_ok: bool
    dns_ok: bool
    dns_ms: float | None
    avg_rtt_ms: float | None
    min_rtt_ms: float | None
    max_rtt_ms: float | None
    loss_percent: float
    jitter_ms: float | None


_SCENARIO_FIXTURES: dict[SimulationScenario, _ScenarioFixture] = {
    "healthy": _ScenarioFixture(
        ssid="Lab-WiFi6-5G (Simulated)",
        signal_percent=88,
        frequency_band="5 GHz",
        channel=36,
        radio_type="802.11ax",
        gateway_ok=True,
        gateway_rtt_ms=2.4,
        internet_ok=True,
        dns_ok=True,
        dns_ms=19.2,
        avg_rtt_ms=24.6,
        min_rtt_ms=21.0,
        max_rtt_ms=28.0,
        loss_percent=0.0,
        jitter_ms=2.5,
    ),
    "weak_signal": _ScenarioFixture(
        ssid="FarRoom-5G (Simulated)",
        signal_percent=27,
        frequency_band="5 GHz",
        channel=149,
        radio_type="802.11ac",
        gateway_ok=True,
        gateway_rtt_ms=14.5,
        internet_ok=True,
        dns_ok=True,
        dns_ms=42.0,
        avg_rtt_ms=48.5,
        min_rtt_ms=36.0,
        max_rtt_ms=68.0,
        loss_percent=0.0,
        jitter_ms=11.0,
    ),
    "high_latency": _ScenarioFixture(
        ssid="CongestedWAN-WiFi (Simulated)",
        signal_percent=76,
        frequency_band="5 GHz",
        channel=44,
        radio_type="802.11ax",
        gateway_ok=True,
        gateway_rtt_ms=4.2,
        internet_ok=True,
        dns_ok=True,
        dns_ms=65.0,
        avg_rtt_ms=235.0,
        min_rtt_ms=205.0,
        max_rtt_ms=280.0,
        loss_percent=0.0,
        jitter_ms=16.5,
    ),
    "packet_loss": _ScenarioFixture(
        ssid="Noisy24G-AP (Simulated)",
        signal_percent=58,
        frequency_band="2.4 GHz",
        channel=6,
        radio_type="802.11n",
        gateway_ok=True,
        gateway_rtt_ms=9.8,
        internet_ok=True,
        dns_ok=True,
        dns_ms=54.0,
        avg_rtt_ms=68.0,
        min_rtt_ms=32.0,
        max_rtt_ms=145.0,
        loss_percent=20.0,
        jitter_ms=28.0,
    ),
    "high_jitter": _ScenarioFixture(
        ssid="SharedAirtime-24G (Simulated)",
        signal_percent=70,
        frequency_band="2.4 GHz",
        channel=11,
        radio_type="802.11n",
        gateway_ok=True,
        gateway_rtt_ms=18.2,
        internet_ok=True,
        dns_ok=True,
        dns_ms=48.0,
        avg_rtt_ms=94.0,
        min_rtt_ms=22.0,
        max_rtt_ms=195.0,
        loss_percent=0.0,
        jitter_ms=64.5,
    ),
    "dns_failure": _ScenarioFixture(
        ssid="BrokenDNS-Corp (Simulated)",
        signal_percent=84,
        frequency_band="5 GHz",
        channel=48,
        radio_type="802.11ax",
        gateway_ok=True,
        gateway_rtt_ms=3.1,
        internet_ok=True,
        dns_ok=False,
        dns_ms=None,
        avg_rtt_ms=26.0,
        min_rtt_ms=24.0,
        max_rtt_ms=29.0,
        loss_percent=0.0,
        jitter_ms=2.1,
    ),
    "gateway_failure": _ScenarioFixture(
        ssid="StaleLease-WiFi (Simulated)",
        signal_percent=66,
        frequency_band="5 GHz",
        channel=36,
        radio_type="802.11ac",
        gateway_ok=False,
        gateway_rtt_ms=None,
        internet_ok=False,
        dns_ok=False,
        dns_ms=None,
        avg_rtt_ms=None,
        min_rtt_ms=None,
        max_rtt_ms=None,
        loss_percent=100.0,
        jitter_ms=None,
    ),
}


def run_simulation_scenario(scenario: SimulationScenario) -> DiagnosticSession:
    """Execute the real diagnostic engine and scorer over a deterministic labelled fixture."""
    fix = _SCENARIO_FIXTURES[scenario]
    now = datetime.now(UTC)
    source: MeasurementSource = "simulation_fixture"

    field_sources: dict[str, MeasurementSource] = {
        key: source
        for key in (
            "adapter_name",
            "adapter_description",
            "adapter_status",
            "interface_status",
            "ssid",
            "signal_percent",
            "frequency_band",
            "channel",
            "radio_type",
            "local_ip_address",
            "default_gateway",
            "dns_servers",
        )
    }

    telemetry = NetworkTelemetry(
        collected_at=now,
        platform="Windows (Simulated Fixture)",
        collection_status="connected",
        status_message=f"SIMULATION MODE: Deterministic '{scenario}' scenario active.",
        is_simulated=True,
        adapter_name="Wi-Fi (Simulated)",
        adapter_description="Virtual Deterministic Wireless Fixture",
        adapter_status="connected",
        interface_status="up",
        mac_address="02:00:00:00:00:01",
        ssid=fix.ssid,
        bssid="02:00:00:00:00:FF",
        signal_percent=fix.signal_percent,
        rssi_dbm=None,
        frequency_band=fix.frequency_band,
        channel=fix.channel,
        radio_type=fix.radio_type,
        authentication="WPA2-Personal",
        cipher="CCMP",
        receive_rate_mbps=433.3 if fix.frequency_band == "5 GHz" else 144.4,
        transmit_rate_mbps=433.3 if fix.frequency_band == "5 GHz" else 144.4,
        local_ip_address="192.168.50.101",
        subnet_mask="255.255.255.0",
        default_gateway="192.168.50.1",
        default_gateways=["192.168.50.1"],
        dns_servers=["192.168.50.1"],
        mtu=1500,
        field_sources=field_sources,
        warnings=[f"Simulated telemetry fixture '{scenario}' — not live laptop readings."],
    )

    gw_status: ProbeStatus = (
        "fail" if not fix.gateway_ok else ("warn" if (fix.gateway_rtt_ms or 0) > 40 else "pass")
    )
    lat_status: ProbeStatus = (
        "unavailable"
        if fix.avg_rtt_ms is None
        else ("fail" if fix.avg_rtt_ms > 180 else ("warn" if fix.avg_rtt_ms > 80 else "pass"))
    )
    loss_status: ProbeStatus = (
        "fail" if fix.loss_percent >= 5 else ("warn" if fix.loss_percent > 0 else "pass")
    )
    jit_status: ProbeStatus = (
        "unavailable"
        if fix.jitter_ms is None
        else ("fail" if fix.jitter_ms > 50 else ("warn" if fix.jitter_ms > 20 else "pass"))
    )
    dns_status: ProbeStatus = (
        "fail" if not fix.dns_ok else ("warn" if (fix.dns_ms or 0) > 120 else "pass")
    )

    tests = [
        DiagnosticTestResult(
            test_name="gateway_reachability",
            measured_value=fix.gateway_ok,
            unit="bool",
            status=gw_status,
            timestamp=now,
            measurement_source="simulation_fixture",
            details={"gateway": "192.168.50.1", "avg_rtt_ms": fix.gateway_rtt_ms, "sent": 3, "received": 3 if fix.gateway_ok else 0},
            error=None if fix.gateway_ok else "Simulated default gateway unreachable (100% loss).",
        ),
        DiagnosticTestResult(
            test_name="internet_connectivity",
            measured_value=fix.internet_ok,
            unit="bool",
            status="pass" if fix.internet_ok and fix.loss_percent == 0 else ("warn" if fix.internet_ok else "fail"),
            timestamp=now,
            measurement_source="simulation_fixture",
            details={"target": "1.1.1.1"},
            error=None if fix.internet_ok else "Simulated internet probe unreachable.",
        ),
        DiagnosticTestResult(
            test_name="dns_resolution",
            measured_value=fix.dns_ms,
            unit="ms",
            status=dns_status,
            timestamp=now,
            measurement_source="simulation_fixture",
            details={"domain": "example.com", "nameservers_queried": ["192.168.50.1"]},
            error=None if fix.dns_ok else "Simulated DNS resolver timeout.",
        ),
        DiagnosticTestResult(
            test_name="ping_latency",
            measured_value=fix.avg_rtt_ms,
            unit="ms",
            status=lat_status,
            timestamp=now,
            measurement_source="simulation_fixture",
            details={
                "target": "1.1.1.1",
                "min_rtt_ms": fix.min_rtt_ms,
                "avg_rtt_ms": fix.avg_rtt_ms,
                "max_rtt_ms": fix.max_rtt_ms,
                "sample_count": 5 if fix.loss_percent == 0 else (4 if fix.loss_percent == 20 else 0),
            },
            error=None if fix.avg_rtt_ms is not None else "No ICMP replies in simulated outage.",
        ),
        DiagnosticTestResult(
            test_name="packet_loss",
            measured_value=fix.loss_percent,
            unit="%",
            status=loss_status,
            timestamp=now,
            measurement_source="simulation_fixture",
            details={
                "target": "1.1.1.1",
                "sent": 5,
                "received": round(5 * (100 - fix.loss_percent) / 100),
                "lost": round(5 * fix.loss_percent / 100),
            },
            error="Simulated 100% packet loss." if fix.loss_percent == 100.0 else None,
        ),
        DiagnosticTestResult(
            test_name="jitter_estimation",
            measured_value=fix.jitter_ms,
            unit="ms",
            status=jit_status,
            timestamp=now,
            measurement_source="simulation_fixture",
            details={"target": "1.1.1.1", "method": "simulation_fixture", "sample_count": 5 if fix.jitter_ms is not None else 0},
            error=None if fix.jitter_ms is not None else "Insufficient replies to compute jitter.",
        ),
        DiagnosticTestResult(
            test_name="throughput",
            measured_value=None,
            unit="Mbps",
            status="unavailable",
            timestamp=now,
            measurement_source="unavailable",
            details={"iperf3_configured": False},
            error="Throughput omitted in simulation fixture unless iPerf3 is run locally.",
        ),
    ]

    findings = evaluate_diagnostics(telemetry, tests)
    health_score = compute_health_score(telemetry, tests)

    return DiagnosticSession(
        session_id=f"sim-{scenario}-{uuid.uuid4().hex[:8]}",
        created_at=now,
        is_simulated=True,
        simulation_scenario=scenario,
        telemetry=telemetry,
        tests=tests,
        findings=findings,
        health_score=health_score,
    )
