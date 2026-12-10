"""Entrypoint for role workers-workflows: DBOS workflow definitions."""

from busmora_ai.bootstrap.event_loop import run
from busmora_ai.bootstrap.worker_runtime import run_worker_role
from busmora_ai.config.settings import WorkflowsRoleSettings
from busmora_ai.entrypoints.workflows.bootstrap import workers_bootstrap_ping
from busmora_ai.observability.logging import configure_logging
from busmora_ai_contracts import ApplicationName

ROLE = "workers-workflows"


def main() -> None:
    settings = WorkflowsRoleSettings()  # pyright: ignore[reportCallIssue]
    configure_logging(role=ROLE, level=settings.log_level, fmt=settings.log_format)
    run(
        run_worker_role(
            role=ROLE,
            application_name=ApplicationName.WORKERS_WORKFLOWS,
            queue_name="workflows",
            workflows=[workers_bootstrap_ping],
            dbos=settings.dbos,
            probes=[],
            timeout_seconds=settings.health_check_timeout_seconds,
        )
    )


if __name__ == "__main__":
    main()
