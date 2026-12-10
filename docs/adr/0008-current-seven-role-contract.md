---
status: accepted
date: 2026-12-06
---

# Python worker roles live in busmora-ai

The current canonical BusMora architecture assigns seven backend process roles to
two deployables. `busmora-api` owns `api-http` and the TypeScript `api-workflows`
worker. `busmora-ai` owns `workers-workflows`, `workers-publish`, `ai-http`,
`ai-agent` and `ai-crawl`. The web process is a separate eighth role.

The old [ADR 0001](0001-repository-scope-and-four-repo-split.md) placement of the
Python worker deployable in `busmora-api` conflicts with the current canonical
architecture and is superseded by this record. API-owned modules remain the only
writers of domain tables. `workers-publish` connects only to the DBOS system
database, not product data; publishing credentials and product behavior remain
outside this bootstrap change.

## Consequences

- `busmora-ai` packages and health-checks all five Python process roles.
- Python DBOS apps own the queues `workflows`, `publish`, `ai-agent` and `ai-crawl`.
- Local workflow and publishing handlers are bootstrap smoke handlers; they do not
  implement product workflows or external publishing.
- The API TypeScript DBOS app uses the `platform` queue.
