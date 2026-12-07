from unittest.mock import AsyncMock

import pytest

from busmora_ai.bootstrap import worker_runtime
from busmora_ai.config.settings import TemporalSettings
from tests.fakes import FakeProbe


@pytest.mark.asyncio
async def test_worker_checks_dependencies_before_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    client = AsyncMock()
    client.service_client.check_health = AsyncMock(return_value=True)
    worker = AsyncMock()

    def worker_factory(*_args: object, **_kwargs: object) -> AsyncMock:
        return worker

    monkeypatch.setattr(worker_runtime, "Worker", worker_factory)
    monkeypatch.setattr(worker_runtime, "connect_temporal", AsyncMock(return_value=client))
    store = FakeProbe("postgres")

    await worker_runtime.run_worker_role(
        role="ai-agent",
        task_queue="ai-agent",
        activities=[],
        temporal=TemporalSettings(),
        probes=[store],
        timeout_seconds=1,
    )

    assert store.calls == 1
    worker.run.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_does_not_poll_when_startup_probe_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = AsyncMock()
    client.service_client.check_health = AsyncMock(return_value=True)
    worker = AsyncMock()

    def worker_factory(*_args: object, **_kwargs: object) -> AsyncMock:
        return worker

    monkeypatch.setattr(worker_runtime, "Worker", worker_factory)
    monkeypatch.setattr(worker_runtime, "connect_temporal", AsyncMock(return_value=client))

    with pytest.raises(RuntimeError, match="startup checks failed: postgres"):
        await worker_runtime.run_worker_role(
            role="ai-agent",
            task_queue="ai-agent",
            activities=[],
            temporal=TemporalSettings(),
            probes=[FakeProbe("postgres", error=OSError("unavailable"))],
            timeout_seconds=1,
        )

    worker.assert_not_called()
