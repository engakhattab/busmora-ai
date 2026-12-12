import pytest
from pydantic import SecretStr

from busmora_ai.bootstrap import worker_runtime
from busmora_ai.config.settings import DBOSSettings
from tests.fakes import FakeProbe


class FakeDBOS:
    created: dict[str, object] | None = None
    queue_name: str | None = None
    launched = False
    destroyed = False

    def __init__(self, *, config: dict[str, object]) -> None:
        FakeDBOS.created = config

    @staticmethod
    def launch() -> None:
        FakeDBOS.launched = True

    @staticmethod
    def register_queue(queue_name: str) -> None:
        raise AssertionError(f"Synchronous queue registration used for {queue_name}")

    @staticmethod
    async def register_queue_async(queue_name: str) -> None:
        FakeDBOS.queue_name = queue_name

    @staticmethod
    def destroy() -> None:
        FakeDBOS.destroyed = True


class ImmediateEvent:
    async def wait(self) -> None:
        return None


def fake_dbos_probe(
    _dsn: SecretStr, *, name: str = "dbos-system-database", **_kwargs: object
) -> FakeProbe:
    return FakeProbe(name)


@pytest.mark.parametrize(
    ("application_name", "queue_name"),
    [("ai-agent", "ai-agent"), ("workers-publish", "publish")],
)
@pytest.mark.asyncio
async def test_worker_checks_dependencies_before_launching_dbos(
    monkeypatch: pytest.MonkeyPatch,
    application_name: str,
    queue_name: str,
) -> None:
    FakeDBOS.launched = False
    FakeDBOS.destroyed = False
    store = FakeProbe("postgres")
    monkeypatch.setattr(worker_runtime, "DBOS", FakeDBOS)
    monkeypatch.setattr(worker_runtime, "__version__", "9.8.7", raising=False)
    monkeypatch.setattr(worker_runtime, "PostgresProbe", fake_dbos_probe)
    monkeypatch.setattr(worker_runtime.asyncio, "Event", ImmediateEvent)

    await worker_runtime.run_worker_role(
        role="ai-agent",
        application_name=application_name,
        queue_name=queue_name,
        workflows=[],
        dbos=DBOSSettings(system_database_url=SecretStr("postgresql://localhost/dbos")),
        probes=[store],
        timeout_seconds=1,
    )

    assert store.calls == 1
    assert FakeDBOS.created is not None
    assert FakeDBOS.created["name"] == application_name
    assert FakeDBOS.created["application_version"] == f"9.8.7-{application_name}"
    assert FakeDBOS.queue_name == queue_name
    assert FakeDBOS.launched
    assert FakeDBOS.destroyed


@pytest.mark.asyncio
async def test_worker_does_not_launch_dbos_when_startup_probe_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    FakeDBOS.launched = False
    monkeypatch.setattr(worker_runtime, "DBOS", FakeDBOS)
    monkeypatch.setattr(worker_runtime, "PostgresProbe", fake_dbos_probe)

    with pytest.raises(RuntimeError, match="startup checks failed: postgres"):
        await worker_runtime.run_worker_role(
            role="ai-agent",
            application_name="ai-agent",
            queue_name="ai-agent",
            workflows=[],
            dbos=DBOSSettings(system_database_url=SecretStr("postgresql://localhost/dbos")),
            probes=[FakeProbe("postgres", error=OSError("unavailable"))],
            timeout_seconds=1,
        )

    assert not FakeDBOS.launched
