"""Shared startup checks and runtime for DBOS workflow applications."""

import asyncio
from collections.abc import Callable, Sequence
from typing import Any

from dbos import DBOS

from busmora_ai import __version__
from busmora_ai.adapters.health.postgres import PostgresProbe
from busmora_ai.application.health import DependencyProbe, check_readiness
from busmora_ai.config.settings import DBOSSettings
from busmora_ai.observability.logging import get_logger

_log = get_logger(__name__)


async def run_worker_role(
    *,
    role: str,
    application_name: str,
    queue_name: str,
    workflows: Sequence[Callable[..., Any]],
    dbos: DBOSSettings,
    probes: Sequence[DependencyProbe],
    timeout_seconds: float,
) -> None:
    startup_probes = [
        *probes,
        PostgresProbe(dbos.system_database_url, name="dbos-system-database"),
    ]
    report = await check_readiness(
        role=role,
        version="startup",
        probes=startup_probes,
        timeout_seconds=timeout_seconds,
    )
    if not report.ready:
        failed = ", ".join(name for name, result in report.checks.items() if not result.ok)
        raise RuntimeError(f"{role} startup checks failed: {failed}")

    DBOS(
        config={
            "name": application_name,
            "application_version": f"{__version__}-{application_name}",
            "system_database_url": dbos.system_database_url.get_secret_value(),
        }
    )
    try:
        DBOS.launch()
        await DBOS.register_queue_async(queue_name)
        _log.info(
            "worker_ready",
            application_name=application_name,
            queue_name=queue_name,
            workflow_names=[workflow.__name__ for workflow in workflows],
            checks=list(report.checks),
        )
        await asyncio.Event().wait()
    finally:
        DBOS.destroy()
        _log.info("worker_stopped", application_name=application_name)
