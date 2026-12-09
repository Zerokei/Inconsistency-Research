#!/usr/bin/env python3
"""Zero-model audit of the experiment-50 evidence obligation oracle."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from common50 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json
from evidence_index import frame_summary, resolve_frames


INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
OPAQUE_MAP = EXP_DIR / "config/opaque-map-v1.json"
ORACLE = EXP_DIR / "evaluation/evidence-obligations-v1.json"
OUTPUT = EXP_DIR / "results/evidence-obligation-audit-v1.json"


def frame_result(ir: dict[str, Any], selector: str) -> dict[str, Any]:
    value = resolve_frames(ir, selector)
    return {
        "status": value["status"],
        "evidence_ceiling": "source_confirmable" if value["matches"] else "requires_dependency_source",
        "matches": [frame_summary(frame) for frame in value["matches"]],
    }


def state_result(ir: dict[str, Any], index: dict[str, Any], obligation: dict[str, Any]) -> dict[str, Any]:
    selector = obligation["selector"]
    needle = selector.casefold()
    exact = [state for state in index["states"] if selector in {state.get("id"), state.get("name")}]
    matches = exact or [state for state in index["states"] if needle in str(state.get("name", "")).casefold()]
    status = "resolved" if len(matches) == 1 else "ambiguous" if matches else "unavailable"
    by_id = {frame["id"]: frame for frame in ir["frames"]}
    writers = sorted({
        by_id[frame_id]["name"]
        for state in matches
        for frame_id in state.get("writer_function_refs", [])
        if frame_id in by_id
    })
    return {
        "status": status,
        "evidence_ceiling": "source_confirmable" if matches else "requires_dependency_source",
        "matches": copy.deepcopy(matches),
        "writer_names": writers,
    }


def boundary_result(ir: dict[str, Any], index: dict[str, Any], obligation: dict[str, Any]) -> dict[str, Any]:
    needle = obligation["target_text"].casefold()
    frame_name = obligation.get("frame_name")
    by_id = {frame["id"]: frame for frame in ir["frames"]}
    edges = []
    for edge in index["edges"]:
        if frame_name and by_id[edge["caller_frame_id"]]["name"] != frame_name:
            continue
        searchable = json.dumps({
            "target": edge.get("target"),
            "target_names": edge.get("target_names"),
            "unresolved_kind": edge.get("unresolved_kind"),
        }, ensure_ascii=False, sort_keys=True).casefold()
        if needle in searchable:
            edges.append(copy.deepcopy(edge))
    statuses = {edge["resolution_status"] for edge in edges}
    ceilings = {edge["evidence_ceiling"] for edge in edges}
    status = statuses.pop() if len(statuses) == 1 else "ambiguous" if edges else "unavailable"
    ceiling = ceilings.pop() if len(ceilings) == 1 else "source_confirmable" if edges else "requires_dependency_source"
    candidates = sorted({by_id[value]["name"] for edge in edges for value in edge.get("callee_candidates", []) if value in by_id})
    return {"status": status, "evidence_ceiling": ceiling, "edges": edges, "candidate_names": candidates}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    inputs = load_json(INPUT_INDEX)
    opaque = {row["parent_task_id"]: row for row in load_json(OPAQUE_MAP)["rows"]}
    tasks = {row["task_id"]: row for row in inputs["tasks"]}
    oracle = load_json(ORACLE)
    if len(oracle["tasks"]) != 17:
        raise RuntimeError("obligation oracle must contain 17 tasks")
    rows = []
    for task in oracle["tasks"]:
        identity = opaque[task["parent_task_id"]]
        input_row = tasks[identity["task_id"]]
        ir_path = REPO_ROOT / input_row["project"]["ir"]["path"]
        index_path = REPO_ROOT / input_row["project"]["evidence_index"]["path"]
        if sha256_file(ir_path) != input_row["project"]["ir"]["sha256"]:
            raise RuntimeError("bound IR changed")
        if sha256_file(index_path) != input_row["project"]["evidence_index"]["sha256"]:
            raise RuntimeError("bound evidence index changed")
        ir = load_json(ir_path)
        index = load_json(index_path)
        results = []
        for obligation in task["obligations"]:
            if obligation["operation"] == "frame":
                actual = frame_result(ir, obligation["selector"])
            elif obligation["operation"] == "state":
                actual = state_result(ir, index, obligation)
            elif obligation["operation"] == "boundary_contains":
                actual = boundary_result(ir, index, obligation)
            else:
                raise RuntimeError(f"unknown obligation operation: {obligation['operation']}")
            checks = {
                "status": actual["status"] == obligation["expected_status"],
                "evidence_ceiling": actual["evidence_ceiling"] == obligation["expected_ceiling"],
            }
            if obligation.get("required_writer"):
                checks["required_writer"] = obligation["required_writer"] in actual.get("writer_names", [])
            if obligation.get("required_candidate"):
                checks["required_candidate"] = obligation["required_candidate"] in actual.get("candidate_names", [])
            results.append({
                "obligation_id": obligation["id"],
                "operation": obligation["operation"],
                "expected_status": obligation["expected_status"],
                "expected_ceiling": obligation["expected_ceiling"],
                "actual": actual,
                "checks": checks,
                "pass": all(checks.values()),
            })
        rows.append({
            "task_id": identity["task_id"],
            "parent_task_id": task["parent_task_id"],
            "profile": task["profile"],
            "obligations": results,
            "pass": all(row["pass"] for row in results),
        })
    obligations = [item for row in rows for item in row["obligations"]]
    failed = [item["obligation_id"] for item in obligations if not item["pass"]]
    output = {
        "schema_version": "taint-evidence-obligation-audit-v1",
        "status": "pass" if not failed else "fail",
        "bindings": {
            "input_index": {"path": relative(INPUT_INDEX), "sha256": sha256_file(INPUT_INDEX)},
            "opaque_map": {"path": relative(OPAQUE_MAP), "sha256": sha256_file(OPAQUE_MAP)},
            "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
        },
        "summary": {
            "tasks": len(rows),
            "tasks_passed": sum(row["pass"] for row in rows),
            "obligations": len(obligations),
            "obligations_passed": sum(item["pass"] for item in obligations),
            "source_resolvable_tasks": sum(row["profile"] == "source_resolvable" for row in rows),
            "mixed_tasks": sum(row["profile"] == "mixed" for row in rows),
            "evidence_ceiling_tasks": sum(row["profile"] == "evidence_ceiling" for row in rows),
        },
        "failed_obligations": failed,
        "tasks": rows,
        "claim_boundary": (
            "Passing proves that every frozen prior-Taint evidence request can be answered with the expected "
            "source fact or explicit evidence ceiling. It does not prove model query planning or vulnerability judgment."
        ),
    }
    write_json(OUTPUT, output, check=args.check)
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))
    if failed:
        print(json.dumps({"failed_obligations": failed}, ensure_ascii=False, indent=2))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

