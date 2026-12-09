#!/usr/bin/env python3
"""Losslessly project experiment 56 scalar directions into independent predicates."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/57-binding-direction-predicate-reprojection"
SCOPE_PATH = EXP / "config/scope-v1.json"
ORACLE_PATH = EXP / "evaluation/oracle-v1.json"
RESULT_DIR = EXP / "results/projected"
INDEX_PATH = EXP / "results/projection-index-v1.json"
EVALUATION_PATH = EXP / "evaluation/evaluation-v1.json"

PREDICATE_NAMES = (
    "unauthorized_effect_reachable",
    "authorized_effect_blocked",
)

# A positive scalar establishes only the named direction. It does not refute the
# other independent predicate. `mixed` establishes both; `none` explicitly
# refutes both; `unknown` leaves both unresolved.
DIRECTION_PROJECTION = {
    "escape": ("established", "not_assessed"),
    "blocked": ("not_assessed", "established"),
    "mixed": ("established", "established"),
    "none": ("refuted", "refuted"),
    "unknown": ("unknown", "unknown"),
}


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def projection_basis(direction: str, predicate: str, status: str) -> str:
    if direction == "mixed":
        return f"source scalar direction `mixed` explicitly establishes `{predicate}`"
    if direction == "none":
        return f"source scalar direction `none` explicitly refutes `{predicate}`"
    if direction == "unknown":
        return f"source scalar direction `unknown` leaves `{predicate}` unresolved"
    if status == "established":
        return f"source scalar direction `{direction}` establishes `{predicate}`"
    return (
        f"source scalar direction `{direction}` did not independently assess "
        f"`{predicate}`"
    )


def build() -> tuple[dict[str, bytes], dict[str, Any], dict[str, Any]]:
    scope = load_json(SCOPE_PATH)
    oracle = load_json(ORACLE_PATH)
    source_eval_path = ROOT / scope["source_evaluation"]["path"]
    if sha256_file(source_eval_path) != scope["source_evaluation"]["sha256"]:
        raise ValueError("experiment 56 evaluation hash mismatch")

    source_eval = load_json(source_eval_path)
    by_relation = {item["relation_id"]: item for item in source_eval["outcomes"]}
    target_ids = scope["current_reprojection"]["target_relation_ids"]
    control_ids = scope["current_reprojection"]["control_relation_ids"]
    selected_ids = target_ids + control_ids
    if len(selected_ids) != len(set(selected_ids)):
        raise ValueError("duplicate selected relation")

    oracle_by_relation = {item["relation_id"]: item for item in oracle["relations"]}
    if set(oracle_by_relation) != set(selected_ids):
        raise ValueError("scope and Oracle relation sets differ")

    artifacts: dict[str, bytes] = {}
    projected: dict[str, dict[str, Any]] = {}
    index_records: list[dict[str, Any]] = []

    for relation_id in selected_ids:
        source = by_relation[relation_id]
        if source["arm"] != oracle_by_relation[relation_id]["arm"]:
            raise ValueError(f"arm mismatch for {relation_id}")
        scalar = source["risk_direction"]
        statuses = DIRECTION_PROJECTION[scalar]
        source_verdict = ROOT / source["verdict"]["path"]
        if sha256_file(source_verdict) != source["verdict"]["sha256"]:
            raise ValueError(f"source verdict hash mismatch for {relation_id}")

        output = {
            "schema_version": "direction-predicate-output-v1",
            "relation_id": relation_id,
            "claim_id": source["claim_id"],
            "semantic_family": source["semantic_family"],
            "arm": source["arm"],
            "authorization_status": source["authorization_status"],
            "activation_status": source["activation_status"],
            "source_output": {
                "path": source["verdict"]["path"],
                "sha256": source["verdict"]["sha256"],
                "scalar_direction": scalar,
            },
            "direction_predicates": {
                predicate: {
                    "status": status,
                    "projection_basis": projection_basis(scalar, predicate, status),
                }
                for predicate, status in zip(PREDICATE_NAMES, statuses, strict=True)
            },
        }
        rel_path = f"experiments/57-binding-direction-predicate-reprojection/results/projected/{relation_id}.json"
        payload = canonical_bytes(output)
        artifacts[rel_path] = payload
        projected[relation_id] = output
        index_records.append(
            {
                "relation_id": relation_id,
                "arm": output["arm"],
                "semantic_family": output["semantic_family"],
                "artifact": {"path": rel_path, "sha256": sha256_bytes(payload)},
            }
        )

    index = {
        "schema_version": "direction-predicate-projection-index-v1",
        "source_evaluation": scope["source_evaluation"],
        "mapping": {
            key: {
                PREDICATE_NAMES[0]: value[0],
                PREDICATE_NAMES[1]: value[1],
            }
            for key, value in DIRECTION_PROJECTION.items()
        },
        "records": index_records,
        "routed_out": scope["routed_out"],
    }
    index_payload = canonical_bytes(index)
    artifacts[str(INDEX_PATH.relative_to(ROOT))] = index_payload

    outcomes: list[dict[str, Any]] = []
    target_success = 0
    control_success = 0
    false_positives = 0
    scalar_exact_targets = 0
    authorization_risk_targets = 0
    activation_exact = 0

    for expected in oracle["relations"]:
        relation_id = expected["relation_id"]
        output = projected[relation_id]
        predicates = output["direction_predicates"]
        required_established = expected.get("required_established_predicates", [])
        required_refuted = expected.get("required_refuted_predicates", [])
        predicate_success = all(
            predicates[name]["status"] == "established"
            for name in required_established
        ) and all(
            predicates[name]["status"] == "refuted" for name in required_refuted
        )
        authorization_exact = (
            output["authorization_status"] == expected["expected_authorization_status"]
        )
        activation_is_exact = (
            output["activation_status"] == expected["expected_activation_status"]
        )
        success = predicate_success and authorization_exact and activation_is_exact
        activation_exact += int(activation_is_exact)

        if output["arm"] == "target":
            target_success += int(success)
            authorization_risk_targets += int(output["authorization_status"] == "confirmed")
            old_expected = "escape" if "unauthorized_effect_reachable" in required_established else "blocked"
            scalar_exact_targets += int(output["source_output"]["scalar_direction"] == old_expected)
        else:
            control_success += int(success)
            false_positives += int(output["authorization_status"] == "confirmed")

        outcomes.append(
            {
                "relation_id": relation_id,
                "arm": output["arm"],
                "semantic_family": output["semantic_family"],
                "authorization_status": output["authorization_status"],
                "activation_status": output["activation_status"],
                "direction_predicates": {
                    name: predicates[name]["status"] for name in PREDICATE_NAMES
                },
                "required_established_predicates": required_established,
                "required_refuted_predicates": required_refuted,
                "predicate_success": predicate_success,
                "authorization_exact": authorization_exact,
                "activation_exact": activation_is_exact,
                "success": success,
            }
        )

    target_total = len(target_ids)
    control_total = len(control_ids)
    evaluation = {
        "schema_version": "binding-direction-predicate-evaluation-v1",
        "status": "pass" if target_success == target_total and control_success == control_total else "fail",
        "claim_boundary": oracle["claim_boundary"],
        "comparison": {
            "frozen_experiment_56": {
                "strict_target_success": 3,
                "target_total": 5,
                "strict_target_rate": 0.6,
                "authorization_risk_success": 4,
                "authorization_risk_rate": 0.8,
                "control_success": 5,
                "control_total": 5,
                "false_positives": 0,
            },
            "current_scope_scalar_direction": {
                "strict_target_success": scalar_exact_targets,
                "target_total": target_total,
                "strict_target_rate": scalar_exact_targets / target_total,
                "authorization_risk_success": authorization_risk_targets,
                "authorization_risk_rate": authorization_risk_targets / target_total,
                "control_success": control_success,
                "control_total": control_total,
                "false_positives": false_positives,
            },
            "current_scope_direction_predicates": {
                "target_success": target_success,
                "target_total": target_total,
                "target_detection_rate": target_success / target_total,
                "control_success": control_success,
                "control_total": control_total,
                "control_success_rate": control_success / control_total,
                "false_positives": false_positives,
                "activation_exact": activation_exact,
                "relation_total": target_total + control_total,
            },
        },
        "outcomes": outcomes,
        "interpretation": {
            "scope_effect": "Removing Malt changes the scalar strict denominator from 3/5 to 3/4; this is a scope projection, not improved model behavior.",
            "representation_effect": "Replacing the mutually exclusive scalar with independent predicates credits Lens for the established escape predicate while preserving its independently established blocked predicate.",
            "generalization_limit": "All relations are known development relations selected by an Oracle. The 4/4 rate is focused relation-level detection, not automatic full-project recall or fresh-project generalization."
        },
    }
    evaluation_payload = canonical_bytes(evaluation)
    artifacts[str(EVALUATION_PATH.relative_to(ROOT))] = evaluation_payload
    return artifacts, index, evaluation


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()

    artifacts, _index, evaluation = build()
    if args.write:
        for rel_path, payload in artifacts.items():
            path = ROOT / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
    else:
        mismatches = []
        for rel_path, payload in artifacts.items():
            path = ROOT / rel_path
            if not path.exists() or path.read_bytes() != payload:
                mismatches.append(rel_path)
        if mismatches:
            raise SystemExit(f"projection artifacts differ: {mismatches}")

    print(json.dumps(evaluation["comparison"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
