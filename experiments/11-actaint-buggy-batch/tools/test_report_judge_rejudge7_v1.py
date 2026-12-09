from copy import deepcopy
from pathlib import Path

import report_judge_rejudge7_v1 as report
from test_judge_rules_v1 import bundle, synthetic_ask


def entry():
    return {"review_id": "R-test", "case_id": "case-neutral", "sample_id": "sample-neutral",
            "project": "Synthetic", "reasons": ["operational_or_evidence_review"],
            "errors": [{"stage": "align", "message": "historical failure"}],
            "possible_tp": [], "unresolved_findings": [], "matching_disagreements": []}


def test_success_removes_active_failure_without_erasing_original_or_promoting_candidate():
    original = entry(); frozen = deepcopy(original)
    result = report.retry.rules.evaluate(bundle(), synthetic_ask)
    result["execution"] = {"superseded_errors": deepcopy(original["errors"])}
    updated, queues, operational = report.merge_entry(original, result, Path("new-result.json"))
    assert original == frozen and original["errors"]
    assert updated["errors"] == [] and operational is False
    assert updated["reasons"] == ["potential_new_tp"]
    assert len(queues["possible_tp"]) == 1 and not queues["fp"]
    assert result["summary"]["extra_tp"] == 0


def test_new_failure_is_retained_and_not_counted_as_fp():
    def ask(stage, payload):
        if stage == "screen":
            raise RuntimeError("new failure")
        return synthetic_ask(stage, payload)
    result = report.retry.rules.evaluate(bundle(), ask)
    updated, queues, operational = report.merge_entry(entry(), result, Path("new-result.json"))
    assert operational and updated["errors"][0]["message"] == "new failure"
    assert updated["reasons"] == ["operational_or_evidence_review"]
    assert not queues["fp"] and not queues["possible_tp"]


def test_judge_fp_closes_pipeline_without_claiming_human_confirmation():
    def ask(stage, payload):
        response = synthetic_ask(stage, payload)
        if stage == "screen":
            response["decision"] = "fp"
        return response
    result = report.retry.rules.evaluate(bundle(), ask)
    updated, queues, operational = report.merge_entry(entry(), result, Path("new-result.json"))
    assert not updated["reasons"] and not operational
    assert len(queues["fp"]) == 1 and "human_review" not in queues["fp"][0]
