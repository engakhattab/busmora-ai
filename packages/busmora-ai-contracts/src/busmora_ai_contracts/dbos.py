"""DBOS application/workflow names and JSON contracts shared with busmora-api."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

from busmora_ai_contracts.agent_step import RunAgentStepInput, RunAgentStepOutput
from busmora_ai_contracts.crawl import CrawlSourcesInput, CrawlSourcesOutput
from busmora_ai_contracts.ping import PingInput, PingOutput
from busmora_ai_contracts.stub import (
    StubRecordInput,
    StubRecordOutput,
    StubRunInput,
    StubRunOutput,
    StubStepInput,
    StubStepOutput,
)


class ApplicationName(StrEnum):
    API_WORKFLOWS = "api-workflows"
    AI_AGENT = "ai-agent"
    AI_CRAWL = "ai-crawl"
    WORKERS_WORKFLOWS = "workers-workflows"
    WORKERS_PUBLISH = "workers-publish"


class WorkflowName(StrEnum):
    PLATFORM_BOOTSTRAP_PING = "platform.bootstrap_ping"
    PLATFORM_STUB_RECORD = "platform.stub_record"
    AI_PING = "ai.ping"
    AI_RUN_AGENT_STEP = "ai.run_agent_step"
    AI_STUB_STEP = "ai.stub_step"
    CRAWL_PING = "crawl.ping"
    CRAWL_CRAWL_SOURCES = "crawl.crawl_sources"
    WORKERS_BOOTSTRAP_PING = "workers.bootstrap_ping"
    WORKERS_STUB_RUN = "workers.stub_run"
    PUBLISH_BOOTSTRAP_PING = "publish.bootstrap_ping"


WorkflowStatus = Literal["available", "planned"]


@dataclass(frozen=True, slots=True)
class WorkflowSpec:
    name: WorkflowName
    application_name: ApplicationName
    queue_name: str
    input_type: Any
    output_type: Any
    status: WorkflowStatus


WORKFLOWS: tuple[WorkflowSpec, ...] = (
    WorkflowSpec(
        WorkflowName.PLATFORM_BOOTSTRAP_PING,
        ApplicationName.API_WORKFLOWS,
        "platform",
        None,
        str,
        "available",
    ),
    WorkflowSpec(
        WorkflowName.AI_PING,
        ApplicationName.AI_AGENT,
        "ai-agent",
        PingInput,
        PingOutput,
        "available",
    ),
    WorkflowSpec(
        WorkflowName.CRAWL_PING,
        ApplicationName.AI_CRAWL,
        "ai-crawl",
        PingInput,
        PingOutput,
        "available",
    ),
    WorkflowSpec(
        WorkflowName.AI_RUN_AGENT_STEP,
        ApplicationName.AI_AGENT,
        "ai-agent",
        RunAgentStepInput,
        RunAgentStepOutput,
        "planned",
    ),
    WorkflowSpec(
        WorkflowName.CRAWL_CRAWL_SOURCES,
        ApplicationName.AI_CRAWL,
        "ai-crawl",
        CrawlSourcesInput,
        CrawlSourcesOutput,
        "planned",
    ),
    WorkflowSpec(
        WorkflowName.WORKERS_BOOTSTRAP_PING,
        ApplicationName.WORKERS_WORKFLOWS,
        "workflows",
        None,
        str,
        "available",
    ),
    WorkflowSpec(
        WorkflowName.PUBLISH_BOOTSTRAP_PING,
        ApplicationName.WORKERS_PUBLISH,
        "publish",
        None,
        str,
        "available",
    ),
    WorkflowSpec(
        WorkflowName.PLATFORM_STUB_RECORD,
        ApplicationName.API_WORKFLOWS,
        "platform",
        StubRecordInput,
        StubRecordOutput,
        "available",
    ),
    WorkflowSpec(
        WorkflowName.AI_STUB_STEP,
        ApplicationName.AI_AGENT,
        "ai-agent",
        StubStepInput,
        StubStepOutput,
        "available",
    ),
    WorkflowSpec(
        WorkflowName.WORKERS_STUB_RUN,
        ApplicationName.WORKERS_WORKFLOWS,
        "workflows",
        StubRunInput,
        StubRunOutput,
        "available",
    ),
)
