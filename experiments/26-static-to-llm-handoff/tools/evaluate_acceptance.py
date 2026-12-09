#!/usr/bin/env python3
"""Independent post-production acceptance evaluator for experiment 26."""

from __future__ import annotations

import argparse
from collections import Counter
from collections import defaultdict
import importlib.util
import math
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable

from common import (
    EXP_DIR,
    canonical_bytes,
    load_json,
    rel,
    repo_path,
    sha256_file,
    write_json,
)
from handoff import (
    build_candidate_queue,
    effect_object,
    expand_entry,
    forbidden_output_violations,
    load_config,
    load_context,
    load_registry,
    load_soft_index,
    reachable,
    semantic_projection,
    trace_to_target,
    validate_source_ref,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--example-dir", type=Path)
    parser.add_argument(
        "--acceptance-config",
        type=Path,
        default=EXP_DIR / "config/acceptance-v2.json",
    )
    return parser.parse_args()


def absolute(path: Path) -> Path:
    return path if path.is_absolute() else EXP_DIR.parents[1] / path


def distribution(values: list[int]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "total": 0, "mean": None, "median": None, "p95": None, "max": None}
    ordered = sorted(values)
    return {
        "count": len(values),
        "total": sum(values),
        "mean": round(mean(values), 6),
        "median": round(median(values), 6),
        "p95": ordered[math.ceil(0.95 * len(ordered)) - 1],
        "max": ordered[-1],
    }


def recursive_source_refs(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        if {"source_id", "start", "length"}.issubset(value):
            yield value
        for child in value.values():
            yield from recursive_source_refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from recursive_source_refs(child)


def load_typed_obligation_modules(
    acceptance_config: dict[str, Any]
) -> tuple[Any, Any]:
    for binding in (
        acceptance_config["connected_evaluator"],
        acceptance_config["typed_obligation_evaluator"],
        *acceptance_config["oracle_anchor_inputs"],
    ):
        path = repo_path(binding["path"])
        if sha256_file(path) != binding["sha256"]:
            raise RuntimeError(f"typed-obligation binding changed: {binding['path']}")
    path = repo_path(acceptance_config["connected_evaluator"]["path"])
    spec = importlib.util.spec_from_file_location("exp26_connected_evaluator", path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError("cannot load bound connected evaluator")
    connected = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(connected)
    parent = connected.load_parent()
    return connected, parent


def handoff_spans(ctx: Any, handoff: dict[str, Any]) -> dict[str, list[tuple[str, int, int]]]:
    result: dict[str, list[tuple[str, int, int]]] = defaultdict(list)

    def span(record: dict[str, Any]) -> tuple[str, int, int] | None:
        ref = record.get("source_ref")
        if not ref or not ref.get("line_start") or not ref.get("line_end"):
            return None
        path = ref.get("path")
        if not path and ref.get("source_id") in ctx.project.source_records:
            path = ctx.project.source_records[ref["source_id"]]["path"]
        if not path:
            return None
        return path, int(ref["line_start"]), int(ref["line_end"])

    def add(category: str, records: Iterable[dict[str, Any]]) -> None:
        for record in records:
            value = span(record)
            if value is not None:
                result[category].append(value)

    add("function", handoff["execution"]["frames"])
    add("guard", handoff["actual_authorization_facts"]["guards"])
    add("effect", handoff["effects"])
    calls = handoff["execution"]["call_facts"]
    add("call_edge", calls)
    add("argument_binding", [item for item in calls if item.get("argument_bindings")])
    add("data_edge", handoff["data_edges"])
    add("lifecycle_fact", handoff["lifecycle_facts"])
    add("unresolved", handoff["unresolved"])
    add("variable", handoff["variables"])
    return result


def obligation_covered(
    obligation: dict[str, Any],
    spans: dict[str, list[tuple[str, int, int]]],
) -> bool:
    for path, start, end in spans.get(obligation["category"], []):
        if (
            path == obligation["source_path"]
            and obligation["line_start"] <= end
            and start <= obligation["line_end"]
        ):
            return True
    return False


def resolve_focus_roots(
    ctx: Any, trace: dict[str, Any]
) -> tuple[list[dict[str, Any]], str]:
    focus = trace["focus_function_ref"]
    direct = [
        entry for entry in ctx.entries if focus in entry["function_refs"]
    ]
    if ctx.functions[focus].get("external_entry") and direct:
        return direct, "focus_is_external_entry"
    ancestors = reachable(ctx.graph.reverse, {focus})
    ancestors.add(focus)
    declared = set(trace.get("declared_candidate_entry_refs", []))
    declared_roots = [
        entry
        for entry in ctx.entries
        if declared.intersection(entry["function_refs"])
        and ancestors.intersection(entry["function_refs"])
    ]
    if declared_roots:
        return declared_roots, "declared_entry_call_connected"
    recovered = [
        entry
        for entry in ctx.entries
        if ancestors.intersection(entry["function_refs"])
    ]
    return recovered, "generic_repaired_graph_fallback"


def expected_expansion_closure(ctx: Any, roots: Iterable[str]) -> set[str]:
    pending = list(sorted(set(roots)))
    visited: set[str] = set()
    while pending:
        current = pending.pop(0)
        if current in visited:
            continue
        visited.add(current)
        neighbors = set(ctx.graph.adjacency.get(current, set()))
        function = ctx.functions[current]
        for variable_ref in function.get("state_read_refs", []):
            relation = ctx.state_by_variable.get(variable_ref)
            if relation:
                neighbors.update(relation["writer_function_refs"])
        for variable_ref in function.get("state_write_refs", []):
            relation = ctx.state_by_variable.get(variable_ref)
            if relation:
                neighbors.update(relation["reader_function_refs"])
        pending.extend(sorted((neighbors & set(ctx.functions)) - visited))
    return visited


def main() -> int:
    args = parse_args()
    run_path = absolute(args.run_index)
    output_path = absolute(args.output)
    example_dir = absolute(args.example_dir) if args.example_dir else None
    config = load_config()
    acceptance_config_path = absolute(args.acceptance_config)
    acceptance_config = load_json(acceptance_config_path)
    connected_evaluator, typed_parent = load_typed_obligation_modules(
        acceptance_config
    )
    known_fact_binding = acceptance_config["known_fact_run"]
    known_fact_path = repo_path(known_fact_binding["path"])
    if sha256_file(known_fact_path) != known_fact_binding["sha256"]:
        raise RuntimeError("known fact run changed")
    known_fact_run = load_json(known_fact_path)
    known_fact_by_sample = {
        item["sample_id"]: item for item in known_fact_run["samples"]
    }
    anchors_by_sample = typed_parent.oracle_anchors()
    run = load_json(run_path)
    registry = load_registry(config)
    registry_by_sample = {item["sample_id"]: item for item in registry["samples"]}
    soft_index = load_soft_index(config)
    soft_by_sample = {item["sample_id"]: item for item in soft_index["samples"]}
    oracle_binding = config["evaluation_inputs"]["known_path_oracle"]
    control_binding = config["evaluation_inputs"]["legitimate_controls"]
    if sha256_file(repo_path(oracle_binding["path"])) != oracle_binding["sha256"]:
        raise RuntimeError("known-path evaluator input changed")
    if sha256_file(repo_path(control_binding["path"])) != control_binding["sha256"]:
        raise RuntimeError("legitimate-control evaluator input changed")
    oracle = load_json(repo_path(oracle_binding["path"]))
    controls = load_json(repo_path(control_binding["path"]))
    oracle_by_sample = {item["sample_id"]: item for item in oracle["cases"]}
    controls_by_sample: dict[str, list[dict[str, Any]]] = {}
    for control in controls["controls"]:
        controls_by_sample.setdefault(control["sample_id"], []).append(control)

    totals: Counter[str] = Counter()
    queue_bytes: list[int] = []
    trace_bytes: list[int] = []
    owner_trace_bytes: list[int] = []
    project_rows = []
    known_rows = []
    control_rows = []
    stability_rows = []
    isolation_violations: list[dict[str, Any]] = []
    source_ref_failures: list[dict[str, Any]] = []
    continuation_rows = []
    example_budget = 3
    example_count = 0
    continuation_samples = {
        "sample-054",
        "sample-063",
        "sample-079",
        "sample-080",
        "sample-083",
    }

    for run_row in run["samples"]:
        if run_row["status"] != "success":
            continue
        sample_id = run_row["sample_id"]
        sample_row = registry_by_sample[sample_id]
        queue_path = repo_path(run_row["output"]["path"])
        if sha256_file(queue_path) != run_row["output"]["sha256"]:
            raise RuntimeError(f"queue changed: {sample_id}")
        queue = load_json(queue_path)
        ctx = load_context(sample_row, config)
        queue_bytes.append(queue_path.stat().st_size)
        queue_entries = {item["entry_ref"] for item in queue["candidates"]}
        expected_entries = {item["entry_ref"] for item in ctx.entries}
        complete_tail = queue_entries == expected_entries
        callers = sum(bool(item["caller_principal_refs"]) for item in queue["candidates"])
        queue_source_valid = all(
            validate_source_ref(ctx, item["source_ref"])
            for item in queue["candidates"]
        )
        violations = forbidden_output_violations(queue, config)
        if violations:
            isolation_violations.append({"sample_id": sample_id, "violations": violations})
        sensitive = set(config["sensitive_effect_kinds"])
        sensitive_effects = [
            item for item in ctx.project.effects if item["kind"] in sensitive
        ]
        explicit_effect_objects = sum(
            bool(item.get("target_variable_ref") or item.get("target_expression"))
            for item in sensitive_effects
        )
        objectized = sum(bool(effect_object(ctx, item)["object_ref"]) for item in sensitive_effects)
        totals["projects"] += 1
        totals["complete_tail_projects"] += int(complete_tail)
        totals["candidates"] += len(queue["candidates"])
        totals["candidate_callers"] += callers
        totals["candidate_source_refs"] += len(queue["candidates"])
        totals["valid_candidate_source_refs"] += int(queue_source_valid) * len(queue["candidates"])
        totals["sensitive_effects"] += len(sensitive_effects)
        totals["sensitive_effects_with_explicit_object"] += explicit_effect_objects
        totals["sensitive_effects_with_fallback_object"] += (
            len(sensitive_effects) - explicit_effect_objects
        )
        totals["objectized_sensitive_effects"] += objectized
        totals["unresolved_records"] += len(ctx.project.unresolved)
        totals["call_edges"] += len(ctx.project.call_edges)
        totals["call_edges_with_caller_context_field"] += sum(
            "caller_context" in item for item in ctx.project.call_edges
        )
        totals["call_edges_with_argument_binding_field"] += sum(
            "argument_bindings" in item for item in ctx.project.call_edges
        )
        project_rows.append(
            {
                "sample_id": sample_id,
                "case_id": sample_row["case_id"],
                "canonical_entries": len(expected_entries),
                "queue_entries": len(queue_entries),
                "complete_tail": complete_tail,
                "caller_bound_candidates": callers,
                "candidate_source_refs_valid": queue_source_valid,
                "sensitive_effects": len(sensitive_effects),
                "sensitive_effects_with_explicit_object": explicit_effect_objects,
                "sensitive_effects_with_fallback_object": len(sensitive_effects)
                - explicit_effect_objects,
                "objectized_sensitive_effects": objectized,
                "unresolved_records": len(ctx.project.unresolved),
            }
        )

        neutral_handoff, _ = expand_entry(
            ctx, queue["candidates"][0]["entry_ref"], page_size=4
        )
        neutral_violations = forbidden_output_violations(neutral_handoff, config)
        if neutral_violations:
            isolation_violations.append(
                {"sample_id": sample_id, "neutral_handoff": neutral_violations}
            )
        for ref in recursive_source_refs(neutral_handoff):
            if not validate_source_ref(ctx, ref):
                source_ref_failures.append(
                    {"sample_id": sample_id, "source_ref": ref}
                )

        case = oracle_by_sample[sample_id]
        trace_rows = []
        case_resolved = True
        case_roots: set[str] = set()
        case_cross_edges = 0
        for oracle_trace in case["oracle_entrypoint_traces"]:
            focus = oracle_trace["focus_function_ref"]
            roots, basis = resolve_focus_roots(ctx, oracle_trace)
            focus_resolved = bool(roots)
            case_resolved = case_resolved and focus_resolved
            root_rows = []
            for root in roots:
                case_roots.add(root["entry_ref"])
                retained = root["entry_ref"] in queue_entries
                try:
                    handoff = trace_to_target(
                        ctx,
                        root["entry_ref"],
                        target_function_ref=focus,
                    )
                    trace_ok = (
                        handoff["execution"]["frames"]
                        and handoff["execution"]["frames"][-1]["function_ref"] == focus
                        and len(handoff["execution"]["edges"])
                        == len(handoff["execution"]["frames"]) - 1
                    )
                    principal_visible = bool(handoff["principals"])
                    all_refs_valid = all(
                        validate_source_ref(ctx, ref)
                        for ref in recursive_source_refs(handoff)
                    )
                    violations = forbidden_output_violations(handoff, config)
                    case_cross_edges += (
                        handoff["metrics"]["cross_contract_edges"]
                        + handoff["metrics"]["cross_file_edges"]
                    )
                    trace_bytes.append(handoff["metrics"]["serialized_bytes"])
                    if violations:
                        isolation_violations.append(
                            {
                                "sample_id": sample_id,
                                "focus": focus,
                                "violations": violations,
                            }
                        )
                    if not all_refs_valid:
                        source_ref_failures.append(
                            {"sample_id": sample_id, "focus": focus}
                        )
                    root_rows.append(
                        {
                            "entry_ref": root["entry_ref"],
                            "retained": retained,
                            "trace_ok": trace_ok,
                            "principal_visible": principal_visible,
                            "source_refs_valid": all_refs_valid,
                            "frames": handoff["metrics"]["frames"],
                            "cross_contract_edges": handoff["metrics"]["cross_contract_edges"],
                            "cross_file_edges": handoff["metrics"]["cross_file_edges"],
                            "serialized_bytes": handoff["metrics"]["serialized_bytes"],
                        }
                    )
                    totals["resolved_root_traces"] += int(trace_ok)
                    totals["root_principals_visible"] += int(principal_visible)
                    totals["trace_source_refs_valid"] += int(all_refs_valid)
                    totals["trace_comparison_neighbors"] += handoff["metrics"][
                        "comparison_neighbors"
                    ]
                    totals["root_traces_with_comparison_neighbors"] += int(
                        handoff["metrics"]["comparison_neighbors"] > 0
                    )
                    if example_dir and example_count < example_budget:
                        example_path = (
                            example_dir
                            / sample_id
                            / f"trace-{root['entry_ref']}-{focus}.json"
                        )
                        write_json(example_path, handoff)
                        example_count += 1
                except Exception as exc:
                    root_rows.append(
                        {
                            "entry_ref": root["entry_ref"],
                            "retained": retained,
                            "trace_ok": False,
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
                totals["resolved_roots"] += 1
                totals["retained_roots"] += int(retained)
            trace_rows.append(
                {
                    "focus_function_ref": focus,
                    "focus_canonical_name": oracle_trace["focus_canonical_name"],
                    "resolution_basis": basis,
                    "resolved": focus_resolved,
                    "roots": root_rows,
                }
            )
        totals["known_cases"] += 1
        totals["resolved_known_cases"] += int(case_resolved)
        if case["cross_boundary"]:
            totals["cross_boundary_cases"] += 1
            totals["resolved_cross_boundary_cases"] += int(case_resolved)
        old_roots = set(case["oracle_root_refs"])
        old_roots_retained = all(
            any(ref in candidate["function_refs"] for candidate in queue["candidates"])
            for ref in old_roots
        )
        totals["old_oracle_root_refs"] += len(old_roots)
        totals["retained_old_oracle_root_refs"] += len(old_roots) if old_roots_retained else 0
        known_fact_row = known_fact_by_sample[sample_id]
        known_facts_path = repo_path(known_fact_row["facts"]["path"])
        if sha256_file(known_facts_path) != known_fact_row["facts"]["sha256"]:
            raise RuntimeError(f"known facts changed: {sample_id}")
        known_facts = load_json(known_facts_path)
        known_reachable = typed_parent.reachable_function_refs(
            known_facts, old_roots
        )
        obligations, excluded_non_path = typed_parent.typed_obligations(
            known_facts,
            anchors_by_sample[sample_id],
            known_reachable,
        )
        obligations, excluded_truncation = (
            connected_evaluator.exclude_truncation_obligations(
                typed_parent, known_facts, obligations
            )
        )
        if len(obligations) != int(case["typed_obligations"]):
            raise RuntimeError(
                f"typed obligation drift: {sample_id} "
                f"expected={case['typed_obligations']} actual={len(obligations)}"
            )
        old_root_entries = sorted(
            {
                ctx.entry_by_function[ref]["entry_ref"]
                for ref in old_roots
                if ref in ctx.entry_by_function
            }
        )
        owner_refs = sorted(
            {
                ref
                for obligation in obligations
                for ref in obligation["oracle_function_refs"]
            }
        )
        trace_by_owner: dict[str, dict[str, Any]] = {}
        delivered_spans: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
        for owner_ref in owner_refs:
            for entry_ref in old_root_entries:
                try:
                    owner_handoff = trace_to_target(
                        ctx,
                        entry_ref,
                        target_function_ref=owner_ref,
                        include_comparisons=False,
                    )
                except (KeyError, ValueError):
                    continue
                trace_by_owner[owner_ref] = owner_handoff
                owner_trace_bytes.append(
                    int(owner_handoff["metrics"]["serialized_bytes"])
                )
                for category, spans in handoff_spans(ctx, owner_handoff).items():
                    delivered_spans[category].extend(spans)
                violations = forbidden_output_violations(owner_handoff, config)
                if violations:
                    isolation_violations.append(
                        {
                            "sample_id": sample_id,
                            "owner_ref": owner_ref,
                            "violations": violations,
                        }
                    )
                if not all(
                    validate_source_ref(ctx, ref)
                    for ref in recursive_source_refs(owner_handoff)
                ):
                    source_ref_failures.append(
                        {"sample_id": sample_id, "owner_ref": owner_ref}
                    )
                break
        owner_resolved = [
            obligation
            for obligation in obligations
            if set(obligation["oracle_function_refs"]).intersection(trace_by_owner)
        ]
        delivered_obligations = [
            obligation
            for obligation in obligations
            if obligation_covered(obligation, delivered_spans)
        ]
        totals["typed_obligations"] += len(obligations)
        totals["owner_trace_resolved_obligations"] += len(owner_resolved)
        totals["delivered_typed_obligations"] += len(delivered_obligations)
        totals["typed_obligation_owner_traces"] += len(trace_by_owner)
        if case["cross_boundary"]:
            totals["cross_boundary_typed_obligations"] += len(obligations)
            totals["delivered_cross_boundary_typed_obligations"] += len(
                delivered_obligations
            )
        known_rows.append(
            {
                "sample_id": sample_id,
                "case_id": case["case_id"],
                "resolved": case_resolved,
                "cross_boundary": case["cross_boundary"],
                "repaired_root_count": len(case_roots),
                "old_oracle_root_refs": len(old_roots),
                "old_oracle_root_refs_retained": old_roots_retained,
                "observed_cross_contract_or_file_edges": case_cross_edges,
                "typed_obligation_delivery": {
                    "obligations": len(obligations),
                    "owner_refs": len(owner_refs),
                    "owner_traces": len(trace_by_owner),
                    "owner_resolved_obligations": len(owner_resolved),
                    "delivered_obligations": len(delivered_obligations),
                    "missing_obligation_ids": [
                        item["id"]
                        for item in obligations
                        if item not in delivered_obligations
                    ],
                    "excluded_non_path_anchor_ids": excluded_non_path,
                    "excluded_truncation_obligation_ids": excluded_truncation,
                },
                "traces": trace_rows,
            }
        )

        for control in controls_by_sample.get(sample_id, []):
            mapped_entries = sorted(
                {
                    candidate["entry_ref"]
                    for candidate in queue["candidates"]
                    if set(candidate["function_refs"])
                    & set(control["control_root_refs"])
                }
            )
            retained = bool(mapped_entries)
            delivery_ok = False
            if mapped_entries:
                control_handoff, _ = expand_entry(
                    ctx, mapped_entries[0], page_size=8
                )
                delivery_ok = bool(control_handoff["execution"]["frames"])
                control_comparisons = control_handoff["metrics"][
                    "comparison_neighbors"
                ]
            else:
                control_comparisons = 0
            totals["controls"] += 1
            totals["retained_controls"] += int(retained and delivery_ok)
            totals["control_comparison_neighbors"] += control_comparisons
            totals["controls_with_comparison_neighbors"] += int(
                control_comparisons > 0
            )
            control_rows.append(
                {
                    "control_id": control["control_id"],
                    "sample_id": sample_id,
                    "case_id": control["case_id"],
                    "mapped_entry_refs": mapped_entries,
                    "retained": retained,
                    "fact_delivery_ok": delivery_ok,
                    "comparison_neighbors": control_comparisons,
                }
            )

        if sample_row.get("evaluation_partition") == "development":
            reverse_ctx = load_context(sample_row, config, reverse_input=True)
            reverse_queue = build_candidate_queue(
                reverse_ctx, soft_by_sample[sample_id]
            )
            stable = canonical_bytes(semantic_projection(queue)) == canonical_bytes(
                semantic_projection(reverse_queue)
            )
            totals["development_stability_samples"] += 1
            totals["stable_development_samples"] += int(stable)
            stability_rows.append(
                {"sample_id": sample_id, "case_id": sample_row["case_id"], "stable": stable}
            )

        if case_resolved and sample_id in continuation_samples:
            first_root = next(
                root
                for trace in trace_rows
                for root in trace["roots"]
                if root.get("trace_ok")
            )
            entry_ref = first_root["entry_ref"]
            state = None
            selected: set[str] = set()
            pages = 0
            while True:
                handoff, state = expand_entry(
                    ctx, entry_ref, state=state, page_size=32
                )
                pages += 1
                selected.update(
                    item["function_ref"] for item in handoff["execution"]["frames"]
                )
                if handoff["continuation"]["status"] == "closed":
                    break
                if pages > 500:
                    raise RuntimeError(f"continuation failed to close: {sample_id}")
            expected = expected_expansion_closure(
                ctx, ctx.entry_by_ref[entry_ref]["function_refs"]
            )
            exact = selected == expected
            totals["continuation_samples"] += 1
            totals["closed_exact_continuations"] += int(exact)
            continuation_rows.append(
                {
                    "sample_id": sample_id,
                    "entry_ref": entry_ref,
                    "pages": pages,
                    "selected_functions": len(selected),
                    "expected_functions": len(expected),
                    "closed_exact": exact,
                }
            )

    project_rate = totals["complete_tail_projects"] / totals["projects"]
    caller_rate = totals["candidate_callers"] / totals["candidates"]
    source_rate = totals["valid_candidate_source_refs"] / totals["candidate_source_refs"]
    case_rate = totals["resolved_known_cases"] / totals["known_cases"]
    root_rate = totals["retained_roots"] / totals["resolved_roots"]
    cross_rate = totals["resolved_cross_boundary_cases"] / totals["cross_boundary_cases"]
    control_rate = totals["retained_controls"] / totals["controls"]
    stability_rate = totals["stable_development_samples"] / totals["development_stability_samples"]
    continuation_rate = totals["closed_exact_continuations"] / totals["continuation_samples"]
    root_trace_rate = totals["resolved_root_traces"] / totals["resolved_roots"]
    root_principal_rate = totals["root_principals_visible"] / totals["resolved_roots"]
    trace_source_rate = totals["trace_source_refs_valid"] / totals["resolved_roots"]
    typed_delivery_rate = (
        totals["delivered_typed_obligations"] / totals["typed_obligations"]
    )
    owner_trace_resolution_rate = (
        totals["owner_trace_resolved_obligations"] / totals["typed_obligations"]
    )
    cross_typed_delivery_rate = (
        totals["delivered_cross_boundary_typed_obligations"]
        / totals["cross_boundary_typed_obligations"]
    )
    gates = config["acceptance_gates"]
    gate_results = {
        "projects_success": {
            "actual": totals["projects"],
            "required": gates["projects_success"],
            "pass": totals["projects"] == gates["projects_success"],
        },
        "complete_entry_tail": {
            "actual": project_rate,
            "required": gates["complete_entry_tail_rate"],
            "pass": project_rate >= gates["complete_entry_tail_rate"],
        },
        "candidate_caller_binding": {
            "actual": caller_rate,
            "required": gates["candidate_caller_binding_rate"],
            "pass": caller_rate >= gates["candidate_caller_binding_rate"],
        },
        "source_reference_valid": {
            "actual": source_rate,
            "required": gates["source_reference_valid_rate"],
            "pass": source_rate >= gates["source_reference_valid_rate"] and not source_ref_failures,
        },
        "known_case_path_resolution": {
            "actual": case_rate,
            "required": gates["known_case_path_resolution_rate"],
            "pass": case_rate >= gates["known_case_path_resolution_rate"],
        },
        "known_root_retention": {
            "actual": root_rate,
            "required": gates["known_root_retention_rate"],
            "pass": root_rate >= gates["known_root_retention_rate"],
        },
        "root_trace_delivery": {
            "actual": root_trace_rate,
            "required": 1.0,
            "pass": root_trace_rate == 1.0,
        },
        "root_principal_visibility": {
            "actual": root_principal_rate,
            "required": 1.0,
            "pass": root_principal_rate == 1.0,
        },
        "trace_source_reference_valid": {
            "actual": trace_source_rate,
            "required": 1.0,
            "pass": trace_source_rate == 1.0,
        },
        "owner_trace_resolution": {
            "actual": owner_trace_resolution_rate,
            "required": acceptance_config["hard_gates"][
                "owner_trace_resolution_rate"
            ],
            "pass": owner_trace_resolution_rate
            >= acceptance_config["hard_gates"]["owner_trace_resolution_rate"],
        },
        "typed_obligation_delivery": {
            "actual": typed_delivery_rate,
            "required": acceptance_config["hard_gates"][
                "typed_obligation_delivery_rate"
            ],
            "pass": typed_delivery_rate
            >= acceptance_config["hard_gates"]["typed_obligation_delivery_rate"],
        },
        "cross_boundary_typed_obligation_delivery": {
            "actual": cross_typed_delivery_rate,
            "required": acceptance_config["hard_gates"][
                "cross_boundary_typed_obligation_delivery_rate"
            ],
            "pass": cross_typed_delivery_rate
            >= acceptance_config["hard_gates"][
                "cross_boundary_typed_obligation_delivery_rate"
            ],
        },
        "cross_boundary_path_resolution": {
            "actual": cross_rate,
            "required": gates["cross_boundary_path_resolution_rate"],
            "pass": cross_rate >= gates["cross_boundary_path_resolution_rate"],
        },
        "legitimate_control_retention": {
            "actual": control_rate,
            "required": gates["legitimate_control_retention_rate"],
            "pass": control_rate >= gates["legitimate_control_retention_rate"],
        },
        "development_reverse_order_stability": {
            "actual": stability_rate,
            "required": gates["development_reverse_order_stability_rate"],
            "pass": stability_rate >= gates["development_reverse_order_stability_rate"],
        },
        "production_isolation": {
            "actual": sum(len(item.get("violations", item.get("neutral_handoff", []))) for item in isolation_violations),
            "required_max": gates["production_isolation_violations_max"],
            "pass": not isolation_violations,
        },
        "continuation_closure_diagnostic": {
            "actual": continuation_rate,
            "required": 1.0,
            "pass": continuation_rate == 1.0,
        },
        "model_calls": {"actual": 0, "required": gates["model_calls"], "pass": True},
    }
    typed_obligations = sum(int(item["typed_obligations"]) for item in oracle["cases"])
    full_store_obligations = sum(
        int(item["full_store_covered_obligations"]) for item in oracle["cases"]
    )
    result = {
        "schema_version": "static-handoff-acceptance-v2",
        "purpose": "post-production zero-model acceptance; known paths are evaluator-only",
        "bindings": {
            "run_index": {"path": rel(run_path), "sha256": sha256_file(run_path)},
            "config": {"path": rel(EXP_DIR / "config/handoff-v1.json"), "sha256": sha256_file(EXP_DIR / "config/handoff-v1.json")},
            "acceptance_config": {
                "path": rel(acceptance_config_path),
                "sha256": sha256_file(acceptance_config_path),
            },
            "known_path_oracle": oracle_binding,
            "legitimate_controls": control_binding,
        },
        "overall_pass": all(item["pass"] for item in gate_results.values()),
        "gate_results": gate_results,
        "summary": dict(sorted(totals.items())),
        "inherited_full_store_evidence_ceiling": {
            "typed_obligations": typed_obligations,
            "full_store_covered_obligations": full_store_obligations,
            "coverage": full_store_obligations / typed_obligations,
            "interpretation": "hash-bound evaluator ceiling, not first-page payload coverage",
        },
        "typed_obligation_delivery": {
            "obligations": totals["typed_obligations"],
            "owner_trace_resolved": totals["owner_trace_resolved_obligations"],
            "delivered": totals["delivered_typed_obligations"],
            "delivery_rate": typed_delivery_rate,
            "cross_boundary_obligations": totals[
                "cross_boundary_typed_obligations"
            ],
            "cross_boundary_delivered": totals[
                "delivered_cross_boundary_typed_obligations"
            ],
            "cross_boundary_delivery_rate": cross_typed_delivery_rate,
        },
        "data_cost": {
            "candidate_queue_bytes": distribution(queue_bytes),
            "known_trace_handoff_bytes": distribution(trace_bytes),
            "typed_owner_trace_handoff_bytes": distribution(owner_trace_bytes),
            "shared_fact_store_bytes": sum(
                int(item["catalog"]["metrics"]["store_bytes"])
                for item in registry["samples"]
            ),
            "paths_pre_materialized_for_production": 0,
        },
        "project_matrix": project_rows,
        "known_path_matrix": known_rows,
        "legitimate_control_matrix": control_rows,
        "development_stability": stability_rows,
        "continuation_diagnostic": continuation_rows,
        "isolation_violations": isolation_violations,
        "source_ref_failures": source_ref_failures,
        "limitations": [
            "All 117 projects were historically exposed; this is not fresh-holdout generalization.",
            "Known focus is read only by this evaluator after production queues are frozen.",
            "Static comparison neighbors are observational and are not labeled safe or unsafe.",
            "Expected authorization and vulnerability verdicts remain responsibilities of the later semantic layer.",
        ],
    }
    write_json(output_path, result)
    print(
        canonical_bytes(
            {
                "output": rel(output_path),
                "overall_pass": result["overall_pass"],
                "gate_results": gate_results,
            }
        ).decode("utf-8").strip()
    )
    return 0 if result["overall_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
