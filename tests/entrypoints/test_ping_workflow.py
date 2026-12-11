import inspect
from collections.abc import Callable
from typing import cast

from busmora_ai import __version__
from busmora_ai.entrypoints.workflows.ping import ai_ping, crawl_ping
from busmora_ai.entrypoints.workflows.publish import publish_bootstrap_ping
from busmora_ai_contracts import __version__ as contracts_version
from busmora_ai_contracts.ping import PingOutput


def _unwrap_workflow[F: Callable[..., object]](fn: F) -> F:
    """Bypass the @DBOS.workflow wrapper so unit tests run without a DBOS system database."""
    return cast(F, inspect.unwrap(fn))


def test_ai_ping_echoes_trace_and_versions() -> None:
    result = PingOutput.model_validate(_unwrap_workflow(ai_ping)({"trace_id": "t-42"}))

    assert result == PingOutput(
        role="ai-agent",
        service_version=__version__,
        contracts_version=contracts_version,
        trace_id="t-42",
    )


def test_crawl_ping_identifies_its_role() -> None:
    result = PingOutput.model_validate(_unwrap_workflow(crawl_ping)({"trace_id": "t-1"}))

    assert result.role == "ai-crawl"


def test_publish_bootstrap_workflow_identifies_its_role() -> None:
    result = _unwrap_workflow(publish_bootstrap_ping)()

    assert result == "workers-publish"
