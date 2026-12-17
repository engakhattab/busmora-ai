"""Entrypoint for role workers-workflows: DBOS workflow definitions."""

from collections.abc import Callable
from contextlib import nullcontext
from typing import Any

from busmora_ai.bootstrap.event_loop import run
from busmora_ai.bootstrap.worker_runtime import dbos_client, run_worker_role
from busmora_ai.config.settings import WorkflowsRoleSettings
from busmora_ai.entrypoints.workflows.bootstrap import workers_bootstrap_ping
from busmora_ai.entrypoints.workflows.stub import build_workers_stub_workflows
from busmora_ai.observability.logging import configure_logging
from busmora_ai_contracts import ApplicationName

ROLE = "workers-workflows"


def role_workflows(*, environment: str, client: Any | None) -> list[Callable[..., Any]]:
    """Return workers-workflows definitions; stub workflows are excluded in production."""
    if environment == "production" or client is None:
        return [workers_bootstrap_ping]
    return [workers_bootstrap_ping, *build_workers_stub_workflows(client)]


def main() -> None:
    settings = WorkflowsRoleSettings()  # pyright: ignore[reportCallIssue]
    configure_logging(role=ROLE, level=settings.log_level, fmt=settings.log_format)
    client_ctx = (
        nullcontext(None)
        if settings.environment == "production"
        else dbos_client(
            settings.dbos,
            application_name=ApplicationName.WORKERS_WORKFLOWS.value,
        )
    )
    with client_ctx as client:
        run(
            run_worker_role(
                role=ROLE,
                application_name=ApplicationName.WORKERS_WORKFLOWS,
                queue_name="workflows",
                workflows=role_workflows(environment=settings.environment, client=client),
                dbos=settings.dbos,
                probes=[],
                timeout_seconds=settings.health_check_timeout_seconds,
            )
        )


if __name__ == "__main__":
    main()
