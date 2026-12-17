# contracts/

Generated, committed artifacts that other repositories consume at a Git tag
(`contracts-vX.Y.Z`). **Do not edit by hand.** Regenerate with:

```bash
uv run python scripts/export_contracts.py
```

CI runs the same script with `--check` and fails if these files are stale.

| Path | Consumer | Use |
|---|---|---|
| `dbos/manifest.json` | busmora-api and busmora-ai workers | DBOS application, queue and workflow names |
| `dbos/<workflow>/input.json`, `dbos/<workflow>/output.json` | API and Python workflow apps | Portable JSON Schema for workflow arguments and results |
| `ai-http/openapi.json` | busmora-api `ai-gateway` | Generate the typed `ai-http` client |
| `events/*.json` | API SSE gateway | Validate progress events and reset snapshots |

Workflows marked `"status": "planned"` have a published contract but no worker
registers them yet.

## T06 stub progress stream (Redis)

`ai.stub_step` writes one ordered event per progress change. A single
`MULTI`/`EXEC` transaction appends to the stream and refreshes the companion
snapshot hash, so `api-http` can replay SSE events and recover from a trimmed
cursor without a second read race. Both keys are workspace-scoped (SYS §9.8):

| Key | Command | Contents |
|---|---|---|
| `<workspace_id>:stub:<run_id>:stream` | `XADD ... MAXLEN ~ 1000` | Field `event` holds a `StubStreamEvent.v1` JSON document; the stable SSE `id` is its `event_id` (`<run_id>.<sequence>`). Redis's physical entry ID stays internal. |
| `<workspace_id>:stub:<run_id>:state` | `HSET` | `run_id`, `status`, `event_id`, `sequence`, `occurred_at`, `result_summary`, `error` (JSON or empty). |

When the requested `Last-Event-ID` is older than the retained stream,
`api-http` emits `reset` whose `snapshot` is the state hash (or PostgreSQL
fallback after the Redis keys expire: 1h active safety TTL, 5m post-completion
replay TTL). `sequence` only increases, so replayed events can be
de-duplicated. The stream never carries secrets: only the sanitized error
envelope and user-safe status text.

Each stub stage has a fixed sequence number, so DBOS recovery can skip completed
checkpoints without resetting an in-memory counter. The writer watches the state
hash before `MULTI`/`EXEC`: re-emitting a committed stage is a no-op. This covers a
crash after Redis commits but before DBOS checkpoints the step.
