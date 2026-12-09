#!/usr/bin/env python3
"""Read-only verification of saved experiment-22 artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common import EXP_DIR, load_json, repo_path, sha256_file


MANIFEST = EXP_DIR / "manifest.json"
FREEZE = EXP_DIR / "config/regression-freeze-v1.json"
ACCEPTANCE = EXP_DIR / "evaluation/acceptance-v1.json"

STORE_RUNS = {
    "development": (EXP_DIR / "results/development-stores-v1/run-index.json", 26),
    "validation": (EXP_DIR / "results/validation-stores-v1/run-index.json", 82),
    "conditioned": (EXP_DIR / "results/conditioned-stores-v1/run-index.json", 9),
}
VIEW_RUNS = {
    "development": (
        EXP_DIR / "results/development-views-v2/run-index.json",
        26,
        257,
    ),
    "validation": (
        EXP_DIR / "results/validation-views-v1/run-index.json",
        82,
        796,
    ),
    "conditioned": (
        EXP_DIR / "results/conditioned-views-v1/run-index.json",
        9,
        90,
    ),
}


def verify_binding(binding: dict[str, Any], errors: list[str]) -> bool:
    path = repo_path(binding["path"])
    if not path.is_file():
        errors.append(f"missing: {binding['path']}")
        return False
    if path.stat().st_size != binding["bytes"]:
        errors.append(
            f"byte mismatch: {binding['path']} "
            f"{path.stat().st_size} != {binding['bytes']}"
        )
        return False
    actual_hash = sha256_file(path)
    if actual_hash != binding["sha256"]:
        errors.append(
            f"sha256 mismatch: {binding['path']} "
            f"{actual_hash} != {binding['sha256']}"
        )
        return False
    return True


def verify_store_run(
    label: str, path: Path, expected_samples: int, errors: list[str]
) -> tuple[int, int]:
    run = load_json(path)
    samples = run.get("samples", [])
    if run.get("sample_count") != expected_samples or len(samples) != expected_samples:
        errors.append(f"{label} store sample count mismatch")
    if run.get("status_counts") != {"success": expected_samples}:
        errors.append(f"{label} store run is not fully successful")

    checked_catalogs = 0
    checked_shards = 0
    for sample in samples:
        if sample.get("status") != "success":
            errors.append(f"failed store sample: {sample.get('sample_id')}")
            continue
        catalog_binding = sample.get("catalog")
        if not isinstance(catalog_binding, dict):
            errors.append(f"missing catalog binding: {sample.get('sample_id')}")
            continue
        if not verify_binding(catalog_binding, errors):
            continue
        checked_catalogs += 1
        catalog_path = repo_path(catalog_binding["path"])
        catalog = load_json(catalog_path)
        store_dir = catalog_path.parent
        for collection, bindings in catalog.get("shards", {}).items():
            if not isinstance(bindings, list):
                errors.append(
                    f"invalid shard collection: {sample.get('sample_id')} {collection}"
                )
                continue
            for binding in bindings:
                shard_binding = dict(binding)
                shard_binding["path"] = str(store_dir / binding["path"])
                verify_binding(shard_binding, errors)
                checked_shards += 1
    return checked_catalogs, checked_shards


def verify_view_run(
    label: str,
    path: Path,
    expected_samples: int,
    expected_candidates: int,
    errors: list[str],
) -> tuple[int, int]:
    run = load_json(path)
    samples = run.get("samples", [])
    if run.get("sample_count") != expected_samples or len(samples) != expected_samples:
        errors.append(f"{label} view sample count mismatch")
    if run.get("candidate_count") != expected_candidates:
        errors.append(f"{label} view candidate count mismatch")
    if run.get("status_counts") != {"success": expected_samples}:
        errors.append(f"{label} view run is not fully successful")

    checked_views = 0
    checked_continuations = 0
    for sample in samples:
        if sample.get("status") != "success":
            errors.append(f"failed view sample: {sample.get('sample_id')}")
            continue
        candidates = sample.get("candidates", [])
        if sample.get("candidate_count") != len(candidates):
            errors.append(f"candidate count mismatch: {sample.get('sample_id')}")
        for candidate in candidates:
            if verify_binding(candidate["view"], errors):
                checked_views += 1
            if verify_binding(candidate["continuation"], errors):
                checked_continuations += 1
    return checked_views, checked_continuations


def main() -> int:
    errors: list[str] = []
    manifest = load_json(MANIFEST)
    freeze = load_json(FREEZE)
    acceptance = load_json(ACCEPTANCE)

    checked_bindings = 0
    for binding in manifest.get("artifacts", []):
        checked_bindings += int(verify_binding(binding, errors))
    for binding in acceptance.get("artifacts", []):
        checked_bindings += int(verify_binding(binding, errors))
    for key in ("implementation", "development_evidence"):
        for binding in freeze.get(key, []):
            checked_bindings += int(verify_binding(binding, errors))

    checked_catalogs = 0
    checked_shards = 0
    for label, (path, expected_samples) in STORE_RUNS.items():
        catalogs, shards = verify_store_run(label, path, expected_samples, errors)
        checked_catalogs += catalogs
        checked_shards += shards

    checked_views = 0
    checked_continuations = 0
    for label, (path, expected_samples, expected_candidates) in VIEW_RUNS.items():
        views, continuations = verify_view_run(
            label, path, expected_samples, expected_candidates, errors
        )
        checked_views += views
        checked_continuations += continuations

    expected_status = "complete_with_failed_frozen_primary_and_unavailable_holdout"
    if manifest.get("status") != expected_status or acceptance.get("status") != expected_status:
        errors.append("final status mismatch")
    if acceptance["acceptance"]["frozen_primary_validation_coverage"]["passed"]:
        errors.append("frozen primary must remain recorded as failed")
    if acceptance["acceptance"]["fresh_holdout_coverage"]["status"] != "unavailable":
        errors.append("fresh holdout must remain unavailable")
    if manifest["policy"]["model_calls"] != 0:
        errors.append("model call count must remain zero")

    result = {
        "ok": not errors,
        "experiment": manifest.get("experiment"),
        "status": manifest.get("status"),
        "checked_bindings": checked_bindings,
        "checked_catalogs": checked_catalogs,
        "checked_shards": checked_shards,
        "checked_views": checked_views,
        "checked_continuations": checked_continuations,
        "frozen_primary_accepted": False,
        "fresh_holdout": "unavailable",
        "model_calls": 0,
        "errors": errors,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
