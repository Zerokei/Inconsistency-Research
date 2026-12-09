#!/usr/bin/env python3
"""Build neutral project-level triage inputs for Semantic Direct Detector v1."""

from __future__ import annotations

import argparse
import importlib
from pathlib import Path
import sys
from typing import Any

from exp27_support import (
    EXP_DIR,
    REPO_ROOT,
    assert_model_visible_is_neutral,
    load_json,
    rel,
    sha256_file,
    sha256_value,
    stable_id,
    virtual_source_path,
    write_json,
)


SELECTION_PATH = EXP_DIR / "selection/micro-development-v1.json"
RUN_INDEX_PATH = REPO_ROOT / "experiments/26-static-to-llm-handoff/results/all-v1/run-index.json"
OUTPUT_DIR = EXP_DIR / "inputs/triage-v1"
PRIVATE_BINDINGS = EXP_DIR / "evaluation/private-bindings-v1.json"
EXP26_TOOLS = REPO_ROOT / "experiments/26-static-to-llm-handoff/tools"


def load_handoff_module() -> Any:
    location = str(EXP26_TOOLS)
    if location not in sys.path:
        sys.path.insert(0, location)
    return importlib.import_module("handoff")


def source_descriptor(ctx: Any, source_id: str) -> dict[str, Any]:
    source = ctx.project.source_records[source_id]
    return {
        "source_id": source_id,
        "virtual_path": virtual_source_path(source["path"]),
        "sha256": source["sha256"],
        "line_count": source.get("line_count") or source.get("lines") or 1,
    }


def local_source_ref(source_ref: dict[str, Any]) -> dict[str, Any]:
    return {
        key: source_ref[key]
        for key in ("source_id", "start", "length", "line_start", "line_end")
        if key in source_ref
    }


def compact_function(ctx: Any, function_ref: str) -> dict[str, Any]:
    item = ctx.functions[function_ref]
    return {
        "function_ref": function_ref,
        "visibility": item["visibility"],
        "caller_principal_ref": item.get("caller_principal_ref"),
        "parameters": item.get("parameters", []),
        "modifiers": item.get("modifiers", []),
        "state_read_refs": item.get("state_read_refs", []),
        "state_write_refs": item.get("state_write_refs", []),
        "guard_refs": item.get("guard_refs", []),
        "effect_refs": item.get("effect_refs", []),
        "call_edge_count": len(item.get("call_edge_refs", [])),
        "unresolved_count": len(item.get("unresolved_refs", [])),
    }


def compact_guard(ctx: Any, guard: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in guard.items()
        if key != "source_ref"
    } | {
        "source_ref": local_source_ref(guard["source_ref"])
    }


def compact_effect(effect: dict[str, Any]) -> dict[str, Any]:
    return {
        "effect_ref": effect["effect_ref"],
        "function_ref": effect["function_ref"],
        "kind": effect["kind"],
        "protected_object": effect["protected_object"],
        "source_ref": local_source_ref(effect["source_ref"]),
    }


def compact_candidate(handoff: Any, ctx: Any, candidate: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    effects = handoff.entry_effects(ctx, candidate["entry_ref"])
    direct_functions = [compact_function(ctx, ref) for ref in candidate["function_refs"]]
    direct_guards = [
        compact_guard(ctx, guard)
        for ref in candidate["function_refs"]
        for guard in ctx.guards_by_function.get(ref, [])
    ]
    compact = {
        "rank": candidate["rank"],
        "entry_ref": candidate["entry_ref"],
        "canonical_name": candidate["canonical_name"],
        "contract": candidate["contract"],
        "signature": candidate["signature"],
        "function_kind": candidate["function_kind"],
        "function_refs": candidate["function_refs"],
        "caller_principal_refs": candidate.get("caller_principal_refs", []),
        "address_parameter_refs": candidate.get("address_parameter_refs", []),
        "static_signals": candidate.get("soft_lane_memberships", []),
        "static_score": candidate.get("soft_score"),
        "direct_functions": direct_functions,
        "direct_guards": direct_guards,
        "reachable_effects": [
            {"effect_ref": item["effect_ref"], "distance": item["distance"]}
            for item in effects
        ],
        "reachable_effect_count": len(effects),
        "uncertainty": candidate.get("uncertainty", {}),
        "source_ref": local_source_ref(candidate["source_ref"]),
    }
    return compact, [compact_effect(item) for item in effects]


def build_one(handoff: Any, config: dict[str, Any], sample_row: dict[str, Any], queue_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    ctx = handoff.load_context(sample_row, config)
    queue = load_json(queue_path)
    source_hashes = sorted(source["sha256"] for source in ctx.project.source_records.values())
    opaque_project_id = stable_id("project27", source_hashes)
    sources = [source_descriptor(ctx, source_id) for source_id in sorted(ctx.project.source_records)]
    effect_catalog: dict[str, dict[str, Any]] = {}
    candidates = []
    for candidate in queue["candidates"]:
        compact, effects = compact_candidate(handoff, ctx, candidate)
        candidates.append(compact)
        for effect in effects:
            prior = effect_catalog.setdefault(effect["effect_ref"], effect)
            if prior != effect:
                raise RuntimeError(f"effect identity collision: {effect['effect_ref']}")
    payload = {
        "schema_version": "semantic-triage-input-v1",
        "opaque_project_id": opaque_project_id,
        "source_snapshot": {
            "snapshot_sha256": sha256_value(sources),
            "sources": sources,
        },
        "objective": "Determine which externally reachable control relations require detailed authorization analysis; do not make a final vulnerability decision in this stage.",
        "coverage_contract": {
            "all_canonical_entries_included": True,
            "queue_is_soft_order_only": True,
            "unselected_entries_are_not_safe": True,
            "one_decision_required_per_entry": True,
        },
        "candidate_queue": candidates,
        "effect_catalog": [effect_catalog[key] for key in sorted(effect_catalog)],
        "output_contract": {
            "schema_version": "semantic-triage-wire-v1",
            "required_entry_refs": [item["entry_ref"] for item in candidates],
            "allowed_decisions": ["expand", "defer", "unresolved"],
            "max_expanded_entries": 24,
            "max_effect_refs_per_entry": 8,
        },
        "metrics": {
            "canonical_entries": len(candidates),
            "unique_sensitive_effects": len(effect_catalog),
            "entry_effect_links": sum(len(item["reachable_effects"]) for item in candidates),
        },
    }
    private = {
        "opaque_project_id": opaque_project_id,
        "sample_id": sample_row["sample_id"],
        "case_id": sample_row["case_id"],
        "catalog_sha256": sample_row["catalog"]["sha256"],
        "queue_path": rel(queue_path),
        "queue_sha256": sha256_file(queue_path),
        "static_snapshot_sha256": ctx.snapshot_sha256,
        "source_sha256": source_hashes,
    }
    return payload, private


def prepare(*, replace: bool = False) -> dict[str, Any]:
    selection = load_json(SELECTION_PATH)
    run_index = load_json(RUN_INDEX_PATH)
    expected_index_hash = selection["bindings"]["static_handoff_index"]["sha256"]
    if sha256_file(RUN_INDEX_PATH) != expected_index_hash:
        raise RuntimeError("experiment 26 run index changed")
    selected = {item["sample_id"]: item for item in selection["case_bindings"]}
    run_rows = {item["sample_id"]: item for item in run_index["samples"]}
    handoff = load_handoff_module()
    config = handoff.load_config()
    registry = handoff.load_registry(config)
    registry_rows = {item["sample_id"]: item for item in registry["samples"]}
    model_index = []
    private_bindings = []
    forbidden_literals = {
        item["case_id"] for item in selection["case_bindings"]
    } | {
        item["finding_id"] for item in selection["anchor_findings"]
        if len(item["finding_id"]) > 3
    }
    for sample_id in sorted(selected):
        run_row = run_rows[sample_id]
        if run_row["status"] != "success":
            raise RuntimeError(f"static handoff is unavailable: {sample_id}")
        queue_path = REPO_ROOT / run_row["output"]["path"]
        if sha256_file(queue_path) != run_row["output"]["sha256"]:
            raise RuntimeError(f"candidate queue changed: {sample_id}")
        payload, private = build_one(handoff, config, registry_rows[sample_id], queue_path)
        assert_model_visible_is_neutral(payload, forbidden_literals)
        output_path = OUTPUT_DIR / f"{payload['opaque_project_id']}.json"
        write_json(output_path, payload, replace=replace)
        model_index.append({
            "opaque_project_id": payload["opaque_project_id"],
            "input_path": rel(output_path),
            "sha256": sha256_file(output_path),
            "bytes": output_path.stat().st_size,
            "canonical_entries": payload["metrics"]["canonical_entries"],
            "unique_sensitive_effects": payload["metrics"]["unique_sensitive_effects"],
            "entry_effect_links": payload["metrics"]["entry_effect_links"],
        })
        private_bindings.append(private)
    index = {
        "schema_version": "semantic-triage-input-index-v1",
        "status": "prepared_no_model_call",
        "selection_sha256": sha256_file(SELECTION_PATH),
        "inputs": model_index,
        "totals": {
            "projects": len(model_index),
            "bytes": sum(item["bytes"] for item in model_index),
            "canonical_entries": sum(item["canonical_entries"] for item in model_index),
            "unique_sensitive_effects_per_project_sum": sum(item["unique_sensitive_effects"] for item in model_index),
            "entry_effect_links": sum(item["entry_effect_links"] for item in model_index),
        },
    }
    private_index = {
        "schema_version": "semantic-private-bindings-v1",
        "model_visible": False,
        "selection_path": rel(SELECTION_PATH),
        "selection_sha256": sha256_file(SELECTION_PATH),
        "bindings": private_bindings,
    }
    write_json(OUTPUT_DIR / "index.json", index, replace=replace)
    write_json(PRIVATE_BINDINGS, private_index, replace=replace)
    return index


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    index = prepare(replace=args.replace)
    print(f"prepared {index['totals']['projects']} neutral triage inputs")
    print(f"bytes={index['totals']['bytes']} entries={index['totals']['canonical_entries']} links={index['totals']['entry_effect_links']}")


if __name__ == "__main__":
    main()

