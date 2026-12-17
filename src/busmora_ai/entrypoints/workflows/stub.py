"""T06 stub workflows: ``ai.stub_step`` (ai-agent) and ``workers.stub_run`` (workers-workflows).

Dependencies are injected when the role starts because DBOS serializes workflow
arguments: the event sink lives in ``ai-agent`` and the cross-application client in
``workers-workflows``. Both workflows use portable JSON at the queue boundary.
"""

from collections.abc import Callable, Coroutine
from typing import Any

from dbos import DBOS, DBOSClient, EnqueueOptions, WorkflowHandle, WorkflowSerializationFormat

from busmora_ai.application.ports.stub import StubEventSink
from busmora_ai.application.stub_events import StubStepEvents
from busmora_ai_contracts import ApplicationName, WorkflowName
from busmora_ai_contracts.stub import (
    StubErrorEnvelope,
    StubRecordInput,
    StubRecordOutput,
    StubRunInput,
    StubRunOutput,
    StubStepInput,
    StubStepOutput,
)

Payload = dict[str, Any]
AiStubStepWorkflow = Callable[[Payload], Coroutine[Any, Any, Payload]]
WorkersStubRunWorkflow = Callable[[Payload], Payload]

INJECTED_FAILURE = StubErrorEnvelope(
    code="stub.injected_failure",
    message="The stub step failed deterministically.",
    kind="terminal",
)


def build_ai_stub_workflows(sink: StubEventSink) -> tuple[AiStubStepWorkflow, ...]:
    """Build the workflows that ``ai-agent`` serves from the ``ai-agent`` queue."""

    @DBOS.workflow(
        name=WorkflowName.AI_STUB_STEP.value,
        serialization_type=WorkflowSerializationFormat.PORTABLE,
    )
    async def ai_stub_step(payload: Payload) -> Payload:
        step = StubStepInput.model_validate(payload)
        events = StubStepEvents(sink, run_id=step.run_id, workspace_id=step.workspace_id)

        await DBOS.run_step_async(
            {"name": "stub-step-started", "retries_allowed": True, "max_attempts": 3},
            events.running,
        )
        if step.test_mode == "sleep_then_succeed":
            # Durable: a worker restart skips a sleep that already completed.
            await DBOS.sleep_async(step.sleep_seconds)
        if step.test_mode == "fail":
            error = INJECTED_FAILURE

            await DBOS.run_step_async(
                {"name": "stub-step-failed", "retries_allowed": True, "max_attempts": 3},
                events.failed,
                error,
            )
            failed = StubStepOutput(run_id=step.run_id, status="failed", error=error)
            return failed.model_dump(mode="json")

        summary = "stub step completed"
        await DBOS.run_step_async(
            {"name": "stub-step-progress", "retries_allowed": True, "max_attempts": 3},
            events.progress,
            50,
        )
        await DBOS.run_step_async(
            {"name": "stub-step-completed", "retries_allowed": True, "max_attempts": 3},
            events.completed,
            summary,
        )
        completed = StubStepOutput(run_id=step.run_id, status="completed", result_summary=summary)
        return completed.model_dump(mode="json")

    return (ai_stub_step,)


def build_workers_stub_workflows(client: DBOSClient) -> tuple[WorkersStubRunWorkflow, ...]:
    """Build the workflows that ``workers-workflows`` serves from the ``workflows`` queue."""

    @DBOS.workflow(
        name=WorkflowName.WORKERS_STUB_RUN.value,
        serialization_type=WorkflowSerializationFormat.PORTABLE,
    )
    def workers_stub_run(payload: Payload) -> Payload:
        run = StubRunInput.model_validate(payload)
        step_input = StubStepInput(
            run_id=run.run_id,
            workspace_id=run.workspace_id,
            trace_id=run.trace_id,
            test_mode=run.test_mode,
            sleep_seconds=run.sleep_seconds,
        )
        step_handle: WorkflowHandle[Payload] = client.enqueue(
            _enqueue_options(
                workflow_name=WorkflowName.AI_STUB_STEP,
                queue_name="ai-agent",
                application_name=ApplicationName.AI_AGENT,
                workflow_id=f"stub-step:{run.run_id}",
            ),
            step_input.model_dump(mode="json"),
        )
        step_output = StubStepOutput.model_validate(step_handle.get_result())

        if step_output.status == "completed":
            summary = step_output.result_summary or "stub run completed"
            outcome = StubRunOutput(run_id=run.run_id, status="completed", result_summary=summary)
        else:
            error = step_output.error
            if error is None:
                raise ValueError("ai.stub_step returned a failure without an error envelope")
            outcome = StubRunOutput(run_id=run.run_id, status="failed", error=error)

        record = StubRecordInput(
            **outcome.model_dump(), workspace_id=run.workspace_id, trace_id=run.trace_id
        )
        record_handle: WorkflowHandle[Payload] = client.enqueue(
            _enqueue_options(
                workflow_name=WorkflowName.PLATFORM_STUB_RECORD,
                queue_name="platform",
                application_name=ApplicationName.API_WORKFLOWS,
                workflow_id=f"stub-record:{run.run_id}",
            ),
            record.model_dump(mode="json"),
        )
        StubRecordOutput.model_validate(record_handle.get_result())
        return outcome.model_dump(mode="json")

    return (workers_stub_run,)


def _enqueue_options(
    *,
    workflow_name: WorkflowName,
    queue_name: str,
    application_name: ApplicationName,
    workflow_id: str,
) -> EnqueueOptions:
    """Deterministic identity, so a retried enqueue returns the existing workflow."""
    return EnqueueOptions(
        workflow_name=workflow_name.value,
        queue_name=queue_name,
        application_name=application_name.value,
        workflow_id=workflow_id,
        workflow_id_reuse_policy="return-existing",
        serialization_type=WorkflowSerializationFormat.PORTABLE,
    )
