#!/usr/bin/env python3
"""Read-only verification for experiment 19 saved results."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP19 = REPO_ROOT / "experiments/19-lane-only-unified-replay"
MANIFEST = EXP19 / "manifest.json"
PLAN_INDEX = EXP19 / "config/plan-index-v1.json"
RUN_INDEX = EXP19 / "results/lane-only-v1/run-index.json"
COVERAGE = EXP19 / "evaluation/coverage-v1.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    manifest = load_json(MANIFEST)
    plan = load_json(PLAN_INDEX)
    run = load_json(RUN_INDEX)
    coverage = load_json(COVERAGE)
    assert plan["sample_count"] == 117
    assert plan["effective_anchor_count"] == 419
    assert run["sample_count"] == 117
    assert run["status_counts"] == {"success": 117}
    assert run["plan_index_sha256"] == sha256_file(PLAN_INDEX)
    assert run["extractor_sha256"] == sha256_file(REPO_ROOT / run["extractor"])
    assert run["materializer_sha256"] == sha256_file(REPO_ROOT / run["materializer"])
    assert manifest["status"] == "complete"
    for record in manifest["execution_frozen_before_full_replay"].values():
        assert sha256_file(REPO_ROOT / record["path"]) == record["sha256"]
    for record in manifest["results"].values():
        assert sha256_file(REPO_ROOT / record["path"]) == record["sha256"]

    planned = {item["sample_id"]: item for item in plan["samples"]}
    assert list(planned) == [item["sample_id"] for item in run["samples"]]
    artifact_count = 0
    for sample in run["samples"]:
        expected = planned[sample["sample_id"]]
        assert sample["case_id"] == expected["case_id"]
        assert sample["finding_id"] == expected["finding_id"]
        assert sample["source_cohort"] == expected["source_cohort"]
        assert sample["plan"] == expected["plan"]
        assert sample["plan_sha256"] == expected["plan_sha256"]
        assert sha256_file(REPO_ROOT / sample["plan"]) == sample["plan_sha256"]
        facts_path = REPO_ROOT / sample["facts"]["path"]
        assert facts_path.stat().st_size == sample["facts"]["bytes"]
        assert sha256_file(facts_path) == sample["facts"]["sha256"]
        artifact_count += 1
        assert sample["capsules"]
        for capsule in sample["capsules"]:
            assert capsule["kind"] == "lane"
            assert "baseline" not in capsule["path"]
            capsule_path = REPO_ROOT / capsule["path"]
            assert capsule_path.stat().st_size == capsule["bytes"]
            assert sha256_file(capsule_path) == capsule["sha256"]
            artifact_count += 1

    totals = coverage["totals"]
    assert totals == {
        "cases": 117,
        "extraction_success": 117,
        "effective_anchors": 419,
        "covered_anchors": 418,
        "complete_cases": 116,
    }
    assert coverage["by_cohort"] == {
        "experiment_16": {
            "cases": 26,
            "extraction_success": 26,
            "effective_anchors": 99,
            "covered_anchors": 99,
            "complete_cases": 26,
        },
        "experiment_17": {
            "cases": 91,
            "extraction_success": 91,
            "effective_anchors": 320,
            "covered_anchors": 319,
            "complete_cases": 90,
        },
    }
    assert sum(item["effective_anchors"] for item in coverage["cases"]) == 419
    assert sum(item["covered_anchors"] for item in coverage["cases"]) == 418
    assert sum(bool(item["complete"]) for item in coverage["cases"]) == 116
    incomplete = [item for item in coverage["cases"] if not item["complete"]]
    assert incomplete == [
        {
            "sample_id": "sample-011",
            "case_id": "dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report",
            "finding_id": "V-1",
            "source_cohort": "experiment_17",
            "status": "success",
            "effective_anchors": 2,
            "covered_anchors": 1,
            "complete": False,
            "missing_anchor_ids": ["E-code-3"],
        }
    ]
    print(
        json.dumps(
            {
                "status": "ok",
                "samples": 117,
                "anchors": "418/419",
                "complete_cases": "116/117",
                "verified_facts_and_capsules": artifact_count,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

