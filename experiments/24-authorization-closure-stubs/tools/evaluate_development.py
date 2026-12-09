#!/usr/bin/env python3
"""GT-isolated development evaluation for experiment 24."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any, Iterable

from closure_stubs import (
    build_graph,
    expand_stub,
    load_project,
    stub_sink_function_refs,
)
from common import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    load_json,
    rel,
    repo_path,
    sha256_file,
    write_json,
)


SELECTION = EXP_DIR / "config/development-selection-v1.json"
EXPERIMENT_23_ROOT = (
    REPO_ROOT / "experiments/23-static-screening-feasibility/results/all-v1"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def absolute(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def reachable(graph: dict[str, set[str]], roots: Iterable[str]) -> set[str]:
    queue = deque(sorted(set(roots)))
    visited: set[str] = set()
    while queue:
        current = queue.popleft()
        if current in visited:
            continue
        visited.add(current)
        queue.extend(sorted(graph.get(current, set()) - visited))
    return visited


def capsule_oracles(facts: dict[str, Any]) -> list[dict[str, Any]]:
    grouped: dict[str, set[str]] = defaultdict(set)
    for capsule in facts["capsules"]:
        grouped[capsule["focus_function_ref"]].update(capsule["entrypoint_refs"])
    functions = {item["id"]: item for item in facts["function_index"]}
    return [
        {
            "focus_function_ref": focus,
            "focus_canonical_name": functions[focus]["canonical_name"],
            "declared_entrypoint_refs": sorted(entries),
            "focus_external_entry": bool(functions[focus]["external_entry"]),
        }
        for focus, entries in sorted(grouped.items())
    ]


def resolve_root_entries(
    oracle: dict[str, Any],
    entries: list[dict[str, Any]],
    graph: dict[str, set[str]],
) -> tuple[list[dict[str, Any]], str]:
    focus = oracle["focus_function_ref"]
    declared = set(oracle["declared_entrypoint_refs"])
    direct = [item for item in entries if focus in item["function_refs"]]
    if oracle["focus_external_entry"] and direct:
        return direct, "focus_is_external_entry"
    declared_resolved = []
    for entry in entries:
        if not declared.intersection(entry["function_refs"]):
            continue
        if focus in reachable(graph, entry["function_refs"]):
            declared_resolved.append(entry)
    if declared_resolved:
        return declared_resolved, "declared_entrypoint_call_connected"
    source_recovered = [
        entry
        for entry in entries
        if focus in reachable(graph, entry["function_refs"])
    ]
    return source_recovered, "source_graph_fallback_after_declared_gap"


def expandable_stub(
    project: Any,
    graph: Any,
    analysis: dict[str, Any],
    entry_ref: str,
    focus_ref: str,
) -> tuple[dict[str, Any] | None, list[str]]:
    downstream = reachable(graph.adjacency, {focus_ref})
    candidates = [
        item
        for item in analysis["relation_index"]["relation_stubs"]
        if item["entry_ref"] == entry_ref
        and set(stub_sink_function_refs(analysis, item)).intersection(downstream)
    ]
    failures: list[str] = []
    for stub in sorted(
        candidates,
        key=lambda item: (item["shortest_distance"], item["stub_ref"]),
    ):
        try:
            expansion = expand_stub(
                project,
                graph,
                analysis,
                stub["stub_ref"],
                via_function_ref=focus_ref,
            )
        except RuntimeError as exc:
            failures.append(str(exc))
            continue
        if focus_ref in expansion["path_function_refs"]:
            return expansion, failures
        failures.append(f"focus absent from expansion {stub['stub_ref']}")
    return None, failures


def baseline_metrics(sample_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    path = EXPERIMENT_23_ROOT / sample_id / "candidates.json"
    payload = load_json(path)
    portfolio = payload["strategies"]["static_portfolio"]["candidates"]
    unique_evidence = {
        ref for item in portfolio for ref in item.get("evidence_function_refs", [])
    }
    function_bytes = payload["function_shard_bytes"]
    return (
        {
            "experiment_23_path": rel(path),
            "experiment_23_sha256": sha256_file(path),
            "eligible_entries": len(payload["eligible_roots"]),
            "static_portfolio_items": len(portfolio),
            "static_portfolio_representation_bytes": sum(
                len(canonical_bytes(item)) for item in portfolio
            ),
            "static_portfolio_unique_evidence_functions": len(unique_evidence),
            "static_portfolio_unique_evidence_shard_bytes": sum(
                function_bytes.get(ref, 0) for ref in unique_evidence
            ),
        },
        payload,
    )


def main() -> int:
    args = parse_args()
    run_path = absolute(args.run_index)
    output_path = absolute(args.output)
    run = load_json(run_path)
    config_binding = run["bindings"]["config"]
    config_path = repo_path(config_binding["path"])
    if sha256_file(config_path) != config_binding["sha256"]:
        raise RuntimeError("run-bound config changed")
    config = load_json(config_path)
    selection = load_json(SELECTION)
    selection_by_sample = {
        item["sample_id"]: item for item in selection["samples"]
    }
    counts: Counter[str] = Counter()
    cases = []
    baseline_totals: Counter[str] = Counter()
    current_totals: Counter[str] = Counter()

    for run_row in run["samples"]:
        if run_row["status"] != "success":
            continue
        sample_id = run_row["sample_id"]
        selection_row = selection_by_sample[sample_id]
        analysis = load_json(repo_path(run_row["output"]["path"]))
        facts_path = repo_path(selection_row["evaluation_facts"]["path"])
        if sha256_file(facts_path) != selection_row["evaluation_facts"]["sha256"]:
            raise RuntimeError(f"evaluation facts changed: {sample_id}")
        facts = load_json(facts_path)
        catalog_path = repo_path(selection_row["catalog"]["path"])
        project = load_project(catalog_path)
        graph = build_graph(project, config)
        entries = analysis["closure"]["entries"]
        stubs = analysis["relation_index"]["relation_stubs"]
        oracle_rows = []
        for oracle in capsule_oracles(facts):
            roots, resolution_basis = resolve_root_entries(
                oracle, entries, graph.adjacency
            )
            root_results = []
            for root in roots:
                expansion, expansion_failures = expandable_stub(
                    project,
                    graph,
                    analysis,
                    root["entry_ref"],
                    oracle["focus_function_ref"],
                )
                root_results.append(
                    {
                        "entry_ref": root["entry_ref"],
                        "function_refs": root["function_refs"],
                        "closure_status": root["closure_status"],
                        "filtered": root["closure_status"] == "certified_filtered",
                        "expandable_stub": expansion is not None,
                        "expansion_stub_ref": (
                            expansion["stub_ref"] if expansion else None
                        ),
                        "expansion_path_function_refs": (
                            expansion["path_function_refs"] if expansion else []
                        ),
                        "expansion_payload_bytes": (
                            len(canonical_bytes(expansion)) if expansion else 0
                        ),
                        "expansion_evidence_function_bytes": (
                            expansion["evidence_function_bytes"]
                            if expansion
                            else 0
                        ),
                        "expansion_failures": expansion_failures,
                    }
                )
            resolved = bool(roots)
            safely_retained = resolved and all(
                not item["filtered"] for item in root_results
            )
            expandable = resolved and all(
                item["expandable_stub"] for item in root_results
            )
            counts["focuses"] += 1
            counts["resolved_focuses"] += int(resolved)
            counts["safely_retained_focuses"] += int(safely_retained)
            counts["expandable_focuses"] += int(expandable)
            counts["resolved_roots"] += len(root_results)
            counts["filtered_oracle_roots"] += sum(
                item["filtered"] for item in root_results
            )
            counts["expandable_roots"] += sum(
                item["expandable_stub"] for item in root_results
            )
            oracle_rows.append(
                {
                    **oracle,
                    "root_resolution_basis": resolution_basis,
                    "resolved": resolved,
                    "safely_retained": safely_retained,
                    "all_roots_expandable": expandable,
                    "roots": root_results,
                }
            )

        baseline, _ = baseline_metrics(sample_id)
        status_counts = analysis["closure"]["entry_status_counts"]
        current = {
            "canonical_entries": len(entries),
            "retained_entries": sum(
                count
                for status, count in status_counts.items()
                if status != "certified_filtered"
            ),
            "certified_filtered_entries": status_counts.get(
                "certified_filtered", 0
            ),
            "relation_stubs": len(stubs),
            "relation_stub_payload_bytes": analysis["relation_index"]["metrics"][
                "stub_payload_bytes"
            ],
        }
        for key, value in baseline.items():
            if isinstance(value, int):
                baseline_totals[key] += value
        for key, value in current.items():
            current_totals[key] += value
        case_ok = all(
            item["resolved"]
            and item["safely_retained"]
            and item["all_roots_expandable"]
            for item in oracle_rows
        )
        counts["cases"] += 1
        counts["passing_cases"] += int(case_ok)
        if selection_row["role"] == "high_load_main":
            counts["main_cases"] += 1
            counts["passing_main_cases"] += int(case_ok)
        else:
            counts["structural_cases"] += 1
            counts["passing_structural_cases"] += int(case_ok)
        cases.append(
            {
                "sample_id": sample_id,
                "case_id": selection_row["case_id"],
                "development_role": selection_row["role"],
                "project_group": selection_row["project_group"],
                "case_pass": case_ok,
                "oracles": oracle_rows,
                "baseline_experiment_23": baseline,
                "experiment_24": current,
                "graph_repairs": {
                    "exact_alias_groups": len(graph.alias_groups),
                    "virtual_dispatch_edges": len(graph.virtual_dispatch_edges),
                    "lifecycle_entry_refs": len(graph.lifecycle_entry_refs),
                },
            }
        )

    baseline_values = dict(baseline_totals)
    current_values = dict(current_totals)
    baseline_entries = baseline_values.get("eligible_entries", 0)
    retained_entries = current_values.get("retained_entries", 0)
    baseline_items = baseline_values.get("static_portfolio_items", 0)
    current_stubs = current_values.get("relation_stubs", 0)
    baseline_bytes = baseline_values.get(
        "static_portfolio_representation_bytes", 0
    )
    current_bytes = current_values.get("relation_stub_payload_bytes", 0)
    output = {
        "schema_version": 1,
        "purpose": "development-only GT-isolated evaluation; no population claim",
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "selection": rel(SELECTION),
        "selection_sha256": sha256_file(SELECTION),
        "summary": dict(counts),
        "compression": {
            "baseline_experiment_23": baseline_values,
            "experiment_24": current_values,
            "retained_entry_ratio_vs_eligible": (
                retained_entries / baseline_entries if baseline_entries else None
            ),
            "relation_item_ratio_vs_static_portfolio": (
                current_stubs / baseline_items if baseline_items else None
            ),
            "representation_byte_ratio_vs_static_portfolio": (
                current_bytes / baseline_bytes if baseline_bytes else None
            ),
        },
        "cases": sorted(cases, key=lambda item: item["sample_id"]),
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "summary": dict(counts),
            "compression": output["compression"],
        }
    )
    return int(counts["passing_cases"] != counts["cases"])


if __name__ == "__main__":
    raise SystemExit(main())
