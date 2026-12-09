#!/usr/bin/env python3
"""Offline integrity and invariant checks for experiment 18."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP = REPO_ROOT / "experiments/18-evidence-lane-expansion"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def verify_binding(record: dict[str, Any], label: str) -> None:
    path = REPO_ROOT / record["path"]
    require(path.is_file(), f"{label}: missing {path}")
    require(sha256_file(path) == record["sha256"], f"{label}: hash drift")


def verify_run(path: Path, expected_samples: int) -> dict[str, int]:
    run = load_json(path)
    require(run["sample_count"] == expected_samples, f"{path}: sample count")
    require(len(run["samples"]) == expected_samples, f"{path}: sample records")
    require(sha256_file(REPO_ROOT / run["plan_index"]) == run["plan_index_sha256"], f"{path}: plans")
    require(sha256_file(REPO_ROOT / run["extractor"]) == run["extractor_sha256"], f"{path}: extractor")
    require(sha256_file(REPO_ROOT / run["config"]) == run["config_sha256"], f"{path}: config")
    require(
        sha256_file(REPO_ROOT / run["materializer"]) == run["materializer_sha256"],
        f"{path}: materializer",
    )
    counts: dict[str, int] = {}
    for sample in run["samples"]:
        counts[sample["status"]] = counts.get(sample["status"], 0) + 1
        plan_path = REPO_ROOT / sample["plan"]
        require(sha256_file(plan_path) == sample["plan_sha256"], f"{sample['sample_id']}: plan")
        if sample["status"] == "failed":
            failure_path = REPO_ROOT / sample["failure"]
            require(sha256_file(failure_path) == sample["failure_sha256"], f"{sample['sample_id']}: failure")
            continue
        facts_path = REPO_ROOT / sample["facts"]["path"]
        require(facts_path.stat().st_size == sample["facts"]["bytes"], f"{sample['sample_id']}: facts bytes")
        require(sha256_file(facts_path) == sample["facts"]["sha256"], f"{sample['sample_id']}: facts hash")
        facts = load_json(facts_path)
        require(facts["case_id"] == sample["case_id"], f"{sample['sample_id']}: case id")
        require(len(facts["capsules"]) == len(sample["capsules"]), f"{sample['sample_id']}: capsules")
        kinds = {"baseline": 0, "lane": 0}
        for capsule in sample["capsules"]:
            kinds[capsule["kind"]] += 1
            capsule_path = REPO_ROOT / capsule["path"]
            require(capsule_path.stat().st_size == capsule["bytes"], f"{sample['sample_id']}: capsule bytes")
            require(sha256_file(capsule_path) == capsule["sha256"], f"{sample['sample_id']}: capsule hash")
            load_json(capsule_path)
        require(kinds["baseline"] == kinds["lane"], f"{sample['sample_id']}: paired capsules")
    require(counts == run["status_counts"], f"{path}: status counts")
    return counts


def main() -> int:
    manifest = load_json(EXP / "manifest.json")
    verify_binding(manifest["dataset_manifest"], "dataset manifest")
    for name, record in manifest["frozen_inputs"].items():
        verify_binding(record, f"frozen input {name}")
    for name, record in manifest["versions"].items():
        verify_binding(record, f"version {name}")
    for name, record in manifest["artifacts"].items():
        verify_binding(record, f"artifact {name}")

    development = verify_run(EXP / "results/development-v3/run-index.json", 9)
    full_v1 = verify_run(EXP / "results/full-replay-v1/run-index.json", 91)
    full_v3 = verify_run(EXP / "results/full-replay-v3/run-index.json", 91)
    require(development == {"success": 9}, "development status")
    require(full_v1 == {"failed": 4, "success": 87}, "full v1 status")
    require(full_v3 == {"failed": 4, "success": 87}, "full v3 status")

    v1 = load_json(EXP / "evaluation/full-comparison-v1.json")
    v3 = load_json(EXP / "evaluation/full-comparison-v3.json")
    dev = load_json(EXP / "evaluation/development-comparison-v3.json")
    require(v1["totals"]["baseline"]["covered_anchors"] == 291, "v1 baseline coverage")
    require(v1["totals"]["lane"]["covered_anchors"] == 301, "v1 lane coverage")
    require(v1["totals"]["portfolio"]["covered_anchors"] == 303, "v1 portfolio coverage")
    require(v3["totals"]["lane"]["covered_anchors"] == 302, "v3 lane coverage")
    require(v3["totals"]["portfolio"]["complete_cases"] == 87, "v3 portfolio cases")
    require(dev["totals"]["lane"]["covered_anchors"] == 41, "development coverage")
    require(dev["totals"]["lane"]["complete_cases"] == 9, "development cases")
    require(v3["portfolio_regression_cases"] == 0, "portfolio regressions")

    generality = load_json(EXP / "evaluation/generality-audit-v1.json")
    require(generality["status"] == "passed", "generality audit")
    require(all(item["passed"] for item in generality["checks"]), "generality checks")
    summary = load_json(EXP / "evaluation/summary-v1.json")
    require(summary["status"] == "complete", "summary status")
    require(summary["focus_identity_v3_replay"]["lane"]["covered_anchors"] == 302, "summary lane")
    require(summary["data_volume_v3"]["capsule_sum_per_case"]["lane_median_change_pct"] == 11.89, "summary size")
    print(
        json.dumps(
            {
                "status": "verified",
                "cases": 91,
                "success": 87,
                "failures": 4,
                "baseline_anchors": 291,
                "lane_anchors": 302,
                "portfolio_anchors": 303,
                "portfolio_complete_cases": 87,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
