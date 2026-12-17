"""Redis Streams writer for ``ai.stub_step`` progress events (SYS §9.7).

Keys are workspace-scoped (SYS §9.8):

    <workspace_id>:stub:<run_id>:stream   XADD ..., MAXLEN ~ N, field ``event``
    <workspace_id>:stub:<run_id>:state    HSET companion run snapshot

``api-http`` reads the same two keys in T06 step 4: it replays the stream for SSE
``Last-Event-ID`` and serves the state hash with an explicit ``reset`` event.
"""

from typing import Any, cast
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import WatchError

from busmora_ai_contracts.stub import StubStreamEvent

DEFAULT_MAXLEN = 1000
"""Approximate stream cap; replay beyond it yields a reset with the state hash."""

DEFAULT_RUNNING_TTL_SECONDS = 3600
"""Safety TTL for active run keys if a worker disappears before terminal completion."""

DEFAULT_TERMINAL_TTL_SECONDS = 300
"""Short post-completion retention for SSE reconnect replay before Postgres takes over."""


def stream_key(*, workspace_id: UUID, run_id: UUID) -> str:
    return f"{workspace_id}:stub:{run_id}:stream"


def state_key(*, workspace_id: UUID, run_id: UUID) -> str:
    return f"{workspace_id}:stub:{run_id}:state"


class RedisStubEventSink:
    def __init__(
        self,
        client: Redis,
        *,
        maxlen: int = DEFAULT_MAXLEN,
        running_ttl_seconds: int = DEFAULT_RUNNING_TTL_SECONDS,
        terminal_ttl_seconds: int = DEFAULT_TERMINAL_TTL_SECONDS,
    ) -> None:
        if maxlen <= 0 or running_ttl_seconds <= 0 or terminal_ttl_seconds <= 0:
            raise ValueError("maxlen and TTL values must be positive")
        self._client = client
        self._maxlen = maxlen
        self._running_ttl_seconds = running_ttl_seconds
        self._terminal_ttl_seconds = terminal_ttl_seconds

    @classmethod
    def from_url(
        cls,
        url: str,
        *,
        maxlen: int = DEFAULT_MAXLEN,
        running_ttl_seconds: int = DEFAULT_RUNNING_TTL_SECONDS,
        terminal_ttl_seconds: int = DEFAULT_TERMINAL_TTL_SECONDS,
    ) -> "RedisStubEventSink":
        return cls(
            Redis.from_url(url),  # pyright: ignore[reportUnknownMemberType]
            maxlen=maxlen,
            running_ttl_seconds=running_ttl_seconds,
            terminal_ttl_seconds=terminal_ttl_seconds,
        )

    async def append(self, event: StubStreamEvent, *, workspace_id: UUID) -> str:
        async with self._client.pipeline(transaction=True) as pipeline:
            # A worker may die after Redis commits but before DBOS checkpoints the step.
            # WATCH keeps the replay a no-op, including simultaneous recovery attempts.
            stream = stream_key(workspace_id=workspace_id, run_id=event.run_id)
            state = state_key(workspace_id=workspace_id, run_id=event.run_id)
            await pipeline.watch(state)
            existing = await pipeline.hget(state, "sequence")
            if existing is not None and int(existing) >= event.sequence:
                return event.event_id
            ttl = (
                self._terminal_ttl_seconds
                if event.status in ("completed", "failed")
                else self._running_ttl_seconds
            )
            pipeline.multi()
            pipeline.xadd(
                stream,
                {"event": event.model_dump_json()},
                maxlen=self._maxlen,
                approximate=True,
            )
            pipeline.hset(
                state,
                mapping=cast(Any, _state_fields(event)),
            )
            pipeline.expire(stream, ttl)
            pipeline.expire(state, ttl)
            try:
                result: list[Any] = await pipeline.execute()
            except WatchError:
                # A concurrent retry won; let the durable step retry the comparison.
                raise RuntimeError("concurrent stub event update") from None
        return str(result[0])

    async def close(self) -> None:
        await self._client.aclose()


def _state_fields(event: StubStreamEvent) -> dict[str, str]:
    snapshot = event.snapshot
    status = snapshot.status if snapshot is not None else event.status
    error = snapshot.error if snapshot is not None else event.error
    summary = snapshot.result_summary if snapshot is not None else None
    return {
        "run_id": str(event.run_id),
        "status": status or "",
        "event_id": event.event_id,
        "sequence": str(event.sequence),
        "occurred_at": event.occurred_at.isoformat(),
        "result_summary": summary or "",
        "error": error.model_dump_json() if error is not None else "",
    }
