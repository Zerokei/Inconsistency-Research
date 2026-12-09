#!/usr/bin/env python3
"""Verify experiment-16 saved inputs, hashes, outputs, and terminal claims."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/16-gt-evidence-sufficiency-audit"


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verify_artifact(record: dict[str, str]) -> Path:
    path = ROOT / record["path"]
    require(path.is_file(), f"missing artifact: {record['path']}")
    require(sha256(path) == record["sha256"], f"hash mismatch: {record['path']}")
    return path


def verify_run(path: Path, expected_samples: int) -> dict[str, Any]:
    run = load(path)
    require(run["sample_count"] == expected_samples, f"unexpected sample count: {path}")
    require(run["status_counts"] == {"success": expected_samples}, f"non-success run: {path}")
    for sample in run["samples"]:
        plan = ROOT / "experiments/16-gt-evidence-sufficiency-audit" / sample["plan"]
        if not plan.is_file():
            plan = path.parents[3] / sample["plan"]
        require(plan.is_file(), f"missing plan for {sample['sample_id']}: {sample['plan']}")
        require(sha256(plan) == sample["plan_sha256"], f"plan hash mismatch: {sample['sample_id']}")
        facts = ROOT / sample["facts"]["path"]
        require(sha256(facts) == sample["facts"]["sha256"], f"facts hash mismatch: {sample['sample_id']}")
        for capsule in sample["capsules"]:
            capsule_path = ROOT / capsule["path"]
            require(
                sha256(capsule_path) == capsule["sha256"],
                f"capsule hash mismatch: {sample['sample_id']}/{capsule['index']}",
            )
    return run


def main() -> None:
    manifest = load(EXP / "manifest.json")
    require(manifest["status"] == "complete", "manifest is not complete")
    dataset_manifest = ROOT / manifest["dataset"]["manifest_path"]
    require(sha256(dataset_manifest) == manifest["dataset"]["manifest_sha256"], "dataset manifest drift")
    selection = ROOT / manifest["selection"]["path"]
    require(sha256(selection) == manifest["selection"]["sha256"], "selection drift")
    require(
        sha256(ROOT / manifest["baseline"]["extractor"])
        == manifest["baseline"]["extractor_sha256"],
        "baseline extractor drift",
    )
    for section, pairs in (
        (
            "baseline",
            (
                ("validation_results", "validation_results_sha256"),
                ("audit", "audit_sha256"),
            ),
        ),
        (
            "oracle",
            (("witness_path", "witness_sha256"),),
        ),
        (
            "optimized",
            (
                ("plan_index", "plan_index_sha256"),
                ("extractor", "extractor_sha256"),
                ("materializer", "materializer_sha256"),
                ("run_index", "run_index_sha256"),
                ("repro_run_index", "repro_run_index_sha256"),
                ("audit", "audit_sha256"),
                ("byte_stability", "byte_stability_sha256"),
            ),
        ),
        (
            "results",
            (
                ("summary", "summary_sha256"),
                ("case_matrix", "case_matrix_sha256"),
                ("report", "report_sha256"),
            ),
        ),
    ):
        for path_key, hash_key in pairs:
            record = manifest[section]
            path = ROOT / record[path_key]
            require(path.is_file(), f"missing manifest artifact: {record[path_key]}")
            require(sha256(path) == record[hash_key], f"manifest artifact drift: {record[path_key]}")

    witnesses = load(EXP / "oracle/gt-witnesses-v1.json")
    require(len(witnesses["samples"]) == 26, "witness sample count mismatch")
    anchors = [anchor for sample in witnesses["samples"] for anchor in sample["anchors"] if anchor["required"]]
    require(len(anchors) == 99, "required witness anchor count mismatch")
    for anchor in anchors:
        source = ROOT / anchor["path"]
        require(source.is_file(), f"missing witness source: {anchor['path']}")
        require(sha256(source) == anchor["sha256"], f"witness source drift: {anchor['path']}")

    dev_run = verify_run(
        ROOT / "experiments/15-authorization-path-representation-v2/development/results/control-path-facts-v1/run-index.json",
        13,
    )
    baseline_run = verify_run(EXP / "baseline/results/control-path-facts-v1/run-index.json", 13)
    optimized_run = verify_run(EXP / "optimized/results/control-path-facts-v2/run-index.json", 26)
    repro_run = verify_run(EXP / "optimized/repro/control-path-facts-v2/run-index.json", 26)

    require(
        optimized_run["extractor_sha256"] == sha256(EXP / "tools/extract_control_path_facts_v2.py"),
        "optimized extractor drift",
    )
    require(
        optimized_run["materializer_sha256"] == sha256(EXP / "tools/materialize_capsule_v2.py"),
        "optimized materializer drift",
    )
    by_id = {item["sample_id"]: item for item in optimized_run["samples"]}
    repro_by_id = {item["sample_id"]: item for item in repro_run["samples"]}
    for sample_id, left in by_id.items():
        right = repro_by_id[sample_id]
        require(left["facts"]["sha256"] == right["facts"]["sha256"], f"unstable facts: {sample_id}")
        require(
            [item["sha256"] for item in left["capsules"]]
            == [item["sha256"] for item in right["capsules"]],
            f"unstable capsules: {sample_id}",
        )

    baseline_audit = load(EXP / "baseline/evaluation/witness-coverage-v1.json")["summary"]
    optimized_audit = load(EXP / "optimized/evaluation/witness-coverage-v2.json")["summary"]
    require(baseline_audit["capsule_covered_anchors"] == 70, "baseline anchor total drift")
    require(baseline_audit["capsule_evidence_complete"] == 10, "baseline completeness drift")
    require(optimized_audit["capsule_covered_anchors"] == 99, "optimized anchor total drift")
    require(optimized_audit["capsule_evidence_complete"] == 26, "optimized completeness drift")
    require(optimized_audit["capsule_candidate_sufficient"] == 25, "candidate connectivity drift")
    require(optimized_audit["capsule_sufficient"] == 19, "confirmed connectivity drift")

    stability = load(EXP / "optimized/evaluation/byte-stability-v2.json")
    require(stability["successful_pairs"] == 26, "stability sample count drift")
    require(stability["all_successful_facts_byte_identical"], "facts are not byte stable")
    require(stability["all_successful_capsules_byte_identical"], "capsules are not byte stable")

    summary = load(EXP / "evaluation/summary-v1.json")
    for record in summary["inputs"].values():
        if isinstance(record, list):
            for item in record:
                verify_artifact(item)
        else:
            verify_artifact(record)
    matrix_path = verify_artifact(summary["matrix"])
    matrix = load(matrix_path)["samples"]
    require(len(matrix) == 26, "case matrix count mismatch")
    require(
        all(item["semantic_recovery"]["status"] == "not_run" for item in matrix),
        "semantic recovery boundary drift",
    )
    require(
        len(dev_run["samples"]) + len(baseline_run["samples"]) == 26,
        "baseline population mismatch",
    )
    print(
        json.dumps(
            {
                "status": "verified",
                "samples": 26,
                "anchors": 99,
                "optimized_evidence_complete": 26,
                "optimized_candidate_sufficient": 25,
                "optimized_confirmed_sufficient": 19,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
