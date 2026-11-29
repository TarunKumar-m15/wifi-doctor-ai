from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from datetime import UTC, datetime

from app.core.subprocess_runner import CommandExecutionResult, run_allowlisted_command
from app.models.diagnostics import DiagnosticTestResult


def run_throughput_probe(
    *,
    iperf3_host: str | None,
    timeout_seconds: float = 10.0,
    which_fn: Callable[[str], str | None] | None = None,
    command_runner: Callable[..., CommandExecutionResult] | None = None,
) -> DiagnosticTestResult:
    """Measure throughput ONLY when iperf3 is installed and explicitly configured."""
    now = datetime.now(UTC)
    check_binary = which_fn or shutil.which

    if not iperf3_host or not iperf3_host.strip():
        return DiagnosticTestResult(
            test_name="throughput",
            measured_value=None,
            unit="Mbps",
            status="unavailable",
            timestamp=now,
            measurement_source="unavailable",
            details={"iperf3_configured": False},
            error="Throughput probe not configured (LOCAL_AGENT_IPERF3_HOST unset); never fabricated.",
        )

    if check_binary("iperf3") is None:
        return DiagnosticTestResult(
            test_name="throughput",
            measured_value=None,
            unit="Mbps",
            status="unavailable",
            timestamp=now,
            measurement_source="unavailable",
            details={"iperf3_configured": True, "iperf3_binary_found": False},
            error="iPerf3 executable not found on PATH; throughput measurement unavailable.",
        )

    runner = command_runner or run_allowlisted_command
    try:
        result = runner(
            "iperf3",
            timeout_seconds=timeout_seconds,
            target=iperf3_host.strip(),
        )
    except ValueError as exc:
        return DiagnosticTestResult(
            test_name="throughput",
            measured_value=None,
            unit="Mbps",
            status="unavailable",
            timestamp=now,
            measurement_source="iperf3",
            error=str(exc),
        )

    if not result.ok:
        return DiagnosticTestResult(
            test_name="throughput",
            measured_value=None,
            unit="Mbps",
            status="fail",
            timestamp=now,
            measurement_source="iperf3",
            details={"target": iperf3_host.strip()},
            error=result.error or result.stderr.strip() or "iPerf3 probe failed.",
        )

    try:
        payload = json.loads(result.stdout)
        bps = float(payload["end"]["sum_received"]["bits_per_second"])
        mbps = round(bps / 1_000_000.0, 2)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return DiagnosticTestResult(
            test_name="throughput",
            measured_value=None,
            unit="Mbps",
            status="fail",
            timestamp=now,
            measurement_source="iperf3",
            error=f"Failed to parse iPerf3 JSON output: {exc}",
        )

    return DiagnosticTestResult(
        test_name="throughput",
        measured_value=mbps,
        unit="Mbps",
        status="pass" if mbps >= 10.0 else "warn",
        timestamp=now,
        measurement_source="iperf3",
        details={"target": iperf3_host.strip(), "duration_seconds": 3},
    )
