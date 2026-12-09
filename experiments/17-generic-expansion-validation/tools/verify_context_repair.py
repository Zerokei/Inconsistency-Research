#!/usr/bin/env python3
"""Verify the versioned PoolTogether H-02 compilation-context repair."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
MANIFEST = EXP_DIR / "context-repair-manifest-v1.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repo_path(value: str) -> Path:
    path = REPO_ROOT / value
    if not path.is_file():
        raise ValueError(f"missing file: {value}")
    return path


def verify_bound_file(record: dict[str, Any]) -> None:
    path = repo_path(record["path"])
    actual = sha256_file(path)
    if actual != record["sha256"]:
        raise ValueError(f"hash mismatch: {record['path']}: {actual} != {record['sha256']}")


def verify_run_artifacts(run: dict[str, Any]) -> None:
    for sample in run["samples"]:
        verify_bound_file(sample["facts"])
        facts_path = repo_path(sample["facts"]["path"])
        if facts_path.stat().st_size != sample["facts"]["bytes"]:
            raise ValueError(f"facts byte count mismatch: {sample['sample_id']}")
        for capsule in sample["capsules"]:
            verify_bound_file(capsule)
            capsule_path = repo_path(capsule["path"])
            if capsule_path.stat().st_size != capsule["bytes"]:
                raise ValueError(
                    f"capsule byte count mismatch: {sample['sample_id']}:{capsule['index']}"
                )


def main() -> int:
    manifest = load_json(MANIFEST)
    verify_bound_file(manifest["parent_experiment_manifest"])
    verify_bound_file(manifest["current_dataset_manifest"])
    for record in manifest["registered_sources"]:
        verify_bound_file(record)
    verify_bound_file(manifest["context_provenance"])

    plan_switch = manifest["plan_switch"]
    index_record = {
        "path": plan_switch["index"],
        "sha256": plan_switch["index_sha256"],
    }
    verify_bound_file(index_record)
    old_plan_path = repo_path(plan_switch["historical_plan"])
    new_plan_path = repo_path(plan_switch["active_plan"])
    if sha256_file(old_plan_path) != plan_switch["historical_plan_sha256"]:
        raise ValueError("historical plan hash mismatch")
    if sha256_file(new_plan_path) != plan_switch["active_plan_sha256"]:
        raise ValueError("active plan hash mismatch")

    old_plan = load_json(old_plan_path)
    new_plan = load_json(new_plan_path)
    expected = copy.deepcopy(old_plan)
    provenance = load_json(repo_path(manifest["context_provenance"]["path"]))
    repairs = {item["root_id"]: item for item in provenance["updated_roots"]}
    repaired_units = {
        "sample-071-unit-01": repairs["root-64a29b20e51b88d24b09"],
        "sample-071-unit-02": repairs["root-ad60a44254c34be5852e"],
    }
    for unit in expected["compilation_units"]:
        repair = repaired_units.get(unit["unit_id"])
        if repair is None:
            continue
        if unit["source_dir"] != repair["old_source_dir"]:
            raise ValueError(f"unexpected historical context: {unit['unit_id']}")
        if unit["source_tree_sha256"] != repair["old_tree_sha256"]:
            raise ValueError(f"unexpected historical tree hash: {unit['unit_id']}")
        unit["source_dir"] = repair["new_source_dir"]
        unit["source_tree_sha256"] = repair["new_tree_sha256"]
    if expected != new_plan:
        raise ValueError("active plan contains changes beyond the two provenance-bound contexts")

    for unit in new_plan["compilation_units"]:
        entrypoint = REPO_ROOT / unit["source_dir"] / unit["entrypoint"]
        if not entrypoint.is_file():
            raise ValueError(f"missing entrypoint: {unit['unit_id']}")
        if sha256_file(entrypoint) != unit["entrypoint_sha256"]:
            raise ValueError(f"entrypoint hash mismatch: {unit['unit_id']}")

    verification = manifest["verification"]
    verify_bound_file(verification["tool"])
    verify_bound_file(verification["historical_full_verifier"])
    for key in (
        "baseline_run",
        "frozen_lane_v3_run",
        "baseline_coverage",
        "frozen_lane_v3_coverage",
    ):
        verify_bound_file(verification[key])

    baseline_run = load_json(repo_path(verification["baseline_run"]["path"]))
    lane_run = load_json(repo_path(verification["frozen_lane_v3_run"]["path"]))
    verify_run_artifacts(baseline_run)
    verify_run_artifacts(lane_run)
    if baseline_run["status_counts"] != {"success": 1}:
        raise ValueError("baseline repair run did not succeed")
    if lane_run["status_counts"] != {"success": 1}:
        raise ValueError("lane repair run did not succeed")
    if baseline_run["samples"][0]["facts"]["metrics"]["compilation_units"] != 3:
        raise ValueError("baseline run did not compile all three units")

    baseline_coverage = load_json(repo_path(verification["baseline_coverage"]["path"]))
    lane_coverage = load_json(repo_path(verification["frozen_lane_v3_coverage"]["path"]))
    if baseline_coverage["run_index_sha256"] != verification["baseline_run"]["sha256"]:
        raise ValueError("baseline coverage is not bound to the saved repair run")
    if lane_coverage["run_index_sha256"] != verification["frozen_lane_v3_run"]["sha256"]:
        raise ValueError("lane coverage is not bound to the saved repair run")
    baseline = baseline_coverage["cases"][0]
    lane = lane_coverage["cases"][0]
    if baseline["covered"]["capsule_union"] != 3:
        raise ValueError("unexpected baseline anchor coverage")
    if baseline["missing_anchor_ids"] != ["E-code-4", "E-code-5"]:
        raise ValueError("unexpected baseline missing anchors")
    if lane["covered"]["capsule_union"] != 5:
        raise ValueError("lane union did not recover all five anchors")
    if lane["covered"]["best_single_capsule"] != 5:
        raise ValueError("no single lane capsule recovered all five anchors")
    if lane["missing_anchor_ids"]:
        raise ValueError("lane repair still has missing anchors")

    print(
        json.dumps(
            {
                "case_id": manifest["case_id"],
                "compilation_units": 3,
                "baseline_anchors": "3/5",
                "lane_v3_anchors": "5/5",
                "status": "verified",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
