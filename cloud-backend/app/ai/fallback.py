from __future__ import annotations

from app.schemas.ai import (
    AIDiagnosisResponse,
    AIExplainResponse,
    AIPacketExplainResponse,
    DiagnosticSessionInput,
    PacketAnalysisInput,
)
from app.services.sanitizer import sanitize_untrusted_text


def generate_fallback_diagnosis(
    session: DiagnosticSessionInput,
    user_question: str | None = None,
    fallback_reason: str | None = None,
) -> AIDiagnosisResponse:
    """Deterministic rule-grounded explanation when Groq LLM is unavailable or invalid."""
    tel = session.telemetry
    score = session.health_score
    findings = session.findings

    confirmed: list[str] = [
        f"Composite health score is {score.score}/100 ({score.grade}) across {score.measured_weight_coverage_percent:.0f}% weighted metric coverage.",
        f"Collection status: {tel.collection_status}"
        + (f" on SSID '{sanitize_untrusted_text(tel.ssid, max_len=64)}'" if tel.ssid else "")
        + (f" ({tel.frequency_band}, Ch {tel.channel})" if tel.frequency_band else "")
        + ".",
    ]

    for test in session.tests:
        if test.measured_value is not None:
            unit = f" {test.unit}" if test.unit else ""
            confirmed.append(
                f"Probe '{test.test_name}' measured {test.measured_value}{unit} ({test.status})."
            )
        elif test.status == "unavailable":
            confirmed.append(f"Probe '{test.test_name}' is unavailable (not measured).")

    hypotheses: list[str] = []
    actions: list[str] = []
    verifications: list[str] = []

    for f in findings:
        hypotheses.append(f"[{f.severity.upper()}] {f.title}: {f.probable_root_cause}")
        for act in f.recommended_actions:
            if act not in actions:
                actions.append(act)
        if f.verification_procedure and f.verification_procedure not in verifications:
            verifications.append(f.verification_procedure)

    if not hypotheses:
        hypotheses.append("Hypothesis: No active wireless or connectivity faults observed in supplied probes.")
    if not actions:
        actions.append("Save this snapshot in browser history as a baseline for future comparisons.")
    if not verifications:
        verifications.append("Re-run diagnostics after any network change to confirm metrics remain healthy.")

    primary_title = findings[0].title if findings else "Diagnostic Summary"
    sim_prefix = "[Simulated Fixture] " if session.is_simulated else ""
    question_note = ""
    if user_question and user_question.strip():
        clean_q = sanitize_untrusted_text(user_question, max_len=120)
        question_note = f" Regarding '{clean_q}', the supplied measurements point primarily to: {primary_title}."

    summary = (
        f"{sim_prefix}Rule-based diagnostic summary: Health score {score.score}/100 ({score.grade}). "
        f"Top finding: {primary_title}.{question_note}"
    )

    concept_note = (
        "Confirmed observations reflect direct probe/OS measurements, whereas probable root causes "
        "remain engineering hypotheses until verified by isolating the Wi-Fi link, router, or DNS."
    )

    return AIDiagnosisResponse(
        source="deterministic_fallback",
        model=None,
        fallback_reason=fallback_reason,
        summary=summary[:1200],
        confirmed_observations=confirmed[:8],
        probable_hypotheses=hypotheses[:8],
        troubleshooting_steps=actions[:8],
        verification_steps=verifications[:6],
        concept_note=concept_note,
    )


def generate_fallback_explanation(
    topic: str,
    session: DiagnosticSessionInput | None = None,
    fallback_reason: str | None = None,
) -> AIExplainResponse:
    """Deterministic networking concept explanation grounded in supplied context when available."""
    clean_topic = sanitize_untrusted_text(topic, max_len=200)
    lowered = clean_topic.lower()

    if "2.4" in lowered or "5 ghz" in lowered or "jitter" in lowered:
        explanation = (
            "The 2.4 GHz band has only three non-overlapping 20 MHz channels (1, 6, and 11) and is "
            "shared with neighboring Wi-Fi networks, Bluetooth, and household devices. Contention for "
            "airtime introduces variable queuing and MAC retries, which often elevates jitter compared "
            "to 5 GHz (which offers far more non-overlapping channels, at the cost of shorter range through walls)."
        )
        takeaways = [
            "2.4 GHz travels farther through walls but suffers more co-channel airtime contention.",
            "5 GHz reduces contention and jitter when signal strength remains adequate.",
            "Sequential RTT jitter measures packet-to-packet latency stability rather than raw average speed.",
        ]
    elif "gateway" in lowered or "isp" in lowered:
        explanation = (
            "Comparing local gateway ping against external internet ping isolates where delay or loss "
            "begins. If the default gateway responds quickly with 0% loss while external targets fail or "
            "show high RTT, the wireless hop to your router is likely healthy and the issue sits upstream "
            "on the modem, WAN link, or ISP."
        )
        takeaways = [
            "Gateway failure points to local Wi-Fi association, DHCP lease, or router L2/L3 issues.",
            "Gateway OK + External Fail points to upstream WAN/ISP outage or captive portal/firewall.",
        ]
    elif "dns" in lowered:
        explanation = (
            "DNS translates domain names (like example.com) into IP addresses before browsers can open "
            "connections. If direct IP pings succeed while DNS fails or responds slowly, web pages feel "
            "completely broken or sluggish even though underlying IP transport is working."
        )
        takeaways = [
            "Direct IP reachability + DNS failure cleanly isolates a name-resolution problem.",
            "Testing against another resolver (e.g., 1.1.1.1 or 8.8.8.8) verifies whether the router/ISP DNS forwarder is at fault.",
        ]
    elif "dbm" in lowered or "signal" in lowered:
        explanation = (
            "Windows reports an approximate 0–100% signal quality metric via netsh rather than a calibrated "
            "RF spectrum analyzer measurement. Converting percentage arbitrarily into dBm creates false precision; "
            "Wi-Fi Doctor AI only shows RSSI in dBm when the OS explicitly reports it."
        )
        takeaways = [
            "Never infer RF interference solely from low signal %; attenuation/distance also lowers signal.",
            "Signal % is displayed alongside band and channel when reported by Windows netsh.",
        ]
    else:
        explanation = (
            f"Regarding '{clean_topic}': wireless diagnostics evaluate the local RF link (signal, band, "
            "channel), local LAN hop (gateway reachability), IP transit (latency, jitter, packet loss), "
            "and name resolution (DNS) separately so symptoms can be isolated step by step."
        )
        takeaways = [
            "Separate local Wi-Fi link symptoms from upstream WAN and DNS symptoms before changing settings.",
            "Always distinguish confirmed measurements from troubleshooting hypotheses.",
        ]

    grounded_context: list[str] = []
    if session is not None:
        grounded_context.append(
            f"Active session score: {session.health_score.score}/100 ({session.health_score.grade})"
        )
        if session.telemetry.frequency_band:
            grounded_context.append(
                f"Observed band/channel: {session.telemetry.frequency_band}, Ch {session.telemetry.channel or 'N/A'}"
            )
        if session.telemetry.signal_percent is not None:
            grounded_context.append(f"Observed signal: {session.telemetry.signal_percent}%")

    return AIExplainResponse(
        source="deterministic_fallback",
        model=None,
        fallback_reason=fallback_reason,
        topic=clean_topic,
        explanation=explanation,
        grounded_context=grounded_context,
        key_takeaways=takeaways,
    )


def generate_fallback_packet_explanation(
    analysis: PacketAnalysisInput,
    user_question: str | None = None,
    fallback_reason: str | None = None,
) -> AIPacketExplainResponse:
    """Deterministic rule-grounded packet analysis explanation when Groq is unavailable."""
    tr = analysis.traffic
    tcp = analysis.tcp
    dns = analysis.dns
    icmp = analysis.icmp
    findings = analysis.findings

    q_note = ""
    if user_question and user_question.strip():
        q_note = f" Question focus: '{sanitize_untrusted_text(user_question, max_len=100)}'."

    what_happened = (
        f"Analyzed {tr.total_packets} packets ({tr.total_bytes} bytes over "
        f"{tr.capture_duration_seconds}s; IPv4={tr.ipv4_packets}, IPv6={tr.ipv6_packets}). "
        f"Observed {tcp.total_tcp_packets} TCP packets ({tcp.retransmissions} retransmissions, "
        f"{tcp.resets} resets), {dns.queries} DNS queries / {dns.responses} responses, "
        f"and {icmp.echo_requests + icmp.icmpv6_echo_requests} ICMP echo requests.{q_note}"
    )

    concerning: list[str] = []
    causes: list[str] = []
    steps: list[str] = []

    non_info = [f for f in findings if f.severity != "info"]
    if non_info:
        for f in non_info:
            concerning.append(f"[{f.severity.upper()}] {f.title}: {f.metric_value}")
            for c in f.possible_causes:
                if c not in causes:
                    causes.append(c)
            if f.recommended_action and f.recommended_action not in steps:
                steps.append(f.recommended_action)
        highest = non_info[0].severity.upper()
        severity_assessment = (
            f"{highest} severity indicated by {len(non_info)} packet-level diagnostic finding(s) "
            f"({', '.join(f.title for f in non_info[:3])})."
        )
    else:
        concerning.append(
            f"No major transport or DNS threshold violations triggered across {tr.total_packets} packets."
        )
        causes.append(
            "Observed TCP retransmission, reset, DNS, and ICMP metrics remained within expected thresholds."
        )
        steps.append(
            "If intermittent stuttering continues, capture specifically while reproducing the symptom on the active Wi-Fi interface."
        )
        severity_assessment = "LOW / INFO — no immediate IP-layer transport or DNS faults detected."

    if analysis.correlation and analysis.correlation.wifi_connected:
        steps.append(
            f"Correlate with live Wi-Fi telemetry ({analysis.correlation.frequency_band or 'band N/A'}, "
            f"Signal {analysis.correlation.signal_percent if analysis.correlation.signal_percent is not None else 'N/A'}%) "
            "using gateway vs external ping tests."
        )

    return AIPacketExplainResponse(
        source="deterministic_fallback",
        model=None,
        fallback_reason=fallback_reason,
        what_happened=what_happened[:1200],
        concerning_metrics=concerning[:8],
        possible_causes=(causes or ["Standard IP-layer network traffic behavior."])[:8],
        severity_assessment=severity_assessment[:400],
        next_steps=steps[:8],
    )
