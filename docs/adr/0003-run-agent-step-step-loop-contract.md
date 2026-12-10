---
status: accepted
date: 2026-11-15
---

# ai.run_agent_step is a step loop with a discriminated outcome

The `workers-workflows` DBOS app remains the only orchestrator. `ai.run_agent_step` is a planned durable workflow on the `ai-agent` app and runs the LangGraph graph for one bounded step, returning one `outcome`: `continue`, `needs_crawl`, `needs_clarification`, or `completed`. The orchestrator dispatches crawling to the `ai-crawl` app, waits up to 7 days for clarification, and persists results through API-owned workflows. The separate crawl app preserves the boundary around untrusted crawled content (SYS §4.7). Cross-app execution must use the shared DBOS system database and portable JSON contracts.

## Consequences

- `task_id` is the LangGraph thread id, so a retried or resumed step continues from its checkpoint; the step must be idempotent.
- Every outcome carries the step's usage so API-owned workflows can record it (NFR-06, FR-27).
- `completed` returns a reference to the result in object storage, not the result inline. The result's typed schema is added when the first result-producing feature lands (T25/T29).
