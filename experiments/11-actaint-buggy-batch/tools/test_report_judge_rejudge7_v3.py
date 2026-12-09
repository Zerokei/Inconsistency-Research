"""The final report keeps all seven cases and applies scope only after merging."""
from pathlib import Path

import judge_effective_review_v2 as view
import report_judge_rejudge7_v3 as finalizer
from test_judge_source_scope_v1 import fixture


def test_finalizer_reports_seven_cases_after_scope_projection(tmp_path, monkeypatch):
    result, plan = fixture()
    result["case_id"] = plan["case_id"] = "gro-h3"
    result["summary"]["strict_matching_final"] = True
    result["errors"][0]["stage"] = "screen"
    prepared, run, parent, pruning, output = [tmp_path / n for n in ("prepared", "run", "parent", "pruning", "output")]
    view.write(pruning / "plan.json", plan)
    view.write(pruning / "applied.json", {"event": {"sha256": plan["sha256"]}})
    view.write(run / "usage-ledger.json", {"cli_tasks_started": 90, "tokens_observed": 12345, "metas": []})

    def fake_previous(_prepared, _run, _parent, base):
        path = base / "cases/gro/result.json"
        view.write(path, result)
        entry = {"sample_id": "gro", "case_id": "gro-h3", "review_id": "R-037", "project": "Gro",
                 "result_path": str(path), "errors": result["errors"], "possible_tp": [],
                 "reasons": ["operational_or_evidence_review"], "matching_disagreements": []}
        view.write(base / "human-review.json", {"summary": {}, "cases": [entry]})
        view.write(base / "closed-reviews.json", {"cases": []})
        view.write(base / "possible_tp.json", {"findings": []})
        view.write(base / "fp.json", {"findings": []})
        view.write(base / "reference-metrics.json", {"tp": 52, "fn": 73, "references_not_final": 0})
        cases = [{"sample_id": "gro", "case_id": "gro-h3", "possible_tp": 0, "fp": 0,
                  "operational_issue_remaining": True, "current_error_count": 1}]
        cases += [{"sample_id": str(i), "case_id": str(i), "possible_tp": 1, "fp": 0,
                   "operational_issue_remaining": False, "current_error_count": 0} for i in range(6)]
        view.write(base / "updated-cases.json", {"cases": cases})
        view.seal(base)

    monkeypatch.setattr(finalizer.previous, "report", fake_previous)
    summary = finalizer.report(prepared, run, parent, pruning, output)
    effective = view.read(Path(summary["provenance"]["scope_projection"]) / "seven-case-effective-summary.json")
    assert effective["case_count"] == effective["completed"] == 7
    assert effective["still_incomplete"] == 0 and effective["possible_tp"] == 6
    assert effective["excluded_mock_findings"] == 1
    assert summary["reference_metrics"]["tp"] == 52
    assert summary["new_usage"]["tokens_observed"] == 12345
    view.verify(output)
