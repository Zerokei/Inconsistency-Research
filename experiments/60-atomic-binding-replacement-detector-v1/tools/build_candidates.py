#!/usr/bin/env python3
"""Run all frozen Atomic Binding Replacement lanes over every configured project."""

from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType
from typing import Any

from common60 import (
    EXP_DIR,
    REPO_ROOT,
    digest_value,
    load_json,
    relative,
    sha256_file,
    stable_id,
    verify_binding,
    write_json,
)


CONFIG = EXP_DIR / "config/detector-v1.json"
RELATION_ROOT = EXP_DIR / "results/relations"
CANDIDATE_ROOT = EXP_DIR / "results/candidates"
INDEX = EXP_DIR / "results/candidate-index-v1.json"

EXP53_TOOLS = REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools"
EXP54_TOOLS = REPO_ROOT / "experiments/54-binding-replacement-detector/tools"
EXP58_TOOLS = REPO_ROOT / "experiments/58-abr2-effect-subject-detection/tools"
EXP59_TOOLS = REPO_ROOT / "experiments/59-abr3-origin-subject-detection/tools"
for tool_dir in (EXP59_TOOLS, EXP58_TOOLS, EXP54_TOOLS, EXP53_TOOLS):
    sys.path.insert(0, str(tool_dir))

import build_relation_index as relation54  # noqa: E402
import detect_replacements as detect54  # noqa: E402
from ir_semantics import IRGraph  # noqa: E402


def load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


effect58 = load_module("abr60_effect_subject_lane", EXP58_TOOLS / "build_static.py")
origin59 = load_module("abr60_ambient_origin_lane", EXP59_TOOLS / "build_static.py")


def normalize_claim(raw: dict[str, Any], lane_id: str) -> dict[str, Any]:
    claim = deepcopy(raw)
    claim["schema_version"] = "authorization-binding-replacement-claim-v2"
    claim["origin"] = {
        "detector": "atomic_binding_replacement",
        "detector_version": "v1",
        "lane_id": lane_id,
        "fact_query_id": raw["origin"]["fact_query_id"],
    }
    return claim


def wrap_candidate(
    project_id: str,
    lane_id: str,
    raw_claim: dict[str, Any],
    *,
    score: int | None,
    signals: list[str],
    lane_metadata: dict[str, Any],
) -> dict[str, Any]:
    claim = normalize_claim(raw_claim, lane_id)
    return {
        "schema_version": "atomic-binding-replacement-candidate-v1",
        "candidate_id": stable_id(
            "abr-candidate", "atomic_binding_replacement", "v1", project_id, lane_id,
            raw_claim["claim_id"], length=20,
        ),
        "project_ref": project_id,
        "lane_id": lane_id,
        "priority_score": score,
        "signals": sorted(set(signals)),
        "claim": claim,
        "source_claim": {
            "schema_version": raw_claim["schema_version"],
            "sha256": digest_value(raw_claim),
        },
        "lane_metadata": lane_metadata,
    }


def principal_candidates(project_id: str, relation: dict[str, Any]) -> list[dict[str, Any]]:
    claims = [
        *detect54.call_formal_claims(project_id, relation),
        *detect54.authority_claims(project_id, relation),
        *detect54.state_key_claims(project_id, relation),
    ]
    unique = {claim["claim_id"]: claim for claim in claims}
    return [
        wrap_candidate(
            project_id,
            "principal_binding_contrast",
            claim,
            score=None,
            signals=["atomic_same_consumer_slot_contrast", f"carrier:{claim['carrier_kind']}"],
            lane_metadata={"carrier_kind": claim["carrier_kind"]},
        )
        for claim in sorted(unique.values(), key=lambda item: item["claim_id"])
    ]


def effect_candidates(
    project_id: str,
    ir: dict[str, Any],
    slots: dict[str, Any],
    relation: dict[str, Any],
    graph: IRGraph,
    min_score: int,
) -> list[dict[str, Any]]:
    rows = effect58.effect_subject_claims(project_id, ir, slots, relation, graph, min_score)
    return [
        wrap_candidate(
            project_id,
            "effect_subject_entitlement",
            row["claim"],
            score=row["candidate_score"],
            signals=row["candidate_signals"],
            lane_metadata={key: value for key, value in row.items() if key != "claim"},
        )
        for row in rows
    ]


def origin_candidates(
    project_id: str,
    relation: dict[str, Any],
    graph: IRGraph,
) -> list[dict[str, Any]]:
    rows = origin59.ambient_origin_claims(project_id, relation, graph)
    return [
        wrap_candidate(
            project_id,
            "ambient_origin_effect_subject",
            row["claim"],
            score=row["candidate_score"],
            signals=row["candidate_signals"],
            lane_metadata={key: value for key, value in row.items() if key != "claim"},
        )
        for row in rows
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    config = load_json(CONFIG)
    bound_paths = {name: verify_binding(value) for name, value in config["bindings"].items()}
    ir_index = load_json(bound_paths["ir_index"])
    slot_index = load_json(bound_paths["principal_slot_index"])
    ir_rows = {row["project_id"]: row for row in ir_index["projects"]}
    slot_rows = {row["project_id"]: row for row in slot_index["projects"]}
    lane_config = {row["lane_id"]: row for row in config["lanes"]}

    project_rows = []
    aggregate = {lane_id: 0 for lane_id in lane_config}
    warning_projects: list[dict[str, Any]] = []
    for project_id in config["project_ids"]:
        ir_row = ir_rows[project_id]
        slot_row = slot_rows[project_id]
        ir_path = verify_binding(ir_row["ir"])
        slot_path = verify_binding({"path": slot_row["path"], "sha256": slot_row["sha256"]})
        ir = load_json(ir_path)
        slots = load_json(slot_path)
        graph = IRGraph(ir, ir_row)
        relation = relation54.build_project(ir, ir_row, slots, slot_row["sha256"])
        relation_path = RELATION_ROOT / f"{project_id}.json"
        write_json(relation_path, relation, check=args.check)

        by_lane = {
            "principal_binding_contrast": principal_candidates(project_id, relation),
            "effect_subject_entitlement": effect_candidates(
                project_id,
                ir,
                slots,
                relation,
                graph,
                int(lane_config["effect_subject_entitlement"]["effect_subject_min_score"]),
            ),
            "ambient_origin_effect_subject": origin_candidates(project_id, relation, graph),
        }
        candidates = sorted(
            [candidate for values in by_lane.values() for candidate in values],
            key=lambda item: item["candidate_id"],
        )
        ids = [item["candidate_id"] for item in candidates]
        if len(ids) != len(set(ids)):
            raise RuntimeError(f"duplicate candidate identity: {project_id}")
        metrics_by_lane = {lane_id: len(values) for lane_id, values in by_lane.items()}
        for lane_id, count in metrics_by_lane.items():
            aggregate[lane_id] += count
            threshold = lane_config[lane_id]["soft_warning_candidates_per_project"]
            if count > threshold:
                warning_projects.append({
                    "project_id": project_id,
                    "lane_id": lane_id,
                    "candidate_count": count,
                    "soft_warning_threshold": threshold,
                    "action": "retained_without_truncation",
                })
        bundle = {
            "schema_version": "atomic-binding-replacement-candidate-bundle-v1",
            "detector_id": config["detector_id"],
            "detector_version": config["detector_version"],
            "project_ref": project_id,
            "upstream": {
                "ir": ir_row["ir"],
                "principal_slots": {"path": slot_row["path"], "sha256": slot_row["sha256"]},
                "relation_index": {"path": relative(relation_path), "sha256": sha256_file(relation_path)},
            },
            "selection_policy": config["selection_policy"],
            "candidates": candidates,
            "metrics": {
                "candidate_count": len(candidates),
                "by_lane": metrics_by_lane,
            },
        }
        bundle_path = CANDIDATE_ROOT / f"{project_id}.json"
        write_json(bundle_path, bundle, check=args.check)
        project_rows.append({
            "project_id": project_id,
            "candidate_bundle": {"path": relative(bundle_path), "sha256": sha256_file(bundle_path)},
            "relation_index": {"path": relative(relation_path), "sha256": sha256_file(relation_path)},
            **bundle["metrics"],
        })

    index = {
        "schema_version": "atomic-binding-replacement-candidate-index-v1",
        "detector_config": {"path": relative(CONFIG), "sha256": sha256_file(CONFIG)},
        "projects": project_rows,
        "warnings": warning_projects,
        "metrics": {
            "project_count": len(project_rows),
            "candidate_count": sum(row["candidate_count"] for row in project_rows),
            "by_lane": aggregate,
            "projects_over_soft_warning": len({row["project_id"] for row in warning_projects}),
            "candidate_truncations": 0,
            "top_k": None,
            "model_calls": 0,
        },
    }
    write_json(INDEX, index, check=args.check)
    print(json.dumps(index["metrics"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
