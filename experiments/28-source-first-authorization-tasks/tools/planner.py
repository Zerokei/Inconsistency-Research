#!/usr/bin/env python3
"""Source-first authorization task planner for experiment 28."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
import re
import sys
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[3]
HANDOFF_TOOLS = REPO_ROOT / "experiments/26-static-to-llm-handoff/tools"
sys.path.insert(0, str(HANDOFF_TOOLS))
import handoff as handoff26  # type: ignore  # noqa: E402
sys.path.pop(0)

from utils28 import (  # noqa: E402
    EXP_DIR,
    canonical_bytes,
    load_json,
    repo_path,
    sha256_bytes,
    sha256_file,
    stable_id,
    verify_binding,
)


TASK_OBJECTIVES = {
    "effect_cluster": (
        "Read the verbatim source and determine which effective principals can reach "
        "the listed concrete effect, how caller and address arguments propagate, and "
        "which source-enforced conditions govern that reachability. Return candidate "
        "hypotheses or missing evidence; do not assume an authorization policy."
    ),
    "relation_cluster": (
        "Read the verbatim source and compare the actual caller, subject, state and "
        "call-boundary conditions of the related entrypoints. Identify observable "
        "authorization differences or missing evidence without assuming which path is valid."
    ),
    "caller_context_cluster": (
        "Read the verbatim source and track the effective caller and address-bearing data "
        "across every listed call boundary. Determine where identity is preserved, replaced, "
        "forwarded or parsed, and report candidate hypotheses or missing evidence."
    ),
}

COMPACT_TASK_OBJECTIVES = {
    "effect_cluster": (
        "From source, determine who can reach the effects and which conditions enforce "
        "that reachability. Do not assume policy."
    ),
    "relation_cluster": (
        "From source, compare caller, subject and state conditions across these entries. "
        "Do not assume which path is valid."
    ),
    "caller_context_cluster": (
        "From source, track effective caller and address data across each boundary. "
        "Report uncertainty; do not assume policy."
    ),
}


@dataclass
class Runtime:
    opaque_project_id: str
    sample_id: str
    decision_path: Path
    decision_sha256: str
    decision: dict[str, Any]
    ctx: Any


def load_config(path: Path | None = None) -> dict[str, Any]:
    config_path = path or EXP_DIR / "config/task-planner-v1.json"
    config = load_json(config_path)
    verify_binding(
        config["dataset_manifest"]["path"],
        config["dataset_manifest"]["sha256"],
    )
    for key in ("config", "run_index"):
        verify_binding(
            config["static_handoff"][f"{key}_path"],
            config["static_handoff"][f"{key}_sha256"],
        )
    selection = config["neutral_selection"]
    verify_binding(selection["index_path"], selection["index_sha256"])
    verify_binding(
        selection["private_project_binding_path"],
        selection["private_project_binding_sha256"],
    )
    return config


def load_runtimes(config: dict[str, Any]) -> list[Runtime]:
    handoff_config = handoff26.load_config(
        repo_path(config["static_handoff"]["config_path"])
    )
    registry = handoff26.load_registry(handoff_config)
    registry_by_sample = {row["sample_id"]: row for row in registry["samples"]}
    binding = load_json(
        repo_path(config["neutral_selection"]["private_project_binding_path"])
    )
    sample_by_project = {
        row["opaque_project_id"]: row["sample_id"] for row in binding["rows"]
    }
    index = load_json(repo_path(config["neutral_selection"]["index_path"]))
    runtimes: list[Runtime] = []
    for input_row in sorted(index["inputs"], key=lambda item: item["opaque_project_id"]):
        project_id = input_row["opaque_project_id"]
        decision_path = repo_path(input_row["path"])
        actual_sha = sha256_file(decision_path)
        if actual_sha != input_row["sha256"]:
            raise RuntimeError(f"neutral decision input changed: {project_id}")
        sample_id = sample_by_project[project_id]
        ctx = handoff26.load_context(registry_by_sample[sample_id], handoff_config)
        runtimes.append(
            Runtime(
                opaque_project_id=project_id,
                sample_id=sample_id,
                decision_path=decision_path,
                decision_sha256=actual_sha,
                decision=load_json(decision_path),
                ctx=ctx,
            )
        )
    return runtimes


def source_text(ctx: Any, source_ref: dict[str, Any]) -> str:
    payload = ctx.project.source_bytes[source_ref["source_id"]]
    start = int(source_ref["start"])
    end = start + int(source_ref["length"])
    return payload[start:end].decode("utf-8")


def virtual_path(ctx: Any, source_ref: dict[str, Any]) -> str:
    record = ctx.project.source_records[source_ref["source_id"]]
    base = Path(record["path"]).name
    return f"{source_ref['source_id'][-8:]}-{base}"


class SourceCatalog:
    def __init__(self, runtime: Runtime):
        self.runtime = runtime
        self.units: dict[str, dict[str, Any]] = {}
        self.by_symbol: dict[tuple[str, str], str] = {}

    def _add(
        self,
        *,
        symbol_kind: str,
        symbol_ref: str,
        canonical_name: str | None,
        source_ref: dict[str, Any],
    ) -> str:
        key = (symbol_kind, symbol_ref)
        if key in self.by_symbol:
            return self.by_symbol[key]
        text = source_text(self.runtime.ctx, source_ref)
        unit_id = stable_id(
            "source28",
            self.runtime.opaque_project_id,
            symbol_kind,
            symbol_ref,
            source_ref["source_id"],
            source_ref["start"],
            source_ref["length"],
        )
        source_record = self.runtime.ctx.project.source_records[source_ref["source_id"]]
        self.units[unit_id] = {
            "source_unit_id": unit_id,
            "symbol_kind": symbol_kind,
            "symbol_ref": symbol_ref,
            "canonical_name": canonical_name,
            "virtual_path": virtual_path(self.runtime.ctx, source_ref),
            "source_id": source_ref["source_id"],
            "source_sha256": source_record["sha256"],
            "start": source_ref["start"],
            "length": source_ref["length"],
            "line_start": source_ref.get("line_start"),
            "line_end": source_ref.get("line_end"),
            "text_sha256": sha256_bytes(text.encode("utf-8")),
            "source_text": text,
        }
        self.by_symbol[key] = unit_id
        return unit_id

    def add_function(self, function_ref: str) -> str | None:
        function = self.runtime.ctx.functions.get(function_ref)
        if not function or not function.get("source_ref"):
            return None
        return self._add(
            symbol_kind="function",
            symbol_ref=function_ref,
            canonical_name=function.get("canonical_name"),
            source_ref=function["source_ref"],
        )

    def add_variable(self, variable_ref: str) -> str | None:
        variable = self.runtime.ctx.variables.get(variable_ref)
        if not variable or not variable.get("source_ref"):
            return None
        return self._add(
            symbol_kind="variable",
            symbol_ref=variable_ref,
            canonical_name=variable.get("name"),
            source_ref=variable["source_ref"],
        )

    def output(self) -> dict[str, Any]:
        units = [self.units[key] for key in sorted(self.units)]
        unique_text_bytes = sum(len(item["source_text"].encode("utf-8")) for item in units)
        full_sources = self.runtime.ctx.project.source_bytes
        return {
            "schema_version": "authorization-source-catalog-v1",
            "opaque_project_id": self.runtime.opaque_project_id,
            "source_units": units,
            "metrics": {
                "source_units": len(units),
                "unique_source_text_bytes": unique_text_bytes,
                "full_project_source_files": len(full_sources),
                "full_project_source_bytes": sum(len(value) for value in full_sources.values()),
            },
        }


def _line_excerpt(ctx: Any, source_ref: dict[str, Any], radius: int = 220) -> str:
    payload = ctx.project.source_bytes[source_ref["source_id"]]
    start = int(source_ref["start"])
    end = start + int(source_ref["length"])
    left = max(0, start - radius)
    right = min(len(payload), end + radius)
    left = payload.rfind(b"\n", left, start) + 1
    newline = payload.find(b"\n", end, right)
    right = right if newline < 0 else newline
    return payload[left:right].decode("utf-8")


def explain_guard(ctx: Any, guard: dict[str, Any]) -> dict[str, Any]:
    function = ctx.functions[guard["function_ref"]]
    function_ref = function["source_ref"]
    function_bytes = ctx.project.source_bytes[function_ref["source_id"]][
        function_ref["start"] : function_ref["start"] + function_ref["length"]
    ]
    guard_ref = guard["source_ref"]
    relative_start = int(guard_ref["start"]) - int(function_ref["start"])
    relative_end = relative_start + int(guard_ref["length"])
    prefix = function_bytes[max(0, relative_start - 120) : relative_start].decode(
        "utf-8", errors="replace"
    )
    suffix = function_bytes[relative_end : relative_end + 420].decode(
        "utf-8", errors="replace"
    )
    expression = guard.get("expression") or ""
    control_effect = "branch_without_direct_termination"
    continuation_condition = "branch_dependent"
    evidence = "raw predicate and enclosing source only"
    expression_head = expression.lstrip()
    require_expression = bool(
        re.match(r"^(?:require|assert)(?:\([^)]*\))?\s*\(", expression_head)
    )
    if require_expression or re.search(
        r"\b(?:require|assert)\s*\([^()]*$", prefix, re.DOTALL
    ):
        control_effect = "revert_on_false"
        continuation_condition = "predicate_true"
        evidence = "predicate is an argument to require/assert"
    else:
        if_match = re.search(r"\bif\s*\([^()]*$", prefix, re.DOTALL)
        immediate = suffix.lstrip()
        if if_match:
            # Slither's predicate span excludes the closing parenthesis. Look only at
            # the immediate branch body, never at an unrelated later revert.
            after_close = immediate[1:].lstrip() if immediate.startswith(")") else immediate
            branch_body = after_close[:320]
            if branch_body.startswith("{"):
                branch_body = branch_body[1:].lstrip()
            # Only a direct first statement is unconditional for this branch.
            # A nested revert inside try/catch or a later conditional is not.
            if re.match(r"^revert\b", branch_body):
                control_effect = "revert_on_true"
                continuation_condition = "predicate_false"
                evidence = "the first direct statement of the if branch is revert"
            elif re.match(r"^return\b", branch_body):
                control_effect = "return_on_true"
                continuation_condition = "predicate_false_for_fallthrough"
                evidence = "the first direct statement of the if branch is return"
        if guard.get("kind") == "loop_condition":
            control_effect = "loop_condition"
            continuation_condition = "loop_dependent"
            evidence = "static guard kind is loop_condition"
    return {
        "guard_ref": guard["id"],
        "function_ref": guard["function_ref"],
        "kind": guard.get("kind"),
        "raw_predicate": expression,
        "control_effect": control_effect,
        "continuation_condition": continuation_condition,
        "classification_evidence": evidence,
        "source_excerpt": _line_excerpt(ctx, guard_ref),
        "source_ref": {
            key: guard_ref.get(key)
            for key in ("source_id", "start", "length", "line_start", "line_end")
        },
    }


_COMPARISON_RE = re.compile(r"(?:==|!=|<=|>=|(?<![<>=!])<(?![=])|(?<![<>=!])>(?![=]))")
_ASSIGNMENT_RE = re.compile(r"(?<![=!<>])=(?!=)")


def unused_comparisons(ctx: Any, function_ref: str) -> list[dict[str, Any]]:
    function = ctx.functions[function_ref]
    text = source_text(ctx, function["source_ref"])
    output: list[dict[str, Any]] = []
    base_line = int(function["source_ref"].get("line_start") or 1)
    for offset, line in enumerate(text.splitlines()):
        stripped = line.strip()
        if not stripped.endswith(";") or not _COMPARISON_RE.search(stripped):
            continue
        lowered = stripped.lower()
        if re.match(r"^(if|while|for|require|assert|return)\b", lowered):
            continue
        if _ASSIGNMENT_RE.search(stripped):
            continue
        output.append(
            {
                "function_ref": function_ref,
                "expression_statement": stripped[:-1].strip(),
                "consumption": "discarded_expression_statement",
                "control_flow_enforcement_observed": False,
                "line": base_line + offset,
                "classification_evidence": "standalone comparison statement with no assignment or control-flow consumer",
            }
        )
    return output


def _all_modifier_refs(ctx: Any, roots: Iterable[str], depth: int) -> set[str]:
    result: set[str] = set()
    queue = deque((ref, 0) for ref in sorted(set(roots)))
    while queue:
        function_ref, current_depth = queue.popleft()
        if current_depth >= depth or function_ref not in ctx.functions:
            continue
        for modifier in ctx.functions[function_ref].get("modifiers", []):
            target = modifier.get("function_ref")
            if not target or target in result:
                continue
            result.add(target)
            queue.append((target, current_depth + 1))
    return result


def _task_specs(
    decision: dict[str, Any], project_id: str, ctx: Any
) -> list[dict[str, Any]]:
    entry_by_ref = {item["entry_ref"]: item for item in decision["entries"]}
    trace_by_ref = {item["trace_ref"]: item for item in decision["traces"]}
    trace_entries: dict[str, list[str]] = defaultdict(list)
    for entry in decision["entries"]:
        for trace_ref in entry.get("trace_refs", []):
            trace_entries[trace_ref].append(entry["entry_ref"])

    effect_groups: dict[str, dict[str, set[str]]] = defaultdict(
        lambda: {"entries": set(), "traces": set(), "effects": set(), "relations": set()}
    )
    context_groups: list[dict[str, Any]] = []
    for trace_ref, trace in sorted(trace_by_ref.items()):
        entries = set(trace_entries.get(trace_ref, []))
        effect_ref = (trace.get("target") or {}).get("effect_ref") or trace.get(
            "requested_effect_ref"
        )
        if effect_ref:
            target_function_ref = (trace.get("target") or {}).get("function_ref")
            if not target_function_ref and effect_ref in ctx.effects:
                target_function_ref = ctx.effects[effect_ref]["function_ref"]
            # A function may perform several coupled writes/calls. Splitting every
            # statement into a separate model turn repeats identical source and hides
            # the combined effect. The effect-site function is the smallest stable
            # source-level cluster; concrete effect refs remain explicit inside it.
            group_key = target_function_ref or effect_ref
            group = effect_groups[group_key]
            group["entries"].update(entries)
            group["traces"].add(trace_ref)
            group["effects"].add(effect_ref)
        edge_groups = trace.get("edge_groups", [])
        has_context_boundary = (
            not effect_ref
            or any(
                entry_by_ref.get(entry_ref, {}).get("selection_source")
                == "caller_context_lane_v2"
                for entry_ref in entries
            )
            or any(item.get("cross_contract") or item.get("cross_file") for item in edge_groups)
            or any(
                observed.get("call", {}).get("caller_context") not in {None, "preserved"}
                for item in edge_groups
                for observed in item.get("observed_edges", [])
            )
            or trace.get("trace_kind") == "caller_context_lane"
        )
        if has_context_boundary:
            context_groups.append(
                {
                    "family": "caller_context_cluster",
                    "entries": entries,
                    "traces": {trace_ref},
                    "effects": {effect_ref} if effect_ref else set(),
                    "relations": set(),
                }
            )

    raw_specs = [
        {
            "family": "effect_cluster",
            **group,
        }
        for _, group in sorted(effect_groups.items())
    ]
    relation_groups: dict[tuple[str, ...], dict[str, set[str]]] = defaultdict(
        lambda: {"entries": set(), "traces": set(), "effects": set(), "relations": set()}
    )
    for relation in decision["relation_packets"]:
        entry_refs = set(relation.get("entry_refs", []))
        trace_refs = {
            trace_ref
            for entry_ref in entry_refs
            for trace_ref in entry_by_ref.get(entry_ref, {}).get("trace_refs", [])
        }
        effect_refs = {
            effect_ref
            for trace_ref in trace_refs
            for effect_ref in [
                (trace_by_ref[trace_ref].get("target") or {}).get("effect_ref")
                or trace_by_ref[trace_ref].get("requested_effect_ref")
            ]
            if effect_ref
        }
        group = relation_groups[tuple(sorted(entry_refs))]
        group["entries"].update(entry_refs)
        group["traces"].update(trace_refs)
        group["effects"].update(effect_refs)
        group["relations"].add(relation["relation_ref"])
    raw_specs.extend(
        {"family": "relation_cluster", **group}
        for _, group in sorted(relation_groups.items())
    )
    raw_specs.extend(context_groups)

    deduplicated: dict[tuple[Any, ...], dict[str, Any]] = {}
    for spec in raw_specs:
        key = (
            spec["family"],
            tuple(sorted(spec["entries"])),
            tuple(sorted(spec["traces"])),
            tuple(sorted(spec["effects"])),
            tuple(sorted(spec["relations"])),
        )
        deduplicated[key] = spec
    output = []
    for key, spec in sorted(deduplicated.items(), key=lambda item: item[0]):
        output.append(
            {
                **spec,
                "task_id": stable_id("task28", project_id, *key),
            }
        )
    return output


def _minimal_entry(entry: dict[str, Any], ctx: Any) -> dict[str, Any]:
    static_entry = ctx.entry_by_ref[entry["entry_ref"]]
    return {
        "entry_ref": entry["entry_ref"],
        "canonical_name": entry["canonical_name"],
        "contract": entry["contract"],
        "signature": entry["signature"],
        "function_kind": entry["function_kind"],
        "function_refs": static_entry["function_refs"],
        "caller_principal_refs": entry.get("caller_principal_refs", []),
        "address_parameter_refs": entry.get("address_parameter_refs", []),
    }


def _minimal_trace(trace: dict[str, Any], entry_refs: list[str]) -> dict[str, Any]:
    edges = []
    for edge in trace.get("edge_groups", []):
        observed = []
        for item in edge.get("observed_edges", []):
            call = item.get("call")
            observed.append(
                {
                    "edge_kind": item.get("edge_kind"),
                    "call_edge_ref": item.get("call_edge_ref"),
                    "call": (
                        {
                            "id": call.get("id"),
                            "kind": call.get("kind"),
                            "caller_context": call.get("caller_context"),
                            "destination_expression": call.get("destination_expression"),
                            "destination_variable_refs": call.get(
                                "destination_variable_refs", []
                            ),
                            "argument_bindings": call.get("argument_bindings", []),
                        }
                        if call
                        else None
                    ),
                }
            )
        edges.append(
            {
                "source_function_ref": edge["source_function_ref"],
                "target_function_ref": edge["target_function_ref"],
                "cross_contract": edge.get("cross_contract", False),
                "cross_file": edge.get("cross_file", False),
                "observed_edges": observed,
            }
        )
    return {
        "trace_ref": trace["trace_ref"],
        "entry_refs": entry_refs,
        "trace_kind": trace.get("trace_kind"),
        "target": trace.get("target"),
        "frames": trace.get("frames", []),
        "edge_groups": edges,
        "state_edges": trace.get("state_edges", []),
        "observed_authorization": trace.get("actual_authorization", {}),
        "evidence_assumptions": trace.get("evidence_assumptions", []),
        "evidence_gaps": trace.get("evidence_gaps", []),
    }


def build_project(runtime: Runtime, config: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    decision = runtime.decision
    ctx = runtime.ctx
    catalog = SourceCatalog(runtime)
    entry_by_ref = {item["entry_ref"]: item for item in decision["entries"]}
    trace_by_ref = {item["trace_ref"]: item for item in decision["traces"]}
    relation_by_ref = {
        item["relation_ref"]: item for item in decision["relation_packets"]
    }
    closures_by_entry: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in decision["authorization_closures"]:
        closures_by_entry[item["entry_ref"]].append(item)
    authorities_by_entry: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in decision["authority_candidates"]:
        for association in candidate.get("associated_entries", []):
            authorities_by_entry[association["entry_ref"]].append(candidate)
    trace_entries: dict[str, list[str]] = defaultdict(list)
    for entry in decision["entries"]:
        for trace_ref in entry.get("trace_refs", []):
            trace_entries[trace_ref].append(entry["entry_ref"])

    tasks: list[dict[str, Any]] = []
    max_neighbors = int(
        config["source_pack"]["max_state_neighbor_functions_per_variable"]
    )
    modifier_depth = int(config["source_pack"]["modifier_recursion_depth"])
    include_state_read_neighbors = bool(
        config["source_pack"].get("include_state_read_neighbors", True)
    )
    fact_scope = config["source_pack"].get("fact_scope", "all_selected_functions")
    state_relation_detail = config["source_pack"].get(
        "state_relation_detail", "full_lists"
    )
    query_handle_profile = config["source_pack"].get(
        "query_handle_profile", "expanded"
    )
    render_profile = config["source_pack"].get("render_profile", "full")
    variable_source_profile = config["source_pack"].get(
        "variable_source_profile", "full_trace"
    )
    initial_guard_profile = config["source_pack"].get(
        "initial_guard_profile", "all_core_guards"
    )
    model_query_profile = config["source_pack"].get(
        "model_query_profile", "concrete_handles"
    )
    inline_variable_profile = config["source_pack"].get(
        "inline_variable_profile", "all_selected_variables"
    )
    markdown_profile = config["source_pack"].get("markdown_profile")
    guard_by_ref = {item["id"]: item for item in ctx.project.guards}
    for raw in _task_specs(decision, runtime.opaque_project_id, ctx):
        entry_refs = sorted(raw["entries"])
        trace_refs = sorted(raw["traces"])
        effect_refs = sorted(raw["effects"])
        relation_refs = sorted(raw["relations"])
        task_sources: dict[str, dict[str, Any]] = {}

        def add_unit(unit_id: str | None, role: str, priority: int) -> None:
            if not unit_id:
                return
            record = task_sources.setdefault(
                unit_id, {"source_unit_ref": unit_id, "roles": set(), "priority": priority}
            )
            record["roles"].add(role)
            record["priority"] = min(record["priority"], priority)

        function_roles: dict[str, set[str]] = defaultdict(set)
        variable_roles: dict[str, set[str]] = defaultdict(set)
        for entry_ref in entry_refs:
            for function_ref in ctx.entry_by_ref[entry_ref]["function_refs"]:
                function_roles[function_ref].add("entrypoint")
        for trace_ref in trace_refs:
            trace = trace_by_ref[trace_ref]
            for frame in trace.get("frames", []):
                function_roles[frame["function_ref"]].add("ordered_trace_frame")
            for guard_ref in trace.get("fact_refs", {}).get("guards", []):
                guard = guard_by_ref.get(guard_ref)
                if not guard:
                    continue
                guard_fact = explain_guard(ctx, guard)
                caller_bound = bool(
                    re.search(
                        r"\b(?:msg\.sender|tx\.origin|_msgSender\s*\()",
                        guard.get("expression") or "",
                    )
                )
                relevant = (
                    variable_source_profile == "full_trace"
                    or caller_bound
                    or guard.get("kind") == "modifier_condition"
                    or guard_fact["control_effect"]
                    in {"revert_on_false", "revert_on_true"}
                )
                if relevant:
                    for ref in guard.get("variable_refs", []):
                        variable_roles[ref].add("guard_variable")
            if variable_source_profile == "full_trace":
                for ref in trace.get("fact_refs", {}).get("state_relations", []):
                    if ref in ctx.variables:
                        variable_roles[ref].add("trace_state_relation")
                for ref in trace.get("fact_refs", {}).get("protected_objects", []):
                    if ref in ctx.variables:
                        variable_roles[ref].add("protected_object")
        for effect_ref in effect_refs:
            effect = ctx.effects.get(effect_ref)
            if not effect:
                continue
            function_roles[effect["function_ref"]].add("effect_site")
            if effect.get("target_variable_ref"):
                variable_roles[effect["target_variable_ref"]].add("effect_target")
            for ref in effect.get("variable_refs", []):
                if ref in ctx.variables:
                    variable_roles[ref].add("effect_variable")
        closure_records: list[dict[str, Any]] = []
        for entry_ref in entry_refs:
            for closure in closures_by_entry.get(entry_ref, []):
                closure_records.append(closure)
                function_roles[closure["target_function_ref"]].add("authorization_closure")
                for ref in closure.get("target_facts", {}).get("modifier_target_refs", []):
                    function_roles[ref].add("closure_modifier")
                for ref in closure.get("target_facts", {}).get("state_read_refs", []):
                    if ref in ctx.variables:
                        variable_roles[ref].add("closure_state_read")
                for ref in closure.get("target_facts", {}).get("state_write_refs", []):
                    if ref in ctx.variables:
                        variable_roles[ref].add("closure_state_write")
        relation_records = [relation_by_ref[ref] for ref in relation_refs]
        for relation in relation_records:
            for ref in relation.get("shared_target_function_refs", []):
                if ref in ctx.functions:
                    function_roles[ref].add("relation_shared_target")
            for ref in relation.get("shared_state_refs", []):
                if ref in ctx.variables:
                    variable_roles[ref].add("relation_shared_state")
            for ref in relation.get("shared_destination_refs", []):
                if ref in ctx.variables:
                    variable_roles[ref].add("relation_shared_destination")
        authority_records: dict[str, dict[str, Any]] = {}
        for entry_ref in entry_refs:
            for candidate in authorities_by_entry.get(entry_ref, []):
                authority_records[candidate["authority_candidate_ref"]] = candidate
                ref = candidate.get("variable_ref")
                if ref in ctx.variables:
                    variable_roles[ref].add("address_like_authority_candidate")

        core_functions = set(function_roles)
        modifier_refs = _all_modifier_refs(ctx, core_functions, modifier_depth)
        for ref in modifier_refs:
            function_roles[ref].add("modifier_body")

        # State neighbors are source navigation aids, not security conclusions.
        for variable_ref in sorted(variable_roles):
            relation = ctx.state_by_variable.get(variable_ref)
            if not relation:
                continue
            neighbors = []
            relation_groups = [
                ("state_writer_neighbor", relation.get("writer_function_refs", []))
            ]
            if include_state_read_neighbors:
                relation_groups.append(
                    ("state_reader_neighbor", relation.get("reader_function_refs", []))
                )
            for role, refs in relation_groups:
                ranked = sorted(
                    (ref for ref in refs if ref in ctx.functions),
                    key=lambda ref: (
                        0 if ctx.functions[ref].get("external_entry") else 1,
                        ctx.functions[ref]["source_ref"]["source_id"],
                        ctx.functions[ref]["source_ref"]["start"],
                        ref,
                    ),
                )
                neighbors.extend((ref, role) for ref in ranked[:max_neighbors])
            for ref, role in neighbors:
                function_roles[ref].add(role)

        for function_ref, roles in sorted(function_roles.items()):
            priority = 2 if all(role.endswith("_neighbor") for role in roles) else 0
            if "relation_shared_target" in roles or "authorization_closure" in roles:
                priority = min(priority, 1)
            unit = catalog.add_function(function_ref)
            for role in sorted(roles):
                add_unit(unit, role, priority)
        for variable_ref, roles in sorted(variable_roles.items()):
            variable = ctx.variables[variable_ref]
            if (
                inline_variable_profile == "state_declarations_only"
                and variable.get("origin") != "state"
            ):
                continue
            unit = catalog.add_variable(variable_ref)
            for role in sorted(roles):
                add_unit(unit, role, 1)

        fact_function_refs = (
            set(core_functions) | set(modifier_refs)
            if fact_scope == "core_and_modifiers"
            else set(function_roles)
        )
        guards = [
            explain_guard(ctx, guard)
            for function_ref in sorted(fact_function_refs)
            for guard in ctx.guards_by_function.get(function_ref, [])
        ]
        if render_profile == "compact_source":
            guards = [
                {key: value for key, value in item.items() if key != "source_excerpt"}
                for item in guards
            ]
        modifier_facts = []
        for function_ref in sorted(modifier_refs):
            function = ctx.functions[function_ref]
            comparisons = unused_comparisons(ctx, function_ref)
            guard_facts = [
                item for item in guards if item["function_ref"] == function_ref
            ]
            terminating = [
                item
                for item in guard_facts
                if item["control_effect"] in {"revert_on_false", "revert_on_true"}
            ]
            modifier_facts.append(
                {
                    "function_ref": function_ref,
                    "canonical_name": function["canonical_name"],
                    "guard_refs": [item["guard_ref"] for item in guard_facts],
                    "unused_comparisons": comparisons,
                    "observed_enforcement": (
                        "terminating_guard_observed"
                        if terminating
                        else "no_terminating_guard_observed"
                    ),
                }
            )

        state_variables = []
        for variable_ref in sorted(variable_roles):
            variable = ctx.variables[variable_ref]
            relation = ctx.state_by_variable.get(variable_ref, {})
            record = {
                "variable_ref": variable_ref,
                "name": variable.get("name"),
                "type": variable.get("type"),
                "origin": variable.get("origin"),
                "observed_roles": sorted(variable_roles[variable_ref]),
            }
            if state_relation_detail == "counts_and_writer_preview":
                writers = relation.get("writer_function_refs", [])
                readers = relation.get("reader_function_refs", [])
                record.update(
                    {
                        "writer_count": len(writers),
                        "reader_count": len(readers),
                        "writer_function_refs_preview": writers[:max_neighbors],
                    }
                )
            else:
                record.update(
                    {
                        "writer_function_refs": relation.get(
                            "writer_function_refs", []
                        ),
                        "reader_function_refs": relation.get(
                            "reader_function_refs", []
                        ),
                    }
                )
            state_variables.append(record)
        effects = []
        for effect_ref in effect_refs:
            effect = ctx.effects.get(effect_ref)
            if effect:
                effects.append(
                    {
                        "effect_ref": effect_ref,
                        "function_ref": effect["function_ref"],
                        "kind": effect["kind"],
                        "target_expression": effect.get("target_expression"),
                        "target_variable_ref": effect.get("target_variable_ref"),
                        "variable_refs": effect.get("variable_refs", []),
                    }
                )
        task_source_refs = []
        for unit_id, item in sorted(
            task_sources.items(), key=lambda pair: (pair[1]["priority"], pair[0])
        ):
            task_source_refs.append(
                {
                    "source_unit_ref": unit_id,
                    "roles": sorted(item["roles"]),
                    "priority": item["priority"],
                }
            )
        if query_handle_profile == "batched":
            trace_effect_pairs = sorted(
                {
                    (entry_ref, effect_ref)
                    for trace_ref in trace_refs
                    for entry_ref in trace_entries.get(trace_ref, [])
                    for effect_ref in [
                        (trace_by_ref[trace_ref].get("target") or {}).get(
                            "effect_ref"
                        )
                        or trace_by_ref[trace_ref].get("requested_effect_ref")
                    ]
                    if effect_ref
                }
            )
            query_handles = [
                {
                    "operation": "get_callees",
                    "entry_refs": entry_refs,
                },
                {
                    "operation": "get_modifier_bodies",
                    "entry_refs": entry_refs,
                },
                {
                    "operation": "trace_to_effect",
                    "entry_effect_pairs": [list(item) for item in trace_effect_pairs],
                },
                {
                    "operation": "get_state_writers",
                    "variable_refs": sorted(variable_roles),
                },
            ]
        else:
            query_handles = []
            for entry_ref in entry_refs:
                query_handles.extend(
                    [
                        {"operation": "get_callees", "entry_ref": entry_ref},
                        {"operation": "get_modifier_bodies", "entry_ref": entry_ref},
                    ]
                )
            for effect_ref in effect_refs:
                for entry_ref in entry_refs:
                    query_handles.append(
                        {
                            "operation": "trace_to_effect",
                            "entry_ref": entry_ref,
                            "effect_ref": effect_ref,
                        }
                    )
            for variable_ref in sorted(variable_roles):
                query_handles.append(
                    {"operation": "get_state_writers", "variable_ref": variable_ref}
                )

        metric_record = {
            "entries": len(entry_refs),
            "traces": len(trace_refs),
            "effects": len(effect_refs),
            "relations": len(relation_refs),
            "source_units": len(task_source_refs),
            "functions": sum(
                1
                for item in task_source_refs
                if catalog.units[item["source_unit_ref"]]["symbol_kind"]
                == "function"
            ),
            "variables": sum(
                1
                for item in task_source_refs
                if catalog.units[item["source_unit_ref"]]["symbol_kind"]
                == "variable"
            ),
        }
        if "render_profile" in config["source_pack"]:
            metric_record["render_profile"] = render_profile
        if "initial_guard_profile" in config["source_pack"]:
            metric_record["initial_guard_profile"] = initial_guard_profile
        if "model_query_profile" in config["source_pack"]:
            metric_record["model_query_profile"] = model_query_profile
        if markdown_profile:
            metric_record["markdown_profile"] = markdown_profile
        task = {
            "schema_version": "authorization-source-task-v1",
            "opaque_project_id": runtime.opaque_project_id,
            "task_id": raw["task_id"],
            "task_family": raw["family"],
            "objective": TASK_OBJECTIVES[raw["family"]],
            "seeds": {
                "entry_refs": entry_refs,
                "trace_refs": trace_refs,
                "effect_refs": effect_refs,
                "relation_refs": relation_refs,
            },
            "source_unit_refs": task_source_refs,
            "observed_facts": {
                "entries": [_minimal_entry(entry_by_ref[ref], ctx) for ref in entry_refs],
                "traces": [
                    _minimal_trace(trace_by_ref[ref], trace_entries.get(ref, []))
                    for ref in trace_refs
                ],
                "guards": guards,
                "modifiers": modifier_facts,
                "effects": effects,
                "state_variables": state_variables,
                "relations": [
                    {
                        key: relation.get(key)
                        for key in (
                            "relation_ref",
                            "entry_refs",
                            "relation_kinds",
                            "shared_state_refs",
                            "writer_reader_state_refs",
                            "shared_destination_refs",
                            "shared_target_function_refs",
                            "transaction_semantics",
                        )
                    }
                    for relation in relation_records
                ],
                "authority_candidates": [
                    {
                        "candidate_ref": item["authority_candidate_ref"],
                        "name": item.get("name"),
                        "type": item.get("type"),
                        "variable_ref": item.get("variable_ref"),
                        "associated_entry_refs": [
                            row["entry_ref"]
                            for row in item.get("associated_entries", [])
                            if row["entry_ref"] in set(entry_refs)
                        ],
                    }
                    for item in sorted(
                        authority_records.values(),
                        key=lambda row: row["authority_candidate_ref"],
                    )
                ],
                "authorization_closures": [
                    {
                        "closure_ref": item["closure_ref"],
                        "entry_ref": item["entry_ref"],
                        "target_function_ref": item["target_function_ref"],
                        "trigger_call_refs": item.get("trigger_call_refs", []),
                        "reasons": item.get("reasons", []),
                    }
                    for item in sorted(
                        closure_records, key=lambda row: row["closure_ref"]
                    )
                ],
            },
            "query_handles": query_handles,
            "uncertainty": {
                "evidence_semantics": "observed_source_and_static_may_reach_facts_only",
                "expected_authorization_inferred": False,
                "open_gaps": sorted(
                    {
                        gap
                        for ref in trace_refs
                        for gap in trace_by_ref[ref].get("evidence_gaps", [])
                    }
                ),
            },
            "metrics": metric_record,
        }
        tasks.append(task)

    tasks.sort(key=lambda item: (item["task_family"], item["task_id"]))
    return catalog.output(), tasks


def _render_source_markdown(
    task: dict[str, Any], source_units: list[dict[str, Any]]
) -> str:
    facts = task["observed_facts"]
    compact = task.get("metrics", {}).get("markdown_profile") == "compact"
    if compact:
        lines = [
            f"# Authorization task {task['task_id']}",
            f"Project {task['opaque_project_id']} | family {task['task_family']}",
            COMPACT_TASK_OBJECTIVES[task["task_family"]],
            "Solidity is ground truth; facts only navigate it. Do not infer policy from names.",
            "",
            "## Entrypoints and paths",
        ]
    else:
        lines = [
            "# Authorization source task",
            "",
            f"Project: {task['opaque_project_id']}",
            f"Task: {task['task_id']}",
            f"Family: {task['task_family']}",
            "",
            task["objective"],
            "",
            "The Solidity below is the semantic ground truth. The facts are navigation hints; "
            "do not infer authorization from names alone.",
            "",
            "## Entrypoints and paths",
        ]
    for entry in facts["entries"]:
        lines.append(
            f"- {entry['entry_ref']} | {entry['canonical_name']} | caller="
            f"{','.join(entry['caller_principal_refs']) or '-'} | address_params="
            f"{','.join(entry['address_parameter_refs']) or '-'}"
        )
    for trace in facts["traces"]:
        path = " -> ".join(frame["function_ref"] for frame in trace["frames"])
        target = trace.get("target") or {}
        lines.append(
            f"- trace {trace['trace_ref']} | entries={','.join(trace['entry_refs'])} | "
            f"target={target.get('effect_ref') or target.get('function_ref') or '-'} | path={path}"
        )
        for edge in trace["edge_groups"]:
            call_summaries = []
            for observed in edge["observed_edges"]:
                call = observed.get("call")
                if not call:
                    continue
                bindings = ", ".join(
                    f"{item.get('formal_name') or item.get('position')}<={item.get('actual_expression') or '?'}"
                    for item in call.get("argument_bindings", [])
                )
                call_summaries.append(
                    f"{call.get('kind')} caller={call.get('caller_context') or '?'}"
                    + (f" args[{bindings}]" if bindings else "")
                )
            boundary = []
            if edge.get("cross_contract"):
                boundary.append("cross-contract")
            if edge.get("cross_file"):
                boundary.append("cross-file")
            lines.append(
                f"  - {edge['source_function_ref']} -> {edge['target_function_ref']}"
                f" | {','.join(boundary) or 'same-boundary'} | "
                f"{' ; '.join(call_summaries) or 'static edge'}"
            )
    lines.extend(["", "## Core observed facts"])
    guard_items = facts["guards"]
    if task.get("metrics", {}).get("initial_guard_profile") == "terminating_or_caller":
        guard_items = [
            item
            for item in guard_items
            if item.get("control_effect") in {"revert_on_false", "revert_on_true"}
            or item.get("kind") == "modifier_condition"
            or re.search(
                r"\b(?:msg\.sender|tx\.origin|_msgSender\s*\()",
                item.get("raw_predicate") or "",
            )
        ]
    for item in guard_items:
        lines.append(
            f"- guard {item['guard_ref']} @ {item['function_ref']}: "
            f"{item.get('raw_predicate') or '?'} | {item.get('control_effect')} | "
            f"continue={item.get('continuation_condition')}"
        )
    for item in facts["modifiers"]:
        unused = ", ".join(
            value["expression_statement"] for value in item["unused_comparisons"]
        )
        lines.append(
            f"- modifier {item['function_ref']} {item['canonical_name']}: "
            f"{item['observed_enforcement']}"
            + (f" | discarded comparison: {unused}" if unused else "")
        )
    for item in facts["effects"]:
        lines.append(
            f"- effect {item['effect_ref']} @ {item['function_ref']}: {item['kind']} "
            f"target={item.get('target_variable_ref') or item.get('target_expression') or '?'}"
        )
    for item in facts["relations"]:
        lines.append(
            f"- relation {item['relation_ref']}: entries={','.join(item.get('entry_refs') or [])} | "
            f"kinds={','.join(item.get('relation_kinds') or [])} | shared_state="
            f"{','.join(item.get('shared_state_refs') or [])}"
        )
    for item in facts["authority_candidates"]:
        lines.append(
            f"- address-like candidate {item['candidate_ref']}: {item.get('name') or '?'} "
            f"({item.get('variable_ref') or '?'}) | entries="
            f"{','.join(item.get('associated_entry_refs') or [])}"
        )
    operations = sorted({item["operation"] for item in task["query_handles"]})
    lines.extend(
        [
            "",
            "Available deterministic queries: " + ", ".join(operations),
            "Open evidence gaps: "
            + (", ".join(task["uncertainty"]["open_gaps"]) or "none recorded"),
            "",
            "## Verbatim Solidity source",
        ]
    )
    for unit in source_units:
        roles = ",".join(unit["task_roles"])
        if compact:
            lines.extend(
                [
                    "",
                    f"### {unit['source_unit_id']} | {unit.get('canonical_name') or unit['symbol_ref']} "
                    f"| {unit['virtual_path']}:{unit.get('line_start') or '?'} "
                    f"| ref={unit['symbol_ref']} | roles={roles}",
                    "~~~~solidity",
                    unit["source_text"],
                    "~~~~",
                ]
            )
        else:
            lines.extend(
                [
                    "",
                    f"### {unit['source_unit_id']} | {unit.get('canonical_name') or unit['symbol_ref']}",
                    f"Location: {unit['virtual_path']}:{unit.get('line_start') or '?'} | "
                    f"symbol={unit['symbol_ref']} | roles={roles}",
                    "~~~~solidity",
                    unit["source_text"],
                    "~~~~",
                ]
            )
    return "\n".join(lines) + "\n"


def render_task(task: dict[str, Any], catalog: dict[str, Any]) -> Any:
    by_ref = {item["source_unit_id"]: item for item in catalog["source_units"]}
    source_units = []
    for binding in task["source_unit_refs"]:
        source = by_ref[binding["source_unit_ref"]]
        render_profile = task.get("metrics", {}).get("render_profile")
        if render_profile in {"compact_source", "minimal_navigation"}:
            unit = {
                "source_unit_id": source["source_unit_id"],
                "symbol_kind": source["symbol_kind"],
                "symbol_ref": source["symbol_ref"],
                "canonical_name": source["canonical_name"],
                "virtual_path": source["virtual_path"],
                "line_start": source["line_start"],
                "line_end": source["line_end"],
                "source_text": source["source_text"],
                "task_roles": binding["roles"],
            }
        else:
            unit = dict(source)
            unit["task_roles"] = binding["roles"]
            unit["task_priority"] = binding["priority"]
        source_units.append(unit)
    if task.get("metrics", {}).get("render_profile") == "source_markdown":
        return _render_source_markdown(task, source_units)
    if task.get("metrics", {}).get("render_profile") == "minimal_navigation":
        facts = task["observed_facts"]

        def compact_trace(trace: dict[str, Any]) -> dict[str, Any]:
            edges = []
            for edge in trace["edge_groups"]:
                calls = []
                for observed in edge["observed_edges"]:
                    call = observed.get("call")
                    if not call:
                        continue
                    calls.append(
                        {
                            "call_ref": call.get("id"),
                            "kind": call.get("kind"),
                            "caller_context": call.get("caller_context"),
                            "destination_expression": call.get(
                                "destination_expression"
                            ),
                            "argument_bindings": [
                                {
                                    "position": binding.get("position"),
                                    "formal_name": binding.get("formal_name"),
                                    "actual_expression": binding.get(
                                        "actual_expression"
                                    ),
                                }
                                for binding in call.get("argument_bindings", [])
                            ],
                        }
                    )
                edges.append(
                    {
                        "source_function_ref": edge["source_function_ref"],
                        "target_function_ref": edge["target_function_ref"],
                        "cross_contract": edge["cross_contract"],
                        "cross_file": edge["cross_file"],
                        "calls": calls,
                    }
                )
            return {
                "trace_ref": trace["trace_ref"],
                "entry_refs": trace["entry_refs"],
                "target": trace["target"],
                "ordered_function_refs": [
                    frame["function_ref"] for frame in trace["frames"]
                ],
                "edge_groups": edges,
                "state_edges": trace["state_edges"],
                "evidence_gaps": trace["evidence_gaps"],
            }

        task_body = {
            key: task[key]
            for key in (
                "opaque_project_id",
                "task_id",
                "task_family",
                "objective",
                "seeds",
            )
        }
        model_guards = facts["guards"]
        if task.get("metrics", {}).get("initial_guard_profile") == "terminating_or_caller":
            model_guards = [
                item
                for item in model_guards
                if item.get("control_effect") in {"revert_on_false", "revert_on_true"}
                or item.get("kind") == "modifier_condition"
                or re.search(
                    r"\b(?:msg\.sender|tx\.origin|_msgSender\s*\()",
                    item.get("raw_predicate") or "",
                )
            ]
        task_body["observed_facts"] = {
            "entries": facts["entries"],
            "traces": [compact_trace(item) for item in facts["traces"]],
            "guards": [
                {
                    key: item.get(key)
                    for key in (
                        "guard_ref",
                        "function_ref",
                        "kind",
                        "raw_predicate",
                        "control_effect",
                        "continuation_condition",
                    )
                }
                for item in model_guards
            ],
            "modifiers": facts["modifiers"],
            "effects": facts["effects"],
            "relations": facts["relations"],
            "authority_candidates": facts["authority_candidates"],
        }
        if task.get("metrics", {}).get("model_query_profile") == "operations_only":
            task_body["available_queries"] = sorted(
                {item["operation"] for item in task["query_handles"]}
            )
        else:
            task_body["query_handles"] = task["query_handles"]
        task_body["uncertainty"] = {
            "evidence_semantics": task["uncertainty"]["evidence_semantics"],
            "open_gaps": task["uncertainty"]["open_gaps"],
        }
    else:
        task_body = {
            key: value for key, value in task.items() if key != "source_unit_refs"
        }
    return {
        "schema_version": "authorization-source-model-input-v1",
        "reading_rule": (
            "Treat verbatim_source_units as semantic ground truth. Structured facts are "
            "navigation aids and may be incomplete; do not infer an authorization policy "
            "from names alone."
        ),
        **task_body,
        "verbatim_source_units": source_units,
    }


def production_isolation_violations(value: Any, config: dict[str, Any], path: str = "$") -> list[str]:
    forbidden_fields = set(config["production_forbidden_fields"])
    forbidden_fragments = config["production_forbidden_source_fragments"]
    output: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in forbidden_fields:
                output.append(f"{path}.{key}:forbidden_field")
            output.extend(production_isolation_violations(child, config, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            output.extend(
                production_isolation_violations(child, config, f"{path}[{index}]")
            )
    elif isinstance(value, str):
        for fragment in forbidden_fragments:
            if fragment in value:
                output.append(f"{path}:forbidden_source:{fragment}")
    return output


def task_metrics(task: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    rendered = render_task(task, catalog)
    rendered_payload = (
        rendered.encode("utf-8")
        if isinstance(rendered, str)
        else canonical_bytes(rendered)
    )
    rendered_bytes = len(rendered_payload)
    by_ref = {item["source_unit_id"]: item for item in catalog["source_units"]}
    source_bytes = sum(
        len(by_ref[item["source_unit_ref"]]["source_text"].encode("utf-8"))
        for item in task["source_unit_refs"]
    )
    return {
        "rendered_bytes": rendered_bytes,
        "source_text_bytes": source_bytes,
        "metadata_bytes": rendered_bytes - source_bytes,
        "source_share": source_bytes / rendered_bytes if rendered_bytes else 0.0,
        "rendered_sha256": sha256_bytes(rendered_payload),
    }
