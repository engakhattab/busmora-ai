"""Canonical DBOS workflow contracts served by busmora-ai."""

from importlib.metadata import version

from busmora_ai_contracts.dbos import (
    WORKFLOWS,
    ApplicationName,
    WorkflowName,
    WorkflowSpec,
)

__version__ = version("busmora-ai-contracts")

__all__ = [
    "WORKFLOWS",
    "ApplicationName",
    "WorkflowName",
    "WorkflowSpec",
    "__version__",
]
