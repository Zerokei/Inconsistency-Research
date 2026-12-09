#!/usr/bin/env python3
"""Verify all hash bindings and substantive assertions of the four-case retest."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
MANIFEST = EXP_DIR / "infrastructure-retest-manifest-v1.json"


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
    if not path.is_file():
        raise ValueError(f"missing artifact: {record['path']}")
    actual = sha256_file(path)
    if actual != record["sha256"]:
        raise ValueError(f"hash differs: {record['path']}: {actual} != {record['sha256']}")
    return path


def verify_saved_results(run: dict[str, Any]) -> None:
    for sample in run["samples"]:
        if sample["status"] == "failed":
            verify_record(
                {"path": sample["failure"], "sha256": sample["failure_sha256"]}
            )
            continue
        facts_path = verify_record(sample["facts"])
        if facts_path.stat().st_size != sample["facts"]["bytes"]:
            raise ValueError(f"facts byte count differs: {sample['sample_id']}")
        for capsule in sample["capsules"]:
            capsule_path = verify_record(capsule)
            if capsule_path.stat().st_size != capsule["bytes"]:
                raise ValueError(f"capsule byte count differs: {sample['sample_id']}")


def main() -> int:
    manifest = load_json(MANIFEST)
    for record in manifest["manifests"].values():
        verify_record(record)
    for record in manifest["tools"].values():
        verify_record(record)
    for record in manifest["runs"].values():
        verify_record(record)

    plan_index = load_json(REPO_ROOT / manifest["manifests"]["plan_index"]["path"])
    if plan_index["sample_count"] != 4:
        raise ValueError("plan index sample count differs")
    for sample in plan_index["samples"]:
        active = REPO_ROOT / sample["active_plan"]
        historical = REPO_ROOT / sample["historical_plan"]
        if sha256_file(active) != sample["active_plan_sha256"]:
            raise ValueError(f"active plan differs: {sample['sample_id']}")
        if sha256_file(historical) != sample["historical_plan_sha256"]:
            raise ValueError(f"historical plan differs: {sample['sample_id']}")

    failed = load_json(REPO_ROOT / manifest["runs"]["startup_failure"]["path"])
    success = load_json(REPO_ROOT / manifest["runs"]["successful_retest"]["path"])
    coverage = load_json(REPO_ROOT / manifest["runs"]["coverage"]["path"])
    if failed["status_counts"] != {"failed": 4}:
        raise ValueError("startup failure run is not preserved")
    if success["status_counts"] != {"success": 4}:
        raise ValueError("four-case retest is not fully successful")
    verify_saved_results(failed)
    verify_saved_results(success)
    if coverage["totals"]["portfolio_union"] != 17:
        raise ValueError("portfolio did not cover all 17 anchors")
    if coverage["totals"]["complete_cases"] != 4:
        raise ValueError("not all four cases are evidence-complete")
    if any(item["missing_anchor_ids"] for item in coverage["cases"]):
        raise ValueError("coverage still has missing anchors")

    expected_versions = {
        "sample-033": "0.8.1+commit.df193b15.Emscripten.clang",
        "sample-071": "0.8.19+commit.7dd6d404.Emscripten.clang",
        "sample-088": "0.4.17+commit.bdeb9e52.Emscripten.clang",
        "sample-091": "0.8.1+commit.df193b15.Emscripten.clang",
    }
    for sample in success["samples"]:
        versions = {item["long_version"] for item in sample["compiler_modules"]}
        if versions != {expected_versions[sample["sample_id"]]}:
            raise ValueError(f"compiler version differs: {sample['sample_id']}")

    yield_sample = next(item for item in success["samples"] if item["sample_id"] == "sample-091")
    yield_facts = load_json(REPO_ROOT / yield_sample["facts"]["path"])
    dependency_contracts = set(manifest["target_scope"]["dependency_only_contracts"])
    dependency_records = [
        item for item in yield_facts["function_index"] if item["contract"] in dependency_contracts
    ]
    if len(dependency_records) != manifest["target_scope"]["dependency_only_functions"]:
        raise ValueError("dependency-only function count differs")
    if {item["contract"] for item in dependency_records} != dependency_contracts:
        raise ValueError("dependency-only contract set differs")
    if {item["target_scope"] for item in dependency_records} != {"dependency"}:
        raise ValueError("dependency-only declarations became detector targets")

    compiler = load_json(REPO_ROOT / manifest["manifests"]["compiler_provenance"]["path"])
    soljson = REPO_ROOT / compiler["module_path"] / "soljson.js"
    if sha256_file(soljson) != compiler["published_sha256"]:
        raise ValueError("local official solc 0.8.1 differs from the published checksum")

    print(
        json.dumps(
            {
                "cases": "4/4",
                "anchors": "17/17",
                "yield_dependency_functions": "7/7",
                "status": "verified",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
