#!/usr/bin/env python3
"""Build neutral, factorized decision packs from normalized triage selections."""

from __future__ import annotations

import argparse
import importlib
from pathlib import Path
import sys
from typing import Any, Callable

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


PACK_CONFIG = EXP_DIR / "config/decision-pack-v1.json"
TRIAGE_INDEX = EXP_DIR / "results/triage-normalized-v1/index.json"
PRIVATE_BINDINGS = EXP_DIR / "evaluation/private-bindings-v1.json"
SELECTION = EXP_DIR / "selection/micro-development-v1.json"
RUN_INDEX = REPO_ROOT / "experiments/26-static-to-llm-handoff/results/all-v1/run-index.json"
EXP26_TOOLS = REPO_ROOT / "experiments/26-static-to-llm-handoff/tools"
OUTPUT_DIR = EXP_DIR / "inputs/decision-v1"
COMPAT_PACK_CONFIG = EXP_DIR / "config/decision-pack-v1.3.json"
COMPAT_OUTPUT_DIR = EXP_DIR / "inputs/decision-v1.3"


def load_handoff_module() -> Any:
    location = str(EXP26_TOOLS)
    if location not in sys.path:
        sys.path.insert(0, location)
    return importlib.import_module("handoff")


class SourceTable:
    def __init__(self, ctx: Any):
        self.ctx = ctx
        self.rows: dict[str, dict[str, Any]] = {}

    def intern(self, source_ref: dict[str, Any]) -> str:
        source_id = source_ref["source_id"]
        source = self.ctx.project.source_records[source_id]
        start = int(source_ref["start"])
        length = int(source_ref["length"])
        line_start = source_ref.get("line_start")
        line_end = source_ref.get("line_end")
        if not isinstance(line_start, int) or not isinstance(line_end, int):
            payload = self.ctx.project.source_bytes[source_id]
            line_start = payload[:start].count(b"\n") + 1
            line_end = payload[: start + length].count(b"\n") + 1
        claim_ref = {
            "source_id": source_id,
            "virtual_path": virtual_source_path(source["path"]),
            "sha256": source["sha256"],
            "start_line": line_start,
            "end_line": line_end,
        }
        ref_id = stable_id(
            "src27", source_id, start, length, line_start, line_end
        )
        row = {
            "source_ref_id": ref_id,
            "byte_start": start,
            "byte_length": length,
            "claim_source_ref": claim_ref,
        }
        prior = self.rows.setdefault(ref_id, row)
        if prior != row:
            raise RuntimeError(f"source reference collision: {ref_id}")
        return ref_id

    def neutralize(self, value: Any) -> Any:
        if isinstance(value, dict):
            if (
                isinstance(value.get("source_id"), str)
                and isinstance(value.get("start"), int)
                and isinstance(value.get("length"), int)
            ):
                return self.intern(value)
            return {
                key: self.neutralize(child)
                for key, child in value.items()
                if key not in {"sample_id", "case_id"}
            }
        if isinstance(value, list):
            return [self.neutralize(child) for child in value]
        return value

    def catalog(self, *, include_byte_offsets: bool = True) -> list[dict[str, Any]]:
        rows = [self.rows[key] for key in sorted(self.rows)]
        if include_byte_offsets:
            return rows
        return [
            {
                "source_ref_id": item["source_ref_id"],
                "claim_source_ref": item["claim_source_ref"],
            }
            for item in rows
        ]


class Catalog:
    def __init__(self, name: str, key_fn: Callable[[dict[str, Any]], str]):
        self.name = name
        self.key_fn = key_fn
        self.rows: dict[str, dict[str, Any]] = {}

    def add(self, row: dict[str, Any]) -> str:
        key = self.key_fn(row)
        prior = self.rows.setdefault(key, row)
        if prior != row:
            raise RuntimeError(f"{self.name} identity collision: {key}")
        return key

    def values(self) -> list[dict[str, Any]]:
        return [self.rows[key] for key in sorted(self.rows)]


def record_key(prefix: str, row: dict[str, Any]) -> str:
    for key in ("id", "function_ref", "variable_ref", "object_ref"):
        if isinstance(row.get(key), str):
            return row[key]
    return stable_id(prefix, row)


def frame_descriptor(frame: dict[str, Any]) -> dict[str, Any]:
    path_fields = {
        "order",
        "depth",
        "path_cost",
        "parent_function_ref",
        "via_relation",
        "via_ref",
    }
    return {key: value for key, value in frame.items() if key not in path_fields}


def path_frame(frame: dict[str, Any]) -> dict[str, Any]:
    return {
        key: frame.get(key)
        for key in (
            "function_ref",
            "order",
            "depth",
            "path_cost",
            "parent_function_ref",
            "via_relation",
            "via_ref",
        )
    }


def data_dependency_slice(handoff: dict[str, Any], *, hops: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Keep a bounded, label-free data slice around authorization-relevant facts."""
    variables = {item["id"]: item for item in handoff["variables"]}

    def address_like(ref: str) -> bool:
        variable_type = str(variables.get(ref, {}).get("type") or "").lower()
        return "address" in variable_type or "contract " in variable_type

    seeds: set[str] = set()
    for principal in handoff["principals"]:
        if principal.get("variable_ref"):
            seeds.add(principal["variable_ref"])
    for frame in handoff["execution"]["frames"]:
        if frame.get("caller_principal_ref"):
            seeds.add(frame["caller_principal_ref"])
        for parameter in frame.get("parameters", []):
            if parameter.get("variable_ref") and address_like(parameter["variable_ref"]):
                seeds.add(parameter["variable_ref"])
    anchored_records = [
        *handoff["actual_authorization_facts"]["guards"],
        *handoff["effects"],
        *handoff["execution"]["call_facts"],
    ]
    for record in anchored_records:
        if record.get("id"):
            seeds.add(record["id"])
        seeds.update(
            ref
            for ref in record.get("variable_refs", [])
            if address_like(ref)
        )
        if record.get("target_variable_ref"):
            seeds.add(record["target_variable_ref"])
        seeds.update(record.get("destination_variable_refs", []))
        for binding in record.get("argument_bindings", []):
            seeds.update(
                ref
                for ref in binding.get("actual_variable_refs", [])
                if address_like(ref)
            )
            if binding.get("formal_ref"):
                if address_like(binding["formal_ref"]):
                    seeds.add(binding["formal_ref"])
    live = set(seeds)
    direct_kinds = {
        "actual_to_formal",
        "argument_to_call",
        "guard_dominates_call",
        "guard_dominates_effect",
        "value_to_guard",
        "value_to_effect",
        "destination_to_call",
    }
    data_edges = handoff["data_edges"]
    selected_ids = {
        edge["id"] for edge in data_edges if edge.get("kind") in direct_kinds
    }
    for edge in data_edges:
        if edge.get("id") not in selected_ids:
            continue
        live.update(edge.get("source_refs", []))
        if edge.get("target_ref"):
            live.add(edge["target_ref"])
    for _ in range(hops):
        changed = False
        for edge in data_edges:
            if edge.get("kind") != "value_definition":
                continue
            refs = {
                *edge.get("source_refs", []),
                *([edge["target_ref"]] if edge.get("target_ref") else []),
            }
            if not refs.intersection(live):
                continue
            edge_id = edge.get("id")
            if edge_id:
                selected_ids.add(edge_id)
            before = len(live)
            live.update(refs)
            changed = changed or len(live) != before
        if not changed:
            break
    selected_edges = [
        edge for edge in data_edges if edge.get("id") in selected_ids
    ]
    selected_variables = [variable for variable in handoff["variables"] if variable.get("id") in live]
    return selected_edges, selected_variables


def add_trace(
    *,
    tables: dict[str, Catalog],
    sources: SourceTable,
    handoff: dict[str, Any],
    requested_effect_ref: str | None,
    trace_kind: str,
    data_slice_hops: int,
    max_comparison_neighbors: int | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    selected_data_edges, selected_variables = data_dependency_slice(
        handoff, hops=data_slice_hops
    )
    projection = {
        "entry": handoff["entry"],
        "target": handoff.get("target"),
        "principals": handoff["principals"],
        "actual_authorization_facts": handoff["actual_authorization_facts"],
        "execution": handoff["execution"],
        "protected_object_candidates": handoff["protected_object_candidates"],
        "effects": handoff["effects"],
        "data_edges": selected_data_edges,
        "variables": selected_variables,
        "state_relations": handoff["state_relations"],
        "lifecycle_facts": handoff["lifecycle_facts"],
        "comparison_neighbors": (
            handoff["comparison_neighbors"]
            if max_comparison_neighbors is None
            else handoff["comparison_neighbors"][:max_comparison_neighbors]
        ),
        "unresolved": handoff["unresolved"],
        "continuation": handoff["continuation"],
        "evidence": {
            "assumptions": handoff["evidence"]["assumptions"],
            "gaps": handoff["evidence"]["gaps"],
        },
        "metrics": handoff["metrics"],
    }
    neutral = sources.neutralize(projection)
    fact_groups = {
        "guards": neutral["actual_authorization_facts"]["guards"],
        "effects": neutral["effects"],
        "calls": neutral["execution"]["call_facts"],
        "variables": neutral["variables"],
        "data_edges": neutral["data_edges"],
        "lifecycle": neutral["lifecycle_facts"],
        "unresolved": neutral["unresolved"],
        "state_relations": neutral["state_relations"],
        "protected_objects": neutral["protected_object_candidates"],
    }
    refs: dict[str, list[str]] = {}
    for group, rows in fact_groups.items():
        refs[group] = [tables[group].add(row) for row in rows]
    for frame in neutral["execution"]["frames"]:
        tables["functions"].add(frame_descriptor(frame))
    trace_id = stable_id(
        "trace27",
        neutral["entry"]["entry_ref"],
        requested_effect_ref,
        [item["function_ref"] for item in neutral["execution"]["frames"]],
    )
    trace = {
        "trace_ref": trace_id,
        "trace_kind": trace_kind,
        "requested_effect_ref": requested_effect_ref,
        "target": neutral.get("target"),
        "frames": [path_frame(item) for item in neutral["execution"]["frames"]],
        "edge_groups": neutral["execution"]["edges"],
        "state_edges": neutral["execution"]["state_edges"],
        "path_call_refs": neutral["execution"]["path_call_refs"],
        "principal_observations": neutral["principals"],
        "actual_authorization": {
            "guard_refs": refs["guards"],
            "modifier_names": neutral["actual_authorization_facts"]["modifiers"],
            "caller_contexts": neutral["actual_authorization_facts"]["caller_contexts"],
            "interpretation": "not_inferred",
        },
        "fact_refs": refs,
        "comparison_neighbors": neutral["comparison_neighbors"],
        "evidence_assumptions": neutral["evidence"]["assumptions"],
        "evidence_gaps": neutral["evidence"]["gaps"],
        "continuation": neutral["continuation"],
    }
    metrics = {
        "trace_ref": trace_id,
        "frames": len(trace["frames"]),
        "cross_contract_edges": neutral["metrics"]["cross_contract_edges"],
        "cross_file_edges": neutral["metrics"]["cross_file_edges"],
        "comparison_neighbors": len(trace["comparison_neighbors"]),
        "unresolved": len(refs["unresolved"]),
        "data_edges_before_slice": len(handoff["data_edges"]),
        "data_edges_after_slice": len(refs["data_edges"]),
        "variables_before_slice": len(handoff["variables"]),
        "variables_after_slice": len(refs["variables"]),
    }
    return trace, metrics


def selected_targets(ctx: Any, selection: dict[str, Any], limit: int) -> list[str]:
    output = []
    seen_functions = set()
    for effect_ref in selection["selected_effect_refs"]:
        effect = ctx.effects.get(effect_ref)
        if effect is None or effect["function_ref"] in seen_functions:
            continue
        seen_functions.add(effect["function_ref"])
        output.append(effect_ref)
        if len(output) >= limit:
            break
    return output


def build_one(
    handoff: Any,
    static_config: dict[str, Any],
    pack_config: dict[str, Any],
    sample_row: dict[str, Any],
    binding: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    ctx = handoff.load_context(sample_row, static_config)
    project = binding["opaque_project_id"]
    triage_path = EXP_DIR / "results/triage-normalized-v1" / f"{project}.json"
    triage = load_json(triage_path)
    sources = SourceTable(ctx)
    tables = {
        name: Catalog(name, lambda row, prefix=name: record_key(prefix, row))
        for name in (
            "functions",
            "guards",
            "effects",
            "calls",
            "variables",
            "data_edges",
            "lifecycle",
            "unresolved",
            "state_relations",
            "protected_objects",
        )
    }
    entries = []
    traces = []
    trace_metrics = []
    for selection in triage["selected_entries"]:
        entry_ref = selection["entry_ref"]
        targets = selected_targets(
            ctx, selection, pack_config["max_target_functions_per_entry"]
        )
        entry_trace_refs = []
        if targets:
            for effect_ref in targets:
                static_trace = handoff.trace_to_target(
                    ctx,
                    entry_ref,
                    effect_ref=effect_ref,
                    include_comparisons=True,
                )
                trace, metrics = add_trace(
                    tables=tables,
                    sources=sources,
                    handoff=static_trace,
                    requested_effect_ref=effect_ref,
                    trace_kind="selected_effect_shortest_path",
                    data_slice_hops=pack_config["data_dependency_slice_hops"],
                    max_comparison_neighbors=pack_config.get("max_comparison_neighbors_per_trace"),
                )
                traces.append(trace)
                trace_metrics.append(metrics)
                entry_trace_refs.append(trace["trace_ref"])
        else:
            static_trace, _ = handoff.expand_entry(
                ctx,
                entry_ref,
                page_size=pack_config["fallback_expansion_functions"],
            )
            trace, metrics = add_trace(
                tables=tables,
                sources=sources,
                handoff=static_trace,
                requested_effect_ref=None,
                trace_kind="bounded_entry_expansion_no_effect_handle",
                data_slice_hops=pack_config["data_dependency_slice_hops"],
                max_comparison_neighbors=pack_config.get("max_comparison_neighbors_per_trace"),
            )
            traces.append(trace)
            trace_metrics.append(metrics)
            entry_trace_refs.append(trace["trace_ref"])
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
            "triage_authorization_question": selection["authorization_question"],
            "triage_rationale": selection["rationale"],
            "triage_uncertainties": selection["uncertainties"],
            "selected_effect_refs": selection["selected_effect_refs"],
            "trace_refs": entry_trace_refs,
        })
    source_snapshot = [
        {
            "source_id": source_id,
            "virtual_path": virtual_source_path(record["path"]),
            "sha256": record["sha256"],
        }
        for source_id, record in sorted(ctx.project.source_records.items())
    ]
    payload = {
        "schema_version": "semantic-decision-input-v1",
        "opaque_project_id": project,
        "objective": "Determine whether any selected externally reachable control relation lets a subject exercise sensitive control without the authorization basis required by the specific object and effect.",
        "evidence_semantics": "observed static may-reach facts; expected authorization is not supplied",
        "source_snapshot": source_snapshot,
        "coverage_contract": {
            "all_selected_entries_must_be_reviewed": True,
            "omission_is_not_a_safe_finding": True,
            "selected_entry_count": len(entries),
            "selected_entry_refs": [item["entry_ref"] for item in entries],
        },
        "entries": entries,
        "traces": traces,
        "fact_catalogs": {
            name: table.values() for name, table in sorted(tables.items())
        },
        "source_ref_catalog": sources.catalog(
            include_byte_offsets=pack_config.get("include_source_byte_offsets", True)
        ),
        "output_contract": {
            "schema_version": "semantic-decision-wire-v1",
            "claim_schema_version": "authorization-claim-v1",
            "max_claims": 24,
            "source_refs_must_copy_claim_source_ref_objects": True,
        },
        "metrics": {
            "selected_entries": len(entries),
            "target_traces": len(traces),
            "fallback_entry_expansions": sum(
                item["trace_kind"] == "bounded_entry_expansion_no_effect_handle"
                for item in traces
            ),
            "catalog_records": {
                name: len(table.rows) for name, table in sorted(tables.items())
            },
            "source_refs": len(sources.rows),
            "cross_contract_traces": sum(
                item["cross_contract_edges"] > 0 for item in trace_metrics
            ),
            "cross_file_traces": sum(
                item["cross_file_edges"] > 0 for item in trace_metrics
            ),
            "data_edges_before_slice": sum(
                item["data_edges_before_slice"] for item in trace_metrics
            ),
            "data_edges_after_slice": sum(
                item["data_edges_after_slice"] for item in trace_metrics
            ),
            "variables_before_slice": sum(
                item["variables_before_slice"] for item in trace_metrics
            ),
            "variables_after_slice": sum(
                item["variables_after_slice"] for item in trace_metrics
            ),
        },
    }
    private = {
        "opaque_project_id": project,
        "sample_id": binding["sample_id"],
        "case_id": binding["case_id"],
        "triage_path": rel(triage_path),
        "triage_sha256": sha256_file(triage_path),
        "static_snapshot_sha256": ctx.snapshot_sha256,
        "trace_metrics": trace_metrics,
    }
    return payload, private


def prepare(
    *,
    replace: bool = False,
    pack_config_path: Path = PACK_CONFIG,
    output_dir: Path = OUTPUT_DIR,
    private_output: Path | None = None,
) -> dict[str, Any]:
    pack_config = load_json(pack_config_path)
    if not str(pack_config["status"]).startswith("frozen_"):
        raise RuntimeError("decision pack config is not frozen")
    bound_triage = pack_config["triage_selection_index"]
    if bound_triage["sha256"] != sha256_file(TRIAGE_INDEX):
        raise RuntimeError("decision pack config does not bind the triage index")
    selection = load_json(SELECTION)
    private_bindings = load_json(PRIVATE_BINDINGS)["bindings"]
    run_index = load_json(RUN_INDEX)
    handoff = load_handoff_module()
    static_config = handoff.load_config()
    registry = handoff.load_registry(static_config)
    registry_rows = {item["sample_id"]: item for item in registry["samples"]}
    run_rows = {item["sample_id"]: item for item in run_index["samples"]}
    forbidden_literals = {
        item["case_id"] for item in selection["case_bindings"]
    } | {
        item["finding_id"] for item in selection["anchor_findings"]
        if len(item["finding_id"]) > 3
    }
    rows = []
    private_rows = []
    for binding in sorted(private_bindings, key=lambda item: item["opaque_project_id"]):
        if run_rows[binding["sample_id"]]["status"] != "success":
            raise RuntimeError("bound static handoff is unavailable")
        payload, private = build_one(
            handoff,
            static_config,
            pack_config,
            registry_rows[binding["sample_id"]],
            binding,
        )
        assert_model_visible_is_neutral(payload, forbidden_literals)
        path = output_dir / f"{binding['opaque_project_id']}.json"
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
        "schema_version": "semantic-decision-input-index-v1",
        "status": "prepared_no_decision_model_call",
        "config_path": rel(pack_config_path),
        "config_sha256": sha256_file(pack_config_path),
        "triage_selection_index_path": rel(TRIAGE_INDEX),
        "triage_selection_index_sha256": sha256_file(TRIAGE_INDEX),
        "inputs": rows,
        "totals": {
            "projects": len(rows),
            "bytes": sum(item["bytes"] for item in rows),
            "selected_entries": sum(item["selected_entries"] for item in rows),
            "target_traces": sum(item["target_traces"] for item in rows),
            "fallback_entry_expansions": sum(item["fallback_entry_expansions"] for item in rows),
        },
    }
    private_index = {
        "schema_version": "semantic-decision-private-index-v1",
        "model_visible": False,
        "rows": private_rows,
    }
    write_json(output_dir / "index.json", index, replace=replace)
    write_json(
        private_output or EXP_DIR / "evaluation/decision-private-bindings-v1.json",
        private_index,
        replace=replace,
    )
    return index


def prepare_compat_v13(*, replace: bool = False) -> dict[str, Any]:
    return prepare(
        replace=replace,
        pack_config_path=COMPAT_PACK_CONFIG,
        output_dir=COMPAT_OUTPUT_DIR,
        private_output=EXP_DIR / "evaluation/decision-private-bindings-v1.3.json",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--compat-v1.3", action="store_true")
    args = parser.parse_args()
    index = (
        prepare_compat_v13(replace=args.replace)
        if args.compat_v1_3
        else prepare(replace=args.replace)
    )
    print(f"prepared {index['totals']['projects']} factorized decision inputs")
    print(
        f"bytes={index['totals']['bytes']} entries={index['totals']['selected_entries']} "
        f"traces={index['totals']['target_traces']}"
    )


if __name__ == "__main__":
    main()
