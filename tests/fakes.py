"""Test doubles for ports."""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from busmora_ai.application.ports.auth import ServiceJwtError, ServiceTokenClaims
from busmora_ai.application.ports.llm import CompletionRequest, CompletionResult
from busmora_ai_contracts.stub import StubStreamEvent


@dataclass
class FakeProbe:
    name: str
    error: Exception | None = None
    delay_seconds: float = 0.0
    calls: int = 0

    async def check(self) -> None:
        self.calls += 1
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        if self.error is not None:
            raise self.error


@dataclass
class FakeServiceJwtVerifier:
    """Accepts every token and returns configured claims, or raises a configured error."""

    claims: ServiceTokenClaims | None = None
    error: ServiceJwtError | None = None
    tokens: list[str] = field(default_factory=list[str])

    def verify(self, token: str) -> ServiceTokenClaims:
        self.tokens.append(token)
        if self.error is not None:
            raise self.error
        return self.claims or ServiceTokenClaims(
            workspace_id=UUID("00000000-0000-4000-8000-000000000001"),
            user_id=UUID("00000000-0000-4000-8000-000000000002"),
            trace_id="trace-fake",
            expires_at=datetime(2026, 1, 1, tzinfo=UTC),
        )


@dataclass
class RecordingStubEventSink:
    """Records every progress event in call order."""

    calls: list[tuple[UUID, StubStreamEvent]] = field(
        default_factory=list[tuple[UUID, StubStreamEvent]]
    )

    async def append(self, event: StubStreamEvent, *, workspace_id: UUID) -> str:
        self.calls.append((workspace_id, event))
        return f"{len(self.calls)}-0"


@dataclass
class FakeLLM:
    """Returns scripted replies in order and records every request."""

    replies: list[str]
    requests: list[CompletionRequest] = field(default_factory=list[CompletionRequest])

    async def complete(self, request: CompletionRequest) -> CompletionResult:
        self.requests.append(request)
        return CompletionResult(
            text=self.replies.pop(0),
            model="fake-model",
            input_tokens=1,
            output_tokens=1,
            cost_micro_usd=0,
        )
