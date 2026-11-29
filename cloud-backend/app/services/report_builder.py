from __future__ import annotations

from datetime import UTC, datetime

from app.schemas.ai import ReportGenerateRequest, ReportGenerateResponse
from app.services.sanitizer import sanitize_untrusted_text


def generate_structured_report(req: ReportGenerateRequest) -> ReportGenerateResponse:
    """Create structured JSON and Markdown diagnostic report payloads."""
    s = req.session
    now = datetime.now(UTC)
    mode = (
        f"SIMULATION MODE ({s.simulation_scenario})"
        if s.is_simulated
        else "LIVE LOCAL WINDOWS AGENT"
    )
    ssid = sanitize_untrusted_text(s.telemetry.ssid, max_len=100) or "Unavailable"

    exec_summary = (
        f"Session {s.session_id} ({mode}) on SSID '{ssid}' achieved an application-defined "
        f"health score of {s.health_score.score}/100 ({s.health_score.grade}) across "
        f"{s.health_score.measured_weight_coverage_percent:.0f}% weighted metric coverage."
    )

    lines: list[str] = [
        "# Wi-Fi Doctor AI — Diagnostic Report",
        "",
        f"- **Generated At:** {now.isoformat()}",
        f"- **Session ID:** `{s.session_id}`",
        f"- **Mode:** {mode}",
        f"- **Health Score:** {s.health_score.score}/100 ({s.health_score.grade}) *(non-IEEE-certified)*",
        "",
        "## Executive Summary",
        exec_summary,
        "",
        "## Wireless Telemetry Snapshot",
        f"- **Collection Status:** `{s.telemetry.collection_status}`",
        f"- **Adapter:** {s.telemetry.adapter_name or 'Unavailable'}",
        f"- **SSID:** {ssid}",
        f"- **Signal:** {f'{s.telemetry.signal_percent}%' if s.telemetry.signal_percent is not None else 'Unavailable'}",
        f"- **Band / Channel / Radio:** {s.telemetry.frequency_band or '—'} / {s.telemetry.channel or '—'} / {s.telemetry.radio_type or '—'}",
        f"- **Gateway / Local IP:** {s.telemetry.default_gateway or '—'} / {s.telemetry.local_ip_address or '—'}",
        f"- **DNS Servers:** {', '.join(s.telemetry.dns_servers) if s.telemetry.dns_servers else '—'}",
        "",
        "## Probe Results",
    ]

    for t in s.tests:
        val = (
            f"{t.measured_value} {t.unit}".strip()
            if t.measured_value is not None and t.unit
            else (str(t.measured_value) if t.measured_value is not None else "Unavailable")
        )
        err_part = f" — *{t.error}*" if t.error else ""
        lines.append(
            f"- **{t.test_name}** [`{t.status.upper()}`]: {val} (source: `{t.measurement_source}`){err_part}"
        )

    lines.extend(["", "## Diagnostic Findings"])
    for f in s.findings:
        lines.extend(
            [
                f"### [{f.severity.upper()}] {f.title}",
                f"- **Confirmed Observations:** {' '.join(f.confirmed_observations)}",
                f"- **Probable Root Cause (Hypothesis):** {f.probable_root_cause}",
                f"- **Confidence:** {f.confidence}",
                "- **Recommended Actions:**",
                *[f"  - {act}" for act in f.recommended_actions],
                f"- **Verification:** {f.verification_procedure}",
                "",
            ]
        )

    if req.ai_diagnosis is not None:
        ai = req.ai_diagnosis
        lines.extend(
            [
                f"## AI Assistant Summary ({ai.source})",
                ai.summary,
                "",
                "### Key Troubleshooting Steps",
                *[f"- {step}" for step in ai.troubleshooting_steps],
                "",
                f"*{ai.disclaimer}*",
            ]
        )

    structured = {
        "generated_at": now.isoformat(),
        "session_id": s.session_id,
        "is_simulated": s.is_simulated,
        "simulation_scenario": s.simulation_scenario,
        "health_score": s.health_score.model_dump(),
        "telemetry": s.telemetry.model_dump(),
        "tests": [t.model_dump() for t in s.tests],
        "findings": [f.model_dump() for f in s.findings],
        "ai_diagnosis": req.ai_diagnosis.model_dump() if req.ai_diagnosis else None,
    }

    return ReportGenerateResponse(
        generated_at=now,
        session_id=s.session_id,
        is_simulated=s.is_simulated,
        executive_summary=exec_summary,
        markdown_report="\n".join(lines),
        structured_report=structured,
    )
