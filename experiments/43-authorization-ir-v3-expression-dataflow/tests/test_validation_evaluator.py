from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


EXP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP_DIR / "tools"))
SPEC = importlib.util.spec_from_file_location("evaluate_validation", EXP_DIR / "tools/evaluate_validation.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def fixture_ir() -> dict:
    return {
        "states": [{"name": "owners", "type": "mapping(address => bool)", "source_ref": "S1:L1"}],
        "frames": [{
            "name": "C.act(address)",
            "contract": "C",
            "source_ref": "S1:L2-L8",
            "external_entry": True,
            "modifier_applications": [{"name": "onlyOwner()", "body_gate": "conditional"}],
            "records": [{
                "kind": "CALL",
                "target": "T.move(address)",
                "source_ref": "S1:L5",
                "statement": "target.move(receiver);",
                "bindings": [{"position": 0, "formal": "to", "actual": "receiver"}],
            }],
        }],
    }


def test_positive_and_negative_queries() -> None:
    ir = fixture_ir()
    frame = {"name": "C.act(address)", "source_ref_prefix": "S1:"}
    assert MODULE.evaluate_requirement(ir, {"type": "frame", "frame_match": frame})[0]
    assert MODULE.evaluate_requirement(ir, {
        "type": "binding",
        "frame_match": frame,
        "call": {"kind": "CALL", "target_contains": "move"},
        "binding": {"position": 0, "actual": "receiver"},
    })[0]
    assert MODULE.evaluate_requirement(ir, {
        "type": "absence_record",
        "frame_match": frame,
        "match": {"kind": "CHECK"},
    })[0]
    assert MODULE.evaluate_requirement(ir, {
        "type": "state",
        "match": {"name": "owners", "type_contains": "mapping"},
    })[0]


def test_frame_selection_must_be_unique() -> None:
    ir = fixture_ir()
    ir["frames"].append(dict(ir["frames"][0]))
    passed, evidence = MODULE.evaluate_requirement(ir, {
        "type": "frame",
        "frame_match": {"name": "C.act(address)"},
    })
    assert not passed
    assert "found 2" in evidence
