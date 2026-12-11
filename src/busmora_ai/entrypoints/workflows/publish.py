"""Bootstrap workflow used to verify the publishing worker registration."""

from dbos import DBOS


@DBOS.workflow(name="publish.bootstrap_ping")
def publish_bootstrap_ping() -> str:
    return "workers-publish"
