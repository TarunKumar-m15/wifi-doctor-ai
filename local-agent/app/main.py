from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.packet_routes import router as packet_v1_router
from app.api.routes import router as v1_router
from app.core.config import LocalAgentSettings, get_settings


def _allowed_host_headers(settings: LocalAgentSettings) -> set[str]:
    return {
        f"127.0.0.1:{settings.port}",
        f"localhost:{settings.port}",
        "127.0.0.1",
        "localhost",
        "testserver",
    }


class LoopbackHostGuardMiddleware:
    """Pure ASGI middleware rejecting unexpected Host headers to prevent DNS rebinding."""

    def __init__(self, app: ASGIApp, *, allowed_hosts: set[str]) -> None:
        self.app = app
        self.allowed_hosts = allowed_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            host_header = (headers.get("host") or "").strip().lower()
            if host_header and host_header not in self.allowed_hosts:
                resp = JSONResponse(
                    status_code=403,
                    content={
                        "detail": f"Host header '{host_header}' is not allowed on loopback agent."
                    },
                )
                await resp(scope, receive, send)
                return
        await self.app(scope, receive, send)


def create_app(settings: LocalAgentSettings | None = None) -> FastAPI:
    """Create configured FastAPI app with Host-rebinding protection, CORS, and PNA support."""
    cfg = settings or get_settings()
    app = FastAPI(
        title="Wi-Fi Doctor AI — Local Diagnostic Agent",
        version="0.1.0",
        description=(
            "Loopback-only Windows diagnostic agent for read-only wireless telemetry, "
            "bounded ICMP/DNS probing, rule-based diagnostics, and transparent health scoring."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
        allow_private_network=True,
    )
    app.add_middleware(
        LoopbackHostGuardMiddleware,
        allowed_hosts=_allowed_host_headers(cfg),
    )

    app.include_router(v1_router)
    app.include_router(packet_v1_router)
    return app


app = create_app()
