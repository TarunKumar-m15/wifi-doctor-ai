from __future__ import annotations

from app.models.packet import (
    DnsAnalysisStats,
    FindingSeverity,
    IcmpAnalysisStats,
    PacketCorrelationContext,
    PacketFinding,
    ProtocolStats,
    TcpAnalysisStats,
    TrafficAnalysisStats,
)

_SEVERITY_ORDER: dict[FindingSeverity, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


def evaluate_packet_findings(
    *,
    protocols: ProtocolStats,
    tcp: TcpAnalysisStats,
    dns: DnsAnalysisStats,
    traffic: TrafficAnalysisStats,
    icmp: IcmpAnalysisStats,
    correlation: PacketCorrelationContext,
) -> list[PacketFinding]:
    """Generate evidence-based packet diagnostics without claiming unproven RF interference."""
    findings: list[PacketFinding] = []

    if traffic.total_packets == 0:
        findings.append(
            PacketFinding(
                id="empty_capture",
                title="No Packets Captured",
                severity="info",
                metric_value="0 packets",
                evidence=["The analyzed capture file contains 0 dissected packets."],
                possible_causes=[
                    "Selected capture interface had no traffic during the capture window.",
                    "Wrong adapter selected (e.g. disconnected Ethernet or idle virtual adapter).",
                ],
                recommended_action="Verify the active Wi-Fi interface is selected and generate network activity during capture.",
                confidence="high",
                limitations="No packet traffic was available to evaluate TCP, DNS, or ICMP behavior.",
            )
        )
        return findings

    # Rule 1: High TCP retransmission ratio (minimum sample threshold >= 20 TCP packets)
    if tcp.total_tcp_packets >= 20 and tcp.retransmission_ratio_percent is not None:
        ratio = tcp.retransmission_ratio_percent
        if ratio >= 2.0:
            sev: FindingSeverity = "high" if ratio >= 5.0 else "medium"
            evidence = [
                f"Observed {tcp.retransmissions} TCP retransmissions out of {tcp.total_tcp_packets} TCP packets ({ratio}%).",
                f"Fast retransmissions: {tcp.fast_retransmissions}; Duplicate ACKs: {tcp.duplicate_acks}; Out-of-order: {tcp.out_of_order}.",
            ]
            if correlation.wifi_connected and correlation.signal_percent is not None:
                evidence.append(
                    f"Correlated Windows Wi-Fi telemetry showed {correlation.signal_percent}% signal on {correlation.frequency_band or 'unspecified band'}."
                )
            findings.append(
                PacketFinding(
                    id="high_tcp_retransmissions",
                    title="Elevated TCP Retransmission Ratio",
                    severity=sev,
                    metric_value=f"{ratio}% ({tcp.retransmissions}/{tcp.total_tcp_packets})",
                    evidence=evidence,
                    possible_causes=[
                        "Packet loss on the local wireless hop or upstream WAN path.",
                        "Queue congestion / bufferbloat causing delayed or dropped ACKs.",
                        "Remote endpoint pacing behavior or asymmetric path reordering.",
                    ],
                    recommended_action=(
                        "Compare local Wi-Fi signal/gateway ping against external latency, pause heavy uploads, "
                        "and check if retransmissions concentrate on one destination conversation."
                    ),
                    confidence="high" if tcp.total_tcp_packets >= 100 else "medium",
                    limitations=(
                        "Packet retransmissions alone do not prove Wi-Fi RF interference; IP captures cannot observe "
                        "802.11 retries, SNR, or channel utilization without monitor-mode frames."
                    ),
                )
            )

    # Rule 2: DNS performance & repeated failures
    if dns.total_dns_packets > 0:
        slow_dns = dns.avg_response_time_ms is not None and dns.avg_response_time_ms > 120.0
        high_unanswered = dns.queries >= 3 and dns.unanswered_queries >= 2
        repeated_failures = dns.failed_responses >= 3

        if slow_dns or high_unanswered or repeated_failures:
            dns_evidence = [
                f"DNS queries: {dns.queries}, responses: {dns.responses}, unanswered: {dns.unanswered_queries}.",
            ]
            if dns.avg_response_time_ms is not None:
                dns_evidence.append(
                    f"DNS response latency avg {dns.avg_response_time_ms} ms (P95 {dns.p95_response_time_ms} ms, max {dns.max_response_time_ms} ms)."
                )
            if dns.response_codes:
                dns_evidence.append(f"Observed response codes: {dns.response_codes}.")

            dns_sev: FindingSeverity = (
                "high"
                if (high_unanswered and dns.responses == 0) or (dns.avg_response_time_ms or 0) > 250
                else "medium"
            )
            metric_label = (
                f"{dns.avg_response_time_ms} ms avg"
                if dns.avg_response_time_ms is not None
                else f"{dns.unanswered_queries} unanswered"
            )
            findings.append(
                PacketFinding(
                    id="dns_performance_issue",
                    title="Degraded DNS Performance or Failures",
                    severity=dns_sev,
                    metric_value=metric_label,
                    evidence=dns_evidence,
                    possible_causes=[
                        "Slow or overloaded local router DNS forwarder / ISP recursive resolver.",
                        "Dropped UDP/53 packets or firewall/VPN DNS interception.",
                        "Repeated lookups for unreachable/nonexistent domains (NXDOMAIN/SERVFAIL).",
                    ],
                    recommended_action=(
                        "Verify configured DNS resolver reachability, flush local DNS cache (`ipconfig /flushdns`), "
                        "and test response time against 1.1.1.1 or 8.8.8.8."
                    ),
                    confidence="high" if dns.queries >= 5 else "medium",
                    limitations=(
                        "Encrypted DNS (DoH/DoT over TLS/443 or QUIC) is not visible as plaintext DNS packets in ordinary captures."
                    ),
                )
            )

    # Rule 3: Repeated TCP connection resets (explicitly distinguishes normal app behavior)
    if tcp.total_tcp_packets >= 20 and tcp.resets >= 5 and (tcp.reset_ratio_percent or 0.0) >= 8.0:
        rst_ratio = tcp.reset_ratio_percent or 0.0
        findings.append(
            PacketFinding(
                id="repeated_tcp_resets",
                title="Elevated TCP Connection Resets Observed",
                severity="medium" if rst_ratio >= 15.0 else "low",
                metric_value=f"{tcp.resets} RSTs ({rst_ratio}% of TCP)",
                evidence=[
                    f"Observed {tcp.resets} TCP RST packets across {tcp.total_tcp_packets} TCP packets.",
                    f"TCP handshake/teardown counts: SYN={tcp.syn_packets}, SYN-ACK={tcp.syn_ack_packets}, FIN={tcp.fin_packets}.",
                ],
                possible_causes=[
                    "Normal browser/application fast teardown (aborted page loads or HTTP connection pooling).",
                    "Closed service ports, idle NAT timeout, or stateful firewall connection resets.",
                    "Endpoint TLS handshake cancellation or proxy/VPN rejection.",
                ],
                recommended_action=(
                    "Correlate RST timing with actual application errors; isolated browser RSTs during navigation are normal."
                ),
                confidence="medium",
                limitations=(
                    "TCP RST packets frequently reflect normal application or server closure rather than a physical or wireless network fault."
                ),
            )
        )

    # Rule 4: ICMP connectivity & response rate
    total_icmp_req = icmp.echo_requests + icmp.icmpv6_echo_requests
    total_icmp_rep = icmp.echo_replies + icmp.icmpv6_echo_replies
    if (
        total_icmp_req >= 3
        and icmp.response_rate_percent is not None
        and (
            icmp.response_rate_percent < 90.0
            or (icmp.avg_rtt_ms is not None and icmp.avg_rtt_ms > 100.0)
        )
    ):
            icmp_sev: FindingSeverity = (
                "high" if icmp.response_rate_percent < 50.0 else "medium"
            )
            ev = [
                f"ICMP/ICMPv6 echo requests: {total_icmp_req}, replies: {total_icmp_rep} ({icmp.response_rate_percent}% response rate).",
            ]
            if icmp.avg_rtt_ms is not None:
                ev.append(
                    f"Correlated ICMPv4 RTT avg {icmp.avg_rtt_ms} ms (min {icmp.min_rtt_ms} ms, max {icmp.max_rtt_ms} ms across {icmp.rtt_samples} pairs)."
                )
            findings.append(
                PacketFinding(
                    id="icmp_connectivity_degradation",
                    title="ICMP Echo Loss or Elevated RTT in Capture",
                    severity=icmp_sev,
                    metric_value=f"{icmp.response_rate_percent}% reply rate",
                    evidence=ev,
                    possible_causes=[
                        "ICMP rate-limiting or firewall filtering along the target path.",
                        "Transit packet loss or high path latency affecting echo probes.",
                    ],
                    recommended_action=(
                        "Cross-check whether HTTPS/TCP connections succeed while ICMP drops to distinguish ICMP filtering from true packet loss."
                    ),
                    confidence="medium",
                    limitations=(
                        "Missing ICMP replies may indicate router ICMP rate-limiting or firewall policy rather than general traffic loss."
                    ),
                )
            )

    if not findings:
        findings.append(
            PacketFinding(
                id="healthy_packet_trace",
                title="No Significant Transport or DNS Anomalies in Capture",
                severity="info",
                metric_value=f"{traffic.total_packets} packets analyzed",
                evidence=[
                    f"Analyzed {traffic.total_packets} packets ({traffic.total_bytes} bytes) over {traffic.capture_duration_seconds}s.",
                    f"TCP packets: {tcp.total_tcp_packets} (retransmissions: {tcp.retransmissions}); DNS queries/responses: {dns.queries}/{dns.responses}.",
                    f"Protocols seen: TCP={protocols.tcp_packets}, UDP={protocols.udp_packets}, QUIC={protocols.quic_packets}, TLS={protocols.tls_packets}, DNS={protocols.dns_packets}.",
                ],
                possible_causes=[
                    "Observed capture window exhibited normal IP-layer packet delivery and DNS behavior."
                ],
                recommended_action="No remediation needed based on this capture; export report or capture during active symptoms if issues are intermittent.",
                confidence="high" if traffic.total_packets >= 30 else "low",
                limitations=(
                    "Short captures or low packet counts may miss intermittent problems; ordinary captures do not inspect 802.11 PHY/RF air quality."
                ),
            )
        )

    findings.sort(key=lambda item: _SEVERITY_ORDER[item.severity])
    return findings
