"""Bootstrap-only workflow used to verify workflow worker registration."""

from temporalio import workflow


@workflow.defn(name="BusmoraWorkerBootstrapWorkflow")
class WorkerBootstrapWorkflow:
    @workflow.run
    async def run(self) -> str:
        return "workers-workflows"
