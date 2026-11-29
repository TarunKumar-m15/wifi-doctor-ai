from __future__ import annotations

from datetime import UTC, datetime

from app.diagnostics.ping_probe import (
    PingProbeStats,
    compute_ipdv_jitter_ms,
    parse_windows_ping_output,
)
from app.diagnostics.probe_runner import DiagnosticProbeRunner
from app.diagnostics.rule_engine import evaluate_diagnostics
from app.diagnostics.throughput_probe import run_throughput_probe
from app.models.diagnostics import DiagnosticTestResult
from app.models.telemetry import NetworkTelemetry

WINDOWS_PING_OK = """
Pinging 1.1.1.1 with 32 bytes of data:
Reply from 1.1.1.1: bytes=32 time=24ms TTL=56
Reply from 1.1.1.1: bytes=32 time=28ms TTL=56
Reply from 1.1.1.1: bytes=32 time=22ms TTL=56
Reply from 1.1.1.1: bytes=32 time=26ms TTL=56

Ping statistics for 1.1.1.1:
    Packets: Sent = 4, Received = 4, Lost = 0 (0% loss),
Approximate round trip times in milli-seconds:
    Minimum = 22ms, Maximum = 28ms, Average = 25ms
"""

WINDOWS_PING_SUB_MS = """
Pinging 192.168.1.1 with 32 bytes of data:
Reply from 192.168.1.1: bytes=32 time<1ms TTL=64
Reply from 192.168.1.1: bytes=32 time=1ms TTL=64
Reply from 192.168.1.1: bytes=32 time<1ms TTL=64

Ping statistics for 192.168.1.1:
    Packets: Sent = 3, Received = 3, Lost = 0 (0% loss),
"""

WINDOWS_PING_TIMEOUT = """
Pinging 10.0.0.1 with 32 bytes of data:
Request timed out.
Request timed out.
Request timed out.

Ping statistics for 10.0.0.1:
    Packets: Sent = 3, Received = 0, Lost = 3 (100% loss),
"""


def _make_connected_telemetry(**overrides) -> NetworkTelemetry:
    base = {
        "collected_at": datetime.now(UTC),
        "platform": "Windows",
        "collection_status": "connected",
        "status_message": "Connected to 'Office-5G' via Wi-Fi",
        "adapter_name": "Wi-Fi",
        "adapter_status": "connected",
        "interface_status": "up",
        "ssid": "Office-5G",
        "signal_percent": 78,
        "frequency_band": "5 GHz",
        "channel": 36,
        "local_ip_address": "192.168.1.25",
        "default_gateway": "192.168.1.1",
        "dns_servers": ["192.168.1.1"],
    }
    base.update(overrides)
    return NetworkTelemetry(**base)


def test_parse_windows_ping_ok_and_jitter():
    stats = parse_windows_ping_output("1.1.1.1", WINDOWS_PING_OK, requested_count=4)
    assert stats.reachable is True
    assert stats.sent == 4
    assert stats.received == 4
    assert stats.packet_loss_percent == 0.0
    assert stats.min_rtt_ms == 22.0
    assert stats.avg_rtt_ms == 25.0
    assert stats.max_rtt_ms == 28.0
    # Deltas: |28-24|=4, |22-28|=6, |26-22|=4 -> avg = 14/3 = 4.67
    assert stats.jitter_ms == 4.67


def test_parse_windows_ping_sub_ms_and_timeout():
    sub_ms = parse_windows_ping_output("192.168.1.1", WINDOWS_PING_SUB_MS, requested_count=3)
    assert sub_ms.reachable is True
    assert sub_ms.rtts_ms == [0.5, 1.0, 0.5]
    assert sub_ms.jitter_ms == 0.5

    lost = parse_windows_ping_output("10.0.0.1", WINDOWS_PING_TIMEOUT, requested_count=3)
    assert lost.reachable is False
    assert lost.packet_loss_percent == 100.0
    assert lost.jitter_ms is None
    assert "timed out" in (lost.error or "").lower()
    assert compute_ipdv_jitter_ms([12.0]) is None


def test_throughput_unavailable_without_iperf3_never_fabricated():
    res = run_throughput_probe(iperf3_host=None)
    assert res.status == "unavailable"
    assert res.measured_value is None
    assert res.measurement_source == "unavailable"

    res_missing_bin = run_throughput_probe(iperf3_host="192.168.1.10", which_fn=lambda _b: None)
    assert res_missing_bin.status == "unavailable"
    assert res_missing_bin.measured_value is None


def test_probe_runner_skips_active_probes_when_disconnected():
    telemetry = _make_connected_telemetry(
        collection_status="disconnected",
        adapter_status="disconnected",
        ssid=None,
        signal_percent=None,
        default_gateway=None,
        local_ip_address=None,
    )
    runner = DiagnosticProbeRunner()
    tests = runner.run_all(telemetry)
    assert len(tests) == 7
    assert all(t.status == "unavailable" for t in tests)


def test_probe_runner_and_rules_healthy_scenario():
    telemetry = _make_connected_telemetry()

    def fake_ping(target: str, **_kwargs) -> PingProbeStats:
        if target == "192.168.1.1":
            return PingProbeStats(
                target=target,
                sent=3,
                received=3,
                lost=0,
                packet_loss_percent=0.0,
                rtts_ms=[2.0, 3.0, 2.5],
                min_rtt_ms=2.0,
                avg_rtt_ms=2.5,
                max_rtt_ms=3.0,
                jitter_ms=0.75,
                reachable=True,
            )
        return PingProbeStats(
            target=target,
            sent=5,
            received=5,
            lost=0,
            packet_loss_percent=0.0,
            rtts_ms=[20.0, 22.0, 21.0, 23.0, 21.0],
            min_rtt_ms=20.0,
            avg_rtt_ms=21.4,
            max_rtt_ms=23.0,
            jitter_ms=1.75,
            reachable=True,
        )

    def fake_dns(**_kwargs) -> DiagnosticTestResult:
        return DiagnosticTestResult(
            test_name="dns_resolution",
            measured_value=18.5,
            unit="ms",
            status="pass",
            timestamp=datetime.now(UTC),
            measurement_source="dnspython",
            details={"domain": "example.com"},
        )

    runner = DiagnosticProbeRunner(ping_fn=fake_ping, dns_fn=fake_dns)
    tests = runner.run_all(telemetry)
    assert len(tests) == 7
    assert {t.test_name: t.status for t in tests} == {
        "gateway_reachability": "pass",
        "internet_connectivity": "pass",
        "dns_resolution": "pass",
        "ping_latency": "pass",
        "packet_loss": "pass",
        "jitter_estimation": "pass",
        "throughput": "unavailable",
    }
    findings = evaluate_diagnostics(telemetry, tests)
    assert len(findings) == 1
    assert findings[0].id == "healthy_connection"
    assert findings[0].severity == "info"


def test_rule_engine_isolates_dns_failure_while_ip_works():
    telemetry = _make_connected_telemetry()
    now = datetime.now(UTC)
    tests = [
        DiagnosticTestResult(
            test_name="gateway_reachability",
            measured_value=True,
            unit="bool",
            status="pass",
            timestamp=now,
            measurement_source="windows_ping",
            details={"avg_rtt_ms": 3.0},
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
            measured_value=None,
            unit="ms",
            status="fail",
            timestamp=now,
            measurement_source="dnspython",
            error="DNS query timed out",
        ),
        DiagnosticTestResult(
            test_name="ping_latency",
            measured_value=24.0,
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
            measured_value=2.0,
            unit="ms",
            status="pass",
            timestamp=now,
            measurement_source="windows_ping",
        ),
    ]
    findings = evaluate_diagnostics(telemetry, tests)
    ids = [f.id for f in findings]
    assert "dns_resolution_failure" in ids
    dns_finding = next(f for f in findings if f.id == "dns_resolution_failure")
    assert dns_finding.confidence == "high"
    assert any("Direct IP connectivity succeeded" in obs for obs in dns_finding.confirmed_observations)


def test_rule_engine_weak_signal_never_claims_confirmed_interference():
    telemetry = _make_connected_telemetry(signal_percent=28, rssi_dbm=None)
    now = datetime.now(UTC)
    tests = [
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
            measured_value=20.0,
            unit="ms",
            status="pass",
            timestamp=now,
            measurement_source="dnspython",
        ),
        DiagnosticTestResult(
            test_name="ping_latency",
            measured_value=30.0,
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
            measured_value=4.0,
            unit="ms",
            status="pass",
            timestamp=now,
            measurement_source="windows_ping",
        ),
    ]
    findings = evaluate_diagnostics(telemetry, tests)
    weak = next(f for f in findings if f.id == "weak_wifi_signal")
    assert weak.severity == "high"
    assert "interference is confirmed" not in weak.probable_root_cause.lower()
    assert any("cannot be confirmed from signal percentage alone" in exp.lower() for exp in weak.possible_explanations)


def test_rule_engine_detects_gateway_failure_and_instability():
    telemetry = _make_connected_telemetry(signal_percent=65)
    now = datetime.now(UTC)
    tests = [
        DiagnosticTestResult(
            test_name="gateway_reachability",
            measured_value=False,
            unit="bool",
            status="fail",
            timestamp=now,
            measurement_source="windows_ping",
            error="Gateway timed out",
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
            measured_value=210.0,
            unit="ms",
            status="fail",
            timestamp=now,
            measurement_source="windows_ping",
        ),
        DiagnosticTestResult(
            test_name="packet_loss",
            measured_value=20.0,
            unit="%",
            status="fail",
            timestamp=now,
            measurement_source="windows_ping",
            details={"sent": 5, "received": 4},
        ),
        DiagnosticTestResult(
            test_name="jitter_estimation",
            measured_value=55.0,
            unit="ms",
            status="fail",
            timestamp=now,
            measurement_source="windows_ping",
            details={"sample_count": 4},
        ),
    ]
    findings = evaluate_diagnostics(telemetry, tests)
    ids = {f.id for f in findings}
    assert {"gateway_unreachable", "internet_unreachable", "dns_resolution_failure", "packet_loss", "high_latency", "high_jitter", "network_instability"} <= ids


def test_icmp_blocked_with_tcp_fallback_does_not_claim_packet_loss_failure():
    telemetry = _make_connected_telemetry()

    def blocked_ping(target: str, **_kwargs) -> PingProbeStats:
        if target == "192.168.1.1":
            return PingProbeStats(
                target=target, sent=3, received=3, lost=0, packet_loss_percent=0.0,
                rtts_ms=[2.0, 2.0, 2.0], min_rtt_ms=2.0, avg_rtt_ms=2.0, max_rtt_ms=2.0,
                jitter_ms=0.0, reachable=True,
            )
        return PingProbeStats(
            target=target, sent=5, received=0, lost=5, packet_loss_percent=100.0,
            reachable=False, error="All 5 ICMP echo probes timed out.",
        )

    runner = DiagnosticProbeRunner(
        ping_fn=blocked_ping,
        tcp_fn=lambda _h, _p, _t: (True, 29.4, None),
        dns_fn=lambda **_k: DiagnosticTestResult(
            test_name="dns_resolution", measured_value=22.0, unit="ms", status="pass",
            timestamp=datetime.now(UTC), measurement_source="dnspython",
        ),
    )
    tests = runner.run_all(telemetry)
    by_name = {t.test_name: t for t in tests}
    assert by_name["internet_connectivity"].status == "warn"
    assert by_name["internet_connectivity"].measured_value is True
    assert by_name["packet_loss"].status == "unavailable"
    assert by_name["ping_latency"].status == "unavailable"

    findings = evaluate_diagnostics(telemetry, tests)
    assert any(f.id == "icmp_filtered" for f in findings)
    assert all(f.id != "internet_unreachable" for f in findings)


def test_dns_probe_strips_ipv6_zone_and_handles_failures(monkeypatch):
    import dns.exception

    from app.diagnostics.dns_probe import _extract_queryable_dns_servers, run_dns_probe

    cleaned = _extract_queryable_dns_servers(["fe80::90cd:e8ff:fee1:2564%12", "172.20.10.1"])
    assert cleaned == ["172.20.10.1"]

    class FakeOkResolver:
        def __init__(self, configure=False):
            self.nameservers = []
            self.timeout = 0
            self.lifetime = 0

        def resolve(self, _domain, _rdtype):
            return ["93.184.216.34"]

    ok_res = run_dns_probe(dns_servers=["172.20.10.1"], resolver_factory=FakeOkResolver)
    assert ok_res.status == "pass"
    assert ok_res.measurement_source == "dnspython"
    assert ok_res.details["resolved_count"] == 1

    class FakeTimeoutResolver:
        def __init__(self, configure=False):
            self.nameservers = []
            self.timeout = 0
            self.lifetime = 0

        def resolve(self, _domain, _rdtype):
            raise dns.exception.Timeout()

    fail_res = run_dns_probe(dns_servers=["172.20.10.1"], resolver_factory=FakeTimeoutResolver)
    assert fail_res.status == "fail"
    assert fail_res.measured_value is None

    def fail_getaddrinfo(*_args, **_kwargs):
        raise OSError("Name resolution failed")

    monkeypatch.setattr("socket.getaddrinfo", fail_getaddrinfo)
    os_fail = run_dns_probe(dns_servers=[])
    assert os_fail.status == "fail"
    assert os_fail.measurement_source == "socket_getaddrinfo"


def test_throughput_probe_parses_valid_iperf3_json():
    from app.core.subprocess_runner import CommandExecutionResult

    fake_json = '{"end": {"sum_received": {"bits_per_second": 245000000.0}}}'
    res = run_throughput_probe(
        iperf3_host="192.168.1.50",
        which_fn=lambda _b: "C:\\tools\\iperf3.exe",
        command_runner=lambda *_a, **_k: CommandExecutionResult(
            command_id="iperf3", returncode=0, stdout=fake_json, stderr=""
        ),
    )
    assert res.status == "pass"
    assert res.measured_value == 245.0
    assert res.unit == "Mbps"

