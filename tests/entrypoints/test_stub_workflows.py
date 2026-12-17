import inspect
from typing import Any, cast
from uuid import uuid4

from busmora_ai.entrypoints.workflows.stub import (
    WorkersStubRunWorkflow,
    build_workers_stub_workflows,
)
from busmora_ai_contracts import ApplicationName, WorkflowName
from busmora_ai_contracts.stub import StubRecordOutput, StubStepOutput


class _FakeHandle:
    def __init__(self, result: dict[str, Any]) -> None:
        self._result = result
        self.awaited = False

    def get_result(self) -> dict[str, Any]:
        self.awaited = True
        return self._result


class _FakeDBOSClient:
    def __init__(self, step_result: dict[str, Any], record_result: dict[str, Any]) -> None:
        self._results = {
            WorkflowName.AI_STUB_STEP.value: step_result,
            WorkflowName.PLATFORM_STUB_RECORD.value: record_result,
        }
        self.enqueued: list[tuple[Any, dict[str, Any], _FakeHandle]] = []

    def enqueue(self, options: Any, payload: dict[str, Any]) -> _FakeHandle:
        handle = _FakeHandle(self._results[options["workflow_name"]])
        self.enqueued.append((options, payload, handle))
        return handle


def test_workers_stub_run_waits_for_platform_stub_record_response() -> None:
    run_id, workspace_id = uuid4(), uuid4()
    step_result = StubStepOutput(
        run_id=run_id, status="completed", result_summary="stub step completed"
    ).model_dump(mode="json")
    record_result = StubRecordOutput(run_id=run_id, status="completed", recorded=True).model_dump(
        mode="json"
    )
    client = _FakeDBOSClient(step_result, record_result)
    (wrapped_stub_run,) = build_workers_stub_workflows(client)  # type: ignore[arg-type]
    workers_stub_run = cast(WorkersStubRunWorkflow, inspect.unwrap(wrapped_stub_run))

    output = workers_stub_run(
        {
            "run_id": str(run_id),
            "workspace_id": str(workspace_id),
            "trace_id": "trace-wait",
            "test_mode": "succeed",
        }
    )

    assert output["status"] == "completed"
    assert len(client.enqueued) == 2
    record_options, _, record_handle = client.enqueued[1]
    assert record_options["workflow_name"] == WorkflowName.PLATFORM_STUB_RECORD.value
    assert record_options["application_name"] == ApplicationName.API_WORKFLOWS.value
    assert record_handle.awaited is True
