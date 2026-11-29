from __future__ import annotations

import platform
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.collectors.windows_collector import WindowsTelemetryCollector
from app.core.config import LocalAgentSettings, get_settings
from app.diagnostics.health_scorer import compute_health_score
from app.diagnostics.probe_runner import DiagnosticProbeRunner
from app.diagnostics.rule_engine import evaluate_diagnostics
from app.diagnostics.simulator import run_simulation_scenario
from app.models.diagnostics import (
    AgentHealthResponse,
    DiagnosticSession,
    DiagnosticsStatusResponse,
    RunDiagnosticsRequest,
    SimulateDiagnosticsRequest,
)
from app.models.telemetry import InterfaceInventoryResponse, NetworkTelemetry

router = APIRouter(prefix="/api/v1", tags=["local-agent"])


@dataclass
class AgentRuntimeState:
    """In-memory single-flight guard and status tracker for the local agent."""

    started_monotonic: float
    lock: threading.Lock
    running: bool = False
    total_runs: int = 0
    last_run_at: datetime | None = None
    last_session_id: str | None = None
    last_score: int | None = None
    last_is_simulated: bool | None = None
    last_status: str | None = None


_runtime_state = AgentRuntimeState(started_monotonic=time.monotonic(), lock=threading.Lock())


def get_runtime_state() -> AgentRuntimeState:
    return _runtime_state


def get_collector(
    settings: Annotated[LocalAgentSettings, Depends(get_settings)],
) -> WindowsTelemetryCollector:
    return WindowsTelemetryCollector(command_timeout_seconds=settings.command_timeout_seconds)


def build_probe_runner(
    req: RunDiagnosticsRequest,
    settings: LocalAgentSettings,
) -> DiagnosticProbeRunner:
    return DiagnosticProbeRunner(
        ping_target=req.ping_target,
        dns_domain=req.dns_domain,
        ping_count=req.ping_count,
        probe_timeout_seconds=settings.probe_timeout_seconds,
        iperf3_host=settings.iperf3_host,
    )


ProbeRunnerFactory = Callable[[RunDiagnosticsRequest, LocalAgentSettings], DiagnosticProbeRunner]


def get_probe_runner_factory() -> ProbeRunnerFactory:
    return build_probe_runner


@router.get("/health", response_model=AgentHealthResponse)
def health_check(
    settings: Annotated[LocalAgentSettings, Depends(get_settings)],
    state: Annotated[AgentRuntimeState, Depends(get_runtime_state)],
) -> AgentHealthResponse:
    sys_platform = platform.system()
    return AgentHealthResponse(
        platform=sys_platform,
        is_windows=sys_platform == "Windows",
        iperf3_configured=bool(settings.iperf3_host),
        default_ping_count=settings.ping_count,
        uptime_seconds=round(time.monotonic() - state.started_monotonic, 2),
    )


@router.get("/network/interfaces", response_model=InterfaceInventoryResponse)
def get_network_interfaces(
    collector: Annotated[WindowsTelemetryCollector, Depends(get_collector)],
) -> InterfaceInventoryResponse:
    return collector.collect_inventory()


@router.get("/network/current", response_model=NetworkTelemetry)
def get_current_network(
    collector: Annotated[WindowsTelemetryCollector, Depends(get_collector)],
) -> NetworkTelemetry:
    return collector.collect()


@router.get("/diagnostics/status", response_model=DiagnosticsStatusResponse)
def get_diagnostics_status(
    state: Annotated[AgentRuntimeState, Depends(get_runtime_state)],
) -> DiagnosticsStatusResponse:
    return DiagnosticsStatusResponse(
        running=state.running,
        total_runs=state.total_runs,
        last_run_at=state.last_run_at,
        last_session_id=state.last_session_id,
        last_score=state.last_score,
        last_is_simulated=state.last_is_simulated,
        last_status=state.last_status,
    )


@router.post("/diagnostics/run", response_model=DiagnosticSession)
def run_diagnostics(
    settings: Annotated[LocalAgentSettings, Depends(get_settings)],
    collector: Annotated[WindowsTelemetryCollector, Depends(get_collector)],
    state: Annotated[AgentRuntimeState, Depends(get_runtime_state)],
    runner_factory: Annotated[ProbeRunnerFactory, Depends(get_probe_runner_factory)],
    payload: RunDiagnosticsRequest | None = None,
) -> DiagnosticSession:
    if not state.lock.acquire(blocking=False):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="A diagnostic run is already in progress. Please wait for it to complete.",
        )

    state.running = True
    try:
        req = payload or RunDiagnosticsRequest(ping_count=settings.ping_count)
        telemetry = collector.collect()
        probe_runner = runner_factory(req, settings)
        tests = probe_runner.run_all(telemetry)
        findings = evaluate_diagnostics(telemetry, tests)
        health_score = compute_health_score(telemetry, tests)
        now = datetime.now(UTC)
        session = DiagnosticSession(
            session_id=f"diag-{uuid.uuid4().hex[:10]}",
            created_at=now,
            is_simulated=False,
            simulation_scenario=None,
            telemetry=telemetry,
            tests=tests,
            findings=findings,
            health_score=health_score,
        )
        state.total_runs += 1
        state.last_run_at = now
        state.last_session_id = session.session_id
        state.last_score = health_score.score
        state.last_is_simulated = False
        state.last_status = telemetry.collection_status
        return session
    finally:
        state.running = False
        state.lock.release()


@router.post("/diagnostics/simulate", response_model=DiagnosticSession)
def simulate_diagnostics(
    payload: SimulateDiagnosticsRequest,
    state: Annotated[AgentRuntimeState, Depends(get_runtime_state)],
) -> DiagnosticSession:
    session = run_simulation_scenario(payload.scenario)
    state.total_runs += 1
    state.last_run_at = session.created_at
    state.last_session_id = session.session_id
    state.last_score = session.health_score.score
    state.last_is_simulated = True
    state.last_status = f"simulated:{payload.scenario}"
    return session
