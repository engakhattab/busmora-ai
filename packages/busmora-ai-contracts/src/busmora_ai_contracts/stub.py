"""T06 durable cross-language walking skeleton: ``workers.stub_run`` → ``ai.stub_step``
→ ``platform.stub_record``, plus the Redis Stream progress envelope and the internal
``POST /internal/stub/ping`` request/response pair.

These models are the portable JSON boundary between ``busmora-api`` and
``busmora-ai``. They are versioned (``StubStreamEvent.version``, the error envelope)
and evolve additively: never remove or retype a field in place.
"""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from busmora_ai_contracts.base import ContractModel, TraceId

StubTestMode = Literal["succeed", "sleep_then_succeed", "fail"]
"""Controllable stub behaviour: worker-kill recovery and deterministic failure cases."""

StubRunStatus = Literal["pending", "running", "completed", "failed"]
"""Lifecycle of a ``stub_runs`` row."""

StubErrorKind = Literal["retryable", "terminal", "unknown"]
"""Whether a failure may be retried, is final, or has an undetermined outcome."""

StubStreamEventType = Literal["status", "progress", "reset", "error"]
"""SSE event names emitted by the stub stream gateway."""

ShortText = Annotated[str, StringConstraints(min_length=1, max_length=2000)]
ErrorCode = Annotated[
    str, StringConstraints(pattern=r"^[a-z][a-z0-9_.]*$", min_length=1, max_length=128)
]
SleepSeconds = Annotated[float, Field(ge=0, le=600)]
ProgressPercent = Annotated[int, Field(ge=0, le=100)]


class StubErrorEnvelope(ContractModel):
    """Sanitized failure carried across the boundary. Never contains secrets."""

    version: Literal["v1"] = "v1"
    code: ErrorCode
    message: ShortText
    kind: StubErrorKind


class _StubOutcome(ContractModel):
    """Shared success/failure result for a stub workflow."""

    version: Literal["v1"] = "v1"
    run_id: UUID
    status: Literal["completed", "failed"]
    result_summary: ShortText | None = None
    error: StubErrorEnvelope | None = None

    @model_validator(mode="after")
    def _failed_outcome_carries_an_error(self) -> Self:
        if self.status == "failed" and self.error is None:
            raise ValueError("a failed stub outcome must carry an error envelope")
        return self


class _StubInvocationInput(ContractModel):
    version: Literal["v1"] = "v1"
    run_id: UUID
    workspace_id: UUID
    trace_id: TraceId
    test_mode: StubTestMode = "succeed"
    sleep_seconds: SleepSeconds = 5.0
    """How long ``sleep_then_succeed`` waits, so a worker kill lands mid-run."""


# ---------------------------------------------------------------- workers.stub_run


class StubRunInput(_StubInvocationInput):
    """Input for ``workers.stub_run``."""


class StubRunOutput(_StubOutcome):
    """Final outcome of the orchestrated run, after ``platform.stub_record`` is dispatched."""


# ---------------------------------------------------------------- ai.stub_step


class StubStepInput(_StubInvocationInput):
    """Input for ``ai.stub_step``."""


class StubStepOutput(_StubOutcome):
    """The stub AI step's outcome, emitted with ordered Redis Stream progress events."""


# ---------------------------------------------------------------- platform.stub_record


class StubRecordInput(ContractModel):
    version: Literal["v1"] = "v1"
    run_id: UUID
    workspace_id: UUID
    trace_id: TraceId
    status: StubRunStatus
    result_summary: ShortText | None = None
    error: StubErrorEnvelope | None = None

    @model_validator(mode="after")
    def _failed_record_carries_an_error(self) -> Self:
        if self.status == "failed" and self.error is None:
            raise ValueError("a failed stub record must carry an error envelope")
        return self


class StubRecordOutput(ContractModel):
    version: Literal["v1"] = "v1"
    run_id: UUID
    status: StubRunStatus
    recorded: bool
    """False when an idempotent replay found the run already in this terminal state."""


# ---------------------------------------------------------------- progress stream


class StubRunSnapshot(ContractModel):
    """Authoritative run state sent with an explicit ``reset`` when a cursor was trimmed."""

    version: Literal["v1"] = "v1"
    run_id: UUID
    status: StubRunStatus
    result_summary: ShortText | None = None
    error: StubErrorEnvelope | None = None

    @model_validator(mode="after")
    def _failed_snapshot_carries_an_error(self) -> Self:
        if self.status == "failed" and self.error is None:
            raise ValueError("a failed stub snapshot must carry an error envelope")
        return self


class StubStreamEvent(ContractModel):
    """``StubStreamEvent.v1``: one ordered Redis Stream / SSE progress event."""

    version: Literal["v1"] = "v1"
    event_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    event: StubStreamEventType
    run_id: UUID
    sequence: Annotated[int, Field(ge=0)]
    occurred_at: datetime
    status: StubRunStatus | None = None
    message: ShortText | None = None
    progress_percent: ProgressPercent | None = None
    error: StubErrorEnvelope | None = None
    snapshot: StubRunSnapshot | None = None

    @model_validator(mode="after")
    def _event_carries_its_required_payload(self) -> Self:
        if self.event == "reset" and self.snapshot is None:
            raise ValueError("a reset event must carry the authoritative run snapshot")
        if (self.event == "error" or self.status == "failed") and self.error is None:
            raise ValueError("a failed or error stream event must carry the error envelope")
        return self


# ---------------------------------------------------------------- internal ai-http


class StubPingRequest(ContractModel):
    """Body of ``POST /internal/stub/ping``; identity claims arrive in the service JWT."""

    trace_id: TraceId


class StubPingResponse(ContractModel):
    role: str
    service_version: str
    contracts_version: str
    trace_id: TraceId
    workspace_id: UUID
    user_id: UUID
