from __future__ import annotations

import re
from typing import Any

from app.schemas.ai import DiagnosticSessionInput, PacketAnalysisInput

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_PROMPT_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"(reveal|print|leak|show)\s+(your\s+)?(system\s+prompt|api\s*key|env|secret)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(a|an)\s+", re.IGNORECASE),
)


def sanitize_untrusted_text(value: str | None, *, max_len: int = 240) -> str:
    """Strip control chars, normalize whitespace, and defuse delimiter tags."""
    if not value:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub(" ", value)
    cleaned = cleaned.replace("<", "(").replace(">", ")")
    cleaned = " ".join(cleaned.split())
    return cleaned[:max_len]


def detect_prompt_injection(value: str | None) -> bool:
    """Detect common instruction-override attempts in untrusted input fields."""
    if not value:
        return False
    return any(pattern.search(value) for pattern in _PROMPT_INJECTION_PATTERNS)


def build_redacted_evidence(session: DiagnosticSessionInput) -> dict[str, Any]:
    """Extract bounded, privacy-preserving diagnostic evidence for LLM prompts."""
    tel = session.telemetry
    return {
        "session_id": sanitize_untrusted_text(session.session_id, max_len=80),
        "is_simulated": session.is_simulated,
        "simulation_scenario": sanitize_untrusted_text(session.simulation_scenario, max_len=64)
        or None,
        "telemetry": {
            "platform": sanitize_untrusted_text(tel.platform, max_len=48),
            "collection_status": sanitize_untrusted_text(tel.collection_status, max_len=40),
            "ssid": sanitize_untrusted_text(tel.ssid, max_len=80) or None,
            "adapter_name": sanitize_untrusted_text(tel.adapter_name, max_len=80) or None,
            "signal_percent": tel.signal_percent,
            "rssi_dbm": tel.rssi_dbm,
            "frequency_band": sanitize_untrusted_text(tel.frequency_band, max_len=24) or None,
            "channel": tel.channel,
            "radio_type": sanitize_untrusted_text(tel.radio_type, max_len=32) or None,
            "dns_server_count": len(tel.dns_servers),
            "has_gateway": bool(tel.default_gateway),
        },
        "health_score": {
            "score": session.health_score.score,
            "grade": sanitize_untrusted_text(session.health_score.grade, max_len=24),
            "coverage_percent": session.health_score.measured_weight_coverage_percent,
            "cap_reason": sanitize_untrusted_text(session.health_score.cap_reason, max_len=200)
            or None,
        },
        "tests": [
            {
                "test_name": sanitize_untrusted_text(t.test_name, max_len=48),
                "status": t.status,
                "measured_value": t.measured_value,
                "unit": sanitize_untrusted_text(t.unit, max_len=16) or None,
                "measurement_source": sanitize_untrusted_text(t.measurement_source, max_len=48),
                "error": sanitize_untrusted_text(t.error, max_len=160) or None,
            }
            for t in session.tests
        ],
        "findings": [
            {
                "id": sanitize_untrusted_text(f.id, max_len=64),
                "title": sanitize_untrusted_text(f.title, max_len=120),
                "severity": f.severity,
                "confidence": f.confidence,
                "confirmed_observations": [
                    sanitize_untrusted_text(o, max_len=200) for o in f.confirmed_observations[:5]
                ],
                "probable_root_cause": sanitize_untrusted_text(f.probable_root_cause, max_len=240),
            }
            for f in session.findings
        ],
    }


def build_redacted_packet_evidence(analysis: PacketAnalysisInput) -> dict[str, Any]:
    """Return bounded, aggregated packet statistics safe for LLM prompting (zero payloads/PII)."""
    corr = analysis.correlation
    return {
        "analysis_id": sanitize_untrusted_text(analysis.analysis_id, max_len=64),
        "source_type": analysis.source_type,
        "traffic": analysis.traffic.model_dump(),
        "protocols": analysis.protocols.model_dump(),
        "tcp": analysis.tcp.model_dump(),
        "dns": analysis.dns.model_dump(),
        "icmp": analysis.icmp.model_dump(),
        "wifi_context": {
            "wifi_connected": corr.wifi_connected if corr else False,
            "ssid": sanitize_untrusted_text(corr.ssid, max_len=64) if corr and corr.ssid else None,
            "frequency_band": sanitize_untrusted_text(corr.frequency_band, max_len=24)
            if corr and corr.frequency_band
            else None,
            "channel": corr.channel if corr else None,
            "signal_percent": corr.signal_percent if corr else None,
        },
        "findings": [
            {
                "id": sanitize_untrusted_text(f.id, max_len=64),
                "title": sanitize_untrusted_text(f.title, max_len=120),
                "severity": f.severity,
                "metric_value": sanitize_untrusted_text(f.metric_value, max_len=64),
                "evidence": [sanitize_untrusted_text(e, max_len=180) for e in f.evidence[:4]],
                "possible_causes": [
                    sanitize_untrusted_text(c, max_len=160) for c in f.possible_causes[:4]
                ],
                "limitations": sanitize_untrusted_text(f.limitations, max_len=220),
            }
            for f in analysis.findings
        ],
    }
