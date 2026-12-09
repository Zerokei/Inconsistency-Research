#!/usr/bin/env python3
"""Seal the four-case infrastructure retest after checking its measured outcomes."""

from __future__ import annotations

from datetime import date
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
MANIFEST = EXP_DIR / "infrastructure-retest-manifest-v1.json"
PLAN_INDEX = EXP_DIR / "plans/infrastructure-retest-plan-index-v1.json"
ORACLE = EXP_DIR / "oracle/infrastructure-retest-anchors-v1.json"
FAILED_RUN = EXP_DIR / "results/infrastructure-retest-v1/run-index.json"
SUCCESS_RUN = EXP_DIR / "results/infrastructure-retest-v2/run-index.json"
COVERAGE = EXP_DIR / "evaluation/infrastructure-retest-coverage-v2.json"
COMPILER = EXP_DIR / "environment/solc-0.8.1-exact-v1.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record(path: Path, **extra: Any) -> dict[str, Any]:
    return {
        "path": str(path.relative_to(REPO_ROOT)),
        "sha256": sha256_file(path),
        **extra,
    }


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    plan_index = load_json(PLAN_INDEX)
    oracle = load_json(ORACLE)
    failed = load_json(FAILED_RUN)
    success = load_json(SUCCESS_RUN)
    coverage = load_json(COVERAGE)
    compiler = load_json(COMPILER)

    if plan_index["sample_count"] != 4 or oracle["anchor_count"] != 17:
        raise ValueError("unexpected retest population")
    if failed["status_counts"] != {"failed": 4}:
        raise ValueError("startup failure run differs")
    if success["status_counts"] != {"success": 4}:
        raise ValueError("successful retest did not recover all four cases")
    if coverage["run_index_sha256"] != sha256_file(SUCCESS_RUN):
        raise ValueError("coverage is not bound to the successful run")
    if coverage["oracle_sha256"] != sha256_file(ORACLE):
        raise ValueError("coverage is not bound to the current-source oracle")
    expected_totals = {
        "anchors": 17,
        "source_present": 17,
        "function_index": 16,
        "facts_detail": 17,
        "baseline_best": 15,
        "lane_best": 17,
        "portfolio_union": 17,
        "complete_cases": 4,
    }
    if coverage["totals"] != expected_totals:
        raise ValueError("unexpected anchor coverage")
    if compiler["local_soljson_sha256"] != compiler["published_sha256"]:
        raise ValueError("official compiler checksum differs")

    manifests = {
        "parent_experiment": record(EXP_DIR / "manifest.json"),
        "current_dataset": record(REPO_ROOT / "datasets/manifest.json"),
        "plan_index": record(PLAN_INDEX, sample_count=4),
        "oracle": record(ORACLE, anchor_count=17, input_to_extractor=False),
        "compiler_provenance": record(COMPILER),
    }
    tools = {
        name: record(EXP_DIR / f"tools/{filename}")
        for name, filename in {
            "prepare": "prepare_infrastructure_retest.py",
            "extractor": "extract_infrastructure_retest.py",
            "runner": "run_infrastructure_retest.py",
            "coverage_audit": "audit_infrastructure_retest.py",
            "finalizer": "finalize_infrastructure_retest.py",
            "verifier": "verify_infrastructure_retest.py",
        }.items()
    }
    manifest = {
        "schema_version": 1,
        "repair_id": "experiment-17-four-failure-infrastructure-retest-v1",
        "date": date.today().isoformat(),
        "scope": (
            "post-completion infrastructure repair and current-source retest; frozen experiment-17 "
            "plans, failures, results, and summary remain unchanged"
        ),
        "manifests": manifests,
        "tools": tools,
        "runs": {
            "startup_failure": record(
                FAILED_RUN,
                sample_count=4,
                status_counts={"failed": 4},
                failure_kind="runner_virtual_environment_path_resolution",
                preserved=True,
            ),
            "successful_retest": record(
                SUCCESS_RUN,
                sample_count=4,
                status_counts={"success": 4},
            ),
            "coverage": record(
                COVERAGE,
                anchors=17,
                portfolio_union=17,
                complete_cases=4,
            ),
        },
        "case_results": [
            {
                "sample_id": item["sample_id"],
                "case_id": item["case_id"],
                "anchors": item["anchors"],
                "portfolio_covered": item["covered"]["portfolio_union"],
                "lane_best": item["covered"]["lane_best"],
                "baseline_best": item["covered"]["baseline_best"],
            }
            for item in coverage["cases"]
        ],
        "compiler_results": [
            {
                "sample_id": item["sample_id"],
                "versions": sorted(
                    {module["long_version"] for module in item["compiler_modules"]}
                ),
                "soljson_sha256": sorted(
                    {module["soljson_sha256"] for module in item["compiler_modules"]}
                ),
            }
            for item in success["samples"]
        ],
        "target_scope": {
            "case_id": "yield-m7",
            "dependency_only_sections": 4,
            "dependency_only_contracts": [
                "ISourceMock",
                "UniswapV3FactoryMock",
                "UniswapV3OracleLibraryMock",
                "UniswapV3PoolMock",
            ],
            "dependency_only_functions": 7,
        },
        "model_calls": 0,
        "dataset_changes": 0,
        "historical_artifacts_overwritten": 0,
    }
    write_json(MANIFEST, manifest)
    print(json.dumps({"cases": 4, "anchors": "17/17", "status": "sealed"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
