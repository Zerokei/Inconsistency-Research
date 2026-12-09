#!/usr/bin/env python3
"""Measure benign-control retention as workload, never as false positives."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any

from candidate_strategies import adjacency, eligible, load_project
from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


CONTROLS = (
    REPO_ROOT
    / "experiments/14-authorization-path-representation/evaluation/frozen/benign-controls-v1.json"
)
EXP14_INPUTS = (
    REPO_ROOT / "experiments/14-authorization-path-representation/inputs/index.json"
)
BUDGETS = ("absolute_010", "store_fraction_0.20", "item_fraction_1.00")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-run", required=True, type=Path)
    parser.add_argument("--feasibility", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def case_id_for_exp14_samples() -> dict[str, str]:
    result = {}
    for group in load_json(EXP14_INPUTS)["groups"]:
        case_ids = {
            item["registered_path"].split("/")[2]
            for item in group["sources"]
            if item["registered_path"].startswith("datasets/test_cases/")
        }
        if len(case_ids) != 1:
            raise RuntimeError(
                f"ambiguous experiment-14 sample: {group['sample_id']} {case_ids}"
            )
        result[group["sample_id"]] = next(iter(case_ids))
    return result


def matching_target_refs(project: Any, source_refs: list[dict[str, Any]]) -> set[str]:
    sources = {item["id"]: item["path"] for item in project.catalog["sources"]}
    targets: set[str] = set()
    for function in project.functions.values():
        ref = function.get("source_ref")
        if not ref:
            continue
        path = sources.get(ref["source_id"], "")
        for source in source_refs:
            if not (path == source["file"] or path.endswith("/" + source["file"])):
                continue
            if source["start_line"] <= ref["line_end"] and ref["line_start"] <= source["end_line"]:
                targets.add(function["id"])
    return targets


def roots_reaching_targets(project: Any, targets: set[str]) -> set[str]:
    reverse: dict[str, set[str]] = defaultdict(set)
    for source, destinations in adjacency(project).items():
        for destination in destinations:
            reverse[destination].add(source)
    queue = deque(sorted(targets))
    ancestors = set(targets)
    while queue:
        current = queue.popleft()
        for source in sorted(reverse.get(current, set())):
            if source in ancestors:
                continue
            ancestors.add(source)
            queue.append(source)
    return {
        ref for ref in ancestors if ref in project.functions and eligible(project.functions[ref])
    }


def main() -> int:
    args = parse_args()
    run_path = args.candidate_run if args.candidate_run.is_absolute() else REPO_ROOT / args.candidate_run
    feasibility_path = args.feasibility if args.feasibility.is_absolute() else REPO_ROOT / args.feasibility
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    feasibility = load_json(feasibility_path)
    controls = load_json(CONTROLS)["controls"]
    case_map = case_id_for_exp14_samples()
    sample_by_case = {item["case_id"]: item for item in run["samples"]}
    feasibility_cases = {
        item["sample_id"]: item for item in feasibility["cases"]
    }
    strategy_counts: dict[str, dict[str, Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    rows = []
    for control in controls:
        case_id = case_map[control["sample_id"]]
        sample = sample_by_case[case_id]
        payload = load_json(repo_path(sample["output"]["path"]))
        project = load_project(repo_path(payload["project_store"]["path"]))
        targets = matching_target_refs(project, control["source_refs"])
        roots = roots_reaching_targets(project, targets)
        feasibility_case = feasibility_cases[sample["sample_id"]]
        strategies: dict[str, Any] = {}
        for strategy, result in feasibility_case["strategies"].items():
            budget_results = {}
            strategy_items = payload["strategies"][strategy]["candidates"]
            for budget in BUDGETS:
                selected_count = result["budgets"][budget]["selected_items"]
                selected_roots = {
                    ref
                    for item in strategy_items[:selected_count]
                    for ref in item["root_refs"]
                }
                retained = bool(selected_roots & roots)
                budget_results[budget] = {
                    "retained": retained,
                    "selected_control_root_refs": sorted(selected_roots & roots),
                }
                counts = strategy_counts[strategy][budget]
                counts["controls"] += 1
                counts["mapped_controls"] += int(bool(roots))
                counts["retained_controls"] += int(retained)
            strategies[strategy] = budget_results
        rows.append(
            {
                "control_id": control["control_id"],
                "case_id": case_id,
                "sample_id": sample["sample_id"],
                "scenario": control["scenario"],
                "target_function_refs": sorted(targets),
                "control_root_refs": sorted(roots),
                "mapped": bool(roots),
                "strategies": strategies,
            }
        )
    summary = {
        strategy: {
            budget: {
                **dict(counts),
                "retention_rate": (
                    counts["retained_controls"] / counts["mapped_controls"]
                    if counts["mapped_controls"]
                    else None
                ),
            }
            for budget, counts in sorted(budgets.items())
        }
        for strategy, budgets in sorted(strategy_counts.items())
    }
    output = {
        "schema_version": 1,
        "purpose": "benign-control candidate retention as downstream workload; not false-positive measurement",
        "candidate_run": rel(run_path),
        "candidate_run_sha256": sha256_file(run_path),
        "feasibility": rel(feasibility_path),
        "feasibility_sha256": sha256_file(feasibility_path),
        "benign_controls": rel(CONTROLS),
        "benign_controls_sha256": sha256_file(CONTROLS),
        "warning": "candidate retention does not assert that a control is vulnerable; absence does not prove safety",
        "control_count": len(rows),
        "mapped_controls": sum(item["mapped"] for item in rows),
        "summary": summary,
        "controls": rows,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print({"controls": len(rows), "mapped": output["mapped_controls"], "summary": summary})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
