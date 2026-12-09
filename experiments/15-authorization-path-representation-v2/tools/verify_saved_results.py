#!/usr/bin/env python3
"""Verify experiment 15's saved hashes, schemas, and terminal result invariants."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve(path: str, repo_root: Path, base: Path | None = None) -> Path:
    value = Path(path)
    if value.is_absolute():
        return value
    return (base or repo_root) / value


def iter_path_hash_pairs(value: Any, location: str = "manifest") -> list[tuple[str, str, str]]:
    pairs: list[tuple[str, str, str]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key.endswith("_path"):
                hash_key = key.removesuffix("_path") + "_sha256"
                if hash_key not in value:
                    raise AssertionError(f"{location}.{key} has no paired {hash_key}")
                pairs.append((f"{location}.{key}", item, value[hash_key]))
            pairs.extend(iter_path_hash_pairs(item, f"{location}.{key}"))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            pairs.extend(iter_path_hash_pairs(item, f"{location}[{index}]"))
    return pairs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("experiments/15-authorization-path-representation-v2/manifest.json"),
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[3]
    manifest_path = resolve(str(args.manifest), repo_root)
    experiment_dir = manifest_path.parent
    manifest = load_json(manifest_path)

    checked_manifest_hashes = 0
    for label, path_text, expected in iter_path_hash_pairs(manifest):
        path = resolve(path_text, repo_root)
        if not path.is_file():
            raise AssertionError(f"{label} does not exist: {path}")
        actual = sha256_file(path)
        if actual != expected:
            raise AssertionError(f"{label} hash mismatch: expected {expected}, got {actual}")
        checked_manifest_hashes += 1

    schema = load_json(resolve(manifest["fact_layer"]["schema_path"], repo_root))
    annotation_schema = load_json(
        resolve(manifest["fact_layer"]["annotation_schema_path"], repo_root)
    )
    Draft202012Validator.check_schema(schema)
    Draft202012Validator.check_schema(annotation_schema)
    validator = Draft202012Validator(schema)

    run_index = load_json(resolve(manifest["results"]["run_index_path"], repo_root))
    if run_index["sample_count"] != manifest["development"]["sample_count"]:
        raise AssertionError("run-index sample count does not match manifest")
    if run_index["status_counts"] != {"success": run_index["sample_count"]}:
        raise AssertionError(f"non-success result in run index: {run_index['status_counts']}")

    checked_facts = 0
    checked_capsules = 0
    for sample in run_index["samples"]:
        plan_path = resolve(sample["plan"], repo_root, experiment_dir)
        if sha256_file(plan_path) != sample["plan_sha256"]:
            raise AssertionError(f"{sample['sample_id']} plan hash mismatch")
        facts_path = resolve(sample["facts"]["path"], repo_root)
        if sha256_file(facts_path) != sample["facts"]["sha256"]:
            raise AssertionError(f"{sample['sample_id']} facts hash mismatch")
        facts = load_json(facts_path)
        validator.validate(facts)
        if facts["provenance"]["extractor_sha256"] != manifest["implementation"]["extractor_sha256"]:
            raise AssertionError(f"{sample['sample_id']} extractor provenance mismatch")
        if {"expected_authorization", "observed_authorization", "violation", "direction"} & set(facts):
            raise AssertionError(f"{sample['sample_id']} contains forbidden judgment fields")
        checked_facts += 1
        for capsule in sample["capsules"]:
            capsule_path = resolve(capsule["path"], repo_root)
            if sha256_file(capsule_path) != capsule["sha256"]:
                raise AssertionError(
                    f"{sample['sample_id']} capsule-{capsule['index']} hash mismatch"
                )
            checked_capsules += 1

    coverage = load_json(resolve(manifest["results"]["summary_path"], repo_root))["verification"]
    if coverage["passed_checks"] != coverage["total_checks"]:
        raise AssertionError("development fact checks are not all passing")
    if not coverage["byte_stable_facts"] or not coverage["byte_stable_capsules"]:
        raise AssertionError("saved double-run comparison is not byte stable")
    if coverage["smoke_status"] != "passed":
        raise AssertionError("saved smoke verification did not pass")

    print(
        json.dumps(
            {
                "status": "passed",
                "manifest_hashes": checked_manifest_hashes,
                "facts": checked_facts,
                "capsules": checked_capsules,
                "fact_checks": f"{coverage['passed_checks']}/{coverage['total_checks']}",
                "byte_stable_samples": coverage["byte_stable_samples"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
