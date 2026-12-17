from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import uuid4

import pytest
from pydantic import SecretStr

from busmora_ai.adapters.auth.service_jwt import PyJWTServiceJwtVerifier
from busmora_ai.application.ports.auth import ServiceJwtError, ServiceTokenClaims
from busmora_ai.config.settings import ServiceJwtSettings
from tests.jwt_fixtures import eddsa_keypair, rsa_keypair, service_token


def _settings(
    public_pem: str, algorithm: Literal["EdDSA", "RS256"] = "EdDSA"
) -> ServiceJwtSettings:
    return ServiceJwtSettings(public_key=SecretStr(public_pem), algorithm=algorithm)


def test_valid_eddsa_token_yields_verified_claims() -> None:
    key, public_pem = eddsa_keypair()
    workspace_id, user_id = uuid4(), uuid4()
    token = service_token(key, workspace_id=workspace_id, user_id=user_id, trace_id="trace-42")

    claims = PyJWTServiceJwtVerifier(_settings(public_pem)).verify(token)

    assert isinstance(claims, ServiceTokenClaims)
    assert claims.workspace_id == workspace_id
    assert claims.user_id == user_id
    assert claims.trace_id == "trace-42"


def test_valid_rs256_token_yields_verified_claims() -> None:
    key, public_pem = rsa_keypair()
    token = service_token(key, algorithm="RS256")

    claims = PyJWTServiceJwtVerifier(_settings(public_pem, "RS256")).verify(token)

    assert claims.trace_id == "trace-test"


def test_expired_token_is_rejected() -> None:
    key, public_pem = eddsa_keypair()
    issued_at = datetime.now(UTC) - timedelta(minutes=5)
    token = service_token(key, issued_at=issued_at, lifetime_seconds=30)

    with pytest.raises(ServiceJwtError):
        PyJWTServiceJwtVerifier(_settings(public_pem)).verify(token)


def test_token_for_another_audience_is_rejected() -> None:
    key, public_pem = eddsa_keypair()
    token = service_token(key, audience="busmora-api")

    with pytest.raises(ServiceJwtError):
        PyJWTServiceJwtVerifier(_settings(public_pem)).verify(token)


def test_token_lifetime_longer_than_sixty_seconds_is_rejected() -> None:
    key, public_pem = eddsa_keypair()
    token = service_token(key, lifetime_seconds=61)

    with pytest.raises(ServiceJwtError):
        PyJWTServiceJwtVerifier(_settings(public_pem)).verify(token)


@pytest.mark.parametrize("claim", ["workspace_id", "user_id", "trace_id", "iat", "exp"])
def test_token_missing_a_required_claim_is_rejected(claim: str) -> None:
    key, public_pem = eddsa_keypair()
    token = service_token(key, omit=(claim,))

    with pytest.raises(ServiceJwtError):
        PyJWTServiceJwtVerifier(_settings(public_pem)).verify(token)


@pytest.mark.parametrize(
    ("claim", "value"),
    [
        ("workspace_id", "not-a-uuid"),
        ("user_id", "not-a-uuid"),
        ("trace_id", ""),
    ],
)
def test_token_with_a_malformed_identity_claim_is_rejected(claim: str, value: str) -> None:
    key, public_pem = eddsa_keypair()
    token = service_token(key, claims={claim: value})

    with pytest.raises(ServiceJwtError):
        PyJWTServiceJwtVerifier(_settings(public_pem)).verify(token)


@pytest.mark.parametrize("value", [42, None, {"browser_state": "not-a-trace"}])
def test_trace_claim_is_text_not_coerced_arbitrary_json(value: object) -> None:
    key, public_pem = eddsa_keypair()
    token = service_token(key, claims={"trace_id": value})
    with pytest.raises(ServiceJwtError):
        PyJWTServiceJwtVerifier(_settings(public_pem)).verify(token)


def test_token_signed_by_another_key_is_rejected() -> None:
    _, public_pem = eddsa_keypair()
    other_key, _ = eddsa_keypair()
    token = service_token(other_key)

    with pytest.raises(ServiceJwtError):
        PyJWTServiceJwtVerifier(_settings(public_pem)).verify(token)


def test_single_line_escaped_public_key_verifies_token() -> None:
    key, public_pem = eddsa_keypair()
    single_line_pem = public_pem.strip().replace("\n", "\\n")
    token = service_token(key, trace_id="single-line-pem")

    claims = PyJWTServiceJwtVerifier(_settings(single_line_pem)).verify(token)

    assert claims.trace_id == "single-line-pem"
