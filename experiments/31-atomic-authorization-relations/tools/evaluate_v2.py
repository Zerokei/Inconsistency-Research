#!/usr/bin/env python3
"""Evaluation-only audit of whether each exposed relation fits in one v2 atom."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common31 import EXP_DIR, load_json, rel, repo_path, sha256_file, write_json


INDEX = EXP_DIR / "results/index-v2.json"
REQUIREMENTS = repo_path("experiments/30-caller-context-authorization-closure/evaluation/requirements-v1.json")
OUTPUT = EXP_DIR / "evaluation/evidence-v2.json"


def unit_match(unit: dict[str, Any], requirement: dict[str, Any]) -> bool:
    if unit["canonical_name"] != requirement["canonical_name"]:
        return False
    text = unit["source_text"]
    if any(marker not in text for marker in requirement.get("markers_all", [])):
        return False
    if any(marker in text for marker in requirement.get("markers_absent", [])):
        return False
    return True


def evaluate() -> dict[str, Any]:
    index = load_json(INDEX)
    requirements = load_json(REQUIREMENTS)
    projects = {row["sample_id"]: row for row in index["projects"]}
    rows = []
    for relation in requirements["relations"]:
        project = projects[relation["sample_id"]]
        task_path = next(
            row["task"]["path"]
            for row in load_json(repo_path(index["bindings"]["closure_index"]["path"]))["tasks"]
            if row["sample_id"] == relation["sample_id"]
        )
        task = load_json(repo_path(task_path))
        units = {unit["function_ref"]: unit for unit in task["source_units"]}
        atom_matches = []
        atom_diagnostics = []
        for atom_row in project["atom_index"]:
            atom = load_json(repo_path(atom_row["path"]))
            selected = [units[ref] for ref in atom["source_function_refs"]]
            keys_found = {
                required["key"]: any(unit_match(unit, required) for unit in selected)
                for required in relation["required_units"]
            }
            entrypoints_found = {
                name: any(unit["canonical_name"] == name for unit in selected)
                for name in relation["required_entrypoints"]
            }
            complete = all(keys_found.values()) and all(entrypoints_found.values())
            if complete:
                atom_matches.append(atom["atom_id"])
            atom_diagnostics.append(
                {
                    "atom_id": atom["atom_id"],
                    "family": atom["family"],
                    "required_units_found": keys_found,
                    "required_entrypoints_found": entrypoints_found,
                    "complete": complete,
                }
            )
        packet_matches = [
            packet["packet_id"]
            for packet in project["packet_index"]
            if set(packet["atom_ids"]) & set(atom_matches)
        ]
        rows.append(
            {
                "relation_id": relation["relation_id"],
                "sample_id": relation["sample_id"],
                "evidence_ceiling": relation["evidence_ceiling"],
                "complete_in_single_atom": bool(atom_matches),
                "matching_atom_ids": atom_matches,
                "complete_in_single_packet": bool(packet_matches),
                "matching_packet_ids": packet_matches,
                "atom_diagnostics": atom_diagnostics,
            }
        )
    result = {
        "schema_version": "atomic-authorization-evidence-evaluation-v2",
        "status": "evaluation_only_after_v2_materialization",
        "bindings": {
            "index": {"path": rel(INDEX), "sha256": sha256_file(INDEX)},
            "requirements": {"path": rel(REQUIREMENTS), "sha256": sha256_file(REQUIREMENTS)},
        },
        "relations": rows,
        "summary": {
            "relations": len(rows),
            "complete_in_single_atom": sum(row["complete_in_single_atom"] for row in rows),
            "complete_in_single_packet": sum(row["complete_in_single_packet"] for row in rows),
        },
    }
    write_json(OUTPUT, result)
    return result


def main() -> int:
    result = evaluate()
    print(
        f"single_atom={result['summary']['complete_in_single_atom']}/{result['summary']['relations']} "
        f"single_packet={result['summary']['complete_in_single_packet']}/{result['summary']['relations']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
