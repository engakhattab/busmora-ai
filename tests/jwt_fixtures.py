"""Helpers that mint short-lived asymmetric service tokens for tests."""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa

JwtAlgorithm = Literal["EdDSA", "RS256"]
PrivateKey = ed25519.Ed25519PrivateKey | rsa.RSAPrivateKey


def _public_pem(private_key: PrivateKey) -> str:
    public_key = private_key.public_key()
    return public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()


def eddsa_keypair() -> tuple[ed25519.Ed25519PrivateKey, str]:
    key = ed25519.Ed25519PrivateKey.generate()
    return key, _public_pem(key)


def rsa_keypair() -> tuple[rsa.RSAPrivateKey, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key, _public_pem(key)


def service_token(
    private_key: PrivateKey,
    *,
    algorithm: JwtAlgorithm = "EdDSA",
    audience: str = "busmora-ai",
    issued_at: datetime | None = None,
    lifetime_seconds: int = 60,
    workspace_id: UUID | None = None,
    user_id: UUID | None = None,
    trace_id: str = "trace-test",
    claims: Mapping[str, Any] | None = None,
    omit: tuple[str, ...] = (),
) -> str:
    """Sign a service token whose defaults match the §4.7 contract."""
    now = issued_at or datetime.now(UTC)
    payload: dict[str, Any] = {
        "aud": audience,
        "iat": now,
        "exp": now + timedelta(seconds=lifetime_seconds),
        "workspace_id": str(workspace_id or uuid4()),
        "user_id": str(user_id or uuid4()),
        "trace_id": trace_id,
    }
    if claims is not None:
        payload.update(claims)
    for name in omit:
        payload.pop(name, None)
    return jwt.encode(payload, private_key, algorithm=algorithm)
