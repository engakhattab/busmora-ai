"""Check additive compatibility of DBOS and event JSON Schemas against a base ref or directory.

Enforces SYS §6.5 / ADR-0002:
- Existing workflows in ``contracts/dbos/manifest.json`` cannot be removed,
  reassigned to a different application/queue, or downgraded from ``available``.
- Existing JSON Schema properties cannot be removed or retyped.
- Newly added fields or existing optional fields cannot become required.
- Existing event schemas in ``contracts/events/`` cannot be removed.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = ROOT / "contracts"


def _load_dir(directory: Path) -> dict[str, Any]:
    return {
        path.relative_to(directory).as_posix(): json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(directory.rglob("*.json"))
        if path.is_file()
    }


def _load_git_ref(ref: str, prefix: str = "contracts") -> dict[str, Any]:
    if not ref or ref.startswith("-"):
        raise ValueError(f"Invalid git ref: {ref!r}")
    git_bin = shutil.which("git")
    if git_bin is None:
        raise FileNotFoundError("git executable not found on PATH")
    listing = subprocess.run(  # noqa: S603
        [git_bin, "-C", str(ROOT), "ls-tree", "-r", "--name-only", ref, prefix],
        check=True,
        capture_output=True,
        text=True,
    )
    docs: dict[str, Any] = {}
    for line in listing.stdout.splitlines():
        if not line.endswith(".json"):
            continue
        blob = subprocess.run(  # noqa: S603
            [git_bin, "-C", str(ROOT), "show", f"{ref}:{line}"],
            check=True,
            capture_output=True,
            text=True,
        )
        rel = Path(line).relative_to(prefix).as_posix()
        docs[rel] = json.loads(blob.stdout)
    return docs


def _resolve_ref(schema: dict[str, Any], root: dict[str, Any]) -> dict[str, Any]:
    seen: set[str] = set()
    current = schema
    defs_raw = root.get("$defs")
    defs = cast(dict[str, Any], defs_raw) if isinstance(defs_raw, dict) else {}
    while isinstance(current.get("$ref"), str):
        ref = cast(str, current["$ref"])
        if not ref.startswith("#/$defs/") or ref in seen:
            break
        seen.add(ref)
        target = defs.get(ref.removeprefix("#/$defs/"))
        if not isinstance(target, dict):
            break
        current = cast(dict[str, Any], target)
    return current


def _branches(schema: dict[str, Any], root: dict[str, Any]) -> list[dict[str, Any]]:
    resolved = _resolve_ref(schema, root)
    if "anyOf" in resolved:
        items: list[dict[str, Any]] = []
        for option in resolved["anyOf"]:
            items.extend(_branches(option, root))
        return items
    return [resolved]


def _branch_compatible(
    base: dict[str, Any],
    base_root: dict[str, Any],
    current: dict[str, Any],
    current_root: dict[str, Any],
    path: str,
    visited: set[tuple[str, str]],
) -> list[str]:
    b_type = base.get("type")
    c_type = current.get("type")
    if b_type is not None and c_type != b_type and not (b_type == "integer" and c_type == "number"):
        return [f"{path}: type changed from {b_type!r} to {c_type!r}"]
    if "const" in base and current.get("const") != base["const"]:
        return [f"{path}: const changed from {base['const']!r} to {current.get('const')!r}"]
    if "enum" in base:
        b_enum = cast(list[Any], base["enum"])
        c_enum_raw = current.get("enum")
        if not isinstance(c_enum_raw, list):
            return [f"{path}: enum values {b_enum!r} narrowed to {c_enum_raw!r}"]
        c_enum = cast(list[Any], c_enum_raw)
        if not set(b_enum).issubset(set(c_enum)):
            return [f"{path}: enum values {b_enum!r} narrowed to {c_enum!r}"]
    if "format" in base and current.get("format") != base["format"]:
        return [f"{path}: format changed from {base['format']!r} to {current.get('format')!r}"]

    errors: list[str] = []
    if "properties" in base or "properties" in current:
        b_props = base.get("properties", {})
        c_props = current.get("properties", {})
        b_req = set(base.get("required", []))
        c_req = set(current.get("required", []))
        for added_req in sorted(c_req - b_req):
            errors.append(f"{path}.{added_req}: new required field violates additive evolution")
        for prop_name, prop_schema in b_props.items():
            if prop_name not in c_props:
                errors.append(f"{path}.{prop_name}: property removed")
            else:
                errors.extend(
                    _check_node(
                        prop_schema,
                        base_root,
                        c_props[prop_name],
                        current_root,
                        f"{path}.{prop_name}",
                        visited,
                    )
                )
        if (
            base.get("additionalProperties") is not False
            and current.get("additionalProperties") is False
        ):
            errors.append(f"{path}: additionalProperties narrowed to false")

    if "items" in base and "items" in current:
        errors.extend(
            _check_node(
                base["items"],
                base_root,
                current["items"],
                current_root,
                f"{path}[]",
                visited,
            )
        )
    elif "items" in base and "items" not in current:
        errors.append(f"{path}[]: array items schema removed")

    b_disc_raw = base.get("discriminator")
    c_disc_raw = current.get("discriminator")
    if isinstance(b_disc_raw, dict):
        b_disc = cast(dict[str, Any], b_disc_raw)
        b_mapping_raw = b_disc.get("mapping")
        if isinstance(b_mapping_raw, dict):
            b_map = set(cast(dict[str, Any], b_mapping_raw))
            c_mapping_raw = (
                cast(dict[str, Any], c_disc_raw).get("mapping")
                if isinstance(c_disc_raw, dict)
                else None
            )
            c_map = (
                set(cast(dict[str, Any], c_mapping_raw))
                if isinstance(c_mapping_raw, dict)
                else set[str]()
            )
            missing_variants = sorted(b_map - c_map)
            if missing_variants:
                errors.append(f"{path}: discriminator variants removed: {missing_variants}")

    return errors


def _check_node(
    base: dict[str, Any],
    base_root: dict[str, Any],
    current: dict[str, Any],
    current_root: dict[str, Any],
    path: str,
    visited: set[tuple[str, str]],
) -> list[str]:
    key: tuple[str, str] = (str(base.get("$ref", "")), str(current.get("$ref", "")))
    if key != ("", "") and key in visited:
        return []
    next_visited: set[tuple[str, str]] = visited | ({key} if key != ("", "") else set())

    b_branches = _branches(base, base_root)
    c_branches = _branches(current, current_root)
    errors: list[str] = []
    for b_branch in b_branches:
        branch_errors = [
            _branch_compatible(b_branch, base_root, c_branch, current_root, path, next_visited)
            for c_branch in c_branches
        ]
        if all(errs for errs in branch_errors):
            errors.extend(branch_errors[0])
    return errors


def check_contracts_compatibility(
    base_docs: dict[str, Any], current_docs: dict[str, Any]
) -> list[str]:
    """Compare ``current_docs`` against ``base_docs`` and return any breaking changes."""
    errors: list[str] = []

    base_manifest = base_docs.get("dbos/manifest.json")
    current_manifest = current_docs.get("dbos/manifest.json")
    if base_manifest is not None:
        if current_manifest is None:
            return ["dbos/manifest.json: removed"]
        curr_by_name = {wf["name"]: wf for wf in current_manifest.get("workflows", [])}
        for b_wf in base_manifest.get("workflows", []):
            name = b_wf["name"]
            c_wf = curr_by_name.get(name)
            if c_wf is None:
                errors.append(f"dbos/manifest.json: workflow {name!r} removed")
                continue
            for field in ("application_name", "queue_name"):
                if c_wf.get(field) != b_wf.get(field):
                    errors.append(
                        f"dbos/manifest.json ({name}): {field} changed from "
                        f"{b_wf.get(field)!r} to {c_wf.get(field)!r}"
                    )
            if b_wf.get("status") == "available" and c_wf.get("status") != "available":
                errors.append(f"dbos/manifest.json ({name}): available workflow downgraded")
            for role_key in ("input_schema", "output_schema"):
                b_rel = f"dbos/{b_wf[role_key]}"
                c_rel = f"dbos/{c_wf[role_key]}"
                b_schema = base_docs.get(b_rel)
                c_schema = current_docs.get(c_rel)
                if b_schema is None or c_schema is None:
                    errors.append(f"{name} ({role_key}): missing schema ({b_rel} -> {c_rel})")
                else:
                    errors.extend(
                        _check_node(
                            b_schema,
                            b_schema,
                            c_schema,
                            c_schema,
                            f"{name}.{role_key}",
                            set(),
                        )
                    )

    for rel, b_schema in sorted(base_docs.items()):
        if not rel.startswith("events/"):
            continue
        c_schema = current_docs.get(rel)
        if c_schema is None:
            errors.append(f"{rel}: event schema removed")
        else:
            errors.extend(_check_node(b_schema, b_schema, c_schema, c_schema, rel, set()))

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check additive compatibility of DBOS/event schemas"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--base-ref", help="Git ref to compare contracts/ against")
    source.add_argument("--base-dir", type=Path, help="Directory with baseline contract JSONs")
    parser.add_argument(
        "--current-dir",
        type=Path,
        default=CONTRACTS_DIR,
        help="Current contracts directory (defaults to contracts/)",
    )
    args = parser.parse_args()

    base_docs = _load_git_ref(args.base_ref) if args.base_ref else _load_dir(args.base_dir)
    current_docs = _load_dir(args.current_dir)
    problems = check_contracts_compatibility(base_docs, current_docs)
    if problems:
        print("Breaking contract changes detected:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("DBOS and event schemas are additively compatible.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
