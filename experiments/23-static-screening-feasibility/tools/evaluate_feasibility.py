#!/usr/bin/env python3
"""Evaluate static-screening feasibility with GT isolated to this evaluator."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import importlib.util
import math
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable

from candidate_strategies import adjacency, effect_object, load_project
from common import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    load_json,
    rel,
    repo_path,
    sha256_file,
    stable_id,
    write_json,
)


CONFIG = EXP_DIR / "config/candidate-paradigms-v1.json"
KNOWN_RUN = (
    REPO_ROOT
    / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json"
)
CONNECTED_EVALUATOR = (
    REPO_ROOT
    / "experiments/22-shared-fact-store/tools/evaluate_call_connected_source_facts.py"
)
CONNECTED_EVALUATOR_SHA256 = "60c3948bf4c439d699316ed4e9c7c80aa48b6f0fd0335acb0f590a72f518d227"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def load_connected() -> Any:
    if sha256_file(CONNECTED_EVALUATOR) != CONNECTED_EVALUATOR_SHA256:
        raise RuntimeError("experiment-22 connected evaluator changed")
    spec = importlib.util.spec_from_file_location("exp23_connected", CONNECTED_EVALUATOR)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError("cannot import connected evaluator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def distribution(values: list[int | float]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "total": 0,
            "mean": None,
            "median": None,
            "p95": None,
            "max": None,
        }
    ordered = sorted(values)
    return {
        "count": len(values),
        "total": round(sum(values), 6),
        "mean": round(mean(values), 6),
        "median": round(median(values), 6),
        "p95": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 6),
        "max": round(ordered[-1], 6),
    }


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


def full_store_spans(project: Any, parent: Any) -> dict[str, list[tuple[str, int, int]]]:
    sources = {item["id"]: item["path"] for item in project.catalog["sources"]}
    result: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    collections = {
        "function": list(project.functions.values()),
        "guard": project.guards,
        "effect": project.effects,
        "call_edge": project.call_edges,
        "data_edge": project.data_edges,
        "lifecycle_fact": project.lifecycle_facts,
        "unresolved": project.unresolved,
        "variable": project.variables,
    }
    for category, records in collections.items():
        for record in records:
            span = parent.span_for(record, sources)
            if span is None:
                continue
            result[category].append(span)
            if category == "call_edge" and record.get("argument_bindings"):
                result["argument_binding"].append(span)
    return result


def selected_by_absolute(items: list[dict[str, Any]], value: int) -> list[dict[str, Any]]:
    return items[: min(value, len(items))]


def selected_by_fraction(items: list[dict[str, Any]], value: float) -> list[dict[str, Any]]:
    if not items:
        return []
    count = max(1, math.ceil(len(items) * value))
    return items[:count]


def selected_by_store_bytes(
    items: list[dict[str, Any]],
    function_bytes: dict[str, int],
    store_bytes: int,
    value: float,
) -> list[dict[str, Any]]:
    if not items:
        return []
    limit = store_bytes * value
    used_refs: set[str] = set()
    used = 0
    selected: list[dict[str, Any]] = []
    for item in items:
        new_refs = set(item["evidence_function_refs"]) - used_refs
        marginal = sum(function_bytes.get(ref, 0) for ref in new_refs)
        if selected and used + marginal > limit:
            break
        selected.append(item)
        used_refs.update(new_refs)
        used += marginal
    return selected


def make_budget_selections(
    items: list[dict[str, Any]],
    function_bytes: dict[str, int],
    store_bytes: int,
    config: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    output = {
        f"absolute_{value:03d}": selected_by_absolute(items, value)
        for value in config["absolute_item_budgets"]
    }
    output.update(
        {
            f"item_fraction_{value:.2f}": selected_by_fraction(items, value)
            for value in config["item_fraction_budgets"]
        }
    )
    output.update(
        {
            f"store_fraction_{value:.2f}": selected_by_store_bytes(
                items, function_bytes, store_bytes, value
            )
            for value in config["store_byte_fraction_budgets"]
        }
    )
    return output


def selection_metrics(
    selected: list[dict[str, Any]],
    oracle_roots: set[str],
    obligations: list[dict[str, Any]],
    known_graph: dict[str, set[str]],
    function_bytes: dict[str, int],
    oracle_relation_keys: set[str],
) -> dict[str, Any]:
    roots = {
        ref for item in selected for ref in item.get("root_refs", [])
    }
    matched = roots & oracle_roots
    evidence_refs = {
        ref
        for item in selected
        for ref in item.get("evidence_function_refs", [])
    }
    native_covered = [
        obligation["id"]
        for obligation in obligations
        if set(obligation["oracle_function_refs"]) & evidence_refs
    ]
    downstream_reachable = (
        reachable(known_graph, matched)
        if matched
        else set()
    )
    downstream_covered = [
        obligation["id"]
        for obligation in obligations
        if set(obligation["oracle_function_refs"]) & downstream_reachable
    ]
    relation_keys = {
        key for item in selected for key in item.get("relation_keys", [])
    }
    candidate_bytes = sum(len(canonical_bytes(item)) for item in selected)
    evidence_bytes = sum(function_bytes.get(ref, 0) for ref in evidence_refs)
    return {
        "selected_items": len(selected),
        "selected_root_refs": len(roots),
        "selected_evidence_functions": len(evidence_refs),
        "candidate_representation_bytes": candidate_bytes,
        "evidence_shard_bytes": evidence_bytes,
        "oracle_roots": len(oracle_roots),
        "matched_oracle_roots": len(matched),
        "case_hit": bool(matched),
        "all_oracle_roots": bool(oracle_roots) and matched == oracle_roots,
        "obligations": len(obligations),
        "native_obligation_owner_covered": len(native_covered),
        "downstream_obligation_owner_ceiling": len(downstream_covered),
        "oracle_relation_keys": len(oracle_relation_keys),
        "represented_oracle_relation_keys": len(
            relation_keys & oracle_relation_keys
        ),
    }


def _known_graph(facts: dict[str, Any]) -> dict[str, set[str]]:
    result: dict[str, set[str]] = defaultdict(set)
    for call in facts.get("call_edges", []):
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        result[call["source_function_ref"]].update(targets)
    return result


def reduced_profile(root: dict[str, Any]) -> str:
    profile = root["static_profile"]
    value = {
        "effect_kinds": profile["effect_kinds"],
        "relation_count": len(profile["relation_keys"]),
        "caller_bound_guard": profile["caller_bound_guard"],
        "has_modifier": profile["has_modifier"],
        "caller_contexts": profile["caller_contexts"],
    }
    return stable_id("profile", value)


def aggregate_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals: Counter[str] = Counter()
    for row in rows:
        for key in (
            "selected_items",
            "selected_root_refs",
            "selected_evidence_functions",
            "candidate_representation_bytes",
            "evidence_shard_bytes",
            "oracle_roots",
            "matched_oracle_roots",
            "obligations",
            "native_obligation_owner_covered",
            "downstream_obligation_owner_ceiling",
            "oracle_relation_keys",
            "represented_oracle_relation_keys",
        ):
            totals[key] += row[key]
        totals["cases"] += 1
        totals["oracle_cases"] += int(row["oracle_roots"] > 0)
        totals["case_hits"] += int(row["case_hit"])
        totals["all_root_cases"] += int(row["all_oracle_roots"])
    root_denominator = totals["oracle_roots"]
    obligation_denominator = totals["obligations"]
    relation_denominator = totals["oracle_relation_keys"]
    totals.update(
        {
            "root_recall": (
                totals["matched_oracle_roots"] / root_denominator
                if root_denominator
                else None
            ),
            "case_recall": (
                totals["case_hits"] / totals["oracle_cases"]
                if totals["oracle_cases"]
                else None
            ),
            "native_obligation_owner_coverage": (
                totals["native_obligation_owner_covered"] / obligation_denominator
                if obligation_denominator
                else None
            ),
            "downstream_obligation_owner_ceiling_coverage": (
                totals["downstream_obligation_owner_ceiling"]
                / obligation_denominator
                if obligation_denominator
                else None
            ),
            "relation_key_coverage": (
                totals["represented_oracle_relation_keys"] / relation_denominator
                if relation_denominator
                else None
            ),
        }
    )
    return dict(totals)


def main() -> int:
    args = parse_args()
    run_path = args.candidate_run if args.candidate_run.is_absolute() else REPO_ROOT / args.candidate_run
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    config = load_json(CONFIG)
    connected = load_connected()
    parent = connected.load_parent()
    anchors = parent.oracle_anchors()
    known_by_sample = {
        item["sample_id"]: item for item in load_json(KNOWN_RUN)["samples"]
    }

    cases: list[dict[str, Any]] = []
    aggregated: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    partitioned: dict[
        str, dict[str, dict[str, list[dict[str, Any]]]]
    ] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    cross_aggregated: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    upper = Counter()
    upper_payloads: dict[str, list[int | float]] = defaultdict(list)
    reason_counts: Counter[str] = Counter()

    for sample in run["samples"]:
        if sample["status"] != "success":
            continue
        sample_id = sample["sample_id"]
        candidate_payload = load_json(repo_path(sample["output"]["path"]))
        known_facts = load_json(repo_path(known_by_sample[sample_id]["facts"]["path"]))
        catalog_path = repo_path(candidate_payload["project_store"]["path"])
        project = load_project(catalog_path)
        eligible_refs = {
            ref
            for root in candidate_payload["eligible_roots"]
            for ref in root["function_refs"]
        }
        oracle_roots, traces = connected.call_connected_entrypoints(
            known_facts, eligible_refs
        )
        known_reachable = parent.reachable_function_refs(known_facts, oracle_roots)
        obligations, excluded_non_path = parent.typed_obligations(
            known_facts, anchors[sample_id], known_reachable
        )
        obligations, excluded_truncation = connected.exclude_truncation_obligations(
            parent, known_facts, obligations
        )
        cross_boundary = (
            parent.cross_boundary_case(known_facts, oracle_roots, obligations)
            if oracle_roots
            else False
        )
        project_graph = adjacency(project)
        known_graph = _known_graph(known_facts)
        project_reachable = reachable(project_graph, oracle_roots)
        spans = full_store_spans(project, parent)
        full_store_covered = [
            item["id"]
            for item in obligations
            if parent.obligation_covered(item, spans)
        ]
        resolved_owner = [
            item["id"]
            for item in obligations
            if set(item["oracle_function_refs"]) & project_reachable
        ]
        root_callers = {
            ref: project.functions[ref].get("caller_principal_ref")
            for ref in oracle_roots
            if ref in project.functions
        }
        sensitive_effects = [
            effect
            for effect in project.effects
            if effect["function_ref"] in project_reachable
            and effect["kind"] in config["sensitive_effect_kinds"]
        ]
        explicit_objects = [
            effect
            for effect in sensitive_effects
            if effect.get("target_variable_ref") or effect.get("target_expression")
        ]
        oracle_relation_keys = {
            f"{effect['kind']}|{effect_object(effect)}"
            for effect in sensitive_effects
        }
        poe_relations = 0
        complete_poe_relations = 0
        for root_ref in sorted(oracle_roots):
            root_function = project.functions.get(root_ref)
            if root_function is None:
                continue
            principal_refs = {
                root_function.get("caller_principal_ref")
            } | {
                item["variable_ref"]
                for item in root_function.get("parameters", [])
                if "address" in (item.get("type") or "").lower()
            }
            principal_refs.discard(None)
            root_reachable = reachable(project_graph, {root_ref})
            for effect in project.effects:
                if (
                    effect["function_ref"] not in root_reachable
                    or effect["kind"] not in config["sensitive_effect_kinds"]
                ):
                    continue
                poe_relations += max(1, len(principal_refs))
                if principal_refs and (
                    effect.get("target_variable_ref")
                    or effect.get("target_expression")
                ):
                    complete_poe_relations += len(principal_refs)
        all_root_refs = {
            ref
            for root in candidate_payload["eligible_roots"]
            for ref in root["function_refs"]
        }
        profile_to_roots: dict[str, list[dict[str, Any]]] = defaultdict(list)
        oracle_profiles: set[str] = set()
        for root in candidate_payload["eligible_roots"]:
            key = reduced_profile(root)
            profile_to_roots[key].append(root)
            if set(root["function_refs"]) & oracle_roots:
                oracle_profiles.add(key)
        indistinguishable = [
            root
            for key in oracle_profiles
            for root in profile_to_roots[key]
            if not (set(root["function_refs"]) & oracle_roots)
        ]

        reasons: list[str] = []
        if not oracle_roots:
            reasons.append("no_call_connected_oracle_root")
        if oracle_roots - all_root_refs:
            reasons.append("oracle_root_absent_from_eligible_universe")
        if len(full_store_covered) != len(obligations):
            reasons.append("typed_source_obligation_absent_from_full_store")
        if len(resolved_owner) != len(obligations):
            reasons.append("obligation_owner_not_resolved_from_oracle_root")
        if any(value is None for value in root_callers.values()):
            reasons.append("entry_caller_principal_missing")
        if sample["evaluation_partition"] == "context_conditioned":
            reasons.append("requires_project_or_deployment_context")
        if indistinguishable:
            reasons.append("static_profile_has_nonoracle_near_neighbors")
        reason_counts.update(reasons)

        upper["cases"] += 1
        upper["oracle_cases"] += int(bool(oracle_roots))
        upper["eligible_roots"] += len(all_root_refs)
        upper["oracle_roots"] += len(oracle_roots)
        upper["oracle_roots_in_eligible_universe"] += len(
            oracle_roots & all_root_refs
        )
        upper["obligations"] += len(obligations)
        upper["full_store_covered_obligations"] += len(full_store_covered)
        upper["resolved_owner_obligations"] += len(resolved_owner)
        upper["oracle_roots_with_caller"] += sum(bool(value) for value in root_callers.values())
        upper["sensitive_effects"] += len(sensitive_effects)
        upper["sensitive_effects_with_explicit_object"] += len(explicit_objects)
        upper["oracle_relation_keys"] += len(oracle_relation_keys)
        upper["principal_object_effect_relations"] += poe_relations
        upper["complete_principal_object_effect_relations"] += complete_poe_relations
        upper["cross_boundary_cases"] += int(cross_boundary)
        upper["cross_boundary_resolved_cases"] += int(
            cross_boundary and len(resolved_owner) == len(obligations)
        )
        upper["indistinguishable_nonoracle_root_groups"] += len(indistinguishable)
        upper_payloads["eligible_roots_per_case"].append(len(all_root_refs))
        upper_payloads["oracle_roots_per_case"].append(len(oracle_roots))
        upper_payloads["near_neighbors_per_case"].append(len(indistinguishable))

        strategy_results: dict[str, Any] = {}
        function_bytes = {
            key: int(value)
            for key, value in candidate_payload["function_shard_bytes"].items()
        }
        store_bytes = int(candidate_payload["project_store"]["bytes"])
        for strategy, strategy_payload in candidate_payload["strategies"].items():
            items = strategy_payload["candidates"]
            selections = make_budget_selections(
                items, function_bytes, store_bytes, config
            )
            budget_results: dict[str, Any] = {}
            for budget, selected in selections.items():
                metrics = selection_metrics(
                    selected,
                    oracle_roots,
                    obligations,
                    known_graph,
                    function_bytes,
                    oracle_relation_keys,
                )
                metrics["evidence_store_ratio"] = (
                    metrics["evidence_shard_bytes"] / store_bytes
                    if store_bytes
                    else None
                )
                budget_results[budget] = metrics
                aggregated[strategy][budget].append(metrics)
                partitioned[sample["evaluation_partition"]][strategy][budget].append(
                    metrics
                )
                if cross_boundary:
                    cross_aggregated[strategy][budget].append(metrics)
            full_roots = {
                ref for item in items for ref in item["root_refs"]
            }
            strategy_results[strategy] = {
                "candidate_count": len(items),
                "full_selected_root_refs": len(full_roots),
                "full_oracle_root_refs": len(full_roots & oracle_roots),
                "full_nonoracle_workload_root_refs": len(full_roots - oracle_roots),
                "oracle_density_among_selected_roots": (
                    len(full_roots & oracle_roots) / len(full_roots)
                    if full_roots
                    else None
                ),
                "budgets": budget_results,
            }

        cases.append(
            {
                "sample_id": sample_id,
                "case_id": sample["case_id"],
                "evaluation_partition": sample["evaluation_partition"],
                "context_conditioning": sample["context_conditioning"],
                "cross_boundary": cross_boundary,
                "oracle_entrypoint_traces": traces,
                "oracle_root_refs": sorted(oracle_roots),
                "eligible_root_refs": len(all_root_refs),
                "typed_obligations": len(obligations),
                "full_store_covered_obligations": len(full_store_covered),
                "resolved_owner_obligations": len(resolved_owner),
                "excluded_non_path_anchor_ids": excluded_non_path,
                "excluded_truncation_obligation_ids": excluded_truncation,
                "oracle_sensitive_effects": len(sensitive_effects),
                "oracle_sensitive_effects_with_explicit_object": len(explicit_objects),
                "oracle_relation_keys": len(oracle_relation_keys),
                "principal_object_effect_relations": poe_relations,
                "complete_principal_object_effect_relations": complete_poe_relations,
                "indistinguishable_nonoracle_root_groups": len(indistinguishable),
                "static_limit_reasons": reasons,
                "strategies": strategy_results,
            }
        )

    summary = {
        strategy: {
            budget: aggregate_rows(rows)
            for budget, rows in sorted(budgets.items())
        }
        for strategy, budgets in sorted(aggregated.items())
    }
    partition_summary = {
        partition: {
            strategy: {
                budget: aggregate_rows(rows)
                for budget, rows in sorted(budgets.items())
            }
            for strategy, budgets in sorted(strategies.items())
        }
        for partition, strategies in sorted(partitioned.items())
    }
    cross_boundary_summary = {
        strategy: {
            budget: aggregate_rows(rows)
            for budget, rows in sorted(budgets.items())
        }
        for strategy, budgets in sorted(cross_aggregated.items())
    }
    upper_summary = dict(upper)
    upper_summary.update(
        {
            "eligible_universe_root_recall": (
                upper["oracle_roots_in_eligible_universe"] / upper["oracle_roots"]
                if upper["oracle_roots"]
                else None
            ),
            "full_store_typed_obligation_coverage": (
                upper["full_store_covered_obligations"] / upper["obligations"]
                if upper["obligations"]
                else None
            ),
            "resolved_owner_coverage": (
                upper["resolved_owner_obligations"] / upper["obligations"]
                if upper["obligations"]
                else None
            ),
            "entry_caller_principal_coverage": (
                upper["oracle_roots_with_caller"] / upper["oracle_roots"]
                if upper["oracle_roots"]
                else None
            ),
            "explicit_effect_object_coverage": (
                upper["sensitive_effects_with_explicit_object"]
                / upper["sensitive_effects"]
                if upper["sensitive_effects"]
                else None
            ),
            "complete_principal_object_effect_relation_coverage": (
                upper["complete_principal_object_effect_relations"]
                / upper["principal_object_effect_relations"]
                if upper["principal_object_effect_relations"]
                else None
            ),
            "cross_boundary_resolved_case_coverage": (
                upper["cross_boundary_resolved_cases"]
                / upper["cross_boundary_cases"]
                if upper["cross_boundary_cases"]
                else None
            ),
            "distributions": {
                key: distribution(values) for key, values in upper_payloads.items()
            },
        }
    )
    output = {
        "schema_version": 1,
        "purpose": "retrospective static-screening architecture feasibility; not detector recall or blind generalization",
        "candidate_run": rel(run_path),
        "candidate_run_sha256": sha256_file(run_path),
        "config": rel(CONFIG),
        "config_sha256": sha256_file(CONFIG),
        "known_focus_oracle_run": rel(KNOWN_RUN),
        "known_focus_oracle_run_sha256": sha256_file(KNOWN_RUN),
        "oracle_protocol": {
            "separation": "GT, anchors and known focus are read only by this evaluator",
            "root": "resolved/dispatch call-connected eligible external entries",
            "obligation": "source-backed typed obligations on oracle-root reachable known facts; older truncation artifacts excluded",
            "nonoracle_warning": "unmatched eligible entries are downstream workload, not clean negatives or false positives",
            "exposure": "all 117 projects were exposed by earlier experiments; no blind generalization claim",
        },
        "sample_count": len(cases),
        "upper_bound": upper_summary,
        "static_limit_reason_counts": dict(sorted(reason_counts.items())),
        "summary": summary,
        "partition_summary": partition_summary,
        "cross_boundary_summary": cross_boundary_summary,
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "samples": len(cases),
            "upper_bound": upper_summary,
            "static_limit_reason_counts": dict(reason_counts),
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
