# busmora-ai-contracts

The canonical, versioned JSON contract for DBOS workflows served by `busmora-ai`:
application and queue names, workflow names, and input/output models.

- **Python consumers** depend on this package by Git tag (`contracts-vX.Y.Z`).
- **TypeScript consumers** (`busmora-api`) use the JSON Schemas and
  `manifest.json` exported to `contracts/dbos/` at the same tag. Generate TS types
  from the schemas and validate payloads at runtime with Ajv.

Rules (see `docs/adr/0002` and `docs/adr/0003`):

1. Changes are **additive only**: new optional fields, new variants, new workflows.
   Never remove or retype a field in place; publish `..._v2` next to the old one.
2. Models ignore unknown fields, so an older worker keeps accepting payloads from a
   newer caller.
3. Never hand-edit `contracts/`; regenerate with `uv run python scripts/export_contracts.py`.
