from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/32-atomic-relation-luna-validation"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_manifest_bindings() -> None:
    manifest = load(EXP / "manifest.json")
    for binding in manifest["bindings"].values():
        path = ROOT / binding["path"]
        assert path.is_file()
        assert digest(path) == binding["sha256"]


def test_all_packets_and_atoms_completed_once() -> None:
    index = load(EXP / "inputs/index-v1.json")
    assert index["totals"] == {
        "atoms": 28,
        "model_input_bytes": 102403,
        "packets": 10,
        "projects": 4,
    }
    reviewed = []
    candidates = 0
    for packet in index["packets"]:
        destination = EXP / "results/raw" / f"luna-v1-{packet['packet_id']}"
        metadata = load(destination / "metadata.json")
        parsed = load(destination / "parsed.json")
        assert metadata["status"] == "ok"
        assert metadata["turn_started"] and metadata["turn_completed"]
        assert metadata["errors"] == []
        assert metadata["tool_events"] == []
        assert metadata["automatic_retries"] == 0
        expected = {atom["atom_id"] for atom in packet["atoms"]}
        assert set(parsed["reviewed_atom_ids"]) == expected
        assert {row["atom_id"] for row in parsed["atom_results"]} == expected
        reviewed.extend(parsed["reviewed_atom_ids"])
        candidates += sum(len(row["candidates"]) for row in parsed["atom_results"])
    assert len(reviewed) == len(set(reviewed)) == 28
    assert candidates == 14


def test_usage_and_strict_result() -> None:
    summary = load(EXP / "results/summary-v1.json")
    assert summary["model_run"] == {
        "cached_input_tokens": 0,
        "candidate_count": 14,
        "completed_atoms": 28,
        "completed_main_tasks": 10,
        "failed_or_unknown": 0,
        "input_tokens": 83407,
        "latency_seconds": 520.852,
        "model": "gpt-6-luna",
        "output_tokens": 25328,
        "planned_main_tasks": 10,
        "reasoning_effort": "high",
        "reasoning_output_tokens": 12459,
        "semantic_retries": 0,
        "tool_events": 0,
    }
    assert summary["strict_evaluation"]["strict_hits"] == 2
    assert summary["strict_evaluation"]["strict_misses"] == 2
    assert summary["strict_evaluation"]["unknown"] == 0
    outcomes = {row["sample_id"]: row["strict_outcome"] for row in summary["cases"]}
    assert outcomes == {
        "sample-002": "hit",
        "sample-041": "miss",
        "sample-054": "miss",
        "sample-30": "hit",
    }


def test_baseline_comparison() -> None:
    comparison = load(EXP / "results/summary-v1.json")["baseline_comparison"]
    assert comparison["baseline_strict_hits"] == 1
    assert comparison["current_strict_hits"] == 2
    assert comparison["baseline_input_tokens"] == 50125
    assert comparison["current_input_tokens"] == 83407
    assert comparison["input_token_ratio"] == 1.664
