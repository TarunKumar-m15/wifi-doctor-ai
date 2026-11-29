from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.telemetry import NetworkTelemetry

ProbeStatus = Literal["pass", "warn", "fail", "unavailable"]
SeverityLevel = Literal["critical", "high", "medium", "low", "info"]
ConfidenceLevel = Literal["high", "medium", "low"]
HealthGrade = Literal["Excellent", "Good", "Fair", "Poor", "Critical"]
SimulationScenario = Literal[
    "healthy",
    "weak_signal",
    "high_latency",
    "packet_loss",
    "high_jitter",
    "dns_failure",
    "gateway_failure",
]


class DiagnosticTestResult(BaseModel):
    """Normalized output of an independent diagnostic network probe."""

    test_name: str
    measured_value: float | int | str | bool | None = None
    unit: str | None = None
    status: ProbeStatus
    timestamp: datetime
    measurement_source: str
    details: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class DiagnosticFinding(BaseModel):
    """Evidence-based diagnostic finding separating confirmed facts from hypotheses."""

    id: str
    title: str
    severity: SeverityLevel
    category: str
    confirmed_observations: list[str] = Field(default_factory=list)
    supporting_measurements: dict[str, Any] = Field(default_factory=dict)
    probable_root_cause: str
    possible_explanations: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel
    recommended_actions: list[str] = Field(default_factory=list)
    verification_procedure: str


class HealthScoreComponent(BaseModel):
    """Per-metric contribution to the transparent 0-100 health score."""

    component: str
    label: str
    weight: float
    earned_points: float
    max_points: float
    raw_value: float | int | str | bool | None = None
    unit: str | None = None
    status: ProbeStatus
    included_in_denominator: bool = True
    explanation: str


class HealthScoreResult(BaseModel):
    """Application-defined transparent composite health score (non-IEEE-certified)."""

    score: int = Field(ge=0, le=100)
    grade: HealthGrade
    certified: bool = False
    certification_note: str = (
        "Application-defined diagnostic composite score (0-100); not an IEEE-certified measurement."
    )
    is_partial: bool = False
    measured_weight_coverage_percent: float = Field(ge=0.0, le=100.0)
    applied_cap: int | None = None
    cap_reason: str | None = None
    components: list[HealthScoreComponent] = Field(default_factory=list)
    explanation: str


class DiagnosticSession(BaseModel):
    """Complete diagnostic run output combining telemetry, probes, findings, and score."""

    session_id: str
    created_at: datetime
    is_simulated: bool = False
    simulation_scenario: SimulationScenario | None = None
    telemetry: NetworkTelemetry
    tests: list[DiagnosticTestResult]
    findings: list[DiagnosticFinding]
    health_score: HealthScoreResult


class RunDiagnosticsRequest(BaseModel):
    """Validated parameters for executing bounded live diagnostics."""

    ping_count: int = Field(default=5, ge=1, le=10)
    ping_target: Literal["1.1.1.1", "8.8.8.8", "9.9.9.9"] = "1.1.1.1"
    dns_domain: Literal["example.com", "cloudflare.com", "google.com"] = "example.com"


class SimulateDiagnosticsRequest(BaseModel):
    """Request to run a deterministic simulation scenario through the diagnostic engine."""

    scenario: SimulationScenario


class AgentHealthResponse(BaseModel):
    """Local agent readiness and capability metadata."""

    status: Literal["ok"] = "ok"
    service: str = "wifi-doctor-local-agent"
    version: str = "0.1.0"
    platform: str
    is_windows: bool
    iperf3_configured: bool
    default_ping_count: int
    uptime_seconds: float


class DiagnosticsStatusResponse(BaseModel):
    """Current execution state and recent run summary of the local agent."""

    running: bool
    total_runs: int
    last_run_at: datetime | None = None
    last_session_id: str | None = None
    last_score: int | None = None
    last_is_simulated: bool | None = None
    last_status: str | None = None
