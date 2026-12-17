from datetime import UTC, datetime
from typing import Any, cast
from uuid import uuid4

import pytest
from redis.asyncio import Redis

from busmora_ai.adapters.events.redis_stub_events import RedisStubEventSink
from busmora_ai_contracts.stub import StubErrorEnvelope, StubRunSnapshot, StubStreamEvent


class _FakePipeline:
    def __init__(self, calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]]) -> None:
        self._calls = calls

    async def watch(self, _name: str) -> None:
        pass

    async def hget(self, _name: str, _key: str) -> None:
        return None

    def multi(self) -> None:
        pass

    def xadd(self, name: str, fields: dict[str, str], *, maxlen: int, approximate: bool) -> None:
        self._calls.append(("xadd", (name, fields), {"maxlen": maxlen, "approximate": approximate}))

    def hset(self, name: str, *, mapping: dict[str, str]) -> None:
        self._calls.append(("hset", (name,), {"mapping": mapping}))

    def expire(self, name: str, time: int) -> None:
        self._calls.append(("expire", (name, time), {}))

    async def execute(self) -> list[Any]:
        self._calls.append(("execute", (), {}))
        return ["1700000000000-0", 7, True, True]

    async def __aenter__(self) -> "_FakePipeline":
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None


class _FakeRedis:
    def __init__(self) -> None:
        self.transactions: list[bool] = []
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def pipeline(self, *, transaction: bool) -> _FakePipeline:
        self.transactions.append(transaction)
        return _FakePipeline(self.calls)


@pytest.mark.asyncio
async def test_append_writes_the_stream_and_state_hash_in_one_transaction() -> None:
    fake = _FakeRedis()
    sink = RedisStubEventSink(cast(Redis, fake), maxlen=500)
    run_id, workspace_id = uuid4(), uuid4()
    event = StubStreamEvent(
        event_id=f"{run_id}.2",
        event="status",
        run_id=run_id,
        sequence=2,
        occurred_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        status="completed",
        message="stub step completed",
        snapshot=StubRunSnapshot(
            run_id=run_id, status="completed", result_summary="stub step completed"
        ),
    )

    stream_id = await sink.append(event, workspace_id=workspace_id)

    assert stream_id == "1700000000000-0"
    assert fake.transactions == [True]
    assert fake.calls == [
        (
            "xadd",
            (f"{workspace_id}:stub:{run_id}:stream", {"event": event.model_dump_json()}),
            {"maxlen": 500, "approximate": True},
        ),
        (
            "hset",
            (f"{workspace_id}:stub:{run_id}:state",),
            {
                "mapping": {
                    "run_id": str(run_id),
                    "status": "completed",
                    "event_id": f"{run_id}.2",
                    "sequence": "2",
                    "occurred_at": "2026-12-14T12:00:00+00:00",
                    "result_summary": "stub step completed",
                    "error": "",
                }
            },
        ),
        ("expire", (f"{workspace_id}:stub:{run_id}:stream", 300), {}),
        ("expire", (f"{workspace_id}:stub:{run_id}:state", 300), {}),
        ("execute", (), {}),
    ]


@pytest.mark.asyncio
async def test_append_applies_longer_safety_ttl_for_running_events() -> None:
    fake = _FakeRedis()
    sink = RedisStubEventSink(cast(Redis, fake), running_ttl_seconds=1200, terminal_ttl_seconds=60)
    run_id, workspace_id = uuid4(), uuid4()
    event = StubStreamEvent(
        event_id=f"{run_id}.0",
        event="status",
        run_id=run_id,
        sequence=0,
        occurred_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        status="running",
        snapshot=StubRunSnapshot(run_id=run_id, status="running"),
    )

    await sink.append(event, workspace_id=workspace_id)

    expire_calls = [call for call in fake.calls if call[0] == "expire"]
    assert expire_calls == [
        ("expire", (f"{workspace_id}:stub:{run_id}:stream", 1200), {}),
        ("expire", (f"{workspace_id}:stub:{run_id}:state", 1200), {}),
    ]


@pytest.mark.asyncio
async def test_append_records_the_error_envelope_in_the_state_hash() -> None:
    fake = _FakeRedis()
    sink = RedisStubEventSink(cast(Redis, fake))
    run_id, workspace_id = uuid4(), uuid4()
    error = StubErrorEnvelope(
        code="stub.injected_failure",
        message="The stub step failed deterministically.",
        kind="terminal",
    )
    event = StubStreamEvent(
        event_id=f"{run_id}.1",
        event="error",
        run_id=run_id,
        sequence=1,
        occurred_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        status="failed",
        error=error,
        snapshot=StubRunSnapshot(run_id=run_id, status="failed", error=error),
    )

    await sink.append(event, workspace_id=workspace_id)

    hset_mapping = fake.calls[1][2]["mapping"]
    assert hset_mapping["status"] == "failed"
    assert hset_mapping["error"] == error.model_dump_json()
