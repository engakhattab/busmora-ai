# Updates to port back to busmora-docs

The initial foundation branch's ADR 0001 had an outdated role split. ADR 0008 now
records the current seven-role contract from the canonical docs. The 10 Dec 2026
benchmark selects DBOS for this branch; production adoption remains unlocked pending
multi-process recovery, Conductor, workflow-upgrade, database-load and publishing tests.

Branch decisions tracked here that still need detailed alignment in canonical
documents. The system and backend design now carry a DBOS supersession note; the
line-by-line reconciliation of older Temporal-specific sections remains open.

## Repository split (ADR 0001)

- [x] **SYS K-03, SYS ADR-002, D-26, D-51**: replace "two standalone repositories
      (`busmora-backend`, `busmora-frontend`)" with the four repositories
      `busmora-ai`, `busmora-api`, `busmora-web`, `busmora-docs`.
- [x] **SYS §4.3, §4.9, BTD §2.4, §3.4**: current canonical architecture places
      `workers-workflows` and `workers-publish` in the Python workers/AI deployable;
      API owns the TypeScript `api-workflows` worker.
- [x] **Backend preference update**: the active bootstrap branch uses DBOS Transact
      in TypeScript and Python against a shared PostgreSQL system database. This is a
      provisional implementation choice; production adoption is not locked.
- [ ] **BTD scope line and §4 folder tree**: the document covers `busmora-backend`;
      split into a busmora-api design and a busmora-ai design (or point to this repo's
      README and ADRs).
- [ ] **FTD F-9, DS scope line, core/README.md, top-level README "Key Architecture
      Highlights"**: repository names `busmora-frontend` / `busmora-backend`.

## Contracts (ADR 0002)

- [ ] **SYS §6.5, ADR-014, BTD S-10, BTD-ADR-15, BTD §3.4 "Python rules"**: the shared
      `packages/contracts-py` becomes `busmora-ai-contracts`, owned and published by
      busmora-ai at Git tags `contracts-vX.Y.Z`, with JSON Schemas + manifest in
      `contracts/dbos/` and the `ai-http` OpenAPI in `contracts/ai-http/`.
- [x] DBOS workflow payloads are portable JSON; Pydantic remains canonical on the
      Python side and exported JSON Schema is the TypeScript contract.
- [ ] **ADR-014 "additive evolution" CI check**: drift check exists; the
      breaking-change check between tags is still to be built.
- [ ] **BTD §3.4**: the Canvas signal envelope and Redis key layout are to be added to
      `busmora-ai-contracts` with the walking skeleton (T06), not yet published.

## Agent step loop (ADR 0003)

- [ ] **SYS §4.6 flow 1, BTD §3.4**: document that `ai.run_agent_step` returns one of
      `continue | needs_crawl | needs_clarification | completed`, and that the workflow
      (not ai-agent) calls `crawl.crawl_sources` and resumes the step.
- [ ] **BTD §11.1 naming example**: the planned workflow is `crawl.crawl_sources`.
- [ ] Add measured workflow timeouts, concurrency limits and retry policy after the
      DBOS behavior is benchmarked; current contract values are not established.

## Data access (ADR 0004, 0007)

- [ ] **SYS §2.4, BTD §1 stack, BTD §7.5**: "SQLAlchemy / asyncpg" becomes
      "SQLAlchemy Core / psycopg 3" (single driver, shared with the LangGraph checkpointer).
- [ ] **busmora-api brain module**: publish the real `brain_read.*_v1` view columns and
      the RLS session setting name. busmora-ai's dev stand-in assumes `app.workspace_id`
      and the columns in `deploy/dev-init.sql`.

## Tooling and open decisions

- [ ] **SYS §2.4, BTD §1**: Python 3.11+ becomes Python 3.13 for busmora-ai; uv is the
      package and environment manager.
- [ ] **OD-12 (test frameworks)**, Python side: pytest + pytest-asyncio and DBOS
      system-database workflow tests; ruff (lint/format) and pyright strict.
- [ ] **OD-13 (logs)**, busmora-ai side: structlog JSON with redaction in the logger;
      the central sink and error tracking stay open (T11).
- [x] **OD-15 (local DBOS)**: use PostgreSQL from the existing local Compose stack for
      DBOS system state; no separate orchestration server is added to development.
- [ ] **OD-16 (CI)**: GitHub Actions with actions pinned by commit SHA; Dependabot.
- [ ] **D-41 (object storage)**: MinIO no longer publishes community images; local
      development uses RustFS. The production vendor is still chosen in T12.
- [ ] **D-31 / R-list**: record the March 2026 LiteLLM PyPI compromise and the
      mitigations in ADR 0005 as a supply-chain risk.

## Planning (`planning/`)

- [ ] **T01, T05, G1-1, OD-17**: "the backend repository" / "both repositories" now
      means busmora-api and busmora-ai separately (plus busmora-web). T01's busmora-ai
      part is this setup; cross-repository local development still needs a written
      procedure.
- [ ] **Health endpoints** for staging (T12): every busmora-ai role serves
      `GET /health/live` and `GET /health/ready` on port 8100 (ai-http). Worker roles
      run store and DBOS system-database probes before polling, with process-based liveness and no
      dedicated HTTP health servers.
