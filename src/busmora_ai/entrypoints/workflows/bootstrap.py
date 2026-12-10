"""Bootstrap-only workflow used to verify DBOS worker registration."""

from dbos import DBOS


@DBOS.workflow(name="workers.bootstrap_ping")
def workers_bootstrap_ping() -> str:
    return "workers-workflows"
