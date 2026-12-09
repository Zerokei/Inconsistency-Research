#!/usr/bin/env python3
"""Evaluate normalized triage selections against the private development oracle."""

from __future__ import annotations

import json

from exp27_support import EXP_DIR, load_json, rel, sha256_file, write_json


ORACLE = EXP_DIR / "evaluation/gt-entry-oracle-v1.json"
TRIAGE_DIR = EXP_DIR / "results/triage-normalized-v1"
INPUT_DIR = EXP_DIR / "inputs/triage-v1"
OUTPUT = EXP_DIR / "evaluation/triage-evaluation-v1.json"


def evaluate() -> dict:
    oracle = load_json(ORACLE)
    project_inputs = {}
    selections = {}
    for finding in oracle["findings"]:
        project = finding["opaque_project_id"]
        project_inputs.setdefault(project, load_json(INPUT_DIR / f"{project}.json"))
        selections.setdefault(project, load_json(TRIAGE_DIR / f"{project}.json"))
    matrices = []
    for finding in oracle["findings"]:
        project = finding["opaque_project_id"]
        known_entries = {
            item["entry_ref"] for item in project_inputs[project]["candidate_queue"]
        }
        selected_entries = {
            item["entry_ref"] for item in selections[project]["selected_entries"]
        }
        oracle_refs = {ref for group in finding["entry_groups"] for ref in group}
        unknown = sorted(oracle_refs - known_entries)
        if unknown:
            raise RuntimeError(
                f"oracle references entries absent from the static catalog: {unknown}"
            )
        group_hits = [sorted(set(group) & selected_entries) for group in finding["entry_groups"]]
        if finding["entry_group_policy"] == "all_groups_for_full_path":
            retained = all(group_hits)
        else:
            retained = any(group_hits)
        matrices.append({
            "case_id": finding["case_id"],
            "finding_id": finding["finding_id"],
            "role": finding["role"],
            "opaque_project_id": project,
            "entry_group_policy": finding["entry_group_policy"],
            "group_hits": group_hits,
            "retained_for_decision": retained,
            "loss_stage": None if retained else "semantic_triage",
        })
    controls = []
    for control in oracle["legitimate_controls"]:
        project = control["opaque_project_id"]
        selected_entries = {
            item["entry_ref"] for item in selections[project]["selected_entries"]
        }
        controls.append({
            **control,
            "selected_entry_refs": sorted(
                set(control["entry_refs"]) & selected_entries
            ),
            "retained_for_decision": bool(
                set(control["entry_refs"]) & selected_entries
            ),
        })
    semantic = [item for item in matrices if item["role"] == "semantic_anchor"]
    route = [item for item in matrices if item["role"] == "route_boundary_anchor"]
    output = {
        "schema_version": "semantic-triage-evaluation-v1",
        "status": "complete_before_decision_turns",
        "model_visible": False,
        "oracle_path": rel(ORACLE),
        "oracle_sha256": sha256_file(ORACLE),
        "finding_matrix": matrices,
        "control_matrix": controls,
        "summary": {
            "all_exposed_gt": len(matrices),
            "all_exposed_gt_retained": sum(item["retained_for_decision"] for item in matrices),
            "semantic_anchors": len(semantic),
            "semantic_anchors_retained": sum(item["retained_for_decision"] for item in semantic),
            "route_boundary_anchors": len(route),
            "route_boundary_anchors_retained": sum(item["retained_for_decision"] for item in route),
            "legitimate_controls": len(controls),
            "legitimate_controls_retained": sum(item["retained_for_decision"] for item in controls),
        },
    }
    write_json(OUTPUT, output, replace=True)
    return output


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
