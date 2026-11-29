from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from app.diagnostics.dns_probe import run_dns_probe
from app.diagnostics.ping_probe import PingProbeStats, check_tcp_connectivity, run_ping_probe
from app.diagnostics.throughput_probe import run_throughput_probe
from app.models.diagnostics import DiagnosticTestResult, ProbeStatus
from app.models.telemetry import NetworkTelemetry


def _latency_status(avg_rtt_ms: float | None) -> ProbeStatus:
    if avg_rtt_ms is None:
        return "unavailable"
    if avg_rtt_ms <= 80.0:
        return "pass"
    if avg_rtt_ms <= 180.0:
        return "warn"
    return "fail"


def _loss_status(loss_pct: float) -> ProbeStatus:
    if loss_pct == 0.0:
        return "pass"
    if loss_pct < 5.0:
        return "warn"
    return "fail"


def _jitter_status(jitter_ms: float | None) -> ProbeStatus:
    if jitter_ms is None:
        return "unavailable"
    if jitter_ms <= 20.0:
        return "pass"
    if jitter_ms <= 50.0:
        return "warn"
    return "fail"


class DiagnosticProbeRunner:
    """Runs bounded, independent network diagnostic probes against real telemetry context."""

    def __init__(
        self,
        *,
        ping_target: str = "1.1.1.1",
        secondary_ping_target: str = "8.8.8.8",
        dns_domain: str = "example.com",
        ping_count: int = 5,
        probe_timeout_seconds: float = 2.5,
        iperf3_host: str | None = None,
        ping_fn: Callable[..., PingProbeStats] | None = None,
        tcp_fn: Callable[[str, int, float], tuple[bool, float | None, str | None]] | None = None,
        dns_fn: Callable[..., DiagnosticTestResult] | None = None,
        throughput_fn: Callable[..., DiagnosticTestResult] | None = None,
    ) -> None:
        self._ping_target = ping_target
        self._secondary_ping_target = secondary_ping_target
        self._dns_domain = dns_domain
        self._ping_count = max(1, min(ping_count, 10))
        self._probe_timeout = probe_timeout_seconds
        self._iperf3_host = iperf3_host
        self._run_ping = ping_fn or run_ping_probe
        self._check_tcp = tcp_fn or check_tcp_connectivity
        self._run_dns = dns_fn or run_dns_probe
        self._run_throughput = throughput_fn or run_throughput_probe

    def run_all(self, telemetry: NetworkTelemetry) -> list[DiagnosticTestResult]:
        """Run all 7 diagnostic tests safely; skip active probes when Wi-Fi is not connected."""
        now = datetime.now(UTC)

        if telemetry.collection_status != "connected":
            reason = f"Skipped: {telemetry.status_message}"
            unavailable_names = (
                ("gateway_reachability", "bool"),
                ("internet_connectivity", "bool"),
                ("dns_resolution", "ms"),
                ("ping_latency", "ms"),
                ("packet_loss", "%"),
                ("jitter_estimation", "ms"),
            )
            results = [
                DiagnosticTestResult(
                    test_name=name,
                    measured_value=None,
                    unit=unit,
                    status="unavailable",
                    timestamp=now,
                    measurement_source="unavailable",
                    error=reason,
                )
                for name, unit in unavailable_names
            ]
            results.append(
                self._run_throughput(
                    iperf3_host=self._iperf3_host,
                    timeout_seconds=10.0,
                )
            )
            return results

        results: list[DiagnosticTestResult] = []

        # 1. Gateway reachability (bounded to 3 probes for quick L2/L3 LAN check)
        if not telemetry.default_gateway:
            results.append(
                DiagnosticTestResult(
                    test_name="gateway_reachability",
                    measured_value=False,
                    unit="bool",
                    status="fail",
                    timestamp=now,
                    measurement_source="ipconfig_all",
                    error="No default gateway IP is configured on the active Wi-Fi interface.",
                )
            )
        else:
            gw_stats = self._run_ping(
                telemetry.default_gateway,
                count=min(3, self._ping_count),
                probe_timeout_seconds=min(self._probe_timeout, 1.5),
            )
            gw_status: ProbeStatus
            if not gw_stats.reachable:
                gw_status = "fail"
            elif gw_stats.packet_loss_percent > 0 or (gw_stats.avg_rtt_ms or 0.0) > 40.0:
                gw_status = "warn"
            else:
                gw_status = "pass"
            results.append(
                DiagnosticTestResult(
                    test_name="gateway_reachability",
                    measured_value=gw_stats.reachable,
                    unit="bool",
                    status=gw_status,
                    timestamp=datetime.now(UTC),
                    measurement_source="windows_ping",
                    details={
                        "gateway": telemetry.default_gateway,
                        "avg_rtt_ms": gw_stats.avg_rtt_ms,
                        "packet_loss_percent": gw_stats.packet_loss_percent,
                        "sent": gw_stats.sent,
                        "received": gw_stats.received,
                    },
                    error=gw_stats.error,
                )
            )

        # 2. Internet connectivity + latency + packet loss + jitter via bounded external ping batch
        ext_stats = self._run_ping(
            self._ping_target,
            count=self._ping_count,
            probe_timeout_seconds=self._probe_timeout,
        )
        tcp_fallback_used = False
        tcp_ok = False
        tcp_ms: float | None = None
        tcp_err: str | None = None

        if not ext_stats.reachable:
            # Verify against a secondary target and TCP:443 to avoid false outage if ICMP is filtered.
            sec_stats = self._run_ping(
                self._secondary_ping_target,
                count=2,
                probe_timeout_seconds=min(self._probe_timeout, 1.5),
            )
            if sec_stats.reachable:
                ext_stats = sec_stats
            else:
                tcp_fallback_used = True
                tcp_ok, tcp_ms, tcp_err = self._check_tcp(
                    self._ping_target,
                    443,
                    min(self._probe_timeout, 2.5),
                )

        internet_reachable = ext_stats.reachable or tcp_ok
        if ext_stats.reachable:
            internet_status: ProbeStatus = "pass" if ext_stats.packet_loss_percent == 0 else "warn"
            internet_source = "windows_ping"
            internet_error = ext_stats.error
        elif tcp_ok:
            internet_status = "warn"
            internet_source = "tcp_socket_probe"
            internet_error = (
                f"ICMP ping to {self._ping_target} failed, but TCP/443 handshake succeeded "
                f"in {tcp_ms} ms (ICMP may be filtered on this network)."
            )
        else:
            internet_status = "fail"
            internet_source = "windows_ping"
            internet_error = ext_stats.error or tcp_err or "External internet targets unreachable."

        results.append(
            DiagnosticTestResult(
                test_name="internet_connectivity",
                measured_value=internet_reachable,
                unit="bool",
                status=internet_status,
                timestamp=datetime.now(UTC),
                measurement_source=internet_source,
                details={
                    "target": ext_stats.target,
                    "tcp_443_fallback_checked": tcp_fallback_used,
                    "tcp_443_reachable": tcp_ok if tcp_fallback_used else None,
                    "tcp_443_rtt_ms": tcp_ms,
                },
                error=internet_error,
            )
        )

        # 3. DNS resolution
        results.append(
            self._run_dns(
                domain=self._dns_domain,
                dns_servers=telemetry.dns_servers,
                timeout_seconds=self._probe_timeout,
            )
        )

        # 4. Ping latency
        icmp_blocked_with_tcp = (not ext_stats.reachable) and tcp_ok
        latency_value = None if icmp_blocked_with_tcp else ext_stats.avg_rtt_ms
        latency_error = (
            "ICMP echo probes did not respond while TCP/443 succeeded; ICMP latency unavailable."
            if icmp_blocked_with_tcp
            else (None if ext_stats.avg_rtt_ms is not None else ext_stats.error)
        )
        results.append(
            DiagnosticTestResult(
                test_name="ping_latency",
                measured_value=latency_value,
                unit="ms",
                status="unavailable" if icmp_blocked_with_tcp else _latency_status(ext_stats.avg_rtt_ms),
                timestamp=datetime.now(UTC),
                measurement_source="unavailable" if icmp_blocked_with_tcp else "windows_ping",
                details={
                    "target": ext_stats.target,
                    "min_rtt_ms": ext_stats.min_rtt_ms,
                    "avg_rtt_ms": ext_stats.avg_rtt_ms,
                    "max_rtt_ms": ext_stats.max_rtt_ms,
                    "rtts_ms": ext_stats.rtts_ms,
                    "sample_count": ext_stats.received,
                },
                error=latency_error,
            )
        )

        # 5. Packet loss
        if icmp_blocked_with_tcp:
            loss_value: float | None = None
            loss_status: ProbeStatus = "unavailable"
            loss_source = "unavailable"
            loss_error: str | None = (
                "ICMP echo probes blocked while TCP/443 succeeded; ICMP packet loss unavailable."
            )
        else:
            loss_value = ext_stats.packet_loss_percent
            loss_status = _loss_status(ext_stats.packet_loss_percent)
            loss_source = "windows_ping"
            loss_error = ext_stats.error if ext_stats.packet_loss_percent == 100.0 else None

        results.append(
            DiagnosticTestResult(
                test_name="packet_loss",
                measured_value=loss_value,
                unit="%",
                status=loss_status,
                timestamp=datetime.now(UTC),
                measurement_source=loss_source,
                details={
                    "target": ext_stats.target,
                    "sent": ext_stats.sent,
                    "received": ext_stats.received,
                    "lost": ext_stats.lost,
                    "tcp_443_fallback_reachable": tcp_ok if tcp_fallback_used else None,
                },
                error=loss_error,
            )
        )

        # 6. Jitter estimation
        if ext_stats.jitter_ms is None:
            jitter_error = (
                "Jitter requires at least 2 successful RTT samples "
                f"(received {ext_stats.received} of {ext_stats.sent})."
            )
        else:
            jitter_error = None
        results.append(
            DiagnosticTestResult(
                test_name="jitter_estimation",
                measured_value=ext_stats.jitter_ms,
                unit="ms",
                status=_jitter_status(ext_stats.jitter_ms),
                timestamp=datetime.now(UTC),
                measurement_source="windows_ping" if ext_stats.jitter_ms is not None else "unavailable",
                details={
                    "target": ext_stats.target,
                    "method": "mean_sequential_rtt_delta_ms",
                    "sample_count": len(ext_stats.rtts_ms),
                },
                error=jitter_error,
            )
        )

        # 7. Optional throughput (never fabricated)
        results.append(
            self._run_throughput(
                iperf3_host=self._iperf3_host,
                timeout_seconds=10.0,
            )
        )

        return results
