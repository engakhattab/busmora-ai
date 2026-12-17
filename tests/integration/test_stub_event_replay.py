"""Replay the Redis-commit / DBOS-checkpoint gap against the real Redis service."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from redis.asyncio import Redis

from busmora_ai.adapters.events.redis_stub_events import RedisStubEventSink, state_key, stream_key
from busmora_ai.config.settings import AgentRoleSettings
from busmora_ai_contracts.stub import StubRunSnapshot, StubStreamEvent

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_replaying_a_committed_event_has_no_duplicate_effect() -> None:
    url = AgentRoleSettings().redis.url.get_secret_value()  # pyright: ignore[reportCallIssue]
    client = Redis.from_url(url)  # pyright: ignore[reportUnknownMemberType]
    sink = RedisStubEventSink(client)
    run_id, workspace_id = uuid4(), uuid4()
    key = stream_key(workspace_id=workspace_id, run_id=run_id)
    state = state_key(workspace_id=workspace_id, run_id=run_id)
    event = StubStreamEvent(
        event_id=f"{run_id}.0",
        event="status",
        run_id=run_id,
        sequence=0,
        occurred_at=datetime.now(UTC),
        status="running",
        snapshot=StubRunSnapshot(run_id=run_id, status="running"),
    )
    try:
        await sink.append(event, workspace_id=workspace_id)
        await sink.append(event, workspace_id=workspace_id)
        assert await client.xlen(key) == 1
        assert await client.hget(state, "sequence") == b"0"
    finally:
        await client.delete(key, state)
        await sink.close()
