"""Offline checks for pilot blinding, scoring integrity, and cached artifacts."""

import argparse
import importlib.util
import json
from pathlib import Path

import pytest


REPO_ROOT = next(
    parent for parent in Path(__file__).resolve().parents
    if (parent / "datasets").is_dir() and (parent / "experiments").is_dir()
)
TOOLS = REPO_ROOT / "experiments" / "02-astra-medium-pilot" / "tools"


def load_tool(name):
    spec = importlib.util.spec_from_file_location(f"astra_pilot_{name}", TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def evaluator():
    return load_tool("evaluate_pilot")


@pytest.fixture(autouse=True)
def no_subprocess_calls(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Offline pilot tests must never invoke a subprocess/model")

    monkeypatch.setattr("subprocess.run", forbidden)


@pytest.fixture
def prepared(tmp_path, evaluator):
    """Two audits: one complete and one with a failed Astra detector output."""
    audit_ids = ["Code4rena/complete", "Code4rena/failed"]
    sample = tmp_path / "sample.json"
    sample.write_text(json.dumps({"audits": [{"audit_id": a} for a in audit_ids]}))
    args = argparse.Namespace(
        sample=sample, dataset_root=tmp_path / "datasets",
        baseline_root=tmp_path / "baseline", raw_root=tmp_path / "new",
        output_root=tmp_path / "evaluation", seed=20261004,
    )
    for audit_id in audit_ids:
        gt = args.dataset_root / audit_id / "ground_truth" / "ground_truth.md"
        gt.parent.mkdir(parents=True)
        gt.write_text(
            "# GT\n## 2. Vulns\n"
            "### 漏洞一（High，H1）：withdraw lacks authorization\n"
            "Any caller can withdraw another user's balance.\n"
            "### 漏洞二（Medium，M2）：release lacks authorization\n"
            "Any caller can release another user's escrow.\n",
            encoding="utf-8",
        )
        for model in evaluator.MODELS:
            root = args.raw_root if model == evaluator.NEW_MODEL else args.baseline_root
            report = root / audit_id / f"{model}.txt"
            report.parent.mkdir(parents=True, exist_ok=True)
            body = "withdraw and release permit an unauthorized caller to take assets."
            if model == evaluator.OLD_MODELS[0]:
                body += "\nsetOwner also permits an unauthorized caller to take control."
            if audit_id.endswith("/failed") and model == evaluator.NEW_MODEL:
                body = "<RUN FAILED: output limit exceeded>"
            report.write_text(body, encoding="utf-8")
    index = evaluator.prepare(args)
    requests = [json.loads(Path(a["request_path"]).read_text()) for a in index["audits"]]
    return requests


def valid_response(request):
    reports = []
    for record in request["private_metadata"]["reports"]:
        if record["status"] != "ok":
            continue
        excerpts = Path(record["path"]).read_text().splitlines()
        verdicts = []
        for vuln_id in request["private_metadata"]["gt_ids"]:
            verdicts.append({
                "vuln_id": vuln_id,
                **{rubric: {"detected": True, "matched_finding_ids": ["F-1"],
                            "reasoning": "The report identifies the unauthorized caller."}
                   for rubric in ("lenient", "strict")},
            })
        reports.append({
            "report_id": record["report_id"],
            "findings": [{"id": f"F-{i}", "summary": excerpt, "full_text": excerpt}
                         for i, excerpt in enumerate(excerpts, 1)],
            "vulnerabilities": verdicts,
        })
    return {"audit_id": request["audit_id"], "reports": reports}


def test_judge_input_keeps_model_mapping_private(prepared, evaluator, tmp_path):
    for request in prepared:
        visible = "\n".join((request["prompt"], request["instructions"],
                             json.dumps(request["output_schema"])))
        assert all(model not in visible for model in evaluator.MODELS)
        assert "private_metadata" not in visible
        assert str(tmp_path) not in visible
        payload = json.loads(request["prompt"].split("INPUT DATA (JSON)\n", 1)[1])
        assert all(set(report) == {"report_id", "audit_report"} for report in payload["reports"])
        assert {r["model"] for r in request["private_metadata"]["reports"]} == set(evaluator.MODELS)
        assert len(payload["reports"]) == sum(
            r["status"] == "ok" for r in request["private_metadata"]["reports"])


@pytest.mark.parametrize("corruption, error", [
    ("wrong_gt", "unexpected or duplicate GT ID"),
    ("cross_report_finding", "invalid or duplicate finding reference"),
    ("invented_excerpt", "not a verbatim report excerpt"),
])
def test_judge_rejects_contaminated_response(prepared, evaluator, corruption, error):
    request = prepared[0]
    response = valid_response(request)
    # Establish that each rejected response differs from a valid judge result.
    evaluator.validate_response(request, response)
    report = next(r for r in response["reports"] if len(r["findings"]) == 1)
    if corruption == "wrong_gt":
        report["vulnerabilities"][0]["vuln_id"] = "H999"
    elif corruption == "cross_report_finding":
        assert any(len(r["findings"]) == 2 for r in response["reports"])
        report["vulnerabilities"][0]["lenient"]["matched_finding_ids"] = ["F-2"]
    else:
        report["findings"][0]["full_text"] = "invented privileged transfer not stated in this report"
    with pytest.raises(ValueError, match=error):
        evaluator.validate_response(request, response)


def test_failed_detector_counts_as_fn_without_polluting_completed_recall(prepared, evaluator):
    records = []
    for request in prepared:
        rows, warnings = evaluator.validate_response(request, valid_response(request))
        assert warnings == []
        records.extend(rows)
    failed = [r for r in records if r["model"] == evaluator.NEW_MODEL and r["status"] == "run_failed"]
    assert len(failed) == 2  # One row for each rubric.
    assert all(r["gt_detected"] == 0 and r["gt_total"] == 2 for r in failed)
    for row in evaluator.aggregate(records):
        if row["model"] != evaluator.NEW_MODEL:
            continue
        assert row["completed_outputs"] == 1
        assert row["failed_or_unavailable_outputs"] == 1
        assert row["recall_detected"] == 2
        assert row["recall_total"] == 4
        assert row["recall_micro_pct"] == 50.0
        assert row["completed_output_recall_total"] == 2
        assert row["completed_output_recall_micro_pct"] == 100.0


def test_runner_refuses_tampered_cached_output(tmp_path):
    runner = load_tool("run_codex")
    output = tmp_path / "cached.txt"
    output.write_text("Original audit report")
    request = {"audit_id": "Code4rena/cache", "prompt": "contract C {}",
               "instructions": "Audit the supplied source.", "output_path": str(output)}
    prior = {
        "status": "ok", "model_id": runner.MODEL, "reasoning_effort": "medium",
        "prompt_sha256": runner.digest(request["prompt"]),
        "instructions_sha256": runner.digest(request["instructions"]),
        "schema_sha256": runner.digest(json.dumps(None, sort_keys=True)),
        "output_sha256": runner.digest(output.read_text()),
    }
    output.with_suffix(".meta.json").write_text(json.dumps(prior))
    assert runner.run_request(request) == prior
    output.write_text("Truncated or replaced report")
    with pytest.raises(RuntimeError, match="Existing incomplete or different run"):
        runner.run_request(request)


def test_runner_preserves_safeguard_failure_without_retry(tmp_path, capsys):
    runner = load_tool("run_codex")
    output = tmp_path / "blocked.txt"
    request = {"audit_id": "Code4rena/blocked", "prompt": "contract C {}",
               "instructions": "Audit the supplied source.", "output_path": str(output)}
    prior = {
        "audit_id": request["audit_id"], "status": "failed", "exit_code": 1,
        "errors": [{"type": "turn.failed", "error": {
            "message": "This content was flagged for possible cybersecurity risk."}}],
    }
    artifacts = {
        output.with_suffix(".meta.json"): json.dumps(prior).encode(),
        output.with_suffix(".events.jsonl"): b'{"type":"turn.failed"}\n',
        output.with_suffix(".stderr.log"): b"original stderr\n",
    }
    for path, contents in artifacts.items():
        path.write_bytes(contents)
    assert runner.run_request(request) == prior
    assert "SKIP BLOCKED Code4rena/blocked" in capsys.readouterr().out
    assert set(tmp_path.iterdir()) == set(artifacts)
    assert all(path.read_bytes() == contents for path, contents in artifacts.items())
    assert not output.exists()
