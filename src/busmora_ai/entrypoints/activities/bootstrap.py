"""Bootstrap-only publishing activity used to verify the Temporal worker queue."""

from temporalio import activity


@activity.defn(name="publish.bootstrap_ping")
async def publish_bootstrap_ping() -> str:
    return "workers-publish"
