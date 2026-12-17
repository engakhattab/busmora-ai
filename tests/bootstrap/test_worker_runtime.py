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


@pytest.mark.asyncio
async def test_worker_checks_dependencies_before_launching_dbos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    FakeDBOS.launched = False
    FakeDBOS.destroyed = False
    store = FakeProbe("postgres")
    monkeypatch.setattr(worker_runtime, "DBOS", FakeDBOS)
    monkeypatch.setattr(worker_runtime, "PostgresProbe", fake_dbos_probe)
    monkeypatch.setattr(worker_runtime.asyncio, "Event", ImmediateEvent)

    await worker_runtime.run_worker_role(
        role="ai-agent",
        application_name="ai-agent",
        queue_name="ai-agent",
        workflows=[],
        dbos=DBOSSettings(system_database_url=SecretStr("postgresql://localhost/dbos")),
        probes=[store],
        timeout_seconds=1,
    )

    assert store.calls == 1
    assert FakeDBOS.created is not None
    assert FakeDBOS.created["name"] == "ai-agent"
    assert "application_version" not in FakeDBOS.created
    assert FakeDBOS.queue_name == "ai-agent"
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


def test_production_environment_excludes_stub_workflows() -> None:
    from busmora_ai import main_agent, main_workflows
    from tests.fakes import RecordingStubEventSink

    assert [
        wf.__name__ for wf in main_agent.agent_workflows(environment="production", sink=None)
    ] == ["ai_ping"]
    assert len(main_agent.agent_workflows(environment="local", sink=RecordingStubEventSink())) == 2

    assert [
        wf.__name__ for wf in main_workflows.role_workflows(environment="production", client=None)
    ] == ["workers_bootstrap_ping"]
    assert len(main_workflows.role_workflows(environment="local", client=object())) == 2
