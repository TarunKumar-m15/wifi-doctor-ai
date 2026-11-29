from __future__ import annotations

import ipaddress
import math
import subprocess
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.collectors.windows_collector import WindowsTelemetryCollector
from app.core.subprocess_runner import decode_windows_bytes
from app.models.packet import (
    ConversationStat,
    DnsAnalysisStats,
    IcmpAnalysisStats,
    IpCounterItem,
    PacketAnalysisReport,
    PacketCorrelationContext,
    ProtocolCountItem,
    ProtocolStats,
    TcpAnalysisStats,
    TrafficAnalysisStats,
    TrafficTimeBucket,
)
from app.packet.packet_rules import evaluate_packet_findings
from app.packet.tshark_detector import parse_tshark_version, resolve_tshark_executable

PCAP_MAGIC_HEADERS = (
    b"\x0a\x0d\x0d\x0a",  # PCAPNG Section Header Block
    b"\xd4\xc3\xb2\xa1",  # PCAP little-endian microsecond
    b"\xa1\xb2\xc3\xd4",  # PCAP big-endian microsecond
    b"\x4d\x3c\xb2\xa1",  # PCAP little-endian nanosecond
    b"\xa1\xb2\x3c\x4d",  # PCAP big-endian nanosecond
)

TSHARK_EXTRACTION_FIELDS = (
    "frame.time_epoch",                   # 0
    "frame.len",                          # 1
    "frame.protocols",                    # 2
    "ip.src",                             # 3
    "ip.dst",                             # 4
    "ipv6.src",                           # 5
    "ipv6.dst",                           # 6
    "tcp.analysis.retransmission",        # 7
    "tcp.analysis.fast_retransmission",   # 8
    "tcp.analysis.duplicate_ack",         # 9
    "tcp.analysis.out_of_order",          # 10
    "tcp.flags.reset",                    # 11
    "tcp.flags.syn",                      # 12
    "tcp.flags.ack",                      # 13
    "tcp.flags.fin",                      # 14
    "dns.flags.response",                 # 15
    "dns.time",                           # 16 (seconds)
    "dns.qry.type",                       # 17
    "dns.flags.rcode",                    # 18
    "dns.id",                             # 19
    "icmp.type",                          # 20
    "icmp.resptime",                      # 21 (milliseconds)
    "icmpv6.type",                        # 22
)

_DNS_QTYPE_NAMES = {
    "1": "A",
    "2": "NS",
    "5": "CNAME",
    "6": "SOA",
    "12": "PTR",
    "15": "MX",
    "16": "TXT",
    "28": "AAAA",
    "33": "SRV",
    "64": "SVCB",
    "65": "HTTPS",
    "255": "ANY",
}

_DNS_RCODE_NAMES = {
    "0": "NOERROR",
    "1": "FORMERR",
    "2": "SERVFAIL",
    "3": "NXDOMAIN",
    "4": "NOTIMP",
    "5": "REFUSED",
}


class InvalidCaptureFileError(Exception):
    """Raised when a capture file fails magic-byte, extension, or size checks."""


class PacketAnalysisExecutionError(Exception):
    """Raised when TShark analysis fails or times out."""


@dataclass(frozen=True, slots=True)
class FieldRunOutput:
    returncode: int | None
    stdout: str
    stderr: str
    error: str | None = None


FieldExtractorRunner = Callable[[list[str], float], FieldRunOutput]


def _default_field_runner(args: list[str], timeout_seconds: float) -> FieldRunOutput:
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=False,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        return FieldRunOutput(
            returncode=completed.returncode,
            stdout=decode_windows_bytes(completed.stdout),
            stderr=decode_windows_bytes(completed.stderr),
        )
    except subprocess.TimeoutExpired:
        return FieldRunOutput(
            returncode=None,
            stdout="",
            stderr="",
            error=f"TShark PCAP analysis timed out after {timeout_seconds:.1f}s.",
        )
    except OSError as exc:
        return FieldRunOutput(
            returncode=None,
            stdout="",
            stderr="",
            error=f"Failed running TShark analysis: {exc}",
        )


def validate_pcap_file(file_path: Path, *, max_bytes: int) -> int:
    """Validate existence, file size bounds, and PCAP/PCAPNG magic header bytes."""
    if not file_path.is_file():
        raise InvalidCaptureFileError("Capture file does not exist.")
    size = file_path.stat().st_size
    if size <= 0:
        raise InvalidCaptureFileError("Capture file is empty (0 bytes).")
    if size > max_bytes:
        raise InvalidCaptureFileError(
            f"Capture file ({size} bytes) exceeds maximum allowed limit ({max_bytes} bytes)."
        )

    with file_path.open("rb") as fh:
        magic = fh.read(4)
    if len(magic) < 4 or magic not in PCAP_MAGIC_HEADERS:
        raise InvalidCaptureFileError(
            "Invalid capture file format: expected PCAPNG or PCAP magic header."
        )
    return size


def _is_truthy(val: str) -> bool:
    return val.strip().lower() in {"1", "true", "yes"}


def _safe_float(val: str) -> float | None:
    s = val.strip()
    if not s:
        return None
    try:
        num = float(s)
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def _safe_int(val: str) -> int | None:
    s = val.strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def _normalize_ip(val: str) -> str | None:
    s = val.strip()
    if not s:
        return None
    # Handle comma-separated multi-layer values cleanly by taking first IP.
    token = s.split(",", 1)[0].strip()
    try:
        return str(ipaddress.ip_address(token))
    except ValueError:
        return None


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def parse_tshark_fields_output(tsv_stdout: str) -> tuple[
    ProtocolStats,
    TcpAnalysisStats,
    DnsAnalysisStats,
    TrafficAnalysisStats,
    IcmpAnalysisStats,
]:
    """Parse TShark `-T fields` TSV lines into aggregated packet observability metrics."""
    proto = ProtocolStats()
    total_packets = 0
    total_bytes = 0
    ipv4_packets = 0
    ipv6_packets = 0

    first_epoch: float | None = None
    last_epoch: float | None = None
    bucket_packets: Counter[int] = Counter()
    bucket_bytes: Counter[int] = Counter()

    proto_counter: Counter[str] = Counter()
    src_packets: Counter[str] = Counter()
    src_bytes: Counter[str] = Counter()
    dst_packets: Counter[str] = Counter()
    dst_bytes: Counter[str] = Counter()
    conv_packets: Counter[tuple[str, str]] = Counter()
    conv_bytes: Counter[tuple[str, str]] = Counter()
    conv_protos: dict[tuple[str, str], set[str]] = defaultdict(set)

    # TCP
    tcp_total = 0
    tcp_retx = 0
    tcp_fast_retx = 0
    tcp_dup_ack = 0
    tcp_ooo = 0
    tcp_rst = 0
    tcp_syn = 0
    tcp_syn_ack = 0
    tcp_fin = 0

    # DNS
    dns_total = 0
    dns_queries = 0
    dns_responses = 0
    dns_rtts_ms: list[float] = []
    dns_qtypes: Counter[str] = Counter()
    dns_rcodes: Counter[str] = Counter()
    dns_query_ids: set[str] = set()
    dns_resp_ids: set[str] = set()

    # ICMP
    icmp_req = 0
    icmp_rep = 0
    icmpv6_req = 0
    icmpv6_rep = 0
    icmp_rtts_ms: list[float] = []

    for raw_line in (tsv_stdout or "").splitlines():
        if not raw_line.strip():
            continue
        cols = raw_line.split("\t")
        if len(cols) < len(TSHARK_EXTRACTION_FIELDS):
            cols.extend([""] * (len(TSHARK_EXTRACTION_FIELDS) - len(cols)))

        total_packets += 1
        epoch = _safe_float(cols[0])
        pkt_len = _safe_int(cols[1]) or 0
        total_bytes += max(0, pkt_len)

        if epoch is not None:
            if first_epoch is None or epoch < first_epoch:
                first_epoch = epoch
            if last_epoch is None or epoch > last_epoch:
                last_epoch = epoch

        stack = {tok.strip().lower() for tok in cols[2].split(":") if tok.strip()}
        if "tcp" in stack:
            proto.tcp_packets += 1
        if "udp" in stack:
            proto.udp_packets += 1
        if "quic" in stack:
            proto.quic_packets += 1
        if "dns" in stack:
            proto.dns_packets += 1
        if "icmp" in stack:
            proto.icmp_packets += 1
        if "icmpv6" in stack:
            proto.icmpv6_packets += 1
        if "tls" in stack or "ssl" in stack:
            proto.tls_packets += 1
        if "http" in stack or "http2" in stack:
            proto.http_packets += 1
        if "arp" in stack:
            proto.arp_packets += 1
        if "dhcp" in stack or "bootp" in stack:
            proto.dhcp_packets += 1

        known_tracked = {
            "tcp",
            "udp",
            "quic",
            "dns",
            "icmp",
            "icmpv6",
            "tls",
            "ssl",
            "http",
            "http2",
            "arp",
            "dhcp",
            "bootp",
        }
        if not (stack & known_tracked):
            proto.other_packets += 1

        # Pick highest meaningful protocol label for top_protocols chart
        app_label = next(
            (
                label
                for key, label in (
                    ("quic", "QUIC"),
                    ("tls", "TLS"),
                    ("ssl", "TLS"),
                    ("http2", "HTTP/2"),
                    ("http", "HTTP"),
                    ("dns", "DNS"),
                    ("dhcp", "DHCP"),
                    ("bootp", "DHCP"),
                    ("icmpv6", "ICMPv6"),
                    ("icmp", "ICMP"),
                    ("arp", "ARP"),
                    ("tcp", "TCP"),
                    ("udp", "UDP"),
                )
                if key in stack
            ),
            "Other",
        )
        proto_counter[app_label] += 1

        ip4_src = _normalize_ip(cols[3])
        ip4_dst = _normalize_ip(cols[4])
        ip6_src = _normalize_ip(cols[5])
        ip6_dst = _normalize_ip(cols[6])

        if ip4_src or ip4_dst:
            ipv4_packets += 1
        elif ip6_src or ip6_dst:
            ipv6_packets += 1

        src_ip = ip4_src or ip6_src
        dst_ip = ip4_dst or ip6_dst
        if src_ip:
            src_packets[src_ip] += 1
            src_bytes[src_ip] += pkt_len
        if dst_ip:
            dst_packets[dst_ip] += 1
            dst_bytes[dst_ip] += pkt_len
        if src_ip and dst_ip:
            pair = (src_ip, dst_ip) if src_ip <= dst_ip else (dst_ip, src_ip)
            conv_packets[pair] += 1
            conv_bytes[pair] += pkt_len
            conv_protos[pair].add(app_label)

        if epoch is not None and first_epoch is not None:
            sec_offset = max(0, int(epoch - first_epoch))
            bucket_packets[sec_offset] += 1
            bucket_bytes[sec_offset] += pkt_len

        # TCP analysis
        if "tcp" in stack:
            tcp_total += 1
            if _is_truthy(cols[7]):
                tcp_retx += 1
            if _is_truthy(cols[8]):
                tcp_fast_retx += 1
            if _is_truthy(cols[9]):
                tcp_dup_ack += 1
            if _is_truthy(cols[10]):
                tcp_ooo += 1
            if _is_truthy(cols[11]):
                tcp_rst += 1
            syn = _is_truthy(cols[12])
            ack = _is_truthy(cols[13])
            fin = _is_truthy(cols[14])
            if syn and ack:
                tcp_syn_ack += 1
            elif syn:
                tcp_syn += 1
            if fin:
                tcp_fin += 1

        # DNS analysis
        if "dns" in stack:
            dns_total += 1
            is_resp = _is_truthy(cols[15])
            dns_id = cols[19].strip()
            qtype_raw = cols[17].strip().split(",", 1)[0]
            if qtype_raw:
                dns_qtypes[_DNS_QTYPE_NAMES.get(qtype_raw, f"TYPE_{qtype_raw}")] += 1

            if is_resp:
                dns_responses += 1
                if dns_id:
                    dns_resp_ids.add(dns_id)
                dns_time_sec = _safe_float(cols[16])
                if dns_time_sec is not None and dns_time_sec >= 0:
                    dns_rtts_ms.append(round(dns_time_sec * 1000.0, 2))
                rcode_raw = cols[18].strip().split(",", 1)[0]
                if rcode_raw:
                    dns_rcodes[_DNS_RCODE_NAMES.get(rcode_raw, f"RCODE_{rcode_raw}")] += 1
            else:
                dns_queries += 1
                if dns_id:
                    dns_query_ids.add(dns_id)

        # ICMP / ICMPv6 analysis
        if "icmp" in stack:
            itype = cols[20].strip().split(",", 1)[0]
            if itype == "8":
                icmp_req += 1
            elif itype == "0":
                icmp_rep += 1
                rt = _safe_float(cols[21])
                if rt is not None and rt >= 0:
                    icmp_rtts_ms.append(round(rt, 2))

        if "icmpv6" in stack:
            i6type = cols[22].strip().split(",", 1)[0]
            if i6type == "128":
                icmpv6_req += 1
            elif i6type == "129":
                icmpv6_rep += 1

    duration_sec = (
        round(max(0.0, last_epoch - first_epoch), 2)
        if first_epoch is not None and last_epoch is not None
        else 0.0
    )
    avg_pkt_size = round(total_bytes / total_packets, 1) if total_packets > 0 else 0.0

    retx_ratio = round((tcp_retx / tcp_total) * 100.0, 2) if tcp_total > 0 else None
    rst_ratio = round((tcp_rst / tcp_total) * 100.0, 2) if tcp_total > 0 else None

    tcp_stats = TcpAnalysisStats(
        total_tcp_packets=tcp_total,
        retransmissions=tcp_retx,
        fast_retransmissions=tcp_fast_retx,
        duplicate_acks=tcp_dup_ack,
        out_of_order=tcp_ooo,
        resets=tcp_rst,
        syn_packets=tcp_syn,
        syn_ack_packets=tcp_syn_ack,
        fin_packets=tcp_fin,
        retransmission_ratio_percent=retx_ratio,
        reset_ratio_percent=rst_ratio,
    )

    unanswered_dns = (
        len(dns_query_ids - dns_resp_ids)
        if dns_query_ids
        else max(0, dns_queries - dns_responses)
    )
    failed_dns_rcodes = sum(
        count for rcode, count in dns_rcodes.items() if rcode != "NOERROR"
    )
    dns_stats = DnsAnalysisStats(
        total_dns_packets=dns_total,
        queries=dns_queries,
        responses=dns_responses,
        unanswered_queries=unanswered_dns,
        avg_response_time_ms=(
            round(sum(dns_rtts_ms) / len(dns_rtts_ms), 2) if dns_rtts_ms else None
        ),
        min_response_time_ms=round(min(dns_rtts_ms), 2) if dns_rtts_ms else None,
        max_response_time_ms=round(max(dns_rtts_ms), 2) if dns_rtts_ms else None,
        p95_response_time_ms=_percentile(dns_rtts_ms, 95.0),
        query_types=dict(dns_qtypes.most_common(10)),
        response_codes=dict(dns_rcodes.most_common(10)),
        failed_responses=failed_dns_rcodes,
    )

    top_protocols = [
        ProtocolCountItem(
            protocol=p_name,
            packets=cnt,
            share_percent=round((cnt / total_packets) * 100.0, 1) if total_packets > 0 else 0.0,
        )
        for p_name, cnt in proto_counter.most_common(8)
    ]

    top_conversations = [
        ConversationStat(
            source_ip=pair[0],
            destination_ip=pair[1],
            packets=cnt,
            bytes=conv_bytes[pair],
            protocols=sorted(conv_protos[pair])[:5],
        )
        for pair, cnt in conv_packets.most_common(8)
    ]

    top_sources = [
        IpCounterItem(ip=ip_addr, packets=cnt, bytes=src_bytes[ip_addr])
        for ip_addr, cnt in src_packets.most_common(6)
    ]
    top_dests = [
        IpCounterItem(ip=ip_addr, packets=cnt, bytes=dst_bytes[ip_addr])
        for ip_addr, cnt in dst_packets.most_common(6)
    ]

    max_bucket = max(bucket_packets.keys(), default=-1)
    timeline: list[TrafficTimeBucket] = []
    if max_bucket >= 0:
        for sec in range(min(max_bucket + 1, 65)):
            timeline.append(
                TrafficTimeBucket(
                    second_offset=sec,
                    timestamp_label=f"+{sec}s",
                    packets=bucket_packets.get(sec, 0),
                    bytes=bucket_bytes.get(sec, 0),
                )
            )

    traffic_stats = TrafficAnalysisStats(
        total_packets=total_packets,
        total_bytes=total_bytes,
        average_packet_size_bytes=avg_pkt_size,
        capture_duration_seconds=duration_sec,
        ipv4_packets=ipv4_packets,
        ipv6_packets=ipv6_packets,
        top_protocols=top_protocols,
        top_conversations=top_conversations,
        top_source_ips=top_sources,
        top_destination_ips=top_dests,
        traffic_timeline=timeline,
    )

    total_icmp_req = icmp_req + icmpv6_req
    total_icmp_rep = icmp_rep + icmpv6_rep
    unanswered_icmp = max(0, total_icmp_req - total_icmp_rep)
    resp_rate = (
        round(min(100.0, (total_icmp_rep / total_icmp_req) * 100.0), 1)
        if total_icmp_req > 0
        else None
    )
    icmp_stats = IcmpAnalysisStats(
        echo_requests=icmp_req,
        echo_replies=icmp_rep,
        icmpv6_echo_requests=icmpv6_req,
        icmpv6_echo_replies=icmpv6_rep,
        unanswered_echo_requests=unanswered_icmp,
        response_rate_percent=resp_rate,
        avg_rtt_ms=round(sum(icmp_rtts_ms) / len(icmp_rtts_ms), 2) if icmp_rtts_ms else None,
        min_rtt_ms=round(min(icmp_rtts_ms), 2) if icmp_rtts_ms else None,
        max_rtt_ms=round(max(icmp_rtts_ms), 2) if icmp_rtts_ms else None,
        rtt_samples=len(icmp_rtts_ms),
    )

    return proto, tcp_stats, dns_stats, traffic_stats, icmp_stats


class PcapAnalyzer:
    """Validates PCAP/PCAPNG files and extracts structured observability metrics via TShark."""

    def __init__(
        self,
        *,
        configured_tshark_path: str | None = None,
        max_file_bytes: int = 25 * 1024 * 1024,
        field_runner: FieldExtractorRunner | None = None,
        telemetry_collector: WindowsTelemetryCollector | None = None,
    ) -> None:
        self._tshark_path = configured_tshark_path
        self._max_file_bytes = max_file_bytes
        self._run_fields = field_runner or _default_field_runner
        self._telemetry_collector = telemetry_collector or WindowsTelemetryCollector()

    def analyze_file(
        self,
        file_path: Path,
        *,
        source_type: str,
        display_filename: str,
        capture_id: str | None = None,
        tshark_version: str | None = None,
    ) -> PacketAnalysisReport:
        file_size = validate_pcap_file(file_path, max_bytes=self._max_file_bytes)

        tshark_exe = resolve_tshark_executable(self._tshark_path)
        if not tshark_exe:
            raise PacketAnalysisExecutionError(
                "TShark executable not found; cannot parse PCAP/PCAPNG capture."
            )

        if tshark_version is None:
            ver_out = self._run_fields([tshark_exe, "-v"], 5.0)
            tshark_version, _ = parse_tshark_version(ver_out.stdout)

        args = [
            tshark_exe,
            "-n",
            "-r",
            str(file_path),
            "-T",
            "fields",
            "-E",
            "separator=\t",
            "-E",
            "occurrence=f",
        ]
        for field_name in TSHARK_EXTRACTION_FIELDS:
            args.extend(["-e", field_name])

        run_out = self._run_fields(args, 25.0)
        if run_out.error:
            raise PacketAnalysisExecutionError(run_out.error)
        if run_out.returncode not in (0, None):
            err_msg = run_out.stderr.strip() or f"TShark exited with code {run_out.returncode}."
            if "appears to be damaged" in err_msg.lower() or "cut short" in err_msg.lower():
                raise InvalidCaptureFileError(f"Corrupted or truncated capture file: {err_msg}")
            raise PacketAnalysisExecutionError(err_msg)

        proto, tcp_stats, dns_stats, traffic_stats, icmp_stats = parse_tshark_fields_output(
            run_out.stdout
        )

        # Correlate with current Windows Wi-Fi telemetry when available
        correlation = PacketCorrelationContext()
        try:
            tel = self._telemetry_collector.collect()
            correlation = PacketCorrelationContext(
                wifi_connected=tel.collection_status == "connected",
                ssid=tel.ssid,
                adapter_name=tel.adapter_name,
                frequency_band=tel.frequency_band,
                channel=tel.channel,
                signal_percent=tel.signal_percent,
                correlation_notes=[],
            )
            if tel.collection_status == "connected":
                correlation.correlation_notes.append(
                    f"Active Wi-Fi telemetry during analysis: SSID '{tel.ssid or 'unknown'}', "
                    f"Band {tel.frequency_band or 'N/A'}, Channel {tel.channel or 'N/A'}, "
                    f"Signal {tel.signal_percent if tel.signal_percent is not None else 'N/A'}%."
                )
            else:
                correlation.correlation_notes.append(
                    f"Windows Wi-Fi telemetry status is '{tel.collection_status}'."
                )
        except (OSError, RuntimeError, ValueError):
            correlation.correlation_notes.append("Windows Wi-Fi telemetry unavailable for correlation.")

        findings = evaluate_packet_findings(
            protocols=proto,
            tcp=tcp_stats,
            dns=dns_stats,
            traffic=traffic_stats,
            icmp=icmp_stats,
            correlation=correlation,
        )

        limitations = [
            "Ordinary Windows Npcap capture sees IP/transport frames, not raw 802.11 management/PHY frames (no RSSI, SNR, MCS, or RF airtime utilization).",
            "Encrypted payloads (TLS/HTTPS, QUIC, DoH) conceal application-layer headers and HTTP details.",
            "TCP analysis counters reflect Wireshark heuristics observed from the capture vantage point.",
        ]

        return PacketAnalysisReport(
            analysis_id=f"pan-{uuid.uuid4().hex[:10]}",
            analyzed_at=datetime.now(UTC),
            source_type="live_capture" if source_type == "live_capture" else "uploaded_file",
            capture_id=capture_id,
            filename=display_filename,
            file_size_bytes=file_size,
            tshark_version=tshark_version,
            protocols=proto,
            tcp=tcp_stats,
            dns=dns_stats,
            traffic=traffic_stats,
            icmp=icmp_stats,
            findings=findings,
            correlation=correlation,
            limitations=limitations,
        )
