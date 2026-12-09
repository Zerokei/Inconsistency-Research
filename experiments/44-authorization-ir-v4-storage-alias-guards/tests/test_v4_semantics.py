from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


EXP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP_DIR / "tools"))
SPEC = importlib.util.spec_from_file_location("build_ir_v4", EXP_DIR / "tools/build_ir_v4.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class Source:
    def region(self, start: int, end: int) -> str:
        return "Thing storage item = items[id];\nitem.owner = actor;"


def test_storage_alias_member_assignment_becomes_write() -> None:
    frame = {
        "source_ref": "S1:L1-L2",
        "parameters": [{"name": "actor", "type": "address"}],
        "records": [{
            "kind": "BIND",
            "source_ref": "S1:L2",
            "statement": "item.owner = actor;",
            "principal_refs": ["actor"],
        }],
    }
    values = MODULE.storage_alias_writes(frame, Source())
    assert len(values) == 1
    assert values[0]["target"] == "item.owner"
    assert values[0]["effect_kind"] == "storage_alias_lvalue_write"
    assert values[0]["principal_refs"] == ["actor"]


def test_inline_throw_is_reverting_guard() -> None:
    record = {
        "kind": "CHECK",
        "enforcement": "branch_only",
        "branch_body": "modifier gate { if (count > 0) throw; _; }",
        "on_true": "branch_body",
        "on_false": "fallthrough",
        "continuation_condition": "control_flow_dependent",
    }
    assert MODULE.normalize_legacy_terminator(record)
    assert record["enforcement"] == "reverting_guard"
    assert record["on_true"] == "revert"


def test_non_terminating_branch_is_unchanged() -> None:
    record = {
        "kind": "CHECK",
        "enforcement": "branch_only",
        "branch_body": "if (ready) emit Ready();",
    }
    assert not MODULE.normalize_legacy_terminator(record)
