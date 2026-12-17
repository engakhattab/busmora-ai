# busmora-ai

Stateless Python workers and AI compute for **Busmora**, the Arabic-first AI Marketing Director.
This repository owns five process roles:

| Role | What it does | Reached by | Health |
|---|---|---|---|
| `workers-workflows` | DBOS workflow definitions and sequencing | DBOS queue `workflows`; startup check in process logs |
| `workers-publish` | DBOS workflow app for publishing; no application-data database access | DBOS queue `publish`; startup check in process logs |
| `ai-http` | Fast Router and quick replies; read-only Brain retrieval | Internal HTTP from busmora-api (service JWT) | `:8100/health/*` |
| `ai-agent` | Director graph (Router, Orchestrator, specialists), extraction, embeddings and indexing, content, KPIs | DBOS queue `ai-agent`; startup checks stores and system database |
| `ai-crawl` | Bounded crawling with Scrapling, sanitization, crawl cache | DBOS queue `ai-crawl`; startup checks stores and system database |

**Boundaries.** `workers-workflows` owns workflow definitions; `workers-publish`
owns publishing workflows and credentials; API-owned modules persist domain data.
AI workflows never write domain tables. See
[ADR 0001](docs/adr/0001-repository-scope-and-four-repo-split.md) and the current
execution contract in the docs repository.
The product and system design live in the `busmora-docs` repository; changes this
repo needs there are listed in [docs/busmora-docs-updates.md](docs/busmora-docs-updates.md).

> **Status:** foundation only. HTTP roles answer health checks. Worker
> roles expose bootstrap smoke handlers only; product workflow and publishing
> behavior are not implemented by this task.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) 0.13.8 or newer. uv manages Python 3.13, the
  virtual environment and all dependencies. **Do not use pip.**
- Docker with Compose v2 (Docker Desktop on Windows/macOS) for the local stack.
- Git.

### Updating uv

The `uv run` commands below require uv 0.13.8 or newer. `uv self update` only
works for uv installed with Astral's standalone installer. On Linux, if your
existing binary cannot self-update and system `pip` is blocked by PEP 668, install
a separate user-local standalone copy and put it first on the current shell's
`PATH`:

```bash
uv_dir="$HOME/.local/share/uv-standalone/bin"
mkdir -p "$uv_dir"
curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$uv_dir" UV_NO_MODIFY_PATH=1 sh
export PATH="$uv_dir:$PATH"
hash -r
uv --version
```

On Windows PowerShell, use Astral's installer instead of `pip`:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

If you installed uv with a system package manager, update it through that same
manager. See Astral's [installation and upgrade instructions](https://docs.astral.sh/uv/getting-started/installation/).

## Quick start

```bash
uv sync --extra crawl           # creates .venv with Python 3.13, tools and crawler
uv run scrapling install        # browser binaries for ai-crawl readiness
uv run busmora-ai-qdrant-init   # creates .env if absent, starts local stores, runs integration checks
```

The Qdrant initializer preserves existing `.env` values, fills missing local
defaults, starts the Compose stores on localhost, and runs `uv run pytest -m
integration`. The suite verifies Qdrant along with the other AI worker
dependencies. AI Postgres binds to `127.0.0.1:5436` to avoid the API's
development/test ports and common local Postgres services. The Qdrant and store
volumes are persistent. No vector collection is created yet because the
application has not defined an embedding schema.

Run each role in its own terminal:

```bash
uv run busmora-ai-http
uv run busmora-ai-agent
uv run --extra crawl busmora-ai-crawl     # needs the crawl extra, see below
uv run busmora-workers-workflows
uv run busmora-workers-publish
```

Start `api-http` and `api-workflows` from `busmora-api` in another terminal each,
following the API README. Check each role:

```bash
curl --fail http://127.0.0.1:8100/health/ready
curl --fail http://127.0.0.1:3000/health/ready
```

HTTP roles return `200` with `"status": "ready"` when they reach each allowed store;
otherwise they return `503` with failing check names. Worker processes run their
allowed store and DBOS system-database probes before polling their queue. Their liveness
is the process state, and startup check results appear in process logs. Only `ai-http`
and `api-http` expose HTTP health routes. Start both API roles using the API README.

Local services: DBOS workflow state is stored in the API database in the `dbos` schema.
For standalone AI integration tests, set `BUSMORA_AI_DBOS__SYSTEM_DATABASE_URL`
to `postgresql://busmora:busmora_dev@127.0.0.1:5436/busmora`. When running with
the API, point it at the API database instead.

Local service dashboards include
RustFS console at http://127.0.0.1:9001, Qdrant dashboard at
http://127.0.0.1:6333/dashboard.

### Crawling (ai-crawl)

Browser crawling is an optional extra so the other roles stay light
([ADR 0006](docs/adr/0006-crawl-dependencies-isolated.md)):

```bash
uv sync --extra crawl
uv run scrapling install        # downloads browsers and their system dependencies
```

Without it, `ai-crawl` still starts but reports `crawler` as not ready.

## Everyday commands

| Task | Command |
|---|---|
| Install / update the environment | `uv sync` |
| Add a runtime dependency | `uv add <package>` |
| Add a dev tool | `uv add --dev <package>` |
| Format | `uv run ruff format` |
| Lint | `uv run ruff check` (`--fix` to apply fixes) |
| Type-check (strict) | `uv run pyright` |
| Unit tests | `uv run pytest` (pytest + pytest-asyncio) |
| Initialize Qdrant and verify stores | `uv run busmora-ai-qdrant-init` |
| Integration tests (stack running) | `uv run pytest -m integration` |
| Regenerate contracts | `uv run python scripts/export_contracts.py` |
| Check contracts are current | `uv run python scripts/export_contracts.py --check` |
| Git hooks (optional) | `uvx pre-commit install` |

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the same checks, the
integration tests against the compose stack, and builds all five role images.

## Configuration

Settings are typed per role in [`config/settings.py`](src/busmora_ai/config/settings.py)
and validated at startup; a missing or invalid value stops the process. Variables use
the prefix `BUSMORA_AI_` and `__` for nesting (`BUSMORA_AI_POSTGRES__DSN`). Each role
declares only the stores it may use, so `ai-crawl` cannot be given database settings.

Locally, values come from `.env` (git-ignored). In real environments they come from
the secrets store (OD-5), never from a committed file.

## Layout

```
packages/busmora-ai-contracts/   Published contract: app/workflow names, queues, payload models
src/busmora_ai/
  main_*.py         composition roots, one per role
  bootstrap/        event loop and worker runtime (wiring only)
  entrypoints/      FastAPI routes and DBOS workflows; no domain logic
  application/      use cases and the ports they declare (e.g. LLMPort)
  adapters/         implementations of ports: stores, LiteLLM
  config/           typed settings per role
  observability/    structured logging with redaction
contracts/          generated JSON Schemas + OpenAPI (committed, checked in CI)
deploy/             Dockerfile (5 targets), dev compose stack, dev SQL bootstrap
scripts/            contract export and drift check
docs/adr/           decisions specific to this repository
tests/              unit, architecture and integration tests
```

`domain/` (graph, retrieval, content rules) is added with the first feature. The
dependency rule is enforced by `tests/architecture/test_import_boundaries.py`:
`application` and `domain` never import adapters or entrypoints, `entrypoints` never
import adapters, and each SDK (litellm, scrapling, psycopg, boto3, …) is imported only
by its own adapter.

## Contracts with other repositories

busmora-ai owns and publishes its contracts
([ADR 0002](docs/adr/0002-contracts-owned-and-published-by-busmora-ai.md)):

- `contracts/dbos/manifest.json`: DBOS applications, queues and workflow names.
- `contracts/dbos/<workflow>/input.json` and `output.json`: portable JSON Schema for each payload.
- `contracts/ai-http/openapi.json`: the internal HTTP API.

To release a version: bump `version` in `packages/busmora-ai-contracts/pyproject.toml`,
regenerate, merge, then tag `contracts-vX.Y.Z`. Changes must be additive; see the
package [README](packages/busmora-ai-contracts/README.md).

`ai.run_agent_step` is a step loop whose output is `continue | needs_crawl |
needs_clarification | completed`; the busmora-api workflow orchestrates crawling and
clarification ([ADR 0003](docs/adr/0003-run-agent-step-step-loop-contract.md)).

## Local database

busmora-api owns all migrations. Until its migrations exist, the compose Postgres runs
[`deploy/dev-init.sql`](deploy/dev-init.sql) on first start: a read-only `busmora_ai`
role, the `ai_runtime` schema and stand-in `brain_read` views with workspace
row-level security ([ADR 0007](docs/adr/0007-dev-database-bootstrap.md)). Their
columns are provisional. Re-create the database with
`docker compose -f deploy/docker-compose.dev.yml down -v`.

## Docker images

```bash
docker build -f deploy/Dockerfile --target ai-http  -t busmora-ai-http  .
docker build -f deploy/Dockerfile --target ai-agent -t busmora-ai-agent .
docker build -f deploy/Dockerfile --target ai-crawl -t busmora-ai-crawl .
```

Images run as a non-root user and install only from `uv.lock`. Only `ai-http` exposes
port 8100; worker images use process healthchecks and expose no HTTP health ports.

## Git workflow

- `main` is protected; work on short-lived branches and merge by pull request with one
  reviewer (Definition of Done item 6), squash-merged.
- Conventional commit messages (`feat(agent): …`, `fix(crawl): …`, `docs(adr): …`).
- Commit `uv.lock` and regenerated `contracts/` with the change that caused them.

## Windows notes

- Line endings are normalized to LF by `.gitattributes`.
- psycopg's async driver needs the selector event loop on Windows; the entrypoints and
  tests select it automatically ([ADR 0004](docs/adr/0004-psycopg-3-single-postgres-driver.md)).
