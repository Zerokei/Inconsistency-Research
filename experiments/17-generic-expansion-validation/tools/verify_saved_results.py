#!/usr/bin/env python3
"""Offline verification for experiment 17 saved inputs, runs and metrics."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"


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


def main() -> int:
    manifest = load_json(EXP_DIR / "manifest.json")
    require(manifest["status"] == "complete", "manifest is not complete")
    dataset_manifest = REPO_ROOT / manifest["dataset_manifest"]["path"]
    require(
        sha256_file(dataset_manifest) == manifest["dataset_manifest"]["sha256"],
        "dataset manifest hash mismatch",
    )
    frozen_path = REPO_ROOT / manifest["frozen_expansion"]["path"]
    frozen_materializer = REPO_ROOT / manifest["frozen_expansion"]["materializer"]
    require(
        sha256_file(frozen_path) == manifest["frozen_expansion"]["sha256"],
        "frozen expansion hash mismatch",
    )
    require(
        sha256_file(frozen_materializer)
        == manifest["frozen_expansion"]["materializer_sha256"],
        "frozen materializer hash mismatch",
    )
    for name, artifact in manifest["artifacts"].items():
        path = REPO_ROOT / artifact["path"]
        require(path.is_file(), f"missing artifact {name}: {path}")
        require(sha256_file(path) == artifact["sha256"], f"artifact hash mismatch: {name}")

    selection = load_json(REPO_ROOT / manifest["artifacts"]["selection"]["path"])
    oracle = load_json(REPO_ROOT / manifest["oracle"]["path"])
    plan_index = load_json(REPO_ROOT / manifest["artifacts"]["plan_index"]["path"])
    require(selection["sample_count"] == 91, "selection count mismatch")
    require(oracle["sample_count"] == 91 and oracle["anchor_count"] == 325, "oracle count mismatch")
    require(plan_index["sample_count"] == 91, "plan count mismatch")
    require(
        {item["sample_id"] for item in selection["samples"]}
        == {item["sample_id"] for item in oracle["samples"]}
        == {item["sample_id"] for item in plan_index["samples"]},
        "sample identities differ",
    )
    for item in plan_index["samples"]:
        plan_path = EXP_DIR / item["plan"]
        require(sha256_file(plan_path) == item["plan_sha256"], f"plan hash mismatch: {item['sample_id']}")

    for sample in oracle["samples"]:
        for anchor in sample["anchors"]:
            path = REPO_ROOT / anchor["source_path"]
            require(sha256_file(path) == anchor["source_sha256"], f"source hash mismatch: {path}")
            lines = path.read_text(encoding="utf-8").splitlines()
            quote = "\n".join(lines[anchor["line_start"] - 1 : anchor["line_end"]])
            require(
                hashlib.sha256(quote.encode("utf-8")).hexdigest() == anchor["quote_sha256"],
                f"anchor quote mismatch: {sample['sample_id']}/{anchor['id']}",
            )

    run_path = REPO_ROOT / manifest["artifacts"]["final_run"]["path"]
    run = load_json(run_path)
    require(run["sample_count"] == 91, "run sample count mismatch")
    require(run["status_counts"] == {"failed": 4, "success": 87}, "run statuses mismatch")
    for item in run["samples"]:
        if item["status"] == "success":
            facts = REPO_ROOT / item["facts"]["path"]
            require(sha256_file(facts) == item["facts"]["sha256"], f"facts hash mismatch: {item['sample_id']}")
            for capsule in item["capsules"]:
                path = REPO_ROOT / capsule["path"]
                require(
                    sha256_file(path) == capsule["sha256"],
                    f"capsule hash mismatch: {item['sample_id']}/{capsule['index']}",
                )
        else:
            failure = EXP_DIR / "results/registry-remainder-v2" / item["sample_id"] / "failure.json"
            require(failure.is_file(), f"missing failure record: {item['sample_id']}")
            require(
                sha256_file(failure) == item["failure_sha256"],
                f"failure hash mismatch: {item['sample_id']}",
            )

    generality = load_json(REPO_ROOT / manifest["artifacts"]["generality_audit"]["path"])
    invariance = load_json(REPO_ROOT / manifest["artifacts"]["case_id_invariance"]["path"])
    summary = load_json(REPO_ROOT / manifest["artifacts"]["summary"]["path"])
    require(generality["status"] == "passed", "generality audit failed")
    require(invariance["status"] == "passed", "case-id invariance failed")
    require(summary["extraction"] == {"success": 87, "failure": 4, "failure_counts": summary["extraction"]["failure_counts"]}, "summary extraction mismatch")
    adjudicated = summary["adjudicated_coverage"]
    require(adjudicated["complete_cases"] == 78, "adjudicated complete case mismatch")
    require(adjudicated["required_gap_cases"] == 9, "required gap case mismatch")
    require(adjudicated["required_gap_anchors"] == 12, "required gap anchor mismatch")
    require(adjudicated["required_gap_cases_with_explicit_truncation"] == 9, "truncation attribution mismatch")
    print(
        json.dumps(
            {
                "status": "verified",
                "cases": 91,
                "anchors": 325,
                "extracted": 87,
                "adjudicated_complete": 78,
                "required_gap_cases": 9,
                "required_gap_anchors": 12,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
