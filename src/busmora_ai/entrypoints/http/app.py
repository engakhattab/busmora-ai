"""FastAPI application for the ai-http service."""

from collections.abc import Sequence

from fastapi import FastAPI

from busmora_ai import __version__
from busmora_ai.application.health import DependencyProbe
from busmora_ai.application.ports.auth import ServiceJwtVerifier
from busmora_ai.entrypoints.http.health import build_health_router
from busmora_ai.entrypoints.http.stub import build_stub_router

AI_HTTP_ROLE = "ai-http"


def create_http_app(
    *,
    probes: Sequence[DependencyProbe],
    timeout_seconds: float,
    service_jwt: ServiceJwtVerifier,
    expose_docs: bool = False,
    include_stub_routes: bool = False,
) -> FastAPI:
    """ai-http. Internal only (no public ingress). Route-and-reply and Brain retrieval
    routes arrive with their features (T18, T24), behind service-JWT verification."""
    app = FastAPI(
        title="busmora-ai ai-http",
        version=__version__,
        description="Internal AI service for busmora-api: quick replies and Brain retrieval.",
        docs_url="/docs" if expose_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if expose_docs else None,
    )
    app.include_router(
        build_health_router(
            role=AI_HTTP_ROLE, version=__version__, probes=probes, timeout_seconds=timeout_seconds
        )
    )
    if include_stub_routes:
        app.include_router(build_stub_router(service_jwt=service_jwt))
    return app
