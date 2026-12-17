"""``POST /internal/stub/ping``: the T06 synchronous ``api-http → ai-http`` boundary.

The 60-second asymmetric service JWT (SYS §4.7) is required. The token is the only
source of ``workspace_id`` and ``user_id``; ``trace_id`` must match in the body.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status

from busmora_ai import __version__
from busmora_ai.application.ports.auth import (
    ServiceJwtError,
    ServiceJwtVerifier,
    ServiceTokenClaims,
)
from busmora_ai_contracts import __version__ as contracts_version
from busmora_ai_contracts.stub import StubPingRequest, StubPingResponse


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def build_stub_router(*, service_jwt: ServiceJwtVerifier) -> APIRouter:
    router = APIRouter(prefix="/internal/stub", tags=["stub"])

    def require_service_token(
        authorization: Annotated[str | None, Header()] = None,
    ) -> ServiceTokenClaims:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise _unauthorized("missing bearer token")
        try:
            return service_jwt.verify(token)
        except ServiceJwtError as exc:
            raise _unauthorized("invalid service token") from exc

    @router.post("/ping", response_model=StubPingResponse, status_code=status.HTTP_200_OK)
    def stub_ping(
        request: StubPingRequest,
        claims: Annotated[ServiceTokenClaims, Depends(require_service_token)],
    ) -> StubPingResponse:
        if request.trace_id != claims.trace_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="trace_id must match the service token",
            )
        return StubPingResponse(
            role="ai-http",
            service_version=__version__,
            contracts_version=contracts_version,
            trace_id=claims.trace_id,
            workspace_id=claims.workspace_id,
            user_id=claims.user_id,
        )

    return router
