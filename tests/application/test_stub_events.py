from uuid import uuid4

import pytest

from busmora_ai.application.stub_events import StubStepEvents
from busmora_ai_contracts.stub import StubErrorEnvelope, StubRunSnapshot
from tests.fakes import RecordingStubEventSink


@pytest.mark.asyncio
async def test_success_events_are_ordered_and_carry_an_authoritative_snapshot() -> None:
    sink = RecordingStubEventSink()
    run_id, workspace_id = uuid4(), uuid4()
    events = StubStepEvents(sink, run_id=run_id, workspace_id=workspace_id)

    await events.running()
    await events.progress(50)
    await events.completed("stub step completed")

    assert [event.sequence for _, event in sink.calls] == [0, 1, 2]
    assert [event.event for _, event in sink.calls] == ["status", "progress", "status"]
    assert [event.status for _, event in sink.calls] == ["running", "running", "completed"]
    assert sink.calls[1][1].progress_percent == 50
    assert sink.calls[2][1].snapshot == StubRunSnapshot(
        run_id=run_id, status="completed", result_summary="stub step completed"
    )
    assert {workspace_id for workspace_id, _ in sink.calls} == {workspace_id}
    assert len({event.event_id for _, event in sink.calls}) == 3
    assert all(event.run_id == run_id for _, event in sink.calls)


@pytest.mark.asyncio
async def test_failure_event_carries_the_terminal_error_envelope() -> None:
    sink = RecordingStubEventSink()
    run_id, workspace_id = uuid4(), uuid4()
    events = StubStepEvents(sink, run_id=run_id, workspace_id=workspace_id)
    error = StubErrorEnvelope(
        code="stub.injected_failure",
        message="The stub step failed deterministically.",
        kind="terminal",
    )

    await events.running()
    await events.failed(error)

    final = sink.calls[-1][1]
    assert final.sequence == 1
    assert final.event == "error"
    assert final.status == "failed"
    assert final.error == error
    assert final.snapshot == StubRunSnapshot(run_id=run_id, status="failed", error=error)
