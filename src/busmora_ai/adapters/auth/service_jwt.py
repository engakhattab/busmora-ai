"""PyJWT implementation of the internal service-JWT verifier (SYS §4.7)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from busmora_ai.application.ports.auth import ServiceJwtError, ServiceTokenClaims
from busmora_ai.config.settings import ServiceJwtSettings

TraceIdMaxLength = 128


class PyJWTServiceJwtVerifier:
    """Verify ``EdDSA``/``RS256`` tokens against a pinned public key."""

    def __init__(self, settings: ServiceJwtSettings) -> None:
        self._public_key = settings.public_key.get_secret_value().replace("\\n", "\n").strip()
        self._algorithms = [settings.algorithm]
        self._audience = settings.audience
        self._max_lifetime_seconds = settings.max_lifetime_seconds
        self._leeway = timedelta(seconds=settings.leeway_seconds)

    def verify(self, token: str) -> ServiceTokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._public_key,
                algorithms=self._algorithms,
                audience=self._audience,
                leeway=self._leeway,
                options={"require": ["aud", "exp", "iat"]},
            )
        except jwt.PyJWTError as exc:
            raise ServiceJwtError("the service token is not valid") from exc

        try:
            if any(
                not isinstance(payload[name], str)
                for name in ("workspace_id", "user_id", "trace_id")
            ):
                raise ValueError("identity claims must be strings")
            workspace_id = UUID(str(payload["workspace_id"]))
            user_id = UUID(str(payload["user_id"]))
            trace_id = payload["trace_id"]
            expires_at = datetime.fromtimestamp(int(payload["exp"]), UTC)
            lifetime_seconds = int(payload["exp"]) - int(payload["iat"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ServiceJwtError("the service token claims are malformed") from exc

        if not 1 <= len(trace_id) <= TraceIdMaxLength:
            raise ServiceJwtError("the service token claims are malformed")
        if not 0 < lifetime_seconds <= self._max_lifetime_seconds:
            raise ServiceJwtError("the service token lifetime exceeds the 60 second window")
        return ServiceTokenClaims(
            workspace_id=workspace_id,
            user_id=user_id,
            trace_id=trace_id,
            expires_at=expires_at,
        )
