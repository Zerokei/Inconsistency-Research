from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


EXP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP_DIR / "tools"))
SPEC = importlib.util.spec_from_file_location("evaluate_regression", EXP_DIR / "tools/evaluate_regression.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def test_duplicate_frames_are_queried_as_one_source_relation() -> None:
    frame = {
        "name": "C.guard()",
        "source_ref": "S1:L1-L3",
        "modifier_applications": [],
        "records": [{"kind": "CHECK", "condition": "allowed[x]", "source_ref": "S1:L2"}],
    }
    ir = {"states": [], "frames": [dict(frame, id="a"), dict(frame, id="b")]}
    requirement = {
        "type": "record",
        "frame_match": {"name": "C.guard()"},
        "match": {"kind": "CHECK", "condition_contains": "allowed"},
    }
    assert MODULE.evaluate_requirement(ir, requirement)[0]


def test_absence_must_hold_across_all_duplicate_frames() -> None:
    ir = {
        "states": [],
        "frames": [
            {"name": "C.f()", "source_ref": "S1:L1", "modifier_applications": [], "records": []},
            {"name": "C.f()", "source_ref": "S1:L1", "modifier_applications": [], "records": [{"kind": "WRITE", "source_ref": "S1:L1"}]},
        ],
    }
    requirement = {"type": "absence_record", "frame_match": {"name": "C.f()"}, "match": {"kind": "WRITE"}}
    assert not MODULE.evaluate_requirement(ir, requirement)[0]
