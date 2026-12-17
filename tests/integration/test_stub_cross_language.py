"""T06 durable path against the real local stack (deploy/docker-compose.dev.yml).

Starts the real ``ai-agent`` and ``workers-workflows`` processes, enqueues
``workers.stub_run`` through a DBOS client, and checks the Redis progress stream,
the companion state hash and the dispatched ``platform.stub_record`` workflow.
Also starts the real ``ai-http`` process and exercises the service-JWT boundary.

docker compose -f deploy/docker-compose.dev.yml up -d --wait
uv run pytest -m integration
"""

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest
import redis
from dbos import DBOSClient, EnqueueOptions, WorkflowHandle, WorkflowSerializationFormat

from busmora_ai.config.settings import AgentRoleSettings, WorkflowsRoleSettings
from busmora_ai_contracts import ApplicationName, WorkflowName
from busmora_ai_contracts.stub import StubRunOutput
from tests.jwt_fixtures import eddsa_keypair, service_token

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
READY_TIMEOUT_SECONDS = 120
WORKFLOW_TIMEOUT_SECONDS = 90
TERMINAL_STATUSES = {"SUCCESS", "ERROR", "CANCELLED", "MAX_RECOVERY_ATTEMPTS_EXCEEDED"}
_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")


class _Worker:
    """A real worker process, considered ready when it logs ``worker_ready``."""

    def __init__(self, args: list[str], application_name: str) -> None:
        env = {
            **os.environ,
            "BUSMORA_AI_LOG_FORMAT": "console",
            "BUSMORA_AI_LOG_LEVEL": "INFO",
            "PYTHONUNBUFFERED": "1",
        }
        self._process = subprocess.Popen(
            [sys.executable, *args],
            cwd=REPO_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self._lines: list[str] = []
        self._ready = threading.Event()
        self._marker = f"application_name={application_name}"
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        assert self._process.stdout is not None
        for line in self._process.stdout:
            plain = _ANSI_ESCAPE.sub("", line)
            self._lines.append(plain)
            if "worker_ready" in plain and self._marker in plain:
                self._ready.set()

    def wait_ready(self) -> None:
        if not self._ready.wait(READY_TIMEOUT_SECONDS):
            raise AssertionError(
                f"worker did not become ready in {READY_TIMEOUT_SECONDS}s:\n{self.log()}"
            )

    def log(self) -> str:
        return "".join(self._lines[-40:])

    def stop(self) -> None:
        if self._process.poll() is not None:
            return
        self._process.terminate()
        try:
            self._process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait(timeout=10)


_API_WORKFLOWS_STUB = """
import asyncio
from typing import Any
from dbos import DBOS, WorkflowSerializationFormat
from busmora_ai.bootstrap.worker_runtime import run_worker_role
from busmora_ai.config.settings import WorkflowsRoleSettings
from busmora_ai.observability.logging import configure_logging
from busmora_ai_contracts import ApplicationName, WorkflowName
from busmora_ai_contracts.stub import StubRecordInput, StubRecordOutput

settings = WorkflowsRoleSettings()
configure_logging(role="api-workflows-test", level=settings.log_level, fmt="console")

@DBOS.workflow(
    name=WorkflowName.PLATFORM_STUB_RECORD.value,
    serialization_type=WorkflowSerializationFormat.PORTABLE,
)
def platform_stub_record(payload: dict[str, Any]) -> dict[str, Any]:
    record = StubRecordInput.model_validate(payload)
    return StubRecordOutput(
        run_id=record.run_id,
        status=record.status,
        recorded=True,
    ).model_dump(mode="json")

asyncio.run(
    run_worker_role(
        role="api-workflows-test",
        application_name=ApplicationName.API_WORKFLOWS,
        queue_name="platform",
        workflows=[platform_stub_record],
        dbos=settings.dbos,
        probes=[],
        timeout_seconds=settings.health_check_timeout_seconds,
    )
)
"""


class _RunningWorkers:
    def __init__(self) -> None:
        self._specs: list[tuple[list[str], str]] = [
            (["-m", "busmora_ai.main_agent"], ApplicationName.AI_AGENT.value),
            (["-m", "busmora_ai.main_workflows"], ApplicationName.WORKERS_WORKFLOWS.value),
            (["-c", _API_WORKFLOWS_STUB], ApplicationName.API_WORKFLOWS.value),
        ]
        self.workers: list[_Worker] = []
        self.client: DBOSClient | None = None

    def __enter__(self) -> "_RunningWorkers":
        try:
            for args, app_name in self._specs:
                worker = _Worker(args, app_name)
                self.workers.append(worker)
                worker.wait_ready()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        self.client = DBOSClient(
            system_database_url=(
                WorkflowsRoleSettings().dbos.system_database_url.get_secret_value()  # pyright: ignore[reportCallIssue]
            ),
            application_name=ApplicationName.WORKERS_WORKFLOWS.value,
        )
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
        for worker in self.workers:
            worker.stop()
        if self.client is not None:
            self.client.destroy()

    def dbos(self) -> DBOSClient:
        assert self.client is not None, "the worker fixture must be entered first"
        return self.client


@dataclass(frozen=True)
class _StubRun:
    run_id: UUID
    workspace_id: UUID
    result: StubRunOutput


@pytest.fixture(scope="module")
def running_workers() -> Iterator[_RunningWorkers]:
    with _RunningWorkers() as workers:
        yield workers


@pytest.mark.parametrize(
    ("test_mode", "sleep_seconds"), [("succeed", 0.0), ("sleep_then_succeed", 0.5)]
)
def test_workers_stub_run_completes_ai_stub_step_and_records_the_result(
    running_workers: _RunningWorkers, test_mode: str, sleep_seconds: float
) -> None:
    run = _run_stub(running_workers, test_mode=test_mode, sleep_seconds=sleep_seconds)

    assert run.result.status == "completed"
    events, state = _read_progress(run)
    assert [event["sequence"] for event in events] == [0, 1, 2]
    assert [event["event"] for event in events] == ["status", "progress", "status"]
    assert [event["status"] for event in events] == ["running", "running", "completed"]
    assert events[-1]["snapshot"]["result_summary"] == "stub step completed"
    assert state["status"] == "completed"

    record = running_workers.dbos().list_workflows(workflow_ids=[f"stub-record:{run.run_id}"])
    assert [workflow.application_name for workflow in record] == ["api-workflows"]


def test_workers_stub_run_dispatches_a_terminal_failure(
    running_workers: _RunningWorkers,
) -> None:
    run = _run_stub(running_workers, test_mode="fail")

    assert run.result.status == "failed"
    assert run.result.error is not None
    assert run.result.error.code == "stub.injected_failure"
    events, state = _read_progress(run)
    assert [event["sequence"] for event in events] == [0, 1]
    assert events[-1]["event"] == "error"
    assert events[-1]["error"]["code"] == "stub.injected_failure"
    assert state["status"] == "failed"
    assert json.loads(state["error"])["kind"] == "terminal"

    record = running_workers.dbos().list_workflows(workflow_ids=[f"stub-record:{run.run_id}"])
    assert [workflow.application_name for workflow in record] == ["api-workflows"]


def test_ai_http_rejects_and_accepts_service_tokens() -> None:
    private_key, public_pem = eddsa_keypair()
    port = _free_port()
    env = {
        **os.environ,
        "BUSMORA_AI_SERVER__PORT": str(port),
        "BUSMORA_AI_SERVICE_JWT__PUBLIC_KEY": public_pem,
        "BUSMORA_AI_LOG_FORMAT": "console",
        "PYTHONUNBUFFERED": "1",
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "busmora_ai.main_http"],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        _wait_for_http(base_url)
        with httpx.Client(base_url=base_url, timeout=10) as client:
            assert client.post("/internal/stub/ping", json={"trace_id": "t"}).status_code == 401

            token = service_token(private_key, trace_id="trace-integration")
            response = client.post(
                "/internal/stub/ping",
                json={"trace_id": "trace-integration"},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200
            assert response.json()["trace_id"] == "trace-integration"

            expired = service_token(
                private_key,
                issued_at=datetime.now(UTC) - timedelta(minutes=5),
                lifetime_seconds=30,
            )
            assert (
                client.post(
                    "/internal/stub/ping",
                    json={"trace_id": "trace-test"},
                    headers={"Authorization": f"Bearer {expired}"},
                ).status_code
                == 401
            )
    finally:
        process.terminate()
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def _run_stub(workers: _RunningWorkers, *, test_mode: str, sleep_seconds: float = 0.0) -> _StubRun:
    run_id, workspace_id = uuid4(), uuid4()
    workflow_id = f"stub-run-{run_id}"
    handle: WorkflowHandle[dict[str, Any]] = workers.dbos().enqueue(
        EnqueueOptions(
            workflow_name=WorkflowName.WORKERS_STUB_RUN.value,
            queue_name="workflows",
            application_name=ApplicationName.WORKERS_WORKFLOWS.value,
            workflow_id=workflow_id,
            serialization_type=WorkflowSerializationFormat.PORTABLE,
        ),
        {
            "run_id": str(run_id),
            "workspace_id": str(workspace_id),
            "trace_id": f"trace-{run_id}",
            "test_mode": test_mode,
            "sleep_seconds": sleep_seconds,
        },
    )

    deadline = time.monotonic() + WORKFLOW_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if handle.get_status().status in TERMINAL_STATUSES:
            break
        time.sleep(0.25)
    else:
        raise AssertionError(f"workers.stub_run {workflow_id} did not finish in time")

    result = StubRunOutput.model_validate(handle.get_result(polling_interval_sec=0.25))
    return _StubRun(run_id=run_id, workspace_id=workspace_id, result=result)


def _read_progress(run: _StubRun) -> tuple[list[dict[str, Any]], dict[str, str]]:
    url = AgentRoleSettings().redis.url.get_secret_value()  # pyright: ignore[reportCallIssue]
    client: Any = redis.Redis.from_url(url, decode_responses=True)  # pyright: ignore[reportUnknownMemberType]
    try:
        entries = cast(
            list[tuple[str, dict[str, str]]],
            client.xrange(f"{run.workspace_id}:stub:{run.run_id}:stream"),
        )
        state = cast(dict[str, str], client.hgetall(f"{run.workspace_id}:stub:{run.run_id}:state"))
    finally:
        client.close()
    events = [cast(dict[str, Any], json.loads(fields["event"])) for _, fields in entries]
    return events, state


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_http(base_url: str) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base_url}/health/live", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.25)
    raise AssertionError(f"ai-http did not become live at {base_url}")
