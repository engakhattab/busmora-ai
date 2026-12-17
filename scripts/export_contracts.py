"""Export the published contracts into ``contracts/``, or check they are up to date.

    uv run python scripts/export_contracts.py           # regenerate
    uv run python scripts/export_contracts.py --check   # fail on drift (CI)

Outputs (committed; never edit by hand):
    contracts/dbos/manifest.json                DBOS applications, queues and workflows
    contracts/dbos/<workflow>/input.json        JSON Schema of the workflow input
    contracts/dbos/<workflow>/output.json       JSON Schema of the workflow output
    contracts/ai-http/openapi.json              OpenAPI of the internal ai-http service
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from busmora_ai.application.ports.auth import ServiceTokenClaims
from busmora_ai.entrypoints.http.app import create_http_app
from busmora_ai_contracts import WORKFLOWS
from busmora_ai_contracts import __version__ as contracts_version
from busmora_ai_contracts.stub import StubRunSnapshot, StubStreamEvent

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = ROOT / "contracts"


class _ContractExportServiceJwt:
    """Schema export builds the app but never verifies a token."""

    def verify(self, token: str) -> ServiceTokenClaims:
        raise AssertionError("contract export does not verify service tokens")


def _render(document: Any) -> str:
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _schema(model: Any, title: str) -> dict[str, Any]:
    schema = TypeAdapter(model).json_schema(mode="serialization")
    schema.setdefault("title", title)
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    # Pydantic's model validators are not otherwise represented in JSON Schema.
    for subschema in (schema, *schema.get("$defs", {}).values()):
        if "error" in subschema.get("properties", {}) and "status" in subschema.get(
            "properties", {}
        ):
            subschema.setdefault("allOf", []).append(
                {
                    "if": {"properties": {"status": {"const": "failed"}}, "required": ["status"]},
                    "then": {"required": ["error"], "properties": {"error": {"type": "object"}}},
                }
            )
    if model is StubStreamEvent:
        for event, field in [("reset", "snapshot"), ("error", "error")]:
            schema.setdefault("allOf", []).append(
                {
                    "if": {"properties": {"event": {"const": event}}, "required": ["event"]},
                    "then": {"required": [field], "properties": {field: {"type": "object"}}},
                }
            )
    return schema


def build_artifacts() -> dict[Path, str]:
    """Every generated file, keyed by its path relative to ``contracts/``."""
    files: dict[Path, str] = {}
    workflows: list[dict[str, Any]] = []

    for spec in WORKFLOWS:
        stem = spec.name.value
        input_file = Path("dbos") / stem / "input.json"
        output_file = Path("dbos") / stem / "output.json"
        files[input_file] = _render(_schema(spec.input_type, f"{stem} input"))
        files[output_file] = _render(_schema(spec.output_type, f"{stem} output"))
        workflows.append(
            {
                "name": stem,
                "application_name": spec.application_name.value,
                "queue_name": spec.queue_name,
                "status": spec.status,
                "input_schema": input_file.relative_to("dbos").as_posix(),
                "output_schema": output_file.relative_to("dbos").as_posix(),
                "recommended": {
                    "serialization": "portable-json",
                },
            }
        )

    files[Path("dbos") / "manifest.json"] = _render(
        {
            "contracts_version": contracts_version,
            "workflows": workflows,
        }
    )

    app = create_http_app(
        probes=(),
        timeout_seconds=1.0,
        service_jwt=_ContractExportServiceJwt(),
        include_stub_routes=True,
    )
    files[Path("ai-http") / "openapi.json"] = _render(app.openapi())
    for model in (StubStreamEvent, StubRunSnapshot):
        files[Path("events") / f"{model.__name__}.json"] = _render(_schema(model, model.__name__))
    return files


def _existing_files() -> set[Path]:
    if not CONTRACTS_DIR.exists():
        return set()
    return {
        path.relative_to(CONTRACTS_DIR)
        for path in CONTRACTS_DIR.rglob("*")
        if path.is_file() and path.name != "README.md"
    }


def check(expected: dict[Path, str]) -> list[str]:
    problems: list[str] = []
    for relative, content in sorted(expected.items()):
        path = CONTRACTS_DIR / relative
        if not path.exists():
            problems.append(f"missing: contracts/{relative.as_posix()}")
        elif path.read_text(encoding="utf-8") != content:
            problems.append(f"out of date: contracts/{relative.as_posix()}")
    problems.extend(
        f"unexpected: contracts/{extra.as_posix()}"
        for extra in sorted(_existing_files() - expected.keys())
    )
    return problems


def write(expected: dict[Path, str]) -> None:
    for extra in _existing_files() - expected.keys():
        (CONTRACTS_DIR / extra).unlink()
    for relative, content in expected.items():
        path = CONTRACTS_DIR / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--check", action="store_true", help="fail if contracts/ is stale")
    args = parser.parse_args()

    expected = build_artifacts()
    if args.check:
        problems = check(expected)
        if problems:
            print("Contract drift detected. Run: uv run python scripts/export_contracts.py")
            for problem in problems:
                print(f"  - {problem}")
            return 1
        print(f"contracts/ is up to date ({len(expected)} files).")
        return 0

    write(expected)
    print(f"Wrote {len(expected)} files to contracts/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
