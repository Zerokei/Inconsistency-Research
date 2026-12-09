from __future__ import annotations

import importlib.util
import json
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parents[1]
ROOT = EXPERIMENT.parents[1]
VERIFY_PATH = EXPERIMENT / "tools" / "verify.py"
spec = importlib.util.spec_from_file_location("ac12_verify", VERIFY_PATH)
verify_module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(verify_module)


def test_current_experiment_integrity_passes():
    result = verify_module.verify(ROOT, EXPERIMENT)
    assert result["status"] in {"passed", "incomplete"}, result["errors"]
    assert not result["errors"], result["errors"]
    assert result["selected_cases"] == 7
    assert result["unique_sources"] == 12
    assert result["requests"] >= 5
    manifest = json.loads((EXPERIMENT / "manifest.json").read_text(encoding="utf-8"))
    assert result["cli_task_budget"] == manifest["budget"]["max_cli_tasks"]
    if result["status"] == "incomplete":
        assert result["pending_attempts"]


def test_case_and_finding_identifiers_are_rejected_from_prompts():
    errors: list[str] = []
    verify_module._scan_for_leaks(
        "neutral text for case maia-2023-09-h2, finding H-02",
        {"maia-2023-09-h2"}, "request", errors,
    )
    assert any("case identity leaked" in error for error in errors)
    assert any("finding-style identifier leaked" in error for error in errors)


def test_evaluation_markers_are_rejected_from_prompts():
    errors: list[str] = []
    verify_module._scan_for_leaks("ACTaint report and evaluation-reference", set(), "request", errors)
    assert any("evaluation-only material marker leaked" in error for error in errors)


def test_usage_requires_at_least_one_numeric_counter():
    assert verify_module._usage_present({"input_tokens": 10, "output_tokens": 3})
    assert verify_module._usage_present({"details": {"cached": 8}})
    assert not verify_module._usage_present({})
    assert not verify_module._usage_present({"tokens": "unknown"})

