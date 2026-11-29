from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.routes import router as v1_router
from app.core.config import CloudSettings, get_cloud_settings
from app.core.logging import StructuredRequestLoggingMiddleware


class PayloadSizeLimitMiddleware:
    """Reject oversized HTTP request bodies before JSON parsing."""

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            content_length = headers.get("content-length")
            if content_length is not None:
                try:
                    if int(content_length) > self.max_bytes:
                        resp = JSONResponse(
                            status_code=413,
                            content={
                                "detail": f"Request payload exceeds {self.max_bytes} byte limit."
                            },
                        )
                        await resp(scope, receive, send)
                        return
                except ValueError:
                    pass
        await self.app(scope, receive, send)


def create_app(settings: CloudSettings | None = None) -> FastAPI:
    """Create configured stateless Cloud FastAPI service."""
    cfg = settings or get_cloud_settings()
    app = FastAPI(
        title="Wi-Fi Doctor AI — Cloud AI & Reporting Backend",
        version="0.1.0",
        description=(
            "Stateless cloud FastAPI service providing Groq-powered diagnostic explanations "
            "with deterministic rule-based fallback and structured report generation."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )
    app.add_middleware(PayloadSizeLimitMiddleware, max_bytes=cfg.max_payload_bytes)
    app.add_middleware(StructuredRequestLoggingMiddleware)

    app.include_router(v1_router)
    return app


app = create_app()
