from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from busmora_ai_contracts import WORKFLOWS, ApplicationName, WorkflowName
from busmora_ai_contracts.stub import (
    StubErrorEnvelope,
    StubErrorKind,
    StubPingRequest,
    StubPingResponse,
    StubRecordInput,
    StubRecordOutput,
    StubRunInput,
    StubRunOutput,
    StubRunSnapshot,
    StubStepInput,
    StubStepOutput,
    StubStreamEvent,
)

RUN_ID = uuid4()
WORKSPACE_ID = uuid4()
USER_ID = uuid4()
OCCURRED_AT = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("name", "application", "queue"),
    [
        (WorkflowName.WORKERS_STUB_RUN, ApplicationName.WORKERS_WORKFLOWS, "workflows"),
        (WorkflowName.AI_STUB_STEP, ApplicationName.AI_AGENT, "ai-agent"),
        (WorkflowName.PLATFORM_STUB_RECORD, ApplicationName.API_WORKFLOWS, "platform"),
    ],
)
def test_stub_workflows_are_available_on_the_expected_queues(
    name: WorkflowName, application: ApplicationName, queue: str
) -> None:
    spec = next(spec for spec in WORKFLOWS if spec.name is name)

    assert spec.application_name is application
    assert spec.queue_name == queue
    assert spec.status == "available"


def test_stub_run_input_and_output_round_trip() -> None:
    request = StubRunInput.model_validate(
        {
            "run_id": str(RUN_ID),
            "workspace_id": str(WORKSPACE_ID),
            "trace_id": "trace-1",
            "test_mode": "sleep_then_succeed",
            "sleep_seconds": 5,
        }
    )
    result = StubRunOutput.model_validate(
        {
            "run_id": str(RUN_ID),
            "status": "completed",
            "result_summary": "stub run completed",
        }
    )

    assert StubRunInput.model_validate_json(request.model_dump_json()) == request
    assert StubRunOutput.model_validate_json(result.model_dump_json()) == result


def test_stub_run_rejects_an_unsupported_payload_version() -> None:
    with pytest.raises(ValidationError):
        StubRunInput.model_validate(
            {
                "run_id": str(RUN_ID),
                "workspace_id": str(WORKSPACE_ID),
                "trace_id": "trace-version",
                "version": "v2",
            }
        )


def test_stub_step_rejects_an_unknown_test_mode() -> None:
    with pytest.raises(ValidationError):
        StubStepInput.model_validate(
            {
                "run_id": str(RUN_ID),
                "workspace_id": str(WORKSPACE_ID),
                "trace_id": "trace-1",
                "test_mode": "explode",
            }
        )


def test_stub_step_rejects_a_payload_without_the_tenancy_boundary() -> None:
    with pytest.raises(ValidationError):
        StubStepInput.model_validate({"run_id": str(RUN_ID), "trace_id": "trace-1"})


def test_stub_record_result_carries_a_terminal_error_envelope() -> None:
    error = StubErrorEnvelope(
        code="stub.injected_failure",
        message="The stub step failed deterministically.",
        kind="terminal",
    )
    record = StubRecordInput.model_validate(
        {
            "run_id": str(RUN_ID),
            "workspace_id": str(WORKSPACE_ID),
            "trace_id": "trace-1",
            "status": "failed",
            "error": error.model_dump(mode="json"),
        }
    )

    assert record.error == error
    assert StubRecordOutput.model_validate(
        {"run_id": str(RUN_ID), "status": "failed", "recorded": True}
    ).recorded


def test_stub_step_output_distinguishes_completed_and_failed() -> None:
    completed = StubStepOutput.model_validate(
        {"run_id": str(RUN_ID), "status": "completed", "result_summary": "done"}
    )
    failed = StubStepOutput.model_validate(
        {
            "run_id": str(RUN_ID),
            "status": "failed",
            "error": {"code": "stub.injected_failure", "message": "boom", "kind": "terminal"},
        }
    )

    assert completed.error is None
    assert failed.error is not None
    assert failed.error.kind == "terminal"


@pytest.mark.parametrize("kind", ["retryable", "terminal", "unknown"])
def test_error_envelope_kind_distinguishes_failure_outcomes(kind: StubErrorKind) -> None:
    assert StubErrorEnvelope(code="stub.failure", message="failure", kind=kind).kind == kind


def test_error_envelope_rejects_an_unknown_kind() -> None:
    with pytest.raises(ValidationError):
        StubErrorEnvelope.model_validate(
            {"code": "stub.failure", "message": "failure", "kind": "maybe"}
        )


def test_stream_event_defaults_to_v1() -> None:
    event = StubStreamEvent.model_validate(
        {
            "event_id": "1700000000000-0",
            "event": "progress",
            "run_id": str(RUN_ID),
            "sequence": 1,
            "occurred_at": OCCURRED_AT.isoformat(),
            "message": "halfway",
            "progress_percent": 50,
        }
    )

    assert event.version == "v1"
    assert event.progress_percent == 50


def test_stream_event_progress_is_bounded() -> None:
    with pytest.raises(ValidationError):
        StubStreamEvent.model_validate(
            {
                "event_id": "1700000000000-0",
                "event": "progress",
                "run_id": str(RUN_ID),
                "sequence": 1,
                "occurred_at": OCCURRED_AT.isoformat(),
                "progress_percent": 101,
            }
        )


def test_stream_event_reset_requires_an_authoritative_snapshot() -> None:
    payload = {
        "event_id": "1700000000000-0",
        "event": "reset",
        "run_id": str(RUN_ID),
        "sequence": 1,
        "occurred_at": OCCURRED_AT.isoformat(),
    }
    with pytest.raises(ValidationError):
        StubStreamEvent.model_validate(payload)

    snapshot = StubRunSnapshot(run_id=RUN_ID, status="completed", result_summary="done")
    event = StubStreamEvent.model_validate({**payload, "snapshot": snapshot.model_dump()})
    assert event.snapshot == snapshot


def test_stream_event_error_requires_an_error_envelope() -> None:
    payload = {
        "event_id": "1700000000000-0",
        "event": "error",
        "run_id": str(RUN_ID),
        "sequence": 1,
        "occurred_at": OCCURRED_AT.isoformat(),
    }
    with pytest.raises(ValidationError):
        StubStreamEvent.model_validate(payload)

    error = StubErrorEnvelope(code="stub.failure", message="boom", kind="terminal")
    event = StubStreamEvent.model_validate({**payload, "error": error.model_dump()})
    assert event.error == error


def test_failed_snapshot_and_failed_reset_event_require_error_envelopes() -> None:
    with pytest.raises(ValidationError):
        StubRunSnapshot.model_validate({"run_id": str(RUN_ID), "status": "failed"})

    with pytest.raises(ValidationError):
        StubRunSnapshot.model_validate(
            {"version": "v2", "run_id": str(RUN_ID), "status": "completed"}
        )

    error = StubErrorEnvelope(code="stub.failure", message="boom", kind="terminal")
    failed_snapshot = StubRunSnapshot(run_id=RUN_ID, status="failed", error=error)
    assert failed_snapshot.version == "v1"

    with pytest.raises(ValidationError):
        StubStreamEvent.model_validate(
            {
                "event_id": f"{RUN_ID}.1",
                "event": "reset",
                "run_id": str(RUN_ID),
                "sequence": 1,
                "occurred_at": OCCURRED_AT.isoformat(),
                "status": "failed",
                "snapshot": failed_snapshot.model_dump(),
            }
        )

    valid_reset = StubStreamEvent.model_validate(
        {
            "event_id": f"{RUN_ID}.1",
            "event": "reset",
            "run_id": str(RUN_ID),
            "sequence": 1,
            "occurred_at": OCCURRED_AT.isoformat(),
            "status": "failed",
            "error": error.model_dump(),
            "snapshot": failed_snapshot.model_dump(),
        }
    )
    assert valid_reset.error == error


def test_ping_models_round_trip() -> None:
    request = StubPingRequest(trace_id="trace-1")
    response = StubPingResponse(
        role="ai-http",
        service_version="0.1.0",
        contracts_version="0.1.0",
        trace_id=request.trace_id,
        workspace_id=WORKSPACE_ID,
        user_id=USER_ID,
    )

    assert StubPingRequest.model_validate_json(request.model_dump_json()) == request
    assert StubPingResponse.model_validate_json(response.model_dump_json()) == response
