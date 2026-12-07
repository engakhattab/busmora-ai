"""Entrypoint for role workers-publish: Temporal publishing activity worker."""

from busmora_ai.bootstrap.event_loop import run
from busmora_ai.bootstrap.worker_runtime import run_worker_role
from busmora_ai.config.settings import PublishRoleSettings
from busmora_ai.entrypoints.activities.bootstrap import publish_bootstrap_ping
from busmora_ai.observability.logging import configure_logging
from busmora_ai_contracts import TaskQueue

ROLE = "workers-publish"


def main() -> None:
    settings = PublishRoleSettings()  # pyright: ignore[reportCallIssue]
    configure_logging(role=ROLE, level=settings.log_level, fmt=settings.log_format)
    run(
        run_worker_role(
            role=ROLE,
            task_queue=TaskQueue.WORKERS_PUBLISH,
            activities=[publish_bootstrap_ping],
            temporal=settings.temporal,
            probes=[],
            timeout_seconds=settings.health_check_timeout_seconds,
        )
    )


if __name__ == "__main__":
    main()
