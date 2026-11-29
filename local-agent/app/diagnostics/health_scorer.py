from __future__ import annotations

from app.models.diagnostics import (
    DiagnosticTestResult,
    HealthGrade,
    HealthScoreComponent,
    HealthScoreResult,
    ProbeStatus,
)
from app.models.telemetry import NetworkTelemetry

# Documented component weights summing to 100.0 points when all components are evaluated.
WEIGHT_CONNECTIVITY = 25.0
WEIGHT_PACKET_LOSS = 25.0
WEIGHT_LATENCY = 15.0
WEIGHT_JITTER = 15.0
WEIGHT_DNS = 10.0
WEIGHT_SIGNAL = 10.0


def _piecewise_linear(
    value: float,
    *,
    best_val: float,
    worst_val: float,
    max_pts: float,
    min_pts: float = 0.0,
) -> float:
    """Linearly interpolate score between best_val (max_pts) and worst_val (min_pts)."""
    if best_val < worst_val:
        if value <= best_val:
            return max_pts
        if value >= worst_val:
            return min_pts
        ratio = (value - best_val) / (worst_val - best_val)
        return round(max_pts - ratio * (max_pts - min_pts), 2)

    # Higher-is-better case (e.g., signal_percent)
    if value >= best_val:
        return max_pts
    if value <= worst_val:
        return min_pts
    ratio = (best_val - value) / (best_val - worst_val)
    return round(max_pts - ratio * (max_pts - min_pts), 2)


def _find_test(tests: list[DiagnosticTestResult], name: str) -> DiagnosticTestResult | None:
    return next((t for t in tests if t.test_name == name), None)


def _as_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _grade_for_score(score: int) -> HealthGrade:
    if score >= 85:
        return "Excellent"
    if score >= 70:
        return "Good"
    if score >= 50:
        return "Fair"
    if score >= 25:
        return "Poor"
    return "Critical"


def compute_health_score(
    telemetry: NetworkTelemetry,
    tests: list[DiagnosticTestResult],
) -> HealthScoreResult:
    """Compute a transparent 0-100 composite network health score with missing-metric handling."""
    if telemetry.collection_status != "connected":
        return HealthScoreResult(
            score=0,
            grade="Critical",
            is_partial=True,
            measured_weight_coverage_percent=0.0,
            applied_cap=0,
            cap_reason=f"Telemetry status is '{telemetry.collection_status}'.",
            components=[],
            explanation=(
                f"Health score is 0 because wireless telemetry status is '{telemetry.collection_status}' "
                "and active connectivity probes could not run. Unavailable metrics are never treated as healthy."
            ),
        )

    gw_test = _find_test(tests, "gateway_reachability")
    inet_test = _find_test(tests, "internet_connectivity")
    dns_test = _find_test(tests, "dns_resolution")
    lat_test = _find_test(tests, "ping_latency")
    loss_test = _find_test(tests, "packet_loss")
    jitter_test = _find_test(tests, "jitter_estimation")

    components: list[HealthScoreComponent] = []
    cap: int | None = None
    cap_reason: str | None = None

    # 1. Connectivity (Gateway + Internet = 25 pts)
    gw_status = gw_test.status if gw_test else "unavailable"
    inet_status = inet_test.status if inet_test else "unavailable"
    if gw_status == "fail":
        conn_pts = 0.0
        conn_status: ProbeStatus = "fail"
        conn_reason = "Default gateway unreachable; local L2/L3 connectivity failed."
        cap = 15
        cap_reason = "Score capped at 15 because the default gateway is unreachable."
    elif inet_status == "fail":
        conn_pts = 5.0
        conn_status = "fail"
        conn_reason = "Gateway reachable, but external internet connectivity failed."
        cap = 25
        cap_reason = "Score capped at 25 because external internet connectivity failed."
    elif gw_status == "pass" and inet_status == "pass":
        conn_pts = WEIGHT_CONNECTIVITY
        conn_status = "pass"
        conn_reason = "Both default gateway and external internet connectivity passed."
    elif gw_status in {"pass", "warn"} and inet_status == "warn":
        conn_pts = 16.0 if gw_status == "pass" else 12.0
        conn_status = "warn"
        conn_reason = "Internet reachable with warnings (partial loss or ICMP filtering with TCP/443 fallback)."
    elif gw_status == "warn" and inet_status == "pass":
        conn_pts = 18.0
        conn_status = "warn"
        conn_reason = "External internet passed, though gateway showed elevated RTT or minor loss."
    else:
        conn_pts = 0.0
        conn_status = "unavailable"
        conn_reason = "Connectivity probes were unavailable."

    components.append(
        HealthScoreComponent(
            component="connectivity",
            label="Gateway & Internet Connectivity",
            weight=WEIGHT_CONNECTIVITY,
            earned_points=conn_pts,
            max_points=WEIGHT_CONNECTIVITY,
            raw_value=f"gw={gw_status}, internet={inet_status}",
            status=conn_status,
            included_in_denominator=conn_status != "unavailable",
            explanation=conn_reason,
        )
    )

    icmp_blocked_with_tcp = (
        inet_test is not None
        and inet_test.measurement_source == "tcp_socket_probe"
        and inet_test.measured_value is True
    )

    # 2. Packet Loss (25 pts)
    loss_val = _as_float(loss_test.measured_value) if loss_test else None
    if loss_val is not None:
        if loss_val == 0.0:
            loss_pts = WEIGHT_PACKET_LOSS
        elif loss_val <= 2.0:
            loss_pts = _piecewise_linear(loss_val, best_val=0.0, worst_val=2.0, max_pts=25.0, min_pts=18.0)
        elif loss_val <= 5.0:
            loss_pts = _piecewise_linear(loss_val, best_val=2.0, worst_val=5.0, max_pts=18.0, min_pts=10.0)
        else:
            loss_pts = _piecewise_linear(loss_val, best_val=5.0, worst_val=20.0, max_pts=10.0, min_pts=0.0)
        components.append(
            HealthScoreComponent(
                component="packet_loss",
                label="Packet Loss",
                weight=WEIGHT_PACKET_LOSS,
                earned_points=loss_pts,
                max_points=WEIGHT_PACKET_LOSS,
                raw_value=loss_val,
                unit="%",
                status=loss_test.status if loss_test else "pass",
                included_in_denominator=True,
                explanation=f"Measured {loss_val}% packet loss (0% yields full {WEIGHT_PACKET_LOSS:.0f} pts).",
            )
        )
    elif icmp_blocked_with_tcp:
        components.append(
            HealthScoreComponent(
                component="packet_loss",
                label="Packet Loss",
                weight=WEIGHT_PACKET_LOSS,
                earned_points=0.0,
                max_points=WEIGHT_PACKET_LOSS,
                raw_value=None,
                unit="%",
                status="unavailable",
                included_in_denominator=False,
                explanation="ICMP probes filtered while TCP/443 succeeded; excluded from active weight denominator.",
            )
        )
    else:
        components.append(
            HealthScoreComponent(
                component="packet_loss",
                label="Packet Loss",
                weight=WEIGHT_PACKET_LOSS,
                earned_points=0.0,
                max_points=WEIGHT_PACKET_LOSS,
                raw_value=None,
                unit="%",
                status="fail",
                included_in_denominator=True,
                explanation="Packet loss could not be measured due to probe failure; awarded 0 points.",
            )
        )

    # 3. Latency (15 pts)
    lat_val = _as_float(lat_test.measured_value) if lat_test else None
    if lat_val is not None:
        if lat_val <= 35.0:
            lat_pts = WEIGHT_LATENCY
        elif lat_val <= 80.0:
            lat_pts = _piecewise_linear(lat_val, best_val=35.0, worst_val=80.0, max_pts=15.0, min_pts=11.0)
        elif lat_val <= 180.0:
            lat_pts = _piecewise_linear(lat_val, best_val=80.0, worst_val=180.0, max_pts=11.0, min_pts=4.0)
        else:
            lat_pts = _piecewise_linear(lat_val, best_val=180.0, worst_val=400.0, max_pts=4.0, min_pts=0.0)
        components.append(
            HealthScoreComponent(
                component="ping_latency",
                label="Ping Latency (Avg RTT)",
                weight=WEIGHT_LATENCY,
                earned_points=lat_pts,
                max_points=WEIGHT_LATENCY,
                raw_value=lat_val,
                unit="ms",
                status=lat_test.status if lat_test else "pass",
                included_in_denominator=True,
                explanation=f"Average RTT {lat_val} ms (<=35 ms yields full {WEIGHT_LATENCY:.0f} pts).",
            )
        )
    elif icmp_blocked_with_tcp:
        components.append(
            HealthScoreComponent(
                component="ping_latency",
                label="Ping Latency (Avg RTT)",
                weight=WEIGHT_LATENCY,
                earned_points=0.0,
                max_points=WEIGHT_LATENCY,
                raw_value=None,
                unit="ms",
                status="unavailable",
                included_in_denominator=False,
                explanation="ICMP latency unavailable because ICMP is blocked; excluded from denominator.",
            )
        )
    else:
        components.append(
            HealthScoreComponent(
                component="ping_latency",
                label="Ping Latency (Avg RTT)",
                weight=WEIGHT_LATENCY,
                earned_points=0.0,
                max_points=WEIGHT_LATENCY,
                raw_value=None,
                unit="ms",
                status="fail",
                included_in_denominator=True,
                explanation="No ICMP replies received to compute latency; awarded 0 points.",
            )
        )

    # 4. Jitter (15 pts)
    jitter_val = _as_float(jitter_test.measured_value) if jitter_test else None
    if jitter_val is not None:
        if jitter_val <= 5.0:
            jit_pts = WEIGHT_JITTER
        elif jitter_val <= 20.0:
            jit_pts = _piecewise_linear(jitter_val, best_val=5.0, worst_val=20.0, max_pts=15.0, min_pts=10.0)
        elif jitter_val <= 50.0:
            jit_pts = _piecewise_linear(jitter_val, best_val=20.0, worst_val=50.0, max_pts=10.0, min_pts=3.0)
        else:
            jit_pts = _piecewise_linear(jitter_val, best_val=50.0, worst_val=100.0, max_pts=3.0, min_pts=0.0)
        components.append(
            HealthScoreComponent(
                component="jitter_estimation",
                label="Jitter (RTT Variation)",
                weight=WEIGHT_JITTER,
                earned_points=jit_pts,
                max_points=WEIGHT_JITTER,
                raw_value=jitter_val,
                unit="ms",
                status=jitter_test.status if jitter_test else "pass",
                included_in_denominator=True,
                explanation=f"Sequential RTT jitter {jitter_val} ms (<=5 ms yields full {WEIGHT_JITTER:.0f} pts).",
            )
        )
    elif icmp_blocked_with_tcp:
        components.append(
            HealthScoreComponent(
                component="jitter_estimation",
                label="Jitter (RTT Variation)",
                weight=WEIGHT_JITTER,
                earned_points=0.0,
                max_points=WEIGHT_JITTER,
                raw_value=None,
                unit="ms",
                status="unavailable",
                included_in_denominator=False,
                explanation="ICMP jitter unavailable due to filtered ICMP; excluded from denominator.",
            )
        )
    else:
        components.append(
            HealthScoreComponent(
                component="jitter_estimation",
                label="Jitter (RTT Variation)",
                weight=WEIGHT_JITTER,
                earned_points=0.0,
                max_points=WEIGHT_JITTER,
                raw_value=None,
                unit="ms",
                status="fail",
                included_in_denominator=True,
                explanation="Insufficient ICMP replies (<2) to measure jitter due to connectivity/loss; awarded 0 points.",
            )
        )

    # 5. DNS Resolution (10 pts)
    dns_val = _as_float(dns_test.measured_value) if dns_test else None
    if dns_test is None or dns_test.status == "unavailable":
        components.append(
            HealthScoreComponent(
                component="dns_resolution",
                label="DNS Resolution",
                weight=WEIGHT_DNS,
                earned_points=0.0,
                max_points=WEIGHT_DNS,
                raw_value=None,
                unit="ms",
                status="unavailable",
                included_in_denominator=False,
                explanation="DNS probe was unavailable; excluded from denominator.",
            )
        )
    elif dns_test.status == "fail" or dns_val is None:
        if cap is None or cap > 45:
            cap = 45
            cap_reason = "Score capped at 45 because DNS resolution failed."
        components.append(
            HealthScoreComponent(
                component="dns_resolution",
                label="DNS Resolution",
                weight=WEIGHT_DNS,
                earned_points=0.0,
                max_points=WEIGHT_DNS,
                raw_value=dns_val,
                unit="ms",
                status="fail",
                included_in_denominator=True,
                explanation="DNS resolution failed; awarded 0 points and overall score capped.",
            )
        )
    else:
        if dns_val <= 40.0:
            dns_pts = WEIGHT_DNS
        elif dns_val <= 120.0:
            dns_pts = _piecewise_linear(dns_val, best_val=40.0, worst_val=120.0, max_pts=10.0, min_pts=7.0)
        elif dns_val <= 300.0:
            dns_pts = _piecewise_linear(dns_val, best_val=120.0, worst_val=300.0, max_pts=7.0, min_pts=2.0)
        else:
            dns_pts = 1.0
        components.append(
            HealthScoreComponent(
                component="dns_resolution",
                label="DNS Resolution",
                weight=WEIGHT_DNS,
                earned_points=dns_pts,
                max_points=WEIGHT_DNS,
                raw_value=dns_val,
                unit="ms",
                status=dns_test.status,
                included_in_denominator=True,
                explanation=f"DNS resolved in {dns_val} ms (<=40 ms yields full {WEIGHT_DNS:.0f} pts).",
            )
        )

    # 6. Wi-Fi Signal Quality (10 pts)
    sig = telemetry.signal_percent
    if sig is None:
        components.append(
            HealthScoreComponent(
                component="signal_quality",
                label="Wi-Fi Signal Quality",
                weight=WEIGHT_SIGNAL,
                earned_points=0.0,
                max_points=WEIGHT_SIGNAL,
                raw_value=None,
                unit="%",
                status="unavailable",
                included_in_denominator=False,
                explanation="Signal percentage unavailable; excluded from denominator rather than assumed healthy.",
            )
        )
    else:
        if sig >= 75:
            sig_pts = WEIGHT_SIGNAL
            sig_status: ProbeStatus = "pass"
        elif sig >= 50:
            sig_pts = _piecewise_linear(float(sig), best_val=75.0, worst_val=50.0, max_pts=10.0, min_pts=6.0)
            sig_status = "pass"
        elif sig >= 30:
            sig_pts = _piecewise_linear(float(sig), best_val=50.0, worst_val=30.0, max_pts=6.0, min_pts=2.5)
            sig_status = "warn"
        else:
            sig_pts = _piecewise_linear(float(sig), best_val=30.0, worst_val=0.0, max_pts=2.5, min_pts=0.0)
            sig_status = "fail"

        components.append(
            HealthScoreComponent(
                component="signal_quality",
                label="Wi-Fi Signal Quality",
                weight=WEIGHT_SIGNAL,
                earned_points=sig_pts,
                max_points=WEIGHT_SIGNAL,
                raw_value=sig,
                unit="%",
                status=sig_status,
                included_in_denominator=True,
                explanation=f"Windows signal quality {sig}% (>=75% yields full {WEIGHT_SIGNAL:.0f} pts).",
            )
        )

    included = [c for c in components if c.included_in_denominator]
    total_weight = sum(c.weight for c in components)
    active_weight = sum(c.max_points for c in included)
    earned_sum = sum(c.earned_points for c in included)

    coverage = round((active_weight / total_weight) * 100.0, 1) if total_weight > 0 else 0.0
    is_partial = coverage < 100.0

    raw_score = round((earned_sum / active_weight) * 100) if active_weight > 0 else 0
    final_score = min(raw_score, cap) if cap is not None else raw_score
    final_score = max(0, min(100, final_score))

    explanation_parts = [
        (
            f"Score {final_score}/100 ({_grade_for_score(final_score)}) computed from "
            f"{earned_sum:.1f}/{active_weight:.0f} active weighted points ({coverage:.0f}% metric coverage)."
        )
    ]
    if is_partial:
        explanation_parts.append(
            "Unavailable non-failure metrics were excluded from the denominator rather than treated as 100%."
        )
    if cap is not None and cap_reason:
        explanation_parts.append(cap_reason)

    return HealthScoreResult(
        score=final_score,
        grade=_grade_for_score(final_score),
        is_partial=is_partial,
        measured_weight_coverage_percent=coverage,
        applied_cap=cap,
        cap_reason=cap_reason,
        components=components,
        explanation=" ".join(explanation_parts),
    )
