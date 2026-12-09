from __future__ import annotations

import json
from pathlib import Path


EXP = Path(__file__).resolve().parents[1]


def load(path: str) -> dict:
    return json.loads((EXP / path).read_text(encoding="utf-8"))


def test_zero_model_evidence_gate_and_isolation() -> None:
    index = load("results/task-index-v1.json")
    evidence = load("evaluation/evidence-v1.json")
    transfer = load("evaluation/frozen-system-transfer-v1.json")
    assert index["totals"]["projects"] == 6
    assert index["totals"]["packets"] == 13
    assert index["totals"]["atoms"] == 29
    assert index["production_isolation"]["violation_count"] == 0
    assert evidence["summary"] == {
        "cases": 6,
        "complete_in_single_atom": 6,
        "complete_in_single_packet": 6,
    }
    assert transfer["summary"]["scheduler_eligible"] == 2
    assert transfer["summary"]["scheduler_ineligible"] == 4


def test_saved_model_summary() -> None:
    summary = load("results/summary-v1.json")
    assert summary["model_run"]["completed_main_tasks"] == 13
    assert summary["model_run"]["completed_atoms"] == 29
    assert summary["model_run"]["candidate_count"] == 19
    assert summary["model_run"]["failed_or_unknown"] == 0
    assert summary["model_run"]["tool_events"] == 0
    assert summary["model_run"]["semantic_retries"] == 0
    assert summary["strict_evaluation"]["strict_hits"] == 5
    assert summary["strict_evaluation"]["strict_misses"] == 1
    assert summary["strict_evaluation"]["unknown"] == 0
