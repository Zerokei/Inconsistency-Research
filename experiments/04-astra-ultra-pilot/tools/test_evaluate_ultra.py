"""Offline integrity checks for three-way effort comparison; no model calls."""
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location("ultra_eval", Path(__file__).with_name("evaluate_ultra.py"))
high = importlib.util.module_from_spec(spec)
spec.loader.exec_module(high)


@pytest.fixture
def setup(tmp_path):
    ids = ["Code4rena/completed", "Code4rena/failed", "Code4rena/pending"]
    sample = tmp_path / "sample.json"
    sample.write_text(json.dumps({"audits": [{"audit_id": aid, "secret_old_score": 987654321} for aid in ids]}))
    args = SimpleNamespace(sample=sample, dataset_root=tmp_path / "datasets",
                           raw_root=tmp_path / "ultra", baseline_root=tmp_path / "medium", high_root=tmp_path / "high",
                           output_root=tmp_path / "output", seed=20261004)
    body = "Function mint lacks caller authorization. Anyone can mint."
    for aid in ids:
        gt = args.dataset_root / aid / "ground_truth/ground_truth.md"
        gt.parent.mkdir(parents=True)
        gt.write_text("## 2. 漏洞函数讲解\n### 漏洞一（High，H1）：mint\nMissing authorization.\n"
                      "### 漏洞二（Medium，M1）：burn\nMissing holder check.\n## 3. End\n")
        medium = args.baseline_root / aid / f"{high.MEDIUM_MODEL}.txt"
        medium.parent.mkdir(parents=True)
        medium.write_text(body)
        prior_high = args.high_root / aid / f"{high.HIGH_MODEL}.txt"
        prior_high.parent.mkdir(parents=True)
        prior_high.write_text(body)
        if aid != ids[2]:
            raw = args.raw_root / aid / f"{high.NEW_MODEL}.txt"
            raw.parent.mkdir(parents=True)
            raw.write_text(body if aid == ids[0] else "<RUN FAILED: terminal platform error>")
    index = high.prepare(args)
    requests = [json.loads(Path(entry["request_path"]).read_text()) for entry in index["audits"]]
    for request in requests:
        reports = []
        for item in request["private_metadata"]["reports"]:
            if item["status"] != "ok":
                continue
            reports.append({"report_id": item["report_id"],
                "findings": [{"id": "F-1", "summary": "Unrestricted mint", "full_text": body}],
                "vulnerabilities": [{"vuln_id": vid,
                    "lenient": {"detected": vid == "H1", "matched_finding_ids": ["F-1"] if vid == "H1" else [], "reasoning": "Explicit mint" if vid == "H1" else "Absent"},
                    "strict": {"detected": False, "matched_finding_ids": [], "reasoning": "No mechanism match"}}
                    for vid in request["private_metadata"]["gt_ids"]]})
        high.base.write_json(Path(request["output_path"]), {"audit_id": request["audit_id"], "reports": reports})
    ingest = SimpleNamespace(requests=args.output_root / "requests/eval",
        responses=args.output_root / "responses/eval", output=args.output_root / "summary.json",
        previous_summary=tmp_path / "old_summary.json", allow_partial=True)
    return args, index, requests, ingest


def test_shared_rubrics_fixed_medium_judge_and_anonymization(setup):
    _, index, requests, _ = setup
    assert len(index["audits"]) == 2
    assert index["pending_detection_audits"] == ["Code4rena/pending"]
    for request in requests:
        assert request["model"] == "gpt-6-astra"
        assert request["reasoning_effort"] == "medium"
        assert request["delegation_enabled"] is False
        assert request["instructions"] == high.base.ASTRA_PILOT_EVAL_INSTRUCTIONS
        for rubric in (high.base.EXTRACT_PROMPT, high.base.LENIENT_JUDGE_PROMPT, high.base.STRICT_JUDGE_PROMPT):
            assert rubric in request["prompt"]
        assert all(model not in request["prompt"] for model in high.MODELS)
        assert "RUN FAILED" not in request["prompt"]
        assert "987654321" not in request["prompt"]
    assert len(requests[0]["output_schema"]["properties"]["reports"]["items"]["properties"]["report_id"]["enum"]) == 3


def test_paired_failure_denominators_and_pending_are_distinct(setup):
    _, _, _, args = setup
    result = high.ingest(args)
    assert (result["requested_audits"], result["evaluated_audits"], result["complete"]) == (3, 2, False)
    assert result["pending_detection_audits"] == ["Code4rena/pending"]
    rows = {(r["model"], r["rubric"]): r for r in result["rows"]}
    medium, larger = rows[high.MEDIUM_MODEL, "lenient"], rows[high.NEW_MODEL, "lenient"]
    assert medium["recall_total"] == larger["recall_total"] == 4
    assert (medium["recall_detected"], larger["recall_detected"]) == (2, 1)
    assert larger["completed_outputs"] == 1
    assert larger["failed_or_unavailable_outputs"] == 1
    assert larger["precision_total"] == 1
    assert result["paired_deltas"][0]["ultra_minus_comparator_recall_pp"] == -25
    assert {r["comparator_model"] for r in result["paired_deltas"]} == {high.MEDIUM_MODEL, high.HIGH_MODEL}
    assert len(result["rows"]) == 6
    assert result["completed_triplet_audit_ids"] == ["Code4rena/completed"]
    assert all(r["recall_total"] == 2 for r in result["completed_triplet_rows"])
    assert result["completed_triplet_deltas"][0]["ultra_minus_comparator_detected"] == 0
    args.allow_partial = False
    with pytest.raises(ValueError, match="Pending 1 audits"):
        high.ingest(args)


@pytest.mark.parametrize("fault", ["missing_gt", "missing_report", "bad_ref", "fabricated_excerpt", "integer_boolean", "false_with_match"])
def test_rejects_invalid_responses(setup, fault):
    _, _, requests, args = setup
    path = Path(requests[0]["output_path"])
    response = json.loads(path.read_text())
    report = response["reports"][0]
    if fault == "missing_gt":
        report["vulnerabilities"].pop()
    elif fault == "missing_report":
        response["reports"].pop()
    elif fault == "bad_ref":
        report["vulnerabilities"][0]["lenient"]["matched_finding_ids"] = ["F-999"]
    elif fault == "fabricated_excerpt":
        report["findings"][0]["full_text"] = "Invented statement absent from original."
    elif fault == "integer_boolean":
        report["vulnerabilities"][0]["lenient"]["detected"] = 1
    else:
        report["vulnerabilities"][0]["lenient"]["detected"] = False
    high.base.write_json(path, response)
    with pytest.raises(ValueError):
        high.ingest(args)


@pytest.mark.parametrize("fault", ["gt", "successful_report", "failed_report", "prompt", "instructions", "judge_effort"])
def test_rejects_changed_evidence_or_judge(setup, fault):
    _, index, requests, args = setup
    request = requests[0]
    if fault == "gt":
        Path(request["private_metadata"]["ground_truth_path"]).write_text("changed GT")
    elif fault == "successful_report":
        Path(request["private_metadata"]["reports"][0]["path"]).write_text("changed report")
    elif fault == "failed_report":
        failed = next(r for r in requests[1]["private_metadata"]["reports"] if r["status"] == "run_failed")
        Path(failed["path"]).write_text("now a completed report")
    else:
        request[{"prompt": "prompt", "instructions": "instructions", "judge_effort": "reasoning_effort"}[fault]] = "changed"
        high.base.write_json(Path(index["audits"][0]["request_path"]), request)
    with pytest.raises(ValueError):
        high.ingest(args)


def test_medium_drift_separate_from_primary_scores(setup):
    _, _, requests, args = setup
    initial = high.ingest(args)
    old = {"per_audit": copy.deepcopy(initial["per_audit"]), "response_sources": initial["response_sources"]}
    prior = next(r for r in old["per_audit"] if r["model"] == high.MEDIUM_MODEL and r["rubric"] == "lenient")
    prior["gt_detected"] = 0
    prior["matched_findings"] = 0
    high.base.write_json(args.previous_summary, old)
    result = high.ingest(args)
    assert result["rows"] == initial["rows"]
    assert result["paired_deltas"] == initial["paired_deltas"]
    drift = result["previous_judge_drift"]
    assert drift["available"]
    assert sum(r["new_minus_old_detected"] for r in drift["per_audit_count_drift"]) == 1


def test_new_detection_preparation_preserves_existing_requests(setup):
    args, index, _, _ = setup
    first_bytes = Path(index["audits"][0]["request_path"]).read_bytes()
    second = high.prepare(args)
    assert second == index
    assert Path(index["audits"][0]["request_path"]).read_bytes() == first_bytes
    raw = args.raw_root / "Code4rena/pending" / f"{high.NEW_MODEL}.txt"
    raw.parent.mkdir(parents=True)
    raw.write_text("Successful new report.")
    ready = high.prepare(args)
    assert len(ready["audits"]) == 3
    assert ready["pending_detection_audits"] == []
    assert Path(index["audits"][0]["request_path"]).read_bytes() == first_bytes


def test_changed_existing_request_not_overwritten(setup):
    args, index, requests, _ = setup
    path = Path(requests[0]["private_metadata"]["reports"][0]["path"])
    path.write_text("Changed after preparing a request.")
    with pytest.raises(ValueError, match="existing request changed"):
        high.prepare(args)


def test_medium_cohort_requires_success(setup):
    args, _, _, _ = setup
    (args.baseline_root / "Code4rena/pending" / f"{high.MEDIUM_MODEL}.txt").write_text("<RUN FAILED: previous safeguard>")
    with pytest.raises(ValueError, match="successful Medium report"):
        high.prepare(args)


def test_terminal_metadata_without_text_is_failure_not_pending(setup):
    args, _, _, ingest_args = setup
    raw = args.raw_root / "Code4rena/pending" / f"{high.NEW_MODEL}.txt"
    meta_path = raw.with_suffix(".meta.json")
    meta_path.parent.mkdir(parents=True)
    meta_path.write_text(json.dumps({"status": "failed", "terminal_failure": True,
                                    "errors": ["platform refusal"]}))
    index = high.prepare(args)
    assert len(index["audits"]) == 3
    assert index["pending_detection_audits"] == []
    request = json.loads(Path(index["audits"][-1]["request_path"]).read_text())
    failed = next(r for r in request["private_metadata"]["reports"] if r["model"] == high.NEW_MODEL)
    assert failed["status"] == "run_failed"
    assert failed["metadata_sha256"] == high.base.digest(meta_path.read_text())
    response = {"audit_id": request["audit_id"], "reports": [{"report_id": record["report_id"], "findings": [],
        "vulnerabilities": [{"vuln_id": vid,
            **{rubric: {"detected": False, "matched_finding_ids": [], "reasoning": "Not detected"}
               for rubric in high.RUBRICS}} for vid in request["private_metadata"]["gt_ids"]]}
        for record in request["private_metadata"]["reports"] if record["status"] == "ok"]}
    high.base.write_json(Path(request["output_path"]), response)
    result = high.ingest(ingest_args)
    assert result["complete"]
    assert result["evaluated_audits"] == result["requested_audits"] == 3
    row = next(r for r in result["rows"] if r["model"] == high.NEW_MODEL and r["rubric"] == "lenient")
    assert (row["completed_outputs"], row["failed_or_unavailable_outputs"], row["recall_total"]) == (1, 2, 6)
    meta_path.write_text(json.dumps({"status": "failed", "terminal_failure": True, "errors": ["modified"]}))
    with pytest.raises(ValueError, match="metadata changed"):
        high.ingest(ingest_args)


def test_running_metadata_without_text_remains_pending(setup):
    args, _, _, _ = setup
    meta = args.raw_root / "Code4rena/pending" / f"{high.NEW_MODEL}.meta.json"
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps({"status": "running"}))
    assert high.prepare(args)["pending_detection_audits"] == ["Code4rena/pending"]


def test_original_high_report_is_required(setup):
    args, _, _, _ = setup
    (args.high_root / "Code4rena/pending" / f"{high.HIGH_MODEL}.txt").unlink()
    with pytest.raises(ValueError, match="successful High report"):
        high.prepare(args)


@pytest.mark.parametrize("value", [True, None, 0])
def test_judge_delegation_must_be_explicit_false(setup, value):
    _, index, requests, args = setup
    request = requests[0]
    request["delegation_enabled"] = value
    high.base.write_json(Path(index["audits"][0]["request_path"]), request)
    with pytest.raises(ValueError, match="delegation must remain disabled"):
        high.ingest(args)


def test_three_way_per_gt_flips_and_same_15_gt_guard(setup, tmp_path):
    spec = importlib.util.spec_from_file_location("ultra_transitions", Path(__file__).with_name("compare_verdicts.py"))
    compare = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compare)
    _, _, _, args = setup
    current = high.ingest(args)
    old_sources = []
    for index, source in enumerate(current["response_sources"]):
        previous_source = copy.deepcopy(source)
        response = json.loads(Path(source["response_path"]).read_text())
        request = json.loads(Path(source["request_path"]).read_text())
        if index == 0:
            for model in (high.MEDIUM_MODEL, high.HIGH_MODEL):
                rid = next(r["report_id"] for r in request["private_metadata"]["reports"] if r["model"] == model)
                report = next(r for r in response["reports"] if r["report_id"] == rid)
                for verdict in report["vulnerabilities"]:
                    detected = verdict["vuln_id"] == "M1"
                    verdict["lenient"] = {"detected": detected, "matched_finding_ids": ["F-1"] if detected else [],
                                          "reasoning": "Synthetic earlier different verdict"}
        path = tmp_path / f"previous-response-{index}.json"
        high.base.write_json(path, response)
        previous_source["response_path"] = str(path)
        previous_source["response_sha256"] = high.base.digest(path.read_text())
        old_sources.append(previous_source)
    old_path = tmp_path / "previous-judgments.json"
    high.base.write_json(old_path, {"response_sources": old_sources})
    result = compare.build_transitions(current, old_path)
    row = next(r for r in result["totals"] if r["dataset"] == "all" and r["rubric"] == "lenient")
    for drift in ("medium_judge_drift", "high_judge_drift"):
        assert row["transitions"][drift]["gain"] == row["transitions"][drift]["loss"] == 1
    assert row["ultra_operational_failure_gt"] == 2
    assert row["transitions"]["ultra_vs_medium"]["loss"] == row["transitions"]["ultra_vs_high"]["loss"] == 1
    current["complete"] = True
    with pytest.raises(ValueError, match="11 paired audits"):
        compare.build_transitions(current, old_path)
    current["requested_audits"] = 2
    with pytest.raises(ValueError, match="same 15 GT"):
        compare.build_transitions(current, old_path, expected_audits=2)


@pytest.mark.parametrize("model", [high.MEDIUM_MODEL, high.HIGH_MODEL])
def test_previous_judge_drift_rejects_changed_comparator_hash(setup, tmp_path, model):
    _, _, requests, args = setup
    current = high.ingest(args)
    sources = copy.deepcopy(current["response_sources"])
    request = copy.deepcopy(requests[0])
    record = next(r for r in request["private_metadata"]["reports"] if r["model"] == model)
    record["sha256"] = "different"
    old_request_path = tmp_path / "previous-request.json"
    high.base.write_json(old_request_path, request)
    sources[0]["request_path"] = str(old_request_path)
    high.base.write_json(args.previous_summary, {"per_audit": current["per_audit"], "response_sources": sources})
    with pytest.raises(ValueError, match="changed since previous judging"):
        high.ingest(args)
