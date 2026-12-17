from busmora_ai_contracts import WORKFLOWS, ApplicationName, WorkflowName


def test_workflow_names_match_contracts() -> None:
    assert {spec.name for spec in WORKFLOWS} == set(WorkflowName)


def test_worker_workflows_have_explicit_apps_and_queues() -> None:
    for spec in WORKFLOWS:
        assert isinstance(spec.application_name, ApplicationName)
        assert spec.queue_name


def test_each_worker_application_uses_a_single_queue() -> None:
    queues: dict[ApplicationName, set[str]] = {}
    for spec in WORKFLOWS:
        if spec.status == "available":
            queues.setdefault(spec.application_name, set()).add(spec.queue_name)

    assert {application: sorted(names) for application, names in queues.items()} == {
        ApplicationName.API_WORKFLOWS: ["platform"],
        ApplicationName.AI_AGENT: ["ai-agent"],
        ApplicationName.AI_CRAWL: ["ai-crawl"],
        ApplicationName.WORKERS_WORKFLOWS: ["workflows"],
        ApplicationName.WORKERS_PUBLISH: ["publish"],
    }
