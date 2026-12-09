"""Offline checks for pilot evaluation integrity; no model calls."""
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location("pilot_eval", Path(__file__).with_name("evaluate_pilot.py"))
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


@pytest.fixture
def prepared(tmp_path):
    audit_id = "Code4rena/test-audit"
    sample = tmp_path / "sample.json"
    sample.write_text(json.dumps({"audits": [{"audit_id": audit_id, "private_metric": 987654321}]}))
    dataset_root = tmp_path / "datasets"
    gt = dataset_root / audit_id / "ground_truth" / "ground_truth.md"
    gt.parent.mkdir(parents=True)
    gt.write_text("## 2. 漏洞函数讲解\n### 漏洞一（High，H1）：mint\nMissing owner check.\n"
                  "### 漏洞二（Medium，M1）：burn\nMissing holder check.\n## 3. End\n")
    baseline_root, raw_root = tmp_path / "baseline", tmp_path / "new"
    report_body = "Function mint lacks access control. Anyone can mint arbitrary supply."
    for model in pilot.MODELS:
        path = (raw_root if model == pilot.NEW_MODEL else baseline_root) / audit_id / f"{model}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<RUN FAILED: context overflow>" if model == "glm-5.1" else report_body)
    output_root = tmp_path / "output"
    args = SimpleNamespace(sample=sample, dataset_root=dataset_root, baseline_root=baseline_root,
                           raw_root=raw_root, output_root=output_root, seed=20261004)
    index = pilot.prepare(args)
    request = json.loads(Path(index["audits"][0]["request_path"]).read_text())
    reports = []
    for record in request["private_metadata"]["reports"]:
        if record["status"] != "ok":
            continue
        reports.append({
            "report_id": record["report_id"],
            "findings": [{"id": "F-1", "summary": "Unrestricted mint", "full_text": report_body}],
            "vulnerabilities": [
                {"vuln_id": vid, "lenient": {"detected": vid == "H1", "matched_finding_ids": ["F-1"] if vid == "H1" else [], "reasoning": "Located mint" if vid == "H1" else "Not mentioned"},
                 "strict": {"detected": False, "matched_finding_ids": [], "reasoning": "Mechanism not established"}}
                for vid in request["private_metadata"]["gt_ids"]],
        })
    return request, {"audit_id": audit_id, "reports": reports}, output_root


def test_prepare_blinds_names_and_excludes_run_failure(prepared):
    request, _, _ = prepared
    assert Path(request["output_path"]).is_absolute()
    assert len(request["output_schema"]["properties"]["reports"]["items"]["properties"]["report_id"]["enum"]) == 3
    assert all(model not in request["prompt"] for model in pilot.MODELS)
    assert "RUN FAILED" not in request["prompt"]
    assert "987654321" not in request["prompt"]
    assert "private_metadata" not in request["prompt"]


def test_ingest_preserves_failure_denominators_and_shared_finding_counts(prepared):
    request, response, output_root = prepared
    response_path = Path(request["output_path"])
    pilot.write_json(response_path, response)
    result = pilot.ingest(SimpleNamespace(requests=output_root / "requests/eval",
                                         responses=output_root / "responses/eval",
                                         output=output_root / "summary.json", allow_partial=False))
    assert result["complete"]
    assert len(result["per_audit"]) == 8
    rows = {(r["model"], r["rubric"]): r for r in result["rows"]}
    good = rows[pilot.NEW_MODEL, "lenient"]
    assert (good["recall_detected"], good["recall_total"], good["precision_matched"], good["precision_total"]) == (1, 2, 1, 1)
    assert rows[pilot.NEW_MODEL, "strict"]["unmatched_findings"] == 1
    failed = rows["glm-5.1", "lenient"]
    assert failed["recall_total"] == 2
    assert failed["completed_output_recall_total"] == 0
    assert failed["precision_micro_pct"] is None


@pytest.mark.parametrize("fault", ["missing_gt", "missing_report", "bad_finding_ref", "fabricated_excerpt", "false_with_match", "duplicate_gt", "integer_boolean"])
def test_rejects_incomplete_or_inconsistent_responses(prepared, fault):
    request, original, _ = prepared
    response = copy.deepcopy(original)
    report = response["reports"][0]
    if fault == "missing_gt":
        report["vulnerabilities"].pop()
    elif fault == "missing_report":
        response["reports"].pop()
    elif fault == "bad_finding_ref":
        report["vulnerabilities"][0]["lenient"]["matched_finding_ids"] = ["F-900"]
    elif fault == "fabricated_excerpt":
        report["findings"][0]["full_text"] = "This was never in the report."
    elif fault == "false_with_match":
        report["vulnerabilities"][0]["lenient"]["detected"] = False
    elif fault == "duplicate_gt":
        report["vulnerabilities"].append(report["vulnerabilities"][0])
    elif fault == "integer_boolean":
        report["vulnerabilities"][0]["lenient"]["detected"] = 1
    with pytest.raises(ValueError):
        pilot.validate_response(request, response)


def test_pending_judge_response_is_not_counted_as_model_failure(prepared):
    _, _, output_root = prepared
    args = SimpleNamespace(requests=output_root / "requests/eval", responses=output_root / "responses/eval",
                           output=output_root / "partial.json", allow_partial=False)
    with pytest.raises(ValueError, match="Missing 1 judge responses"):
        pilot.ingest(args)
    args.allow_partial = True
    partial = pilot.ingest(args)
    assert partial["evaluated_audits"] == 0
    assert partial["rows"] == []
    assert not partial["complete"]
