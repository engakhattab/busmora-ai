"""Shared startup checks and runtime for the Temporal worker roles."""

from collections.abc import Callable, Sequence
from typing import Any

from temporalio.worker import Worker

from busmora_ai.adapters.health.temporal import TemporalProbe
from busmora_ai.adapters.temporal_client import connect_temporal
from busmora_ai.application.health import DependencyProbe, check_readiness
from busmora_ai.config.settings import TemporalSettings
from busmora_ai.observability.logging import get_logger

_log = get_logger(__name__)


async def run_worker_role(
    *,
    role: str,
    task_queue: str,
    activities: Sequence[Callable[..., Any]],
    workflows: Sequence[type[Any]] = (),
    temporal: TemporalSettings,
    probes: Sequence[DependencyProbe],
    timeout_seconds: float,
) -> None:
    client = await connect_temporal(temporal)
    startup_probes = [*probes, TemporalProbe(client)]
    report = await check_readiness(
        role=role,
        version="startup",
        probes=startup_probes,
        timeout_seconds=timeout_seconds,
    )
    if not report.ready:
        failed = ", ".join(name for name, result in report.checks.items() if not result.ok)
        raise RuntimeError(f"{role} startup checks failed: {failed}")

    worker = Worker(
        client,
        task_queue=task_queue,
        activities=list(activities),
        workflows=list(workflows),
    )

    _log.info("worker_ready", task_queue=task_queue, checks=list(report.checks))
    await worker.run()
    _log.info("worker_stopped", task_queue=task_queue)
