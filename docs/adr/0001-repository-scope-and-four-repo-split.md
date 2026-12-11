---
status: superseded
date: 2026-11-15
superseded_by: 0008-current-seven-role-contract
---

# Historical decision: busmora-ai held only the three AI process roles

This record captured the initial repository proposal. The current role contract is recorded in [ADR 0008](0008-current-seven-role-contract.md) and the canonical `busmora-docs` architecture.

The earlier rationale was superseded when the canonical architecture placed Python workflow and publishing workers in this repository.

## Consequences

- API-owned modules remain the only writers of domain tables.
- The two repositories meet only through published contracts: DBOS application/workflow names, queues and JSON payload schemas, the `ai-http` OpenAPI, and the api-owned `brain_read` views (see 0002).
