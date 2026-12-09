import pytest

from assessment import assess


def fixture():
    rows = {
        str(i): {"gt": gt, "complete": True, "entry_verdict": "confirmed" if gt else "refuted",
                 "control": "frozen" if 3 <= i < 6 else None, "usage": {}}
        for i, gt in enumerate([56, 57, 69] + [None] * 7)
    }
    review = {"strict": {str(i): {"matched": True} for i in range(3)},
              "025_evidence_ceiling": {"correct": True}}
    return rows, review


def test_wrong_root_match_cannot_pass():
    rows, review = fixture()
    assert assess(rows, review)["passed"]
    review["strict"]["0"]["matched"] = False
    assert not assess(rows, review)["passed"]


def test_passing_requires_evidence_ceiling_and_clean_controls():
    rows, review = fixture()
    review["025_evidence_ceiling"]["correct"] = False
    assert not assess(rows, review)["passed"]
    review["025_evidence_ceiling"]["correct"] = True
    rows["3"]["entry_verdict"] = "confirmed"
    assert not assess(rows, review)["passed"]


def test_missing_review_cannot_count_as_confirmed():
    rows, review = fixture()
    del review["strict"]["1"]
    with pytest.raises(ValueError):
        assess(rows, review)


def test_full_gate_uses_all_alerts_and_all_abstentions():
    rows = {}
    mechanisms = [17, 43, 43, 56, 57, 66, 69, 72]
    for i in range(126):
        rows[str(i)] = {"gt": mechanisms[i] if i < 8 else None, "complete": True,
                        "entry_verdict": "confirmed" if i < 16 else "unresolved" if i < 50 else "refuted",
                        "control": "legitimate" if i >= 69 else None, "usage": {}}
    review = {"strict": {str(i): {"matched": True} for i in range(8)},
              "025_evidence_ceiling": {"correct": True}}
    assert assess(rows, review, full=True)["passed"]
    rows["9"]["complete"] = False
    assert not assess(rows, review, full=True)["passed"]
    rows["9"]["complete"] = True
    rows["50"]["entry_verdict"] = "incomplete"
    assert not assess(rows, review, full=True)["passed"]
    rows["50"]["entry_verdict"] = "confirmed"
    assert not assess(rows, review, full=True)["passed"]


def test_extended_controls_cannot_bypass_original_development_gate():
    from assessment import ADDITIONAL_CONTROLS

    rows, review = fixture()
    for i in range(10,14):
        rows[str(i)] = {"gt": None, "complete": True, "entry_verdict": "refuted", "control": "control", "usage": {}}
    for i,k in enumerate(sorted(ADDITIONAL_CONTROLS)):
        rows[k] = {"gt": None, "complete": True, "entry_verdict": "refuted" if i < 4 else "unresolved",
                   "control": "control", "usage": {}}
    assert assess(rows, review)["passed"]
    rows["3"]["entry_verdict"] = "unresolved"
    assert not assess(rows, review)["passed"]
    rows["3"]["entry_verdict"] = "refuted"
    rows[sorted(ADDITIONAL_CONTROLS)[0]]["entry_verdict"] = "unresolved"
    assert not assess(rows, review)["passed"]
