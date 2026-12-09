#!/usr/bin/env python3
"""Read-only verification of saved experiment-21 artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, repo_path, sha256_file


MANIFEST = EXP_DIR / "manifest.json"
FREEZE = EXP_DIR / "config/validation-freeze-v1.json"
RUN = EXP_DIR / "results/full-v1/run-index.json"
ACCEPTANCE = EXP_DIR / "evaluation/acceptance-v1.json"


def verify_binding(binding: dict[str, Any], errors: list[str]) -> None:
    path = repo_path(binding["path"])
    if not path.is_file():
        errors.append(f"missing: {binding['path']}")
        return
    actual_hash = sha256_file(path)
    if actual_hash != binding["sha256"]:
        errors.append(
            f"sha256 mismatch: {binding['path']} {actual_hash} != {binding['sha256']}"
        )
    if "bytes" in binding and path.stat().st_size != binding["bytes"]:
        errors.append(
            f"byte mismatch: {binding['path']} {path.stat().st_size} != {binding['bytes']}"
        )


def main() -> int:
    errors: list[str] = []
    manifest = load_json(MANIFEST)
    freeze = load_json(FREEZE)
    run = load_json(RUN)
    acceptance = load_json(ACCEPTANCE)

    for binding in manifest["artifacts"]:
        verify_binding(binding, errors)
    for binding in freeze["bindings"]:
        verify_binding(binding, errors)
    for binding in acceptance["bindings"]:
        verify_binding(binding, errors)

    if run["sample_count"] != 117 or run["status_counts"] != {"success": 117}:
        errors.append("full run is not 117/117 successful")
    if run["candidate_count"] != 1143:
        errors.append(f"candidate count is {run['candidate_count']}, expected 1143")

    checked_views = 0
    for sample in run["samples"]:
        if sample["status"] != "success":
            errors.append(f"failed sample: {sample['sample_id']}")
            continue
        for candidate in sample["candidates"]:
            if set(candidate["tiers"]) != {"direct", "authorization", "boundary"}:
                errors.append(
                    f"tier mismatch: {sample['sample_id']} {candidate['candidate_id']}"
                )
            for tier, record in candidate["tiers"].items():
                checked_views += 1
                path = repo_path(record["path"])
                if not path.is_file():
                    errors.append(f"missing view: {record['path']}")
                    continue
                if sha256_file(path) != record["sha256"]:
                    errors.append(f"view hash mismatch: {record['path']}")
                if path.stat().st_size != record["bytes"]:
                    errors.append(f"view byte mismatch: {record['path']}")

    if checked_views != 3429:
        errors.append(f"checked {checked_views} views, expected 3429")
    expected_checks = {
        "all_cases_success": True,
        "all_top10_candidate_views": True,
        "entrypoint_and_entry_caller_100_percent": True,
        "development_adaptive_fact_coverage_at_least_90_percent": True,
        "validation_top10_recovered_typed_obligation_coverage_at_least_90_percent": False,
        "cross_boundary_typed_obligation_coverage_at_least_85_percent": True,
        "adaptive_median_byte_ratio_at_most_25_percent": True,
        "development_byte_stability_100_percent": True,
    }
    if acceptance["checks"] != expected_checks:
        errors.append("acceptance checks differ from the frozen result")
    if acceptance["frozen_v1_accepted"] is not False:
        errors.append("frozen v1 must remain recorded as failed")
    if acceptance["model_calls"] != 0 or manifest["policy"]["model_calls"] != 0:
        errors.append("model call count must remain zero")
    if manifest["status"] != "complete_with_failed_primary_acceptance":
        errors.append("manifest status mismatch")

    result = {
        "ok": not errors,
        "experiment": manifest["experiment"],
        "checked_manifest_artifacts": len(manifest["artifacts"]),
        "checked_freeze_bindings": len(freeze["bindings"]),
        "checked_acceptance_bindings": len(acceptance["bindings"]),
        "checked_views": checked_views,
        "errors": errors,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
