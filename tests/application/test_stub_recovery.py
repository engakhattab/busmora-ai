from uuid import uuid4

import pytest

from busmora_ai.application.stub_events import StubStepEvents
from tests.fakes import RecordingStubEventSink


@pytest.mark.asyncio
async def test_replayed_workflow_skips_started_checkpoint_without_reusing_event_identity() -> None:
    sink = RecordingStubEventSink()
    run_id, workspace_id = uuid4(), uuid4()
    before_crash = StubStepEvents(sink, run_id=run_id, workspace_id=workspace_id)
    await before_crash.running()
    recovered = StubStepEvents(sink, run_id=run_id, workspace_id=workspace_id)
    # DBOS has checkpointed running(); recovery starts with the next step.
    await recovered.progress(50)
    await recovered.completed("stub step completed")
    assert [event.sequence for _, event in sink.calls] == [0, 1, 2]
    assert [event.status for _, event in sink.calls] == ["running", "running", "completed"]
