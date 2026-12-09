from __future__ import annotations

import importlib.util
import json
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parents[1]
ROOT = EXPERIMENT.parents[1]
SPEC = json.loads((EXPERIMENT / "evaluation" / "quickset-v1.json").read_text())
INDEX = json.loads((EXPERIMENT / "inputs" / "index.json").read_text())


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


evaluator = load_module("ac12_evaluate", EXPERIMENT / "tools" / "evaluate.py")


def _finding(finding_id: str, file: str, source: str, start: int = 1) -> dict:
    line = source.splitlines()[start - 1]
    return {
        "finding_id": finding_id,
        "source_refs": [{"file": file, "start_line": start, "end_line": start, "quote": line}],
    }


def _empty_detection(findings=None):
    return {"status": "completed", "findings": findings or []}


def _base_adjudication(sample="sample-01"):
    return {"schema_version": 1, "sample_id": sample, "reviewer": "reviewer-1",
            "gt_decisions": [], "finding_dispositions": [], "negative_control_reviews": []}


def test_omitted_gt_is_unknown_and_omitted_extra_is_not_fp():
    source = "pragma solidity ^0.8.10;"
    finding = _finding("R-1", "MIMOAutoAction.sol", source)
    result = evaluator.evaluate("sample-01", _empty_detection([finding]), _base_adjudication(), spec=SPEC, input_index=INDEX)
    assert result["canonical_gt"] == {
        "tp": 0, "fn": 0, "unknown": 1, "invariant": "0 + 0 + 1 = 1",
        "decisions": {
            "mimo-h2/H-02": {
                "decision": "unknown", "finding_ids": [], "basis": "not_adjudicated",
                "reviewer": None, "rationale": "No explicit adjudication supplied."
            }
        },
    }
    assert result["findings"]["false_positives"] == 0
    assert result["findings"]["unresolved_extra"] == 1


def test_explicit_strict_gt_hit_counts_once_even_with_two_reports():
    source = (ROOT / "datasets/test_cases/mimo-h2/buggy/MIMOAutoAction.sol").read_text()
    line = next(i for i, text in enumerate(source.splitlines(), 1) if "function setAutomation" in text)
    a = _finding("R-1", "MIMOAutoAction.sol", source, line)
    b = _finding("R-2", "MIMOAutoAction.sol", source, line)
    adjudication = _base_adjudication()
    adjudication["gt_decisions"] = [{
        "gt_id": "mimo-h2/H-02", "decision": "hit", "finding_ids": ["R-1"],
        "basis": "human_review", "reviewer": "reviewer-1",
        "rationale": "Explicitly reviewed identity-existence root cause and both affected entry points."
    }]
    adjudication["finding_dispositions"] = [
        {"finding_id": "R-1", "disposition": "matched_gt", "gt_id": "mimo-h2/H-02",
         "basis": "human_review", "reviewer": "reviewer-1", "rationale": "Canonical root cause match."},
        {"finding_id": "R-2", "disposition": "duplicate_of", "duplicate_finding_id": "R-1",
         "basis": "human_review", "reviewer": "reviewer-1", "rationale": "Same root cause already reported."},
    ]
    result = evaluator.evaluate("sample-01", _empty_detection([a, b]), adjudication, spec=SPEC, input_index=INDEX)
    assert result["canonical_gt"]["tp"] == 1
    assert result["canonical_gt"]["fn"] == 0
    assert result["canonical_gt"]["unknown"] == 0
    assert result["findings"]["dispositions"]["duplicate_of"] == 1
    assert result["findings"]["false_positives"] == 0


def test_hit_without_finding_mapping_is_rejected():
    adjudication = _base_adjudication()
    adjudication["gt_decisions"] = [{
        "gt_id": "mimo-h2/H-02", "decision": "hit", "finding_ids": [],
        "basis": "human_review", "reviewer": "reviewer-1", "rationale": "Claimed hit."
    }]
    try:
        evaluator.evaluate("sample-01", _empty_detection(), adjudication, spec=SPEC, input_index=INDEX)
    except evaluator.EvaluationError as exc:
        assert "hit requires" in str(exc)
    else:
        raise AssertionError("hit without a report mapping was accepted")


def test_fp_requires_human_explicit_decision():
    source = "pragma solidity ^0.8.10;"
    finding = _finding("R-1", "MIMOAutoAction.sol", source)
    adjudication = _base_adjudication()
    adjudication["finding_dispositions"] = [{
        "finding_id": "R-1", "disposition": "confirmed_fp", "basis": "frozen_rule",
        "reviewer": "reviewer-1", "rationale": "Looks wrong."
    }]
    try:
        evaluator.evaluate("sample-01", _empty_detection([finding]), adjudication, spec=SPEC, input_index=INDEX)
    except evaluator.EvaluationError as exc:
        assert "confirmed_fp must" in str(exc)
    else:
        raise AssertionError("rule-based FP was accepted without human review")


def test_source_reference_diagnostics_validate_file_line_and_exact_quote():
    finding = {"finding_id": "R-1", "source_refs": [
        {"file": "MIMOAutoAction.sol", "start_line": 1, "end_line": 1, "quote": "wrong source quote"},
        {"file": "missing.sol", "start_line": 1, "end_line": 1, "quote": "x"},
        {"file": "MIMOAutoAction.sol", "start_line": 999999, "end_line": 999999, "quote": "x"},
    ]}
    sources = evaluator._input_source_index(INDEX, "sample-01")
    issues = evaluator.validate_source_refs([finding], sources)
    assert {issue["issue"] for issue in issues} == {
        "quote_not_exactly_in_cited_lines", "unknown_source_file", "line_range_out_of_bounds"
    }


def test_symbol_mentions_are_diagnostic_only_not_semantic_matching():
    gt = next(item for item in SPEC["groups"][0]["ground_truth"])
    finding = {"finding_id": "R-1", "title": "setAutomation", "source_refs": []}
    result = evaluator._required_symbols_present(gt, [finding], ["R-1"])
    assert result["diagnostic_only"] is True
    assert result["missing"]

