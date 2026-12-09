"""No-model protection checks for activating a derived recovery report."""
from copy import deepcopy
import json

import pytest

import report_scoped_recovery_v1 as report
from test_judge_scoped_screen_v1 import CASE


def test_preserve_good_findings_and_matching():
    parent = json.loads((CASE / "result.json").read_text())
    result = deepcopy(parent)
    result["findings"][17]["status"] = "fp"
    report.protected(parent, result, {"F-18"})
    result["findings"][0]["summary"] += " changed"
    with pytest.raises(ValueError, match="Completed finding changed"):
        report.protected(parent, result, {"F-18"})


def test_source_screen_cannot_resolve_alignment_or_create_extra_tp():
    parent = json.loads((CASE / "result.json").read_text())
    result = deepcopy(parent)
    result["alignment"][17]["relation"] = "unmatched"
    with pytest.raises(ValueError, match="Protected field changed: alignment"):
        report.protected(parent, result, {"F-18"})
    result = deepcopy(parent)
    result["findings"][17]["status"] = "extra_tp"
    with pytest.raises(ValueError, match="cannot confirm an extra TP"):
        report.protected(parent, result, {"F-18"})


def test_pointer_activation_preserves_unrelated_state_and_detects_race(tmp_path):
    exp = tmp_path / "experiments/11-actaint-buggy-batch"
    output = exp / "results/new"
    output.mkdir(parents=True)
    summary = {"aggregate": {"parent_review": str(exp / "results/old"),
        "pending_review": {"case_count": 38, "possible_tp_finding_count": 142,
                           "reason_case_counts": {"potential_new_tp": 38}}},
        "new_usage": {"cli_tasks_started_upper_bound": 19, "tokens_observed": 100}}
    report.view.write(output / "summary.json", summary)
    report.view.seal(output)
    manifest = {"budget": {"cap": 648}, "evaluation": {
        "latest_human_review": {"path": "results/old", "next_review_id": "R-007"},
        "human_review_history": [{"decision": "preserve"}]}}
    report.runner.write(exp / "manifest.json", manifest)
    pointer = report.activate(tmp_path, output)
    after = report.read(exp / "manifest.json")
    assert after["budget"] == manifest["budget"]
    assert after["evaluation"]["human_review_history"] == manifest["evaluation"]["human_review_history"]
    assert pointer["next_review_id"] == "R-007"
    assert pointer["path"] == "results/new/effective-review"
    with pytest.raises(ValueError, match="Current review changed"):
        report.activate(tmp_path, output)
