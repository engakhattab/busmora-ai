"""Entrypoint for role ai-crawl DBOS workflows."""

from busmora_ai.adapters.health.crawler import CrawlerProbe
from busmora_ai.adapters.health.object_storage import ObjectStorageProbe
from busmora_ai.adapters.health.redis import RedisProbe
from busmora_ai.bootstrap.event_loop import run
from busmora_ai.bootstrap.worker_runtime import run_worker_role
from busmora_ai.config.settings import CrawlRoleSettings
from busmora_ai.entrypoints.workflows.ping import crawl_ping
from busmora_ai.observability.logging import configure_logging
from busmora_ai_contracts import ApplicationName

ROLE = "ai-crawl"


def main() -> None:
    settings = CrawlRoleSettings()  # pyright: ignore[reportCallIssue]  (values come from env)
    configure_logging(role=ROLE, level=settings.log_level, fmt=settings.log_format)

    run(
        run_worker_role(
            role=ROLE,
            application_name=ApplicationName.AI_CRAWL,
            queue_name="ai-crawl",
            workflows=[crawl_ping],
            dbos=settings.dbos,
            probes=[
                RedisProbe(settings.redis.url),
                ObjectStorageProbe(settings.object_storage),
                CrawlerProbe(),
            ],
            timeout_seconds=settings.health_check_timeout_seconds,
        )
    )


if __name__ == "__main__":
    main()
