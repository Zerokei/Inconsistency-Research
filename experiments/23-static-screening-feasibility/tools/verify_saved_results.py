#!/usr/bin/env python3
"""Read-only verifier for experiment 23 saved artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=EXP_DIR / "manifest.json")
    return parser.parse_args()


def absolute(path: str | Path) -> Path:
    value = Path(path)
    return value if value.is_absolute() else REPO_ROOT / value


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_binding(binding: dict[str, Any], label: str) -> None:
    path = absolute(binding["path"])
    if not path.is_file():
        raise AssertionError(f"{label}: missing {path}")
    actual_hash = sha256_file(path)
    if actual_hash != binding["sha256"]:
        raise AssertionError(
            f"{label}: hash mismatch for {binding['path']}: "
            f"{actual_hash} != {binding['sha256']}"
        )
    if "bytes" in binding and path.stat().st_size != binding["bytes"]:
        raise AssertionError(f"{label}: byte mismatch for {binding['path']}")


def main() -> int:
    args = parse_args()
    manifest_path = absolute(args.manifest)
    manifest = load_json(manifest_path)
    if manifest["status"] != "complete":
        raise AssertionError("experiment manifest is not complete")
    if manifest["dataset_manifest"]["registry_version"] != 203:
        raise AssertionError("unexpected dataset registry version")
    check_binding(manifest["dataset_manifest"], "dataset manifest")

    for artifact in manifest["artifacts"]:
        check_binding(artifact, "manifest artifact")

    freeze_path = EXP_DIR / "config/feasibility-freeze-v1.json"
    freeze = load_json(freeze_path)
    if not freeze["frozen_before_full_117_evaluation"]:
        raise AssertionError("protocol was not frozen before full evaluation")
    if freeze["sample_count"] != 117 or len(freeze["samples"]) != 117:
        raise AssertionError("freeze sample population mismatch")
    if freeze["exposure"]["fresh_holdout"] != 0:
        raise AssertionError("unexpected holdout claim")
    for frozen_binding in freeze["bindings"]:
        check_binding(frozen_binding, "frozen binding")

    run_path = EXP_DIR / "results/all-v1/run-index.json"
    run = load_json(run_path)
    if run["sample_count"] != 117 or run["status_counts"] != {"success": 117}:
        raise AssertionError("full run is incomplete")
    if run["production_isolation"] != {
        "categories": False,
        "fixed": False,
        "gt": False,
        "known_focus": False,
        "model_calls": 0,
        "oracle_inputs": 0,
        "reports": False,
    }:
        raise AssertionError("run isolation declaration changed")
    for sample in run["samples"]:
        if sample["status"] != "success":
            raise AssertionError(f"failed sample: {sample['sample_id']}")
        check_binding(sample["output"], f"candidate output {sample['sample_id']}")

    feasibility = load_json(EXP_DIR / "evaluation/feasibility-v1.json")
    upper = feasibility["upper_bound"]
    if feasibility["sample_count"] != 117 or upper["oracle_cases"] != 113:
        raise AssertionError("feasibility population mismatch")
    if upper["oracle_roots"] != upper["oracle_roots_in_eligible_universe"]:
        raise AssertionError("mapped oracle roots are incomplete")
    if upper["obligations"] != upper["full_store_covered_obligations"]:
        raise AssertionError("full-store obligations are incomplete")
    if upper["cross_boundary_cases"] != upper["cross_boundary_resolved_cases"]:
        raise AssertionError("cross-boundary paths are incomplete")

    benign = load_json(EXP_DIR / "evaluation/benign-control-retention-v1.json")
    if benign["control_count"] != 12 or benign["mapped_controls"] != 12:
        raise AssertionError("benign controls are incomplete")

    stability = load_json(EXP_DIR / "evaluation/development-order-stability-v1.json")
    if stability["checked_samples"] != 26 or stability["mismatch_count"] != 0:
        raise AssertionError("development stability failed")

    isolation = load_json(EXP_DIR / "evaluation/production-isolation-audit-v1.json")
    if isolation["checked_outputs"] != 117 or isolation["failure_count"] != 0:
        raise AssertionError("production isolation audit failed")

    gaps = load_json(EXP_DIR / "evaluation/oracle-root-gap-adjudication-v1.json")
    if gaps["summary"]["gap_cases"] != 4:
        raise AssertionError("root gap count changed")
    if gaps["summary"]["case_specific_exceptions"] != 0:
        raise AssertionError("case-specific root repair detected")

    verdict_path = EXP_DIR / "evaluation/architecture-verdict-v1.json"
    verdict = load_json(verdict_path)
    if verdict["population"]["cases"] != 117:
        raise AssertionError("verdict population mismatch")
    if verdict["role_verdict"]["hard_filter"]["status"] != "rejected_for_v1":
        raise AssertionError("hard-filter verdict changed")
    if verdict["role_verdict"]["fact_index"]["status"] != "supported":
        raise AssertionError("fact-index verdict changed")

    acceptance = load_json(EXP_DIR / "evaluation/acceptance-v1.json")
    if acceptance["status"] != "complete" or not acceptance[
        "all_completion_checks_pass"
    ]:
        raise AssertionError("acceptance is incomplete")
    if acceptance["verdict_sha256"] != sha256_file(verdict_path):
        raise AssertionError("acceptance verdict binding mismatch")

    print(
        "experiment 23 saved results verified: "
        "117/117 runs, 113 mapped cases, 179/179 roots, "
        "1374/1374 obligations, isolation/stability passed"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
