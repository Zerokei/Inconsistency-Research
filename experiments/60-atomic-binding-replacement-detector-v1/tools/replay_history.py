#!/usr/bin/env python3
"""Normalize the frozen experiments 57-59 semantic results without new model calls."""

from __future__ import annotations

import argparse
import json
from typing import Any

from common60 import EXP_DIR, load_json, relative, sha256_file, verify_binding, write_json


CONFIG = EXP_DIR / "config/historical-replay-v1.json"
OUTPUT = EXP_DIR / "evaluation/historical-semantic-replay-v1.json"


def status_map(predicates: dict[str, Any]) -> dict[str, str]:
    return {
        key: value if isinstance(value, str) else value["status"]
        for key, value in predicates.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    config = load_json(CONFIG)
    paths = {name: verify_binding(binding) for name, binding in config["bindings"].items()}
    oracle = load_json(paths["development_oracle"])
    lane_for_family = {row["family_id"]: row["lane_id"] for row in oracle["families"]}

    targets: list[dict[str, Any]] = []
    controls: list[dict[str, Any]] = []

    abr1 = load_json(paths["abr1_evaluation"])
    for row in abr1["outcomes"]:
        item = {
            "semantic_key": row["semantic_family"],
            "lane_id": "principal_binding_contrast",
            "authorization_status": row["authorization_status"],
            "activation_status": row["activation_status"],
            "direction_predicates": row["direction_predicates"],
            "source_relation_id": row["relation_id"],
            "source_experiment": 57,
        }
        (targets if row["arm"] == "target" else controls).append(item)

    abr2 = load_json(paths["abr2_evaluation"])
    abr2_outputs = {
        row["relation_id"]: row
        for row in load_json(paths["abr2_adjudicated_index"])["outputs"]
    }
    for row in abr2["target_relations"]:
        confirmed = next(
            candidate for candidate in row["candidate_results"]
            if candidate["authorization_status"] == "confirmed"
        )
        source = abr2_outputs[confirmed["candidate_relation_id"]]
        targets.append({
            "semantic_key": row["relation_id"],
            "lane_id": "effect_subject_entitlement",
            "authorization_status": source["authorization_status"],
            "activation_status": source["activation_status"],
            "direction_predicates": status_map(source["direction_predicates"]),
            "source_relation_id": source["relation_id"],
            "source_experiment": 58,
        })
    for row in abr2["legal_controls"]:
        source = abr2_outputs[row["relation_id"]]
        controls.append({
            "semantic_key": row["relation_id"],
            "lane_id": "effect_subject_entitlement",
            "authorization_status": source["authorization_status"],
            "activation_status": source["activation_status"],
            "direction_predicates": status_map(source["direction_predicates"]),
            "source_relation_id": source["relation_id"],
            "source_experiment": 58,
        })

    abr3 = load_json(paths["abr3_evaluation"])
    abr3_outputs = {
        row["relation_id"]: row
        for row in load_json(paths["abr3_adjudicated_index"])["outputs"]
    }
    for row in abr3["target_semantic_families"]:
        confirmed = next(
            candidate for candidate in row["candidate_results"]
            if candidate["authorization_status"] == "confirmed"
        )
        source = abr3_outputs[confirmed["relation_id"]]
        targets.append({
            "semantic_key": row["family_id"],
            "lane_id": "ambient_origin_effect_subject",
            "authorization_status": source["authorization_status"],
            "activation_status": source["activation_status"],
            "direction_predicates": status_map(source["direction_predicates"]),
            "source_relation_id": source["relation_id"],
            "source_experiment": 59,
        })
    for row in abr3["legal_controls"]:
        source = abr3_outputs[row["relation_id"]]
        controls.append({
            "semantic_key": row["relation_id"],
            "lane_id": "ambient_origin_effect_subject",
            "authorization_status": source["authorization_status"],
            "activation_status": source["activation_status"],
            "direction_predicates": status_map(source["direction_predicates"]),
            "source_relation_id": source["relation_id"],
            "source_experiment": 59,
        })

    expected_keys = {row["historical_semantic_key"] for row in oracle["families"]}
    target_keys = {row["semantic_key"] for row in targets}
    if target_keys != expected_keys:
        raise RuntimeError(f"historical target identity mismatch: {target_keys ^ expected_keys}")
    for row in targets:
        family = next(
            item for item in oracle["families"]
            if item["historical_semantic_key"] == row["semantic_key"]
        )
        if row["lane_id"] != lane_for_family[family["family_id"]]:
            raise RuntimeError(f"lane mismatch: {row['semantic_key']}")

    metrics = {
        "target_families_confirmed": sum(row["authorization_status"] == "confirmed" for row in targets),
        "target_families_total": len(targets),
        "legal_controls_refuted": sum(row["authorization_status"] == "refuted" for row in controls),
        "legal_controls_total": len(controls),
        "legal_control_false_positives": sum(
            row["authorization_status"] == "confirmed" for row in controls
        ),
        "new_model_calls": 0,
    }
    result = {
        "schema_version": "atomic-binding-replacement-historical-semantic-replay-v1",
        "claim_boundary": (
            "Deterministic normalization of frozen known-development semantic results. "
            "It is not a fresh unified model run and cannot establish Detector v1 recall or precision."
        ),
        "bindings": {
            name: {"path": relative(path), "sha256": sha256_file(path)}
            for name, path in paths.items()
        },
        "targets": sorted(targets, key=lambda item: item["semantic_key"]),
        "controls": sorted(controls, key=lambda item: item["semantic_key"]),
        "metrics": metrics,
        "status": "pass" if (
            metrics["target_families_confirmed"] == 8
            and metrics["legal_controls_total"] == 8
            and metrics["legal_control_false_positives"] == 0
        ) else "fail",
    }
    write_json(OUTPUT, result, check=args.check)
    print(json.dumps({"status": result["status"], **metrics}, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
