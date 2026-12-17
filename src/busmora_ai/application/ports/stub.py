"""Port for writing ordered stub progress events."""

from typing import Protocol
from uuid import UUID

from busmora_ai_contracts.stub import StubStreamEvent


class StubEventSink(Protocol):
    async def append(self, event: StubStreamEvent, *, workspace_id: UUID) -> str:
        """Persist one event and its companion snapshot; return the stream position."""
        ...
