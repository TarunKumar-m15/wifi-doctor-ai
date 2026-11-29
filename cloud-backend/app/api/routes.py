from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.ai.orchestrator import AIServiceOrchestrator
from app.core.config import CloudSettings, get_cloud_settings
from app.schemas.ai import (
    AIDiagnoseRequest,
    AIDiagnosisResponse,
    AIExplainRequest,
    AIExplainResponse,
    AIPacketExplainRequest,
    AIPacketExplainResponse,
    CloudHealthResponse,
    ReportGenerateRequest,
    ReportGenerateResponse,
)
from app.services.rate_limiter import SlidingWindowRateLimiter
from app.services.report_builder import generate_structured_report

router = APIRouter(prefix="/api/v1", tags=["cloud-backend"])

_rate_limiter = SlidingWindowRateLimiter()


def get_rate_limiter() -> SlidingWindowRateLimiter:
    return _rate_limiter


def get_orchestrator(
    settings: Annotated[CloudSettings, Depends(get_cloud_settings)],
) -> AIServiceOrchestrator:
    return AIServiceOrchestrator(settings=settings)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_ip = forwarded.split(",", 1)[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _enforce_rate_limit(
    *,
    request: Request,
    limiter: SlidingWindowRateLimiter,
    bucket: str,
    limit: int,
) -> None:
    allowed, retry_after = limiter.check(
        client_ip=_extract_client_ip(request),
        bucket=bucket,
        limit=limit,
        window_seconds=60.0,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for '{bucket}' endpoints. Retry after {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )


@router.get("/health", response_model=CloudHealthResponse)
def health_check(
    settings: Annotated[CloudSettings, Depends(get_cloud_settings)],
) -> CloudHealthResponse:
    return CloudHealthResponse(
        groq_configured=settings.has_valid_groq_key,
        rate_limit_general_per_min=settings.rate_limit_general_per_min,
        rate_limit_ai_per_min=settings.rate_limit_ai_per_min,
    )


@router.post("/ai/diagnose", response_model=AIDiagnosisResponse)
async def ai_diagnose(
    request: Request,
    payload: AIDiagnoseRequest,
    settings: Annotated[CloudSettings, Depends(get_cloud_settings)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
    orchestrator: Annotated[AIServiceOrchestrator, Depends(get_orchestrator)],
) -> AIDiagnosisResponse:
    _enforce_rate_limit(
        request=request,
        limiter=limiter,
        bucket="ai",
        limit=settings.rate_limit_ai_per_min,
    )
    return await orchestrator.diagnose(payload)


@router.post("/ai/explain", response_model=AIExplainResponse)
async def ai_explain(
    request: Request,
    payload: AIExplainRequest,
    settings: Annotated[CloudSettings, Depends(get_cloud_settings)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
    orchestrator: Annotated[AIServiceOrchestrator, Depends(get_orchestrator)],
) -> AIExplainResponse:
    _enforce_rate_limit(
        request=request,
        limiter=limiter,
        bucket="ai",
        limit=settings.rate_limit_ai_per_min,
    )
    return await orchestrator.explain(payload)


@router.post("/ai/packet-explain", response_model=AIPacketExplainResponse)
async def ai_packet_explain(
    request: Request,
    payload: AIPacketExplainRequest,
    settings: Annotated[CloudSettings, Depends(get_cloud_settings)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
    orchestrator: Annotated[AIServiceOrchestrator, Depends(get_orchestrator)],
) -> AIPacketExplainResponse:
    _enforce_rate_limit(
        request=request,
        limiter=limiter,
        bucket="ai",
        limit=settings.rate_limit_ai_per_min,
    )
    return await orchestrator.explain_packet_analysis(payload)


@router.post("/reports/generate", response_model=ReportGenerateResponse)
def generate_report(
    request: Request,
    payload: ReportGenerateRequest,
    settings: Annotated[CloudSettings, Depends(get_cloud_settings)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
) -> ReportGenerateResponse:
    _enforce_rate_limit(
        request=request,
        limiter=limiter,
        bucket="general",
        limit=settings.rate_limit_general_per_min,
    )
    return generate_structured_report(payload)
