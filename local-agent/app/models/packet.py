from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

InterfaceCategory = Literal["wifi", "ethernet", "bluetooth", "loopback", "virtual", "other"]
CaptureState = Literal["IDLE", "STARTING", "CAPTURING", "STOPPING", "COMPLETED", "FAILED"]
FindingSeverity = Literal["critical", "high", "medium", "low", "info"]
ConfidenceLevel = Literal["high", "medium", "low"]


class TSharkStatusInfo(BaseModel):
    """Availability and version metadata for the local TShark binary and Npcap."""

    installed: bool
    executable_path: str | None = None
    version: str | None = None
    npcap_available: bool | None = None
    npcap_version: str | None = None
    permission_issue: bool = False
    monitor_mode_supported: bool = False
    monitor_mode_note: str = (
        "Standard Windows Npcap capture inspects IP/transport/application traffic on the adapter. "
        "Raw 802.11 management/RF monitor mode is generally unavailable on standard Windows Wi-Fi drivers."
    )
    status_message: str
    warnings: list[str] = Field(default_factory=list)


class CaptureInterfaceInfo(BaseModel):
    """Single capture interface reported by `tshark -D`."""

    index: int = Field(ge=1)
    device_name: str
    friendly_name: str
    category: InterfaceCategory
    is_active_wifi: bool = False
    is_capturable: bool = True
    matched_adapter_description: str | None = None


class PacketInterfacesResponse(BaseModel):
    """Enumerated capture interfaces alongside TShark/Npcap status."""

    tshark: TSharkStatusInfo
    interfaces: list[CaptureInterfaceInfo] = Field(default_factory=list)
    recommended_interface: str | None = None


class PacketCaptureStartRequest(BaseModel):
    """Validated capture start request requiring explicit user consent."""

    interface_id: str = Field(..., min_length=1, max_length=220)
    duration_seconds: int = Field(default=15, ge=5, le=60)
    max_packets: int = Field(default=2000, ge=50, le=10_000)
    user_consent: bool = False


class PacketCaptureStatusResponse(BaseModel):
    """Live or completed status of the managed local packet capture session."""

    capture_id: str | None = None
    state: CaptureState
    interface_id: str | None = None
    interface_name: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_limit_seconds: int | None = None
    max_packets: int | None = None
    elapsed_seconds: float | None = None
    packet_count: int = Field(default=0, ge=0)
    file_size_bytes: int = Field(default=0, ge=0)
    file_ready: bool = False
    error: str | None = None


class ProtocolStats(BaseModel):
    tcp_packets: int = 0
    udp_packets: int = 0
    quic_packets: int = 0
    dns_packets: int = 0
    icmp_packets: int = 0
    icmpv6_packets: int = 0
    tls_packets: int = 0
    http_packets: int = 0
    arp_packets: int = 0
    dhcp_packets: int = 0
    other_packets: int = 0


class TcpAnalysisStats(BaseModel):
    total_tcp_packets: int = 0
    retransmissions: int = 0
    fast_retransmissions: int = 0
    duplicate_acks: int = 0
    out_of_order: int = 0
    resets: int = 0
    syn_packets: int = 0
    syn_ack_packets: int = 0
    fin_packets: int = 0
    retransmission_ratio_percent: float | None = None
    reset_ratio_percent: float | None = None


class DnsAnalysisStats(BaseModel):
    total_dns_packets: int = 0
    queries: int = 0
    responses: int = 0
    unanswered_queries: int = 0
    avg_response_time_ms: float | None = None
    min_response_time_ms: float | None = None
    max_response_time_ms: float | None = None
    p95_response_time_ms: float | None = None
    query_types: dict[str, int] = Field(default_factory=dict)
    response_codes: dict[str, int] = Field(default_factory=dict)
    failed_responses: int = 0


class ProtocolCountItem(BaseModel):
    protocol: str
    packets: int
    share_percent: float


class IpCounterItem(BaseModel):
    ip: str
    packets: int
    bytes: int


class ConversationStat(BaseModel):
    source_ip: str
    destination_ip: str
    packets: int
    bytes: int
    protocols: list[str] = Field(default_factory=list)


class TrafficTimeBucket(BaseModel):
    second_offset: int
    timestamp_label: str
    packets: int
    bytes: int


class TrafficAnalysisStats(BaseModel):
    total_packets: int = 0
    total_bytes: int = 0
    average_packet_size_bytes: float = 0.0
    capture_duration_seconds: float = 0.0
    ipv4_packets: int = 0
    ipv6_packets: int = 0
    top_protocols: list[ProtocolCountItem] = Field(default_factory=list)
    top_conversations: list[ConversationStat] = Field(default_factory=list)
    top_source_ips: list[IpCounterItem] = Field(default_factory=list)
    top_destination_ips: list[IpCounterItem] = Field(default_factory=list)
    traffic_timeline: list[TrafficTimeBucket] = Field(default_factory=list)


class IcmpAnalysisStats(BaseModel):
    echo_requests: int = 0
    echo_replies: int = 0
    icmpv6_echo_requests: int = 0
    icmpv6_echo_replies: int = 0
    unanswered_echo_requests: int = 0
    response_rate_percent: float | None = None
    avg_rtt_ms: float | None = None
    min_rtt_ms: float | None = None
    max_rtt_ms: float | None = None
    rtt_samples: int = 0


class PacketFinding(BaseModel):
    """Evidence-based diagnostic finding derived from packet captures."""

    id: str
    title: str
    severity: FindingSeverity
    metric_value: str
    evidence: list[str] = Field(default_factory=list)
    possible_causes: list[str] = Field(default_factory=list)
    recommended_action: str
    confidence: ConfidenceLevel
    limitations: str


class PacketCorrelationContext(BaseModel):
    """Cross-layer context linking IP packet metrics with active Windows Wi-Fi telemetry."""

    wifi_connected: bool = False
    ssid: str | None = None
    adapter_name: str | None = None
    frequency_band: str | None = None
    channel: int | None = None
    signal_percent: int | None = None
    capture_layer_note: str = (
        "Packet capture reflects OS IP/transport frames (non-monitor mode); RF metrics come from Windows netsh."
    )
    correlation_notes: list[str] = Field(default_factory=list)


class PacketAnalysisReport(BaseModel):
    """Aggregated, privacy-preserving packet analysis report."""

    analysis_id: str
    analyzed_at: datetime
    source_type: Literal["live_capture", "uploaded_file"]
    capture_id: str | None = None
    filename: str
    file_size_bytes: int = Field(ge=0)
    tshark_version: str | None = None
    protocols: ProtocolStats
    tcp: TcpAnalysisStats
    dns: DnsAnalysisStats
    traffic: TrafficAnalysisStats
    icmp: IcmpAnalysisStats
    findings: list[PacketFinding] = Field(default_factory=list)
    correlation: PacketCorrelationContext
    limitations: list[str] = Field(default_factory=list)


class AnalyzeCaptureRequest(BaseModel):
    """Analyze a previously completed managed local capture by ID."""

    capture_id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]{4,64}$")


class PacketCaptureResultResponse(BaseModel):
    """Combined status and optional analysis result for a capture ID."""

    status: PacketCaptureStatusResponse
    analysis: PacketAnalysisReport | None = None
