"""Entrypoint for role ai-agent DBOS workflows."""

from collections.abc import Callable
from typing import Any

from busmora_ai.adapters.events.redis_stub_events import RedisStubEventSink
from busmora_ai.adapters.health.object_storage import ObjectStorageProbe
from busmora_ai.adapters.health.postgres import AI_RUNTIME_SCHEMA, BRAIN_READ_VIEWS, PostgresProbe
from busmora_ai.adapters.health.qdrant import QdrantProbe
from busmora_ai.adapters.health.redis import RedisProbe
from busmora_ai.application.ports.stub import StubEventSink
from busmora_ai.bootstrap.event_loop import run
from busmora_ai.bootstrap.worker_runtime import run_worker_role
from busmora_ai.config.settings import AgentRoleSettings
from busmora_ai.entrypoints.workflows.ping import ai_ping
from busmora_ai.entrypoints.workflows.stub import build_ai_stub_workflows
from busmora_ai.observability.logging import configure_logging
from busmora_ai_contracts import ApplicationName

ROLE = "ai-agent"


def main() -> None:
    settings = AgentRoleSettings()  # pyright: ignore[reportCallIssue]  (values come from env)
    configure_logging(role=ROLE, level=settings.log_level, fmt=settings.log_format)
    run(_serve(settings))


def agent_workflows(*, environment: str, sink: StubEventSink | None) -> list[Callable[..., Any]]:
    """Return ai-agent workflows; stub workflows are excluded in production."""
    if environment == "production" or sink is None:
        return [ai_ping]
    return [ai_ping, *build_ai_stub_workflows(sink)]


async def _serve(settings: AgentRoleSettings) -> None:
    sink = (
        None
        if settings.environment == "production"
        else RedisStubEventSink.from_url(settings.redis.url.get_secret_value())
    )
    try:
        await run_worker_role(
            role=ROLE,
            application_name=ApplicationName.AI_AGENT,
            queue_name="ai-agent",
            workflows=agent_workflows(environment=settings.environment, sink=sink),
            dbos=settings.dbos,
            probes=[
                PostgresProbe(
                    settings.postgres.dsn,
                    required_relations=BRAIN_READ_VIEWS,
                    required_schemas=(AI_RUNTIME_SCHEMA,),
                ),
                QdrantProbe(settings.qdrant.url, api_key=settings.qdrant.api_key),
                RedisProbe(settings.redis.url),
                ObjectStorageProbe(settings.object_storage),
            ],
            timeout_seconds=settings.health_check_timeout_seconds,
        )
    finally:
        if sink is not None:
            await sink.close()


if __name__ == "__main__":
    main()
