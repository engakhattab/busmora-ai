from busmora_ai_contracts import WORKFLOWS, ApplicationName, WorkflowName


def test_workflow_names_match_contracts() -> None:
    assert {spec.name for spec in WORKFLOWS} == set(WorkflowName)


def test_worker_workflows_have_explicit_apps_and_queues() -> None:
    for spec in WORKFLOWS:
        assert isinstance(spec.application_name, ApplicationName)
        assert spec.queue_name


def test_worker_role_workflows_use_distinct_queues() -> None:
    available = [spec for spec in WORKFLOWS if spec.status == "available"]
    assert len({(spec.application_name, spec.queue_name) for spec in available}) == len(available)
