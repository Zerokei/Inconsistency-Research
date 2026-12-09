#!/usr/bin/env python3
"""Build v2 plans with every independently compilable registered source root.

The focus function remains frozen from the v1 plan. Additional compilation
units are source-only context: the extractor must still establish (or mark as
unresolved) any relationship between them and the focus path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


LIMITS = {
    "max_functions": 96,
    "max_policy_functions": 24,
    "max_policy_callees": 48,
    "max_secondary_functions": 24,
    "max_source_distance": 400,
    "max_guards": 256,
    "max_effects": 224,
    "max_call_edges": 384,
    "max_data_edges": 768,
    "max_variables": 512,
    "max_neighbors": 64,
    "max_depth": 8,
    "max_dispatch_candidates": 32,
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("experiments/16-gt-evidence-sufficiency-audit/optimized/plans"),
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=Path("experiments/16-gt-evidence-sufficiency-audit/optimized/plan-index-v2.json"),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = args.repo_root.resolve()
    output_dir = (root / args.output_dir).resolve()
    index_path = (root / args.index).resolve()
    experiment_dir = index_path.parents[1]
    output_dir.mkdir(parents=True, exist_ok=True)

    selection_path = root / "experiments/15-authorization-path-representation-v2/selection/additional-26-v1.json"
    dev_index_path = root / "experiments/15-authorization-path-representation-v2/development/plan-index-v1.json"
    val_index_path = root / "experiments/16-gt-evidence-sufficiency-audit/baseline/plan-index-v1.json"
    context_plan_path = root / "experiments/11-actaint-buggy-batch/plan.complete-v1.json"
    source_map_path = root / "experiments/11-actaint-buggy-batch/prepared/20261030-v1/provenance/source-map.json"

    selection = load_json(selection_path)
    context_plan = load_json(context_plan_path)
    source_map = load_json(source_map_path)
    split_by_sample = {item["sample_id"]: item["split"] for item in selection["samples"]}

    base_samples: dict[str, tuple[Path, dict[str, Any]]] = {}
    for frozen_index_path in (dev_index_path, val_index_path):
        frozen_index = load_json(frozen_index_path)
        for item in frozen_index["samples"]:
            plan_path = frozen_index_path.parents[1] / item["plan"]
            base_samples[item["sample_id"]] = (plan_path, load_json(plan_path))

    source_case_by_id = {item["case_id"]: item for item in source_map["cases"]}
    contexts_by_alias: dict[str, list[dict[str, Any]]] = {}
    for context in context_plan["entries"]:
        contexts_by_alias.setdefault(context["sample_id"], []).append(context)

    index_samples: list[dict[str, Any]] = []
    for sample_id in sorted(base_samples, key=lambda item: int(item.split("-")[1])):
        base_path, base_plan = base_samples[sample_id]
        case_id = base_plan["case_id"]
        source_case = source_case_by_id[case_id]
        contexts = sorted(
            contexts_by_alias[source_case["opaque_alias"]],
            key=lambda item: (item["entrypoint"], item["source_dir"]),
        )
        base_units = {item["unit_id"]: item for item in base_plan["compilation_units"]}
        primary_focus = base_plan["focus"][0]
        base_unit = base_units[primary_focus["unit_id"]]
        base_entrypoint = base_unit["entrypoint"]
        main_matches = [item for item in contexts if item["entrypoint"] == base_entrypoint]
        if not main_matches:
            main_matches = [
                item
                for item in contexts
                if item["entrypoint_sha256"] == base_unit["entrypoint_sha256"]
            ]
        if len(main_matches) > 1:
            raise ValueError(
                f"{sample_id}: frozen focus entrypoint {base_entrypoint!r} resolved to {len(main_matches)} contexts"
            )
        main_context = main_matches[0] if main_matches else None
        if main_context is not None:
            contexts = [main_context] + [item for item in contexts if item is not main_context]
        registered_by_sha = {
            source["sha256"]: source["original_path"] for source in source_case["sources"]
        }

        context_records: list[tuple[dict[str, Any], dict[str, str]]] = []
        skipped_contexts: list[dict[str, str]] = []
        for context in contexts:
            context_dir = root / "experiments/11-actaint-buggy-batch" / context["source_dir"]
            aliases: dict[str, str] = {}
            for compiled_path in sorted(context_dir.rglob("*.sol")):
                compiled_sha = sha256_file(compiled_path)
                canonical = registered_by_sha.get(compiled_sha)
                if (
                    canonical is not None
                    and (root / canonical).is_file()
                    and sha256_file(root / canonical) == compiled_sha
                ):
                    aliases[str(compiled_path.relative_to(context_dir))] = canonical
            if context["entrypoint"] not in aliases:
                skipped_contexts.append(
                    {
                        "entrypoint": context["entrypoint"],
                        "reason": "frozen context entrypoint is not byte-identical to the current registered source",
                    }
                )
                continue
            context_records.append((context, aliases))

        valid_main = next(
            (record for record in context_records if main_context is not None and record[0] is main_context),
            None,
        )
        units: list[dict[str, Any]] = []
        context_unit_ids: dict[tuple[str, str], str] = {}
        if valid_main is None:
            frozen_main = dict(base_unit)
            frozen_main["unit_id"] = f"{sample_id}-main"
            units.append(frozen_main)

        ordered_records = (
            [valid_main] + [record for record in context_records if record is not valid_main]
            if valid_main is not None
            else context_records
        )
        for context, aliases in ordered_records:
            is_main = valid_main is not None and context is valid_main[0]
            unit_id = f"{sample_id}-main" if is_main else f"{sample_id}-aux-{len(units):02d}"
            context_unit_ids[(context["entrypoint"], context["entrypoint_sha256"])] = unit_id
            units.append(
                {
                    "unit_id": unit_id,
                    "source_dir": f"experiments/11-actaint-buggy-batch/{context['source_dir']}",
                    "entrypoint": context["entrypoint"],
                    "entrypoint_sha256": context["entrypoint_sha256"],
                    "source_tree_sha256": context["source_tree_sha256"],
                    "source_tree_basis": "frozen_directory",
                    "compiler_version": context["compiler_version"],
                    "solcjs_module_env": "EXP16_SOLCJS_" + context["compiler_version"].replace(".", "_"),
                    "remappings": context["remappings"],
                    "target_source_paths": sorted(set(aliases.values())),
                    "source_aliases": aliases,
                }
            )

        focus: list[dict[str, str]] = []
        for base_focus in base_plan["focus"]:
            focus_unit = base_units[base_focus["unit_id"]]
            if base_focus is primary_focus:
                unit_id = f"{sample_id}-main"
            else:
                matching_contexts = [
                    context
                    for context, _ in context_records
                    if context["entrypoint"] == focus_unit["entrypoint"]
                    or context["entrypoint_sha256"] == focus_unit["entrypoint_sha256"]
                ]
                if len(matching_contexts) > 1:
                    raise ValueError(
                        f"{sample_id}: focus unit {focus_unit['unit_id']} resolved to multiple valid contexts"
                    )
                if matching_contexts:
                    context = matching_contexts[0]
                    unit_id = context_unit_ids[(context["entrypoint"], context["entrypoint_sha256"])]
                else:
                    unit_id = f"{sample_id}-aux-{len(units):02d}"
                    frozen_unit = dict(focus_unit)
                    frozen_unit["unit_id"] = unit_id
                    units.append(frozen_unit)
            focus.append({"unit_id": unit_id, "function": base_focus["function"]})

        adapter = base_plan["compiler_adapter"]
        if "ast_standard_json" in adapter:
            adapter = "experiments/16-gt-evidence-sufficiency-audit/tools/solcjs_ast_standard_json.js"
        plan = {
            "schema_version": 1,
            "case_id": case_id,
            "compiler_adapter": adapter,
            "compilation_units": units,
            "focus": focus,
            "limits": LIMITS,
        }
        relative_plan = f"optimized/plans/{sample_id}-plan-v2.json"
        plan_path = experiment_dir / relative_plan
        plan_path.write_bytes(canonical_bytes(plan))
        index_samples.append(
            {
                "sample_id": sample_id,
                "split": split_by_sample[sample_id],
                "case_id": case_id,
                "base_plan": str(base_path.relative_to(root)),
                "base_plan_sha256": sha256_file(base_path),
                "plan": relative_plan,
                "plan_sha256": sha256_file(plan_path),
                "compilation_units": len(units),
                "skipped_contexts": skipped_contexts,
            }
        )

    index = {
        "schema_version": 2,
        "selection": str(selection_path.relative_to(root)),
        "selection_sha256": sha256_file(selection_path),
        "frozen_context_plan": str(context_plan_path.relative_to(root)),
        "frozen_context_plan_sha256": sha256_file(context_plan_path),
        "frozen_source_map": str(source_map_path.relative_to(root)),
        "frozen_source_map_sha256": sha256_file(source_map_path),
        "optimization_policy": {
            "focus_unchanged": True,
            "include_all_registered_compilation_roots": True,
            "relationship_expansion": [
                "call_graph_forward_reverse",
                "shared_state",
                "same_contract",
                "same_source_proximity",
                "shared_modifier",
                "bounded_secondary_root_summary",
            ],
            "limits": LIMITS,
        },
        "sample_count": len(index_samples),
        "samples": index_samples,
    }
    index_path.write_bytes(canonical_bytes(index))
    print(json.dumps({"index": str(index_path), "samples": len(index_samples)}, sort_keys=True))


if __name__ == "__main__":
    main()
