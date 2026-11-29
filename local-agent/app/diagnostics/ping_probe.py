from __future__ import annotations

import re
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app.core.subprocess_runner import CommandExecutionResult, run_allowlisted_command

_REPLY_TIME_RE = re.compile(r"time\s*([=<])\s*(\d+(?:\.\d+)?)\s*ms", re.IGNORECASE)
_PACKETS_RE = re.compile(
    r"Sent\s*=\s*(\d+)\s*,\s*Received\s*=\s*(\d+)\s*,\s*Lost\s*=\s*(\d+)\s*\((\d+)%\s*loss\)",
    re.IGNORECASE,
)
_RTT_SUMMARY_RE = re.compile(
    r"Minimum\s*=\s*(\d+(?:\.\d+)?)\s*ms\s*,\s*"
    r"Maximum\s*=\s*(\d+(?:\.\d+)?)\s*ms\s*,\s*"
    r"Average\s*=\s*(\d+(?:\.\d+)?)\s*ms",
    re.IGNORECASE,
)

PingRunner = Callable[..., CommandExecutionResult]


@dataclass(slots=True)
class PingProbeStats:
    """Structured ping statistics extracted from bounded Windows ICMP echo probes."""

    target: str
    sent: int
    received: int
    lost: int
    packet_loss_percent: float
    rtts_ms: list[float] = field(default_factory=list)
    min_rtt_ms: float | None = None
    avg_rtt_ms: float | None = None
    max_rtt_ms: float | None = None
    jitter_ms: float | None = None
    reachable: bool = False
    error: str | None = None


def compute_ipdv_jitter_ms(rtts_ms: list[float]) -> float | None:
    """Compute mean consecutive inter-packet delay variation (|RTT[i] - RTT[i-1]|)."""
    if len(rtts_ms) < 2:
        return None
    deltas = [abs(rtts_ms[i] - rtts_ms[i - 1]) for i in range(1, len(rtts_ms))]
    return round(sum(deltas) / len(deltas), 2)


def parse_windows_ping_output(target: str, stdout: str, requested_count: int) -> PingProbeStats:
    """Safely parse `ping.exe` output into RTT samples, loss percentage, and jitter."""
    if not stdout or not stdout.strip():
        return PingProbeStats(
            target=target,
            sent=requested_count,
            received=0,
            lost=requested_count,
            packet_loss_percent=100.0,
            reachable=False,
            error="No output returned from ping command.",
        )

    lowered = stdout.lower()
    if "could not find host" in lowered:
        return PingProbeStats(
            target=target,
            sent=requested_count,
            received=0,
            lost=requested_count,
            packet_loss_percent=100.0,
            reachable=False,
            error=f"Could not resolve ping target '{target}'.",
        )

    rtts_ms: list[float] = []
    for line in stdout.splitlines():
        if "reply from" not in line.lower():
            continue
        match = _REPLY_TIME_RE.search(line)
        if match:
            op, num_str = match.group(1), match.group(2)
            # Windows ping reports `time<1ms` when sub-millisecond; record 0.5ms transparently.
            val = 0.5 if op == "<" and float(num_str) <= 1.0 else float(num_str)
            rtts_ms.append(round(val, 2))

    packets_match = _PACKETS_RE.search(stdout)
    if packets_match:
        sent = int(packets_match.group(1))
        received = int(packets_match.group(2))
        lost = int(packets_match.group(3))
        loss_pct = round((lost / sent) * 100.0, 2) if sent > 0 else 100.0
    else:
        sent = requested_count
        received = len(rtts_ms)
        lost = max(0, sent - received)
        loss_pct = round((lost / sent) * 100.0, 2) if sent > 0 else 100.0

    min_rtt: float | None = None
    avg_rtt: float | None = None
    max_rtt: float | None = None
    if rtts_ms:
        min_rtt = round(min(rtts_ms), 2)
        avg_rtt = round(sum(rtts_ms) / len(rtts_ms), 2)
        max_rtt = round(max(rtts_ms), 2)
    else:
        rtt_match = _RTT_SUMMARY_RE.search(stdout)
        if rtt_match and received > 0:
            min_rtt = round(float(rtt_match.group(1)), 2)
            max_rtt = round(float(rtt_match.group(2)), 2)
            avg_rtt = round(float(rtt_match.group(3)), 2)

    jitter_ms = compute_ipdv_jitter_ms(rtts_ms)
    reachable = received > 0

    error_msg: str | None = None
    if not reachable:
        if "destination host unreachable" in lowered:
            error_msg = f"Destination host {target} is unreachable."
        elif "transmit failed" in lowered or "general failure" in lowered:
            error_msg = f"Network transmit failure reaching {target}."
        elif "request timed out" in lowered:
            error_msg = f"All {sent} ICMP echo probes to {target} timed out."
        else:
            error_msg = f"100% packet loss reaching {target}."

    return PingProbeStats(
        target=target,
        sent=sent,
        received=received,
        lost=lost,
        packet_loss_percent=loss_pct,
        rtts_ms=rtts_ms,
        min_rtt_ms=min_rtt,
        avg_rtt_ms=avg_rtt,
        max_rtt_ms=max_rtt,
        jitter_ms=jitter_ms,
        reachable=reachable,
        error=error_msg,
    )


def run_ping_probe(
    target: str,
    *,
    count: int = 5,
    probe_timeout_seconds: float = 2.5,
    command_runner: PingRunner | None = None,
) -> PingProbeStats:
    """Execute a bounded Windows ICMP echo probe batch."""
    bounded_count = max(1, min(int(count), 10))
    timeout_ms = max(250, min(int(probe_timeout_seconds * 1000), 10_000))
    # Allow enough subprocess wall time for all probes to complete or time out cleanly.
    subprocess_timeout = min(25.0, max(6.0, bounded_count * (probe_timeout_seconds + 1.1) + 1.5))

    runner = command_runner or run_allowlisted_command
    result = runner(
        "ping",
        timeout_seconds=subprocess_timeout,
        target=target,
        count=bounded_count,
        timeout_ms=timeout_ms,
    )
    if result.error:
        return PingProbeStats(
            target=target,
            sent=bounded_count,
            received=0,
            lost=bounded_count,
            packet_loss_percent=100.0,
            reachable=False,
            error=result.error,
        )

    return parse_windows_ping_output(target, result.stdout, bounded_count)


def check_tcp_connectivity(
    host: str,
    port: int = 443,
    timeout_seconds: float = 2.5,
) -> tuple[bool, float | None, str | None]:
    """Perform a single bounded TCP handshake check to distinguish ICMP blocking from outage."""
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout_seconds):
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return True, elapsed_ms, None
    except OSError as exc:
        return False, None, str(exc)
