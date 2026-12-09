#!/usr/bin/env python3
"""Build broad-candidate semantic decision packets for experiment 27 v2.

The v2 packet remains label-free.  It augments the frozen v1 triage selections
with three deterministic, general-purpose evidence lanes:

* caller-context entries that can be crowded out by effect salience;
* modifier/direct-callee authorization closure;
* compact state/call relation and address-valued authority candidates.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import re
from pathlib import Path
from typing import Any

from exp27_support import (
    EXP_DIR,
    REPO_ROOT,
    assert_model_visible_is_neutral,
    load_json,
    rel,
    sha256_file,
    stable_id,
    virtual_source_path,
    write_json,
)
from prepare_decision import (
    Catalog,
    PRIVATE_BINDINGS,
    RUN_INDEX,
    SELECTION,
    SourceTable,
    TRIAGE_INDEX,
    add_trace,
    load_handoff_module,
    record_key,
    selected_targets,
)


PACK_CONFIG = EXP_DIR / "config/decision-pack-v2.json"
OUTPUT_DIR = EXP_DIR / "inputs/decision-v2"
PRIVATE_OUTPUT = EXP_DIR / "evaluation/decision-private-bindings-v2.json"
TRIAGE_INPUT_DIR = EXP_DIR / "inputs/triage-v1"
TRIAGE_RESULT_DIR = EXP_DIR / "results/triage-normalized-v1"
EXP26_TOOLS = REPO_ROOT / "experiments/26-static-to-llm-handoff/tools"


AUTH_WORDS = {
    "admin", "authoriz", "authority", "access", "owner", "role", "permission",
    "minter", "govern", "operator", "keeper", "relayer", "trusted", "source",
    "sender", "caller", "forward", "verify", "validate", "check",
}
CONTEXT_WORDS = {
    "fallback", "callback", "hook", "before", "after", "receive", "dispatch",
    "bridge", "relay", "context", "calldata", "message",
}
SENSITIVE_WORDS = {
    "upgrade", "liquidat", "settle", "execute", "transfer", "mint", "burn",
    "withdraw", "redeem", "claim", "bond", "unbond", "pause", "config",
}
GENERIC_TOKENS = {
    "address", "bytes", "bool", "uint", "int", "string", "mapping", "contract",
    "function", "external", "public", "internal", "private", "memory", "calldata",
    "storage", "get", "set", "is", "has", "the", "a", "an", "to", "from",
}


def tokens(value: str) -> set[str]:
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return {
        token.lower()
        for token in re.findall(r"[A-Za-z][A-Za-z0-9]*", expanded)
        if len(token) >= 3 and token.lower() not in GENERIC_TOKENS
    }


def address_like(variable_type: str | None) -> bool:
    lowered = str(variable_type or "").lower()
    return "address" in lowered or "contract " in lowered or lowered.startswith("i")


def without_auxiliary_source_refs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep semantic handles while avoiding one source catalog row per helper symbol.

    Guards, effects, calls, functions, state relations and selected authority
    candidates retain exact source anchors.  Generic variables/data-flow edges
    are auxiliary joins, so their stable handles are enough for the model and
    their often-duplicated line records are omitted from the transport packet.
    """
    return [
        {key: value for key, value in row.items() if key != "source_ref"}
        for row in rows
    ]


def compact_trace_auxiliary_sources(handoff: dict[str, Any]) -> dict[str, Any]:
    return {
        **handoff,
        "data_edges": without_auxiliary_source_refs(handoff["data_edges"]),
        "variables": without_auxiliary_source_refs(handoff["variables"]),
    }


def tables() -> dict[str, Catalog]:
    return {
        name: Catalog(name, lambda row, prefix=name: record_key(prefix, row))
        for name in (
            "functions", "guards", "effects", "calls", "variables", "data_edges",
            "lifecycle", "unresolved", "state_relations", "protected_objects",
        )
    }


def context_lane_supplements(
    triage_input: dict[str, Any],
    selected_refs: set[str],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    candidates = []
    for entry in triage_input["candidate_queue"]:
        if entry["entry_ref"] in selected_refs:
            continue
        signals = set(entry.get("static_signals", []))
        functions = entry.get("direct_functions", [])
        fallback = any(
            item.get("function_kind") in {"fallback", "receive"}
            for item in functions
        ) or entry.get("function_kind") in {"fallback", "receive"}
        bytes_parameter = any(
            "bytes" in str(parameter.get("type") or "").lower()
            for function in functions
            for parameter in function.get("parameters", [])
        )
        guard_text = " ".join(
            str(item.get("expression") or "") for item in entry.get("direct_guards", [])
        ).lower()
        explicit_context = any(
            marker in guard_text
            for marker in ("msg.data", "calldata", "msg.sender", "_msgsender", "sender")
        )
        boundary = "dangerous_external_boundary" in signals
        caller_policy = "explicit_caller_policy" in signals
        identity_carrying_boundary = boundary and caller_policy and bytes_parameter
        if not (fallback or explicit_context or identity_carrying_boundary):
            continue
        # Caller identity can be transported in dynamic bytes even when no local
        # guard names msg.sender.  Reserve that evidence shape before generic
        # fallbacks and ordinary caller checks so effect-salience rank cannot
        # crowd the context boundary out of this small lane.
        lane_priority = (
            0 if identity_carrying_boundary
            else 1 if fallback
            else 2
        )
        candidates.append((lane_priority, int(entry["rank"]), entry["entry_ref"], entry))
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    output = []
    for _, _, _, entry in candidates[: config["context_lane_entries_per_project"]]:
        effects = [
            item["effect_ref"]
            for item in entry.get("reachable_effects", [])[
                : config["context_lane_effects_per_entry"]
            ]
        ]
        output.append({
            "entry_ref": entry["entry_ref"],
            "selected_effect_refs": effects,
            "authorization_question": (
                "How does this caller-context boundary preserve, replace, append, or parse "
                "the effective actor, and which sensitive effects rely on that identity?"
            ),
            "rationale": (
                "Deterministic context lane retained a fallback/receive or bytes-bearing "
                "dangerous external boundary independently of effect-salience ranking."
            ),
            "uncertainties": [
                "Context transformation and downstream target semantics require expansion."
            ],
            "selection_source": "caller_context_lane_v2",
            "frozen_rank": entry["rank"],
        })
    return output


def _function_name(ctx: Any, function_ref: str) -> str:
    function = ctx.functions.get(function_ref, {})
    return str(function.get("canonical_name") or function.get("signature") or function_ref)


def _keyword_score(name: str) -> tuple[int, list[str]]:
    lowered = name.lower()
    reasons = []
    score = 0
    if any(word in lowered for word in AUTH_WORDS):
        score += 900
        reasons.append("authorization_name")
    if any(word in lowered for word in CONTEXT_WORDS):
        score += 500
        reasons.append("caller_context_name")
    if any(word in lowered for word in SENSITIVE_WORDS):
        score += 900
        reasons.append("sensitive_effect_name")
    return score, reasons


def closure_candidates(
    ctx: Any,
    seed_function_refs: set[str],
    limit: int,
) -> list[dict[str, Any]]:
    calls_by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for call in ctx.project.call_edges:
        calls_by_source[call["source_function_ref"]].append(call)
    candidates: dict[str, dict[str, Any]] = {}

    def add(target_ref: str | None, score: int, reason: str, source_ref: str, call_ref: str | None = None) -> None:
        if not target_ref or target_ref not in ctx.functions or target_ref in seed_function_refs:
            return
        row = candidates.setdefault(target_ref, {
            "target_function_ref": target_ref,
            "score": 0,
            "reasons": set(),
            "source_function_refs": set(),
            "trigger_call_refs": set(),
        })
        row["score"] = max(row["score"], score)
        row["reasons"].add(reason)
        row["source_function_refs"].add(source_ref)
        if call_ref:
            row["trigger_call_refs"].add(call_ref)

    for source_ref in sorted(seed_function_refs):
        function = ctx.functions[source_ref]
        for modifier in function.get("modifiers", []):
            add(modifier.get("function_ref"), 2500, "modifier_body", source_ref)
        for call in calls_by_source.get(source_ref, []):
            target_ref = call.get("target_function_ref")
            if not target_ref or target_ref not in ctx.functions:
                continue
            score, reasons = _keyword_score(_function_name(ctx, target_ref))
            if call.get("caller_context") not in {None, "preserved"}:
                score += 800
                reasons.append("caller_context_transform")
            if ctx.guards_by_function.get(target_ref):
                score += 150
                reasons.append("target_has_guards")
            score += 50
            reasons.append("direct_callee")
            for reason in reasons:
                add(target_ref, score, reason, source_ref, call.get("id"))

    ranked = sorted(
        candidates.values(),
        key=lambda item: (
            -item["score"],
            _function_name(ctx, item["target_function_ref"]),
            item["target_function_ref"],
        ),
    )[:limit]
    return [
        {
            **item,
            "reasons": sorted(item["reasons"]),
            "source_function_refs": sorted(item["source_function_refs"]),
            "trigger_call_refs": sorted(item["trigger_call_refs"]),
        }
        for item in ranked
    ]


def add_function_facts(
    handoff: Any,
    ctx: Any,
    function_ref: str,
    fact_tables: dict[str, Catalog],
    sources: SourceTable,
) -> dict[str, Any]:
    function = ctx.functions[function_ref]
    function_descriptor = {
        "function_ref": function_ref,
        "contract": function["contract"],
        "canonical_name": function["canonical_name"],
        "signature": function["signature"],
        "function_kind": function["function_kind"],
        "caller_principal_ref": function.get("caller_principal_ref"),
        "parameters": function.get("parameters", []),
        "modifiers": function.get("modifiers", []),
        "source_ref": function["source_ref"],
    }
    guards = ctx.guards_by_function.get(function_ref, [])
    effects = ctx.effects_by_function.get(function_ref, [])
    calls = [
        item for item in ctx.project.call_edges
        if item["source_function_ref"] == function_ref
    ]
    # Closure facts answer who/what guards a direct target.  Generic local
    # value-definition chains remain in the base trace and would dominate the
    # packet size if repeated for every closure target.
    data_edges: list[dict[str, Any]] = []
    lifecycle = ctx.lifecycle_by_function.get(function_ref, [])
    unresolved = ctx.unresolved_by_function.get(function_ref, [])
    state_refs = sorted(set(
        function.get("state_read_refs", []) + function.get("state_write_refs", [])
    ))
    state_relations = [
        ctx.state_by_variable[ref] for ref in state_refs if ref in ctx.state_by_variable
    ]
    protected = [handoff.effect_object(ctx, effect) for effect in effects]
    variable_refs = set(state_refs)
    if function.get("caller_principal_ref"):
        variable_refs.add(function["caller_principal_ref"])
    for field in ("parameters", "returns"):
        variable_refs.update(
            item["variable_ref"] for item in function.get(field, [])
            if item.get("variable_ref")
        )
    for record in [*guards, *effects]:
        variable_refs.update(record.get("variable_refs", []))
        if record.get("target_variable_ref"):
            variable_refs.add(record["target_variable_ref"])
    for call in calls:
        variable_refs.update(call.get("destination_variable_refs", []))
        for binding in call.get("argument_bindings", []):
            variable_refs.update(binding.get("actual_variable_refs", []))
            if binding.get("formal_ref"):
                variable_refs.add(binding["formal_ref"])
    for edge in data_edges:
        variable_refs.update(
            ref for ref in edge.get("source_refs", []) if str(ref).startswith("var-")
        )
        if str(edge.get("target_ref") or "").startswith("var-"):
            variable_refs.add(edge["target_ref"])
    variables = [ctx.variables[ref] for ref in sorted(variable_refs) if ref in ctx.variables]
    raw_groups = {
        "functions": [function_descriptor],
        "guards": guards,
        "effects": effects,
        "calls": calls,
        "data_edges": data_edges,
        "lifecycle": lifecycle,
        "unresolved": unresolved,
        "state_relations": state_relations,
        "protected_objects": protected,
        "variables": variables,
    }
    refs: dict[str, list[str]] = {}
    for group, rows in raw_groups.items():
        if group in {"variables", "data_edges"}:
            rows = without_auxiliary_source_refs(rows)
        neutral = sources.neutralize(rows)
        refs[group] = [fact_tables[group].add(row) for row in neutral]
    neutral_function = sources.neutralize(function_descriptor)
    return {
        "function_ref": function_ref,
        "canonical_name": function["canonical_name"],
        "source_ref_id": neutral_function["source_ref"],
        "fact_refs": refs,
        "state_read_refs": sorted(function.get("state_read_refs", [])),
        "state_write_refs": sorted(function.get("state_write_refs", [])),
        "modifier_target_refs": sorted(
            item["function_ref"]
            for item in function.get("modifiers", [])
            if item.get("function_ref")
        ),
    }


def relation_packets(
    ctx: Any,
    entries: list[dict[str, Any]],
    function_sets: dict[str, set[str]],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    profiles = {}
    calls_by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for call in ctx.project.call_edges:
        calls_by_source[call["source_function_ref"]].append(call)
    for entry in entries:
        ref = entry["entry_ref"]
        functions = function_sets[ref]
        reads = set()
        writes = set()
        calls = []
        guards = []
        for function_ref in functions:
            function = ctx.functions[function_ref]
            reads.update(function.get("state_read_refs", []))
            writes.update(function.get("state_write_refs", []))
            calls.extend(calls_by_source.get(function_ref, []))
            guards.extend(ctx.guards_by_function.get(function_ref, []))
        destinations = {
            variable_ref
            for call in calls
            for variable_ref in call.get("destination_variable_refs", [])
        }
        targets = {
            call["target_function_ref"]
            for call in calls if call.get("target_function_ref")
        }
        profiles[ref] = {
            "functions": functions,
            "reads": reads,
            "writes": writes,
            "destinations": destinations,
            "targets": targets,
            "call_refs": {call["id"] for call in calls},
            "calls": calls,
            "guard_refs": {guard["id"] for guard in guards},
            "caller_refs": set(entry["caller_principal_refs"]),
            "address_parameter_refs": set(entry["address_parameter_refs"]),
            "contract": entry["contract"],
        }
    candidates = []
    for index, left in enumerate(entries):
        for right in entries[index + 1:]:
            left_ref = left["entry_ref"]
            right_ref = right["entry_ref"]
            a = profiles[left_ref]
            b = profiles[right_ref]
            shared_state = (a["reads"] | a["writes"]) & (b["reads"] | b["writes"])
            shared_destinations = a["destinations"] & b["destinations"]
            shared_targets = a["targets"] & b["targets"]
            if not (shared_state or shared_destinations or shared_targets):
                continue
            writer_reader = {
                ref for ref in shared_state
                if (ref in a["writes"] and ref in b["reads"])
                or (ref in b["writes"] and ref in a["reads"])
            }
            score = (
                20 * len(shared_destinations)
                + 12 * len(writer_reader)
                + 8 * len(shared_state)
                + 5 * len(shared_targets)
                + (3 if a["contract"] == b["contract"] else 0)
                + (2 if bool(a["address_parameter_refs"] ^ b["address_parameter_refs"]) else 0)
            )
            candidates.append({
                "relation_ref": stable_id(
                    "relation27", left_ref, right_ref,
                    sorted(shared_state), sorted(shared_destinations), sorted(shared_targets),
                ),
                "score": score,
                "entry_refs": [left_ref, right_ref],
                "relation_kinds": sorted({
                    *(["shared_state"] if shared_state else []),
                    *(["writer_reader_state"] if writer_reader else []),
                    *(["shared_call_destination"] if shared_destinations else []),
                    *(["shared_call_target"] if shared_targets else []),
                }),
                "shared_state_refs": sorted(shared_state),
                "writer_reader_state_refs": sorted(writer_reader),
                "shared_destination_refs": sorted(shared_destinations),
                "shared_target_function_refs": sorted(shared_targets),
                "entry_bindings": [
                    {
                        "entry_ref": ref,
                        "function_refs": sorted(profiles[ref]["functions"]),
                        "caller_refs": sorted(profiles[ref]["caller_refs"]),
                        "address_parameter_refs": sorted(profiles[ref]["address_parameter_refs"]),
                        "state_read_refs": sorted(profiles[ref]["reads"] & shared_state),
                        "state_write_refs": sorted(profiles[ref]["writes"] & shared_state),
                        "call_refs": sorted(
                            call["id"]
                            for call in profiles[ref]["calls"]
                            if (
                                set(call.get("destination_variable_refs", []))
                                & shared_destinations
                            )
                            or call.get("target_function_ref") in shared_targets
                        ),
                        "guard_refs": sorted(profiles[ref]["guard_refs"])[:8],
                    }
                    for ref in (left_ref, right_ref)
                ],
                "transaction_semantics": "same_or_cross_transaction_state_coupled_hypothesis",
                "semantic_interpretation": "not_inferred",
            })
    return sorted(
        candidates,
        key=lambda item: (-item["score"], item["relation_ref"]),
    )[: config["max_relation_packets_per_project"]]


def authority_candidates(
    ctx: Any,
    entries: list[dict[str, Any]],
    function_sets: dict[str, set[str]],
    config: dict[str, Any],
    fact_tables: dict[str, Catalog],
    sources: SourceTable,
) -> list[dict[str, Any]]:
    address_state = [
        variable for variable in ctx.variables.values()
        if variable.get("origin") == "state" and address_like(variable.get("type"))
    ]
    by_variable: dict[str, dict[str, Any]] = {}
    calls_by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for call in ctx.project.call_edges:
        calls_by_source[call["source_function_ref"]].append(call)
    for entry in entries:
        entry_ref = entry["entry_ref"]
        functions = function_sets[entry_ref]
        observed = set()
        entry_words = tokens(entry["canonical_name"] + " " + entry["signature"] + " " + entry["contract"])
        for function_ref in functions:
            function = ctx.functions[function_ref]
            observed.update(function.get("state_read_refs", []))
            observed.update(function.get("state_write_refs", []))
            for call in calls_by_source.get(function_ref, []):
                observed.update(call.get("destination_variable_refs", []))
                entry_words.update(tokens(str(call.get("target_signature") or "")))
        ranked = []
        for variable in address_state:
            variable_ref = variable["id"]
            overlap = sorted(entry_words & tokens(variable.get("name") or variable.get("expression") or ""))
            is_observed = variable_ref in observed
            if not is_observed and not overlap:
                continue
            score = (100 if is_observed else 0) + 12 * len(overlap)
            ranked.append((score, variable_ref, overlap, is_observed, variable))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        for score, variable_ref, overlap, is_observed, variable in ranked[
            : config["authority_candidates_per_entry"]
        ]:
            neutral_variable = sources.neutralize(variable)
            fact_tables["variables"].add({
                key: value for key, value in neutral_variable.items()
                if key != "source_ref"
            })
            state_relation_refs = []
            if variable_ref in ctx.state_by_variable:
                neutral_relation = sources.neutralize(ctx.state_by_variable[variable_ref])
                state_relation_refs.append(fact_tables["state_relations"].add(neutral_relation))
            row = by_variable.setdefault(variable_ref, {
                "authority_candidate_ref": stable_id("authority27", variable_ref),
                "variable_ref": variable_ref,
                "name": variable.get("name") or variable.get("expression"),
                "type": variable.get("type"),
                "source_ref_id": neutral_variable.get("source_ref"),
                "state_relation_refs": state_relation_refs,
                "associated_entries": [],
                "semantic_interpretation": "possible_authority_or_counterparty_not_inferred",
            })
            row["associated_entries"].append({
                "entry_ref": entry_ref,
                "score": score,
                "basis": sorted({
                    *(["observed_data_or_destination"] if is_observed else []),
                    *(["lexical_scope_overlap"] if overlap else []),
                }),
                "shared_tokens": overlap,
            })
    return [
        {
            **row,
            "associated_entries": sorted(
                row["associated_entries"], key=lambda item: item["entry_ref"]
            ),
        }
        for _, row in sorted(by_variable.items())
    ]


def build_one(
    handoff: Any,
    static_config: dict[str, Any],
    config: dict[str, Any],
    sample_row: dict[str, Any],
    binding: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    ctx = handoff.load_context(sample_row, static_config)
    project = binding["opaque_project_id"]
    triage_result_path = TRIAGE_RESULT_DIR / f"{project}.json"
    triage_input_path = TRIAGE_INPUT_DIR / f"{project}.json"
    triage = load_json(triage_result_path)
    triage_input = load_json(triage_input_path)
    selections = [
        {**item, "selection_source": "semantic_triage_v1", "frozen_rank": None}
        for item in triage["selected_entries"]
    ]
    selected_refs = {item["entry_ref"] for item in selections}
    supplements = context_lane_supplements(triage_input, selected_refs, config)
    selections.extend(supplements)

    sources = SourceTable(ctx)
    fact_tables = tables()
    entries = []
    traces = []
    trace_metrics = []
    function_sets: dict[str, set[str]] = {}
    closure_rows = []
    for selection in selections:
        entry_ref = selection["entry_ref"]
        targets = selected_targets(ctx, selection, config["max_target_functions_per_entry"])
        if targets:
            static_trace = handoff.trace_to_target(
                ctx, entry_ref, effect_ref=targets[0], include_comparisons=True
            )
            trace_kind = "selected_effect_shortest_path"
            requested_effect_ref = targets[0]
        else:
            static_trace, _ = handoff.expand_entry(
                ctx, entry_ref, page_size=config["fallback_expansion_functions"]
            )
            trace_kind = "bounded_entry_expansion_no_effect_handle"
            requested_effect_ref = None
        trace, metrics = add_trace(
            tables=fact_tables,
            sources=sources,
            handoff=compact_trace_auxiliary_sources(static_trace),
            requested_effect_ref=requested_effect_ref,
            trace_kind=trace_kind,
            data_slice_hops=config["data_dependency_slice_hops"],
            max_comparison_neighbors=config["max_comparison_neighbors_per_trace"],
        )
        traces.append(trace)
        trace_metrics.append(metrics)
        base_functions = {item["function_ref"] for item in trace["frames"]}
        closures = closure_candidates(
            ctx, base_functions, config["authorization_closure_targets_per_entry"]
        )
        closure_targets = set()
        entry_closure_refs = []
        for closure in closures:
            target_ref = closure["target_function_ref"]
            facts = add_function_facts(
                handoff, ctx, target_ref, fact_tables, sources
            )
            closure_ref = stable_id("closure27", entry_ref, target_ref)
            entry_closure_refs.append(closure_ref)
            closure_targets.add(target_ref)
            closure_rows.append({
                "closure_ref": closure_ref,
                "entry_ref": entry_ref,
                **closure,
                "target_facts": facts,
                "semantic_interpretation": "not_inferred",
            })
        function_sets[entry_ref] = base_functions | closure_targets
        entry = ctx.entry_by_ref[entry_ref]
        entries.append({
            "entry_ref": entry_ref,
            "canonical_name": entry["canonical_name"],
            "contract": entry["contract"],
            "signature": entry["signature"],
            "function_kind": entry["function_kind"],
            "caller_principal_refs": entry["caller_principal_refs"],
            "address_parameter_refs": entry["address_parameter_refs"],
            "source_ref_id": sources.intern(entry["source_ref"]),
            "selection_source": selection["selection_source"],
            "frozen_rank": selection.get("frozen_rank"),
            "authorization_question": selection["authorization_question"],
            "selection_rationale": selection["rationale"],
            "selection_uncertainties": selection["uncertainties"],
            "selected_effect_refs": selection["selected_effect_refs"],
            "trace_refs": [trace["trace_ref"]],
            "authorization_closure_refs": entry_closure_refs,
        })

    relations = relation_packets(ctx, entries, function_sets, config)
    relation_variable_refs = {
        ref
        for relation in relations
        for ref in (
            relation["shared_state_refs"] + relation["shared_destination_refs"]
        )
    }
    for variable_ref in sorted(relation_variable_refs):
        if variable_ref in ctx.variables:
            fact_tables["variables"].add(sources.neutralize(
                without_auxiliary_source_refs([ctx.variables[variable_ref]])[0]
            ))
        if variable_ref in ctx.state_by_variable:
            fact_tables["state_relations"].add(
                sources.neutralize(ctx.state_by_variable[variable_ref])
            )
    authorities = authority_candidates(
        ctx, entries, function_sets, config, fact_tables, sources
    )
    source_snapshot = [
        {
            "source_id": source_id,
            "virtual_path": virtual_source_path(record["path"]),
            "sha256": record["sha256"],
        }
        for source_id, record in sorted(ctx.project.source_records.items())
    ]
    payload = {
        "schema_version": "semantic-decision-input-v2",
        "opaque_project_id": project,
        "objective": (
            "Generate broad, falsifiable authorization-risk candidates for later validation; "
            "a candidate is not a confirmed vulnerability."
        ),
        "evidence_semantics": (
            "observed static may-reach facts plus neutral relation/authority hypotheses; "
            "expected authorization and exploitability remain validator questions"
        ),
        "source_snapshot": source_snapshot,
        "coverage_contract": {
            "all_selected_entries_must_be_reviewed": True,
            "omission_is_not_a_safe_finding": True,
            "selected_entry_count": len(entries),
            "selected_entry_refs": [item["entry_ref"] for item in entries],
            "semantic_triage_entries": len(entries) - len(supplements),
            "caller_context_lane_entries": len(supplements),
        },
        "entries": entries,
        "traces": traces,
        "authorization_closures": closure_rows,
        "relation_packets": relations,
        "authority_candidates": authorities,
        "fact_catalogs": {
            name: table.values() for name, table in sorted(fact_tables.items())
        },
        "source_ref_catalog": sources.catalog(include_byte_offsets=False),
        "output_contract": {
            "schema_version": "semantic-decision-wire-v1",
            "claim_schema_version": "authorization-claim-v1",
            "detector_version": "semantic-direct-v2",
            "max_claims": 32,
            "candidate_is_not_confirmed_vulnerability": True,
            "source_refs_must_copy_claim_source_ref_objects": True,
        },
        "metrics": {
            "selected_entries": len(entries),
            "semantic_triage_entries": len(entries) - len(supplements),
            "caller_context_lane_entries": len(supplements),
            "target_traces": len(traces),
            "authorization_closures": len(closure_rows),
            "relation_packets": len(relations),
            "authority_candidates": len(authorities),
            "catalog_records": {
                name: len(table.rows) for name, table in sorted(fact_tables.items())
            },
            "source_refs": len(sources.rows),
            "cross_contract_traces": sum(
                item["cross_contract_edges"] > 0 for item in trace_metrics
            ),
            "cross_file_traces": sum(
                item["cross_file_edges"] > 0 for item in trace_metrics
            ),
        },
    }
    selection = load_json(SELECTION)
    forbidden_literals = {
        item["case_id"] for item in selection["case_bindings"]
    } | {
        item["finding_id"] for item in selection["anchor_findings"]
        if len(item["finding_id"]) > 3
    }
    assert_model_visible_is_neutral(payload, forbidden_literals)
    private = {
        "opaque_project_id": project,
        "sample_id": binding["sample_id"],
        "case_id": binding["case_id"],
        "triage_result_path": rel(triage_result_path),
        "triage_result_sha256": sha256_file(triage_result_path),
        "triage_input_path": rel(triage_input_path),
        "triage_input_sha256": sha256_file(triage_input_path),
        "static_snapshot_sha256": ctx.snapshot_sha256,
        "context_lane_entry_refs": [item["entry_ref"] for item in supplements],
        "trace_metrics": trace_metrics,
    }
    return payload, private


def prepare(*, replace: bool = False) -> dict[str, Any]:
    config = load_json(PACK_CONFIG)
    if config["status"] not in {
        "development_draft_before_offline_sufficiency_audit",
        "frozen_after_offline_sufficiency_audit",
    }:
        raise RuntimeError("unexpected v2 pack config status")
    if config["triage_selection_index"]["sha256"] != sha256_file(TRIAGE_INDEX):
        raise RuntimeError("v2 pack config does not bind the triage index")
    private_bindings = load_json(PRIVATE_BINDINGS)["bindings"]
    run_index = load_json(RUN_INDEX)
    handoff = load_handoff_module()
    static_config = handoff.load_config()
    registry = handoff.load_registry(static_config)
    registry_rows = {item["sample_id"]: item for item in registry["samples"]}
    run_rows = {item["sample_id"]: item for item in run_index["samples"]}
    rows = []
    private_rows = []
    for binding in sorted(private_bindings, key=lambda item: item["opaque_project_id"]):
        if run_rows[binding["sample_id"]]["status"] != "success":
            raise RuntimeError("bound static handoff is unavailable")
        payload, private = build_one(
            handoff,
            static_config,
            config,
            registry_rows[binding["sample_id"]],
            binding,
        )
        path = OUTPUT_DIR / f"{binding['opaque_project_id']}.json"
        write_json(path, payload, replace=replace)
        rows.append({
            "opaque_project_id": binding["opaque_project_id"],
            "path": rel(path),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            **payload["metrics"],
        })
        private_rows.append(private)
    index = {
        "schema_version": "semantic-decision-input-index-v2",
        "status": "prepared_before_v2_model_run",
        "config_path": rel(PACK_CONFIG),
        "config_sha256": sha256_file(PACK_CONFIG),
        "triage_selection_index_path": rel(TRIAGE_INDEX),
        "triage_selection_index_sha256": sha256_file(TRIAGE_INDEX),
        "inputs": rows,
        "totals": {
            "projects": len(rows),
            "bytes": sum(item["bytes"] for item in rows),
            "selected_entries": sum(item["selected_entries"] for item in rows),
            "semantic_triage_entries": sum(item["semantic_triage_entries"] for item in rows),
            "caller_context_lane_entries": sum(item["caller_context_lane_entries"] for item in rows),
            "target_traces": sum(item["target_traces"] for item in rows),
            "authorization_closures": sum(item["authorization_closures"] for item in rows),
            "relation_packets": sum(item["relation_packets"] for item in rows),
            "authority_candidates": sum(item["authority_candidates"] for item in rows),
        },
    }
    private_index = {
        "schema_version": "semantic-decision-private-index-v2",
        "model_visible": False,
        "rows": private_rows,
    }
    write_json(OUTPUT_DIR / "index.json", index, replace=replace)
    write_json(PRIVATE_OUTPUT, private_index, replace=replace)
    return index


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    index = prepare(replace=args.replace)
    print(
        f"prepared {index['totals']['projects']} v2 packets "
        f"bytes={index['totals']['bytes']} entries={index['totals']['selected_entries']} "
        f"closures={index['totals']['authorization_closures']} "
        f"relations={index['totals']['relation_packets']}"
    )


if __name__ == "__main__":
    main()
