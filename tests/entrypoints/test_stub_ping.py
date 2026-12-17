from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from pydantic import SecretStr

from busmora_ai import __version__
from busmora_ai.adapters.auth.service_jwt import PyJWTServiceJwtVerifier
from busmora_ai.config.settings import ServiceJwtSettings
from busmora_ai.entrypoints.http.app import create_http_app
from busmora_ai_contracts import __version__ as contracts_version
from tests.jwt_fixtures import eddsa_keypair, service_token


@pytest.fixture(scope="module")
def signing_key() -> tuple[Ed25519PrivateKey, str]:
    return eddsa_keypair()


def _client(public_pem: str, *, include_stub_routes: bool = True) -> TestClient:
    verifier = PyJWTServiceJwtVerifier(ServiceJwtSettings(public_key=SecretStr(public_pem)))
    return TestClient(
        create_http_app(
            probes=[],
            timeout_seconds=1,
            service_jwt=verifier,
            include_stub_routes=include_stub_routes,
        )
    )


def test_ping_is_omitted_when_stub_routes_are_disabled(
    signing_key: tuple[Ed25519PrivateKey, str],
) -> None:
    response = _client(signing_key[1], include_stub_routes=False).post(
        "/internal/stub/ping", json={"trace_id": "t"}
    )

    assert response.status_code == 404


def test_ping_rejects_a_missing_bearer_token(signing_key: tuple[Ed25519PrivateKey, str]) -> None:
    response = _client(signing_key[1]).post("/internal/stub/ping", json={"trace_id": "t"})

    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


def test_ping_rejects_a_non_bearer_authorization_scheme(
    signing_key: tuple[Ed25519PrivateKey, str],
) -> None:
    response = _client(signing_key[1]).post(
        "/internal/stub/ping",
        json={"trace_id": "t"},
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
    )

    assert response.status_code == 401


def test_ping_rejects_an_invalid_signature(signing_key: tuple[Ed25519PrivateKey, str]) -> None:
    other_key, _ = eddsa_keypair()
    token = service_token(other_key)

    response = _client(signing_key[1]).post(
        "/internal/stub/ping",
        json={"trace_id": "trace-test"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_ping_rejects_an_expired_token(signing_key: tuple[Ed25519PrivateKey, str]) -> None:
    token = service_token(
        signing_key[0],
        issued_at=datetime.now(UTC) - timedelta(minutes=5),
        lifetime_seconds=30,
    )

    response = _client(signing_key[1]).post(
        "/internal/stub/ping",
        json={"trace_id": "trace-test"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_ping_echoes_verified_identity_claims(
    signing_key: tuple[Ed25519PrivateKey, str],
) -> None:
    workspace_id, user_id = uuid4(), uuid4()
    token = service_token(
        signing_key[0],
        workspace_id=workspace_id,
        user_id=user_id,
        trace_id="trace-42",
    )

    response = _client(signing_key[1]).post(
        "/internal/stub/ping",
        json={"trace_id": "trace-42"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "role": "ai-http",
        "service_version": __version__,
        "contracts_version": contracts_version,
        "trace_id": "trace-42",
        "workspace_id": str(workspace_id),
        "user_id": str(user_id),
    }


def test_ping_rejects_a_body_trace_that_does_not_match_the_token(
    signing_key: tuple[Ed25519PrivateKey, str],
) -> None:
    token = service_token(signing_key[0], trace_id="trace-from-token")

    response = _client(signing_key[1]).post(
        "/internal/stub/ping",
        json={"trace_id": "trace-from-body"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 400
