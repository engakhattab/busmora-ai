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
| `dbos/*.input.json`, `dbos/*.output.json` | API and Python workflow apps | Portable JSON Schema for workflow arguments and results |
| `ai-http/openapi.json` | busmora-api `ai-gateway` | Generate the typed `ai-http` client |

Workflows marked `"status": "planned"` have a published contract but no worker
registers them yet.
