"""Ordered progress events for one ``ai.stub_step`` run.

Every event carries a monotonically increasing sequence number and the authoritative
run snapshot, so a client reconnecting after a trimmed stream can reset from the same
data the companion Redis state hash holds.
"""

from datetime import UTC, datetime
from uuid import UUID

from busmora_ai.application.ports.stub import StubEventSink
from busmora_ai_contracts.stub import (
    ProgressPercent,
    StubErrorEnvelope,
    StubRunSnapshot,
    StubRunStatus,
    StubStreamEvent,
    StubStreamEventType,
)


class StubStepEvents:
    def __init__(self, sink: StubEventSink, *, run_id: UUID, workspace_id: UUID) -> None:
        self._sink = sink
        self._run_id = run_id
        self._workspace_id = workspace_id

    async def running(self) -> None:
        await self._emit("status", sequence=0, status="running", message="stub step started")

    async def progress(self, percent: ProgressPercent) -> None:
        await self._emit(
            "progress",
            sequence=1,
            status="running",
            message="stub step in progress",
            progress_percent=percent,
        )

    async def completed(self, summary: str) -> None:
        await self._emit("status", sequence=2, status="completed", message=summary, summary=summary)

    async def failed(self, error: StubErrorEnvelope) -> None:
        await self._emit("error", sequence=1, status="failed", message=error.message, error=error)

    async def _emit(
        self,
        event: StubStreamEventType,
        *,
        sequence: int,
        status: StubRunStatus,
        message: str,
        summary: str | None = None,
        progress_percent: ProgressPercent | None = None,
        error: StubErrorEnvelope | None = None,
    ) -> None:
        snapshot = StubRunSnapshot(
            run_id=self._run_id,
            status=status,
            result_summary=summary,
            error=error,
        )
        stream_event = StubStreamEvent(
            event_id=f"{self._run_id}.{sequence}",
            event=event,
            run_id=self._run_id,
            sequence=sequence,
            occurred_at=datetime.now(UTC),
            status=status,
            message=message,
            progress_percent=progress_percent,
            error=error,
            snapshot=snapshot,
        )
        await self._sink.append(stream_event, workspace_id=self._workspace_id)
