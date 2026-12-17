import copy
import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_contracts_compat.py"
CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_contracts_compat", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_current_contracts_are_compatible_with_head() -> None:
    script = _load_script()
    base = script._load_git_ref("HEAD")
    current = script._load_dir(CONTRACTS_DIR)

    assert script.check_contracts_compatibility(base, current) == []


def test_adding_an_optional_field_passes() -> None:
    script = _load_script()
    current = script._load_dir(CONTRACTS_DIR)
    updated: dict[str, Any] = copy.deepcopy(current)
    updated["dbos/workers.stub_run/input.json"]["properties"]["note"] = {"type": "string"}

    assert script.check_contracts_compatibility(current, updated) == []


def test_removing_or_retyping_or_requiring_a_field_fails() -> None:
    script = _load_script()
    base = script._load_dir(CONTRACTS_DIR)

    removed = copy.deepcopy(base)
    removed["dbos/workers.stub_run/input.json"]["properties"].pop("trace_id")
    assert any("removed" in msg for msg in script.check_contracts_compatibility(base, removed))

    retyped = copy.deepcopy(base)
    retyped["dbos/workers.stub_run/input.json"]["properties"]["sleep_seconds"]["type"] = "string"
    assert any("type changed" in msg for msg in script.check_contracts_compatibility(base, retyped))

    required = copy.deepcopy(base)
    required["dbos/workers.stub_run/input.json"]["properties"]["note"] = {"type": "string"}
    required["dbos/workers.stub_run/input.json"]["required"].append("note")
    assert any(
        "new required field" in msg for msg in script.check_contracts_compatibility(base, required)
    )

    queue_changed = copy.deepcopy(base)
    queue_changed["dbos/manifest.json"]["workflows"][0]["queue_name"] = "other"
    assert any(
        "queue_name changed" in msg
        for msg in script.check_contracts_compatibility(base, queue_changed)
    )
