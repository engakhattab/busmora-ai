"""JSON-serializable DBOS workflow contracts for worker-role health checks."""

from dbos import DBOS

from busmora_ai import __version__
from busmora_ai_contracts import WorkflowName
from busmora_ai_contracts import __version__ as contracts_version
from busmora_ai_contracts.ping import PingInput, PingOutput


def _pong(role: str, payload: dict[str, str]) -> dict[str, str]:
    result = PingOutput(
        role=role,
        service_version=__version__,
        contracts_version=contracts_version,
        trace_id=PingInput.model_validate(payload).trace_id,
    )
    return result.model_dump(mode="json")


@DBOS.workflow(name=WorkflowName.AI_PING.value)
def ai_ping(payload: dict[str, str]) -> dict[str, str]:
    return _pong("ai-agent", payload)


@DBOS.workflow(name=WorkflowName.CRAWL_PING.value)
def crawl_ping(payload: dict[str, str]) -> dict[str, str]:
    return _pong("ai-crawl", payload)
