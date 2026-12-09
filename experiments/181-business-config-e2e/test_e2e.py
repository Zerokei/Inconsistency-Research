import pytest
import e2e
from score_business import score


def test_only_supplied_source_lines_can_support_a_decision():
    packet = {"documents": [{"lines": ["12 function set() public {}"]}]}
    answer = dict.fromkeys(e2e.FIELDS, "sample")
    answer.update(verdict="refuted", source_lines=[12])
    receipt = {"status": "completed", "answer": answer}
    assert e2e.classify(receipt, packet)["verdict"] == "refuted"
    answer["source_lines"] = [88]
    assert e2e.classify(receipt, packet)["status"] == "invalid_answer"
    assert e2e.classify({"status": "incomplete"}, packet) == {"status": "incomplete"}


def test_missing_and_unresolved_are_distinct_and_targets_stay_in_denominator():
    inv = [{"source": "a", "entry": "f", "key": "1"}, {"source": "b", "entry": "g", "key": "2"}]
    targets = {"A": ("a", "f"), "B": ("b", "g")}
    results = {"1": {"status": "completed", "verdict": "confirmed"},
               "2": {"status": "completed", "verdict": "unresolved"}}
    with pytest.raises(ValueError, match="root review"):
        score(targets, inv, results, {})
    correct = {"1": {"class": "TP", "finding": "A", "reason": "matched"}}
    scored = score(targets, inv, results, correct)
    assert (scored["recall"], scored["FN"], scored["precision"]) == (0.5, 1, 1)
    with pytest.raises(ValueError, match="registered entry"):
        score(targets, inv, results, {"1": {**correct["1"], "finding": "B"}})
    with pytest.raises(ValueError, match="Missing"):
        score(targets, inv, {"1": results["1"]}, correct)
