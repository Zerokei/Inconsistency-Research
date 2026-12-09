#!/usr/bin/env python3
"""Read-only verification for experiment 20 saved results."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP = REPO_ROOT / "experiments/20-automatic-candidate-generation"
MANIFEST = EXP / "manifest.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_record(record: dict[str, Any]) -> Path:
    path = REPO_ROOT / record["path"]
    assert path.is_file(), path
    assert sha256_file(path) == record["sha256"], path
    if "bytes" in record:
        assert path.stat().st_size == record["bytes"], path
    return path


def main() -> int:
    manifest = load_json(MANIFEST)
    assert manifest["experiment"] == "20-automatic-candidate-generation"
    assert manifest["status"] == "complete"
    verify_record(manifest["dataset_manifest"])
    for record in manifest["frozen_inputs"].values():
        verify_record(record)
    for record in manifest["exploratory_baselines"].values():
        verify_record(record)
    for record in manifest["results"].values():
        verify_record(record)
    for record in manifest["documents"].values():
        verify_record(record)

    freeze = load_json(EXP / "config/validation-freeze-v3.json")
    assert freeze["frozen_before_context_neutral_validation"] is True
    assert freeze["selected_strategy"] == "authorization-lanes-v3"
    for binding in freeze["bindings"]:
        assert sha256_file(REPO_ROOT / binding["path"]) == binding["sha256"]

    lineage = load_json(EXP / "evaluation/input-lineage-audit-v1.json")
    assert lineage["summary"]["sample_count"] == 117
    assert lineage["summary"]["source_coverage_counts"] == {"exact": 117}
    assert lineage["summary"]["evaluation_partition_counts"] == {
        "context_conditioned": 9,
        "context_neutral_validation": 82,
        "development": 26,
    }

    neutral = load_json(EXP / "config/neutral-plan-index-v1.json")
    assert neutral["sample_count"] == 117
    for sample in neutral["samples"]:
        plan_path = REPO_ROOT / sample["plan"]
        assert sha256_file(plan_path) == sample["plan_sha256"]
        assert "focus" not in load_json(plan_path)
        assert sample["focus_field_present"] is False

    static_run = load_json(EXP / "results/static-index-v2/run-index.json")
    assert static_run["sample_count"] == 117
    assert static_run["status_counts"] == {"success": 117}
    indexed_functions = 0
    static_bytes = 0
    for sample in static_run["samples"]:
        assert sample["status"] == "success"
        record = sample["static_index"]
        path = verify_record(record)
        payload = load_json(path)
        assert payload["metrics"]["focus_count"] == 0
        indexed_functions += payload["metrics"]["indexed_functions"]
        static_bytes += record["bytes"]
    assert indexed_functions == 32907
    assert static_bytes == 35947545

    candidates = load_json(EXP / "results/authorization-lanes-v3/candidate-index.json")
    assert candidates["sample_count"] == 117
    candidate_count = 0
    candidate_bytes = 0
    candidate_by_sample: dict[str, dict[str, Any]] = {}
    for sample in candidates["samples"]:
        path = REPO_ROOT / sample["path"]
        assert path.stat().st_size == sample["bytes"]
        assert sha256_file(path) == sample["sha256"]
        payload = load_json(path)
        assert payload["input_contract"]["focus_count"] == 0
        assert payload["ranking"]["lexical_features_used"] is False
        assert [item["rank"] for item in payload["candidates"]] == list(
            range(1, len(payload["candidates"]) + 1)
        )
        candidate_count += len(payload["candidates"])
        candidate_bytes += sample["bytes"]
        candidate_by_sample[sample["sample_id"]] = payload
    assert candidate_count == 6369
    assert candidate_bytes == 15642545

    lane_plans = load_json(EXP / "config/candidate-lane-plan-index-v3.json")
    assert lane_plans["sample_count"] == 117
    assert lane_plans["focus_count"] == 1143
    for sample in lane_plans["samples"]:
        neutral_parent = load_json(REPO_ROOT / sample["neutral_parent_plan"])
        assert "focus" not in neutral_parent
        plan = load_json(REPO_ROOT / sample["plan"])
        assert len(plan["focus"]) == sample["focus_count"]
        ranked = candidate_by_sample[sample["sample_id"]]["candidates"]
        expected = [(item["rank"], item["candidate_id"]) for item in ranked[:10]]
        actual = [(item["rank"], item["candidate_id"]) for item in sample["focus_map"]]
        assert actual == expected

    lane_run = load_json(EXP / "results/candidate-lanes-v3/run-index.json")
    assert lane_run["sample_count"] == 117
    assert lane_run["status_counts"] == {"success": 117}
    capsules = 0
    facts_bytes = 0
    capsule_bytes = 0
    for sample in lane_run["samples"]:
        assert sample["status"] == "success"
        facts = sample["facts"]
        verify_record(facts)
        facts_bytes += facts["bytes"]
        ranks = [item["rank"] for item in sample["capsules"]]
        assert ranks == list(range(1, len(ranks) + 1))
        for capsule in sample["capsules"]:
            verify_record(capsule)
            capsule_bytes += capsule["bytes"]
            capsules += 1
    assert capsules == 1143
    assert facts_bytes == 245454911
    assert capsule_bytes == 820656908

    validation = load_json(EXP / "evaluation/authorization-lanes-v3-validation.json")
    ranked = validation["summary"]["ranked_case_recall"]
    assert ranked == {
        "top_1": {"numerator": 32, "denominator": 82},
        "top_5": {"numerator": 55, "denominator": 82},
        "top_10": {"numerator": 71, "denominator": 82},
    }
    assert validation["summary"]["candidate_universe_case_recall"] == {
        "numerator": 82,
        "denominator": 82,
    }

    audit = load_json(EXP / "evaluation/candidate-lanes-v3-audit.json")
    assert audit["totals"] == {
        "cases": 117,
        "success": 117,
        "planned_capsules": 1143,
        "materialized_capsules": 1143,
        "effective_anchors": 419,
    }
    top10 = audit["top_k"]["top_10"]
    assert top10["candidate_recovered_cases"] == 94
    assert top10["union_covered_anchors"] == 418
    assert top10["union_complete_cases"] == 116
    assert top10["matched_complete_cases"] == 92

    print(
        json.dumps(
            {
                "status": "ok",
                "focus_free_static_runs": "117/117",
                "candidates": candidate_count,
                "validation_top10": "71/82",
                "candidate_lane_capsules": capsules,
                "top10_union_anchors": "418/419",
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

