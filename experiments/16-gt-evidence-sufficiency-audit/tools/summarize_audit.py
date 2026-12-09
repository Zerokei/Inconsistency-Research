#!/usr/bin/env python3
"""Build the experiment-16 case matrix and aggregate audit summary."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact(path: Path, root: Path) -> dict[str, str]:
    return {"path": str(path.relative_to(root)), "sha256": sha256_file(path)}


def run_samples(paths: list[Path]) -> dict[str, dict[str, Any]]:
    samples: dict[str, dict[str, Any]] = {}
    for path in paths:
        for sample in load_json(path)["samples"]:
            if sample["sample_id"] in samples:
                raise ValueError(f"duplicate sample: {sample['sample_id']}")
            samples[sample["sample_id"]] = sample
    return samples


def gap_kind(anchor: dict[str, Any]) -> str:
    if anchor["covered"]:
        return "covered"
    if not anchor["source_present"]:
        return "missing_compilation_root"
    if not anchor["index_covered"]:
        return "index_missing"
    if anchor["detail_node_types"]:
        return "role_inadequate"
    return "indexed_not_expanded"


def distribution(values: list[int]) -> dict[str, int]:
    ordered = sorted(values)
    return {
        "min": ordered[0],
        "median": round(statistics.median(ordered)),
        "p90": ordered[max(0, (len(ordered) * 9 + 9) // 10 - 1)],
        "max": ordered[-1],
        "total": sum(ordered),
    }


def size_summary(
    rows: dict[str, dict[str, Any]], root: Path
) -> dict[str, Any]:
    facts_bytes = [row["facts"]["bytes"] for row in rows.values()]
    capsule_bytes = [sum(item["bytes"] for item in row["capsules"]) for row in rows.values()]
    emitted_functions = [row["facts"]["metrics"]["emitted_functions"] for row in rows.values()]
    statuses: list[str] = []
    for row in rows.values():
        facts = load_json(root / row["facts"]["path"])
        statuses.extend(capsule["status"] for capsule in facts["capsules"])
    return {
        "facts_bytes_per_sample": distribution(facts_bytes),
        "capsule_bytes_per_sample": distribution(capsule_bytes),
        "emitted_functions_per_sample": distribution(emitted_functions),
        "capsule_statuses": dict(sorted(Counter(statuses).items())),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = args.repo_root.resolve()
    exp = root / "experiments/16-gt-evidence-sufficiency-audit"
    baseline_audit_path = exp / "baseline/evaluation/witness-coverage-v1.json"
    optimized_audit_path = exp / "optimized/evaluation/witness-coverage-v2.json"
    dev_run_path = root / "experiments/15-authorization-path-representation-v2/development/results/control-path-facts-v1/run-index.json"
    val_run_path = exp / "baseline/results/control-path-facts-v1/run-index.json"
    optimized_run_path = exp / "optimized/results/control-path-facts-v2/run-index.json"
    repro_run_path = exp / "optimized/repro/control-path-facts-v2/run-index.json"
    stability_path = exp / "optimized/evaluation/byte-stability-v2.json"
    witness_path = exp / "oracle/gt-witnesses-v1.json"

    baseline_audit = load_json(baseline_audit_path)
    optimized_audit = load_json(optimized_audit_path)
    witnesses = load_json(witness_path)
    baseline_runs = run_samples([dev_run_path, val_run_path])
    optimized_runs = run_samples([optimized_run_path])
    baseline_by_id = {item["sample_id"]: item for item in baseline_audit["samples"]}
    optimized_by_id = {item["sample_id"]: item for item in optimized_audit["samples"]}
    witness_by_id = {item["sample_id"]: item for item in witnesses["samples"]}

    matrix: list[dict[str, Any]] = []
    gap_totals: Counter[str] = Counter()
    for sample_id in sorted(optimized_by_id, key=lambda value: int(value.split("-")[1])):
        baseline = baseline_by_id[sample_id]
        optimized = optimized_by_id[sample_id]
        witness = witness_by_id[sample_id]
        baseline_run = baseline_runs[sample_id]
        optimized_run = optimized_runs[sample_id]
        gaps = Counter(
            gap_kind(anchor)
            for anchor in baseline.get("facts_anchors", [])
            if anchor["required"] and not anchor["covered"]
        )
        gap_totals.update(gaps)
        if optimized["capsule_sufficient"]:
            relation_status = "confirmed_static_connectivity"
        elif optimized["capsule_candidate_sufficient"]:
            relation_status = "source_compatible_binding_only"
        else:
            relation_status = "evidence_complete_semantic_binding_missing"
        matrix.append(
            {
                "sample_id": sample_id,
                "split": optimized["split"],
                "case_id": optimized["case_id"],
                "required_anchors": optimized["required_anchor_count"],
                "baseline": {
                    "covered_anchors": baseline["capsule_covered_anchor_count"],
                    "evidence_complete": baseline["capsule_evidence_complete"],
                    "confirmed_sufficient": baseline["capsule_sufficient"],
                    "candidate_sufficient": baseline["capsule_candidate_sufficient"],
                    "gap_kinds": dict(sorted(gaps.items())),
                    "facts_bytes": baseline_run["facts"]["bytes"],
                    "capsule_bytes": sum(item["bytes"] for item in baseline_run["capsules"]),
                },
                "optimized": {
                    "covered_anchors": optimized["capsule_covered_anchor_count"],
                    "evidence_complete": optimized["capsule_evidence_complete"],
                    "confirmed_sufficient": optimized["capsule_sufficient"],
                    "candidate_sufficient": optimized["capsule_candidate_sufficient"],
                    "relation_status": relation_status,
                    "facts_bytes": optimized_run["facts"]["bytes"],
                    "capsule_bytes": sum(item["bytes"] for item in optimized_run["capsules"]),
                },
                "semantic_recovery": {
                    "status": "not_run",
                    "reason": "本实验只审计静态证据充分性；不以 Oracle 驱动模型判断，也不把证据存在等同于语义层检出。",
                },
                "evidence_ceiling": {
                    "kinds": sorted({item["kind"] for item in witness["evidence_ceiling"]}),
                    "affects": sorted({item["affects"] for item in witness["evidence_ceiling"]}),
                    "statements": len(witness["evidence_ceiling"]),
                },
            }
        )

    matrix_output = {
        "schema_version": 1,
        "samples": matrix,
    }
    evaluation_dir = exp / "evaluation"
    evaluation_dir.mkdir(parents=True, exist_ok=True)
    matrix_path = evaluation_dir / "case-matrix-v1.json"
    matrix_path.write_bytes(canonical_bytes(matrix_output))

    baseline_sizes = size_summary(baseline_runs, root)
    optimized_sizes = size_summary(optimized_runs, root)
    summary = {
        "schema_version": 1,
        "inputs": {
            "witnesses": artifact(witness_path, root),
            "baseline_audit": artifact(baseline_audit_path, root),
            "optimized_audit": artifact(optimized_audit_path, root),
            "baseline_runs": [artifact(dev_run_path, root), artifact(val_run_path, root)],
            "optimized_run": artifact(optimized_run_path, root),
            "optimized_repro_run": artifact(repro_run_path, root),
            "byte_stability": artifact(stability_path, root),
        },
        "population": {
            "samples": len(matrix),
            "required_anchors": optimized_audit["summary"]["required_anchors"],
            "development_samples": sum(item["split"] == "schema_development" for item in matrix),
            "validation_samples": sum(item["split"] == "representation_validation" for item in matrix),
        },
        "baseline": {
            "audit": baseline_audit["summary"],
            "gap_anchors_by_cause": dict(sorted(gap_totals.items())),
            "sizes": baseline_sizes,
        },
        "optimized": {
            "audit": optimized_audit["summary"],
            "sizes": optimized_sizes,
            "run_success": load_json(optimized_run_path)["status_counts"],
            "byte_stability": {
                key: load_json(stability_path)[key]
                for key in (
                    "sample_count",
                    "successful_pairs",
                    "all_successful_facts_byte_identical",
                    "all_successful_capsules_byte_identical",
                )
            },
        },
        "interpretation": {
            "evidence_complete": "全部所需源码锚点都有角色相符的详细事实；不要求关系绑定已由源码证明。",
            "candidate_sufficient": "证据完整，且允许 source-compatible dynamic dispatch candidate 后处于同一分量；部署绑定仍是 unresolved。",
            "confirmed_sufficient": "证据完整，且无需 source-compatible dispatch candidate 即处于同一静态关系分量。",
            "semantic_recovery": "not_run",
            "validation_note": "validation 在基线审计后参与了缺口分析，因此优化结果是 paired remediation，不是未见 holdout 泛化率。",
        },
        "matrix": artifact(matrix_path, root),
    }
    summary_path = evaluation_dir / "summary-v1.json"
    summary_path.write_bytes(canonical_bytes(summary))
    print(json.dumps({"summary": str(summary_path), "matrix": str(matrix_path)}, sort_keys=True))


if __name__ == "__main__":
    main()
