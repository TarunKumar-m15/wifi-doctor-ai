from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class TelemetryInput(BaseModel):
    """Bounded wireless telemetry evidence supplied by the frontend/local agent."""

    collected_at: str | None = Field(default=None, max_length=64)
    platform: str = Field(default="Windows", max_length=64)
    collection_status: str = Field(default="connected", max_length=40)
    status_message: str = Field(default="", max_length=300)
    is_simulated: bool = False
    adapter_name: str | None = Field(default=None, max_length=120)
    adapter_description: str | None = Field(default=None, max_length=200)
    adapter_status: str | None = Field(default=None, max_length=40)
    ssid: str | None = Field(default=None, max_length=128)
    signal_percent: int | None = Field(default=None, ge=0, le=100)
    rssi_dbm: int | None = Field(default=None, ge=-120, le=0)
    frequency_band: str | None = Field(default=None, max_length=32)
    channel: int | None = Field(default=None, ge=1, le=233)
    radio_type: str | None = Field(default=None, max_length=40)
    local_ip_address: str | None = Field(default=None, max_length=64)
    default_gateway: str | None = Field(default=None, max_length=64)
    dns_servers: list[str] = Field(default_factory=list, max_length=10)


class ProbeInput(BaseModel):
    """Bounded probe test evidence."""

    test_name: str = Field(..., max_length=64)
    measured_value: float | int | str | bool | None = None
    unit: str | None = Field(default=None, max_length=24)
    status: Literal["pass", "warn", "fail", "unavailable"]
    measurement_source: str = Field(..., max_length=64)
    error: str | None = Field(default=None, max_length=300)


class FindingInput(BaseModel):
    """Bounded diagnostic finding evidence."""

    id: str = Field(..., max_length=80)
    title: str = Field(..., max_length=160)
    severity: Literal["critical", "high", "medium", "low", "info"]
    category: str = Field(..., max_length=64)
    confirmed_observations: list[str] = Field(default_factory=list, max_length=10)
    probable_root_cause: str = Field(..., max_length=500)
    confidence: Literal["high", "medium", "low"]
    recommended_actions: list[str] = Field(default_factory=list, max_length=10)
    verification_procedure: str = Field(default="", max_length=400)


class HealthScoreInput(BaseModel):
    """Bounded composite score evidence."""

    score: int = Field(..., ge=0, le=100)
    grade: str = Field(..., max_length=32)
    is_partial: bool = False
    measured_weight_coverage_percent: float = Field(default=100.0, ge=0.0, le=100.0)
    cap_reason: str | None = Field(default=None, max_length=250)
    explanation: str = Field(default="", max_length=500)


class DiagnosticSessionInput(BaseModel):
    """Validated diagnostic session payload sent from frontend to cloud backend."""

    session_id: str = Field(..., max_length=80)
    created_at: str = Field(..., max_length=64)
    is_simulated: bool = False
    simulation_scenario: str | None = Field(default=None, max_length=64)
    telemetry: TelemetryInput
    tests: list[ProbeInput] = Field(..., max_length=20)
    findings: list[FindingInput] = Field(..., max_length=20)
    health_score: HealthScoreInput


class AIDiagnoseRequest(BaseModel):
    session: DiagnosticSessionInput
    user_question: str | None = Field(default=None, max_length=500)


class LLMDiagnosisPayload(BaseModel):
    """Strict JSON contract enforced on LLM responses before returning to clients."""

    summary: str = Field(..., min_length=10, max_length=1200)
    confirmed_observations: list[str] = Field(..., min_length=1, max_length=8)
    probable_hypotheses: list[str] = Field(..., min_length=1, max_length=8)
    troubleshooting_steps: list[str] = Field(..., min_length=1, max_length=8)
    verification_steps: list[str] = Field(..., min_length=1, max_length=6)
    concept_note: str = Field(..., min_length=10, max_length=600)


class AIDiagnosisResponse(LLMDiagnosisPayload):
    source: Literal["groq", "deterministic_fallback"]
    model: str | None = None
    fallback_reason: str | None = None
    disclaimer: str = (
        "Explanations are strictly grounded in the supplied diagnostic evidence; "
        "probable root causes are hypotheses until verified on your network."
    )


class AIExplainRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=300)
    session: DiagnosticSessionInput | None = None


class LLMExplainPayload(BaseModel):
    """Strict JSON contract enforced on LLM educational/concept responses."""

    explanation: str = Field(..., min_length=15, max_length=1500)
    grounded_context: list[str] = Field(default_factory=list, max_length=6)
    key_takeaways: list[str] = Field(..., min_length=1, max_length=6)


class AIExplainResponse(LLMExplainPayload):
    source: Literal["groq", "deterministic_fallback"]
    model: str | None = None
    fallback_reason: str | None = None
    topic: str
    disclaimer: str = (
        "Concept guidance uses supplied session measurements when present and never executes hidden tests."
    )


class ReportGenerateRequest(BaseModel):
    session: DiagnosticSessionInput
    ai_diagnosis: AIDiagnosisResponse | None = None


class ReportGenerateResponse(BaseModel):
    generated_at: datetime
    session_id: str
    is_simulated: bool
    executive_summary: str
    markdown_report: str
    structured_report: dict[str, Any]


class CloudHealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "wifi-doctor-cloud-backend"
    version: str = "0.1.0"
    ai_provider: str = "groq"
    groq_configured: bool
    rate_limit_general_per_min: int
    rate_limit_ai_per_min: int


class PacketProtocolSummaryInput(BaseModel):
    tcp_packets: int = Field(default=0, ge=0)
    udp_packets: int = Field(default=0, ge=0)
    quic_packets: int = Field(default=0, ge=0)
    dns_packets: int = Field(default=0, ge=0)
    icmp_packets: int = Field(default=0, ge=0)
    icmpv6_packets: int = Field(default=0, ge=0)
    tls_packets: int = Field(default=0, ge=0)
    http_packets: int = Field(default=0, ge=0)
    arp_packets: int = Field(default=0, ge=0)
    dhcp_packets: int = Field(default=0, ge=0)


class PacketTcpSummaryInput(BaseModel):
    total_tcp_packets: int = Field(default=0, ge=0)
    retransmissions: int = Field(default=0, ge=0)
    fast_retransmissions: int = Field(default=0, ge=0)
    duplicate_acks: int = Field(default=0, ge=0)
    out_of_order: int = Field(default=0, ge=0)
    resets: int = Field(default=0, ge=0)
    syn_packets: int = Field(default=0, ge=0)
    syn_ack_packets: int = Field(default=0, ge=0)
    fin_packets: int = Field(default=0, ge=0)
    retransmission_ratio_percent: float | None = Field(default=None, ge=0.0, le=100.0)
    reset_ratio_percent: float | None = Field(default=None, ge=0.0, le=100.0)


class PacketDnsSummaryInput(BaseModel):
    total_dns_packets: int = Field(default=0, ge=0)
    queries: int = Field(default=0, ge=0)
    responses: int = Field(default=0, ge=0)
    unanswered_queries: int = Field(default=0, ge=0)
    avg_response_time_ms: float | None = Field(default=None, ge=0.0)
    p95_response_time_ms: float | None = Field(default=None, ge=0.0)
    max_response_time_ms: float | None = Field(default=None, ge=0.0)
    query_types: dict[str, int] = Field(default_factory=dict)
    response_codes: dict[str, int] = Field(default_factory=dict)
    failed_responses: int = Field(default=0, ge=0)


class PacketIcmpSummaryInput(BaseModel):
    echo_requests: int = Field(default=0, ge=0)
    echo_replies: int = Field(default=0, ge=0)
    icmpv6_echo_requests: int = Field(default=0, ge=0)
    icmpv6_echo_replies: int = Field(default=0, ge=0)
    unanswered_echo_requests: int = Field(default=0, ge=0)
    response_rate_percent: float | None = Field(default=None, ge=0.0, le=100.0)
    avg_rtt_ms: float | None = Field(default=None, ge=0.0)


class PacketTrafficSummaryInput(BaseModel):
    total_packets: int = Field(default=0, ge=0)
    total_bytes: int = Field(default=0, ge=0)
    average_packet_size_bytes: float = Field(default=0.0, ge=0.0)
    capture_duration_seconds: float = Field(default=0.0, ge=0.0)
    ipv4_packets: int = Field(default=0, ge=0)
    ipv6_packets: int = Field(default=0, ge=0)


class PacketFindingInput(BaseModel):
    id: str = Field(..., max_length=80)
    title: str = Field(..., max_length=160)
    severity: Literal["critical", "high", "medium", "low", "info"]
    metric_value: str = Field(..., max_length=80)
    evidence: list[str] = Field(default_factory=list, max_length=8)
    possible_causes: list[str] = Field(default_factory=list, max_length=8)
    recommended_action: str = Field(default="", max_length=400)
    confidence: Literal["high", "medium", "low"]
    limitations: str = Field(default="", max_length=400)


class PacketCorrelationInput(BaseModel):
    wifi_connected: bool = False
    ssid: str | None = Field(default=None, max_length=128)
    frequency_band: str | None = Field(default=None, max_length=32)
    channel: int | None = Field(default=None, ge=1, le=233)
    signal_percent: int | None = Field(default=None, ge=0, le=100)


class PacketAnalysisInput(BaseModel):
    """Strictly aggregated packet summary metrics (no raw payloads, cookies, or credentials)."""

    analysis_id: str = Field(..., max_length=80)
    source_type: Literal["live_capture", "uploaded_file"]
    file_size_bytes: int = Field(default=0, ge=0)
    tshark_version: str | None = Field(default=None, max_length=40)
    protocols: PacketProtocolSummaryInput
    tcp: PacketTcpSummaryInput
    dns: PacketDnsSummaryInput
    traffic: PacketTrafficSummaryInput
    icmp: PacketIcmpSummaryInput
    findings: list[PacketFindingInput] = Field(default_factory=list, max_length=20)
    correlation: PacketCorrelationInput | None = None


class AIPacketExplainRequest(BaseModel):
    packet_analysis: PacketAnalysisInput
    user_question: str | None = Field(default=None, max_length=400)


class LLMPacketExplainPayload(BaseModel):
    """Structured explanation schema for aggregated packet analysis."""

    what_happened: str = Field(..., min_length=10, max_length=1200)
    concerning_metrics: list[str] = Field(..., min_length=1, max_length=8)
    possible_causes: list[str] = Field(..., min_length=1, max_length=8)
    severity_assessment: str = Field(..., min_length=5, max_length=400)
    next_steps: list[str] = Field(..., min_length=1, max_length=8)


class AIPacketExplainResponse(LLMPacketExplainPayload):
    source: Literal["groq", "deterministic_fallback"]
    model: str | None = None
    fallback_reason: str | None = None
    disclaimer: str = (
        "Analysis is derived strictly from aggregated capture statistics; no raw packet payloads, "
        "cookies, or credentials were transmitted, and IP captures do not directly measure 802.11 RF interference."
    )
