"""Against the real local stack (deploy/docker-compose.dev.yml) and the repo's .env.

docker compose -f deploy/docker-compose.dev.yml up -d --wait
uv run pytest -m integration
"""

import pytest
from dbos import DBOS

from busmora_ai.config.settings import WorkflowsRoleSettings
from busmora_ai.entrypoints.workflows.bootstrap import workers_bootstrap_ping

pytestmark = pytest.mark.integration


def test_dbos_system_database_runs_a_durable_workflow() -> None:
    settings = WorkflowsRoleSettings()  # pyright: ignore[reportCallIssue]
    DBOS(
        config={
            "name": "busmora-integration-test",
            "application_version": "test",
            "system_database_url": settings.dbos.system_database_url.get_secret_value(),
        }
    )
    try:
        DBOS.launch()
        handle = DBOS.start_workflow(workers_bootstrap_ping)
        assert handle.get_result() == "workers-workflows"
    finally:
        DBOS.destroy()
