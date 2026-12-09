#!/usr/bin/env python3
"""Build frozen-v1 validation plans from experiment-11 compilation contexts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


DEFAULT_LIMITS = {
    "max_functions": 48,
    "max_guards": 128,
    "max_effects": 96,
    "max_call_edges": 160,
    "max_data_edges": 256,
    "max_variables": 256,
    "max_neighbors": 24,
    "max_depth": 8,
    "max_dispatch_candidates": 24,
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
        "--catalog",
        type=Path,
        default=Path("experiments/16-gt-evidence-sufficiency-audit/baseline/focus-catalog-v1.json"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("experiments/16-gt-evidence-sufficiency-audit/baseline/plans"),
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=Path("experiments/16-gt-evidence-sufficiency-audit/baseline/plan-index-v1.json"),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = args.repo_root.resolve()
    catalog_path = (root / args.catalog).resolve()
    output_dir = (root / args.output_dir).resolve()
    index_path = (root / args.index).resolve()
    experiment_dir = catalog_path.parents[1]
    exp11_dir = root / "experiments/11-actaint-buggy-batch"
    frozen_plan_path = exp11_dir / "plan.complete-v1.json"
    frozen_plan = load_json(frozen_plan_path)
    source_map_path = exp11_dir / frozen_plan["source_map"]
    source_map = load_json(source_map_path)
    catalog = load_json(catalog_path)

    contexts_by_alias: dict[str, list[dict[str, Any]]] = {}
    for entry in frozen_plan["entries"]:
        contexts_by_alias.setdefault(entry["sample_id"], []).append(entry)
    source_by_case = {case["case_id"]: case for case in source_map["cases"]}
    output_dir.mkdir(parents=True, exist_ok=True)

    index_samples: list[dict[str, Any]] = []
    for sample in catalog["samples"]:
        source_case = source_by_case[sample["case_id"]]
        alias = source_case["opaque_alias"]
        candidates = [
            entry for entry in contexts_by_alias[alias] if entry["entrypoint"] == sample["entrypoint"]
        ]
        if len(candidates) != 1:
            raise ValueError(
                f"{sample['sample_id']}: entrypoint {sample['entrypoint']!r} resolved to {len(candidates)} contexts"
            )
        context = candidates[0]
        registered_by_sha = {
            source["sha256"]: source["original_path"] for source in source_case["sources"]
        }
        context_dir = exp11_dir / context["source_dir"]
        source_aliases: dict[str, str] = {}
        for compiled_path in sorted(context_dir.rglob("*.sol")):
            compiled_sha = sha256_file(compiled_path)
            canonical = registered_by_sha.get(compiled_sha)
            if canonical is not None:
                source_aliases[str(compiled_path.relative_to(context_dir))] = canonical
        if sample["entrypoint"] not in source_aliases:
            raise ValueError(
                f"{sample['sample_id']}: selected entrypoint has no registered byte-identical alias"
            )
        unit_id = f"{sample['sample_id']}-main"
        compiler_env = "EXP16_SOLCJS_" + context["compiler_version"].replace(".", "_")
        relative_plan = f"baseline/plans/{sample['sample_id']}-plan-v1.json"
        compiler_adapter = (
            "experiments/16-gt-evidence-sufficiency-audit/tools/solcjs_ast_standard_json.js"
            if sample.get("ast_only_compilation")
            else "experiments/15-authorization-path-representation-v2/tools/solcjs_standard_json.js"
        )
        plan = {
            "schema_version": 1,
            "case_id": sample["case_id"],
            "compiler_adapter": compiler_adapter,
            "compilation_units": [
                {
                    "unit_id": unit_id,
                    "source_dir": f"experiments/11-actaint-buggy-batch/{context['source_dir']}",
                    "entrypoint": context["entrypoint"],
                    "entrypoint_sha256": context["entrypoint_sha256"],
                    "source_tree_sha256": context["source_tree_sha256"],
                    "source_tree_basis": "frozen_directory",
                    "compiler_version": context["compiler_version"],
                    "solcjs_module_env": compiler_env,
                    "remappings": context["remappings"],
                    "target_source_paths": sorted(source_aliases.values()),
                    "source_aliases": source_aliases,
                }
            ],
            "focus": [{"unit_id": unit_id, "function": sample["function"]}],
            "limits": DEFAULT_LIMITS,
        }
        plan_path = experiment_dir / relative_plan
        plan_path.write_bytes(canonical_bytes(plan))
        index_samples.append(
            {
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "plan": relative_plan,
                "plan_sha256": sha256_file(plan_path),
            }
        )

    index = {
        "schema_version": 1,
        "catalog": str(catalog_path.relative_to(experiment_dir)),
        "catalog_sha256": sha256_file(catalog_path),
        "frozen_context_plan": str(frozen_plan_path.relative_to(root)),
        "frozen_context_plan_sha256": sha256_file(frozen_plan_path),
        "frozen_source_map": str(source_map_path.relative_to(root)),
        "frozen_source_map_sha256": sha256_file(source_map_path),
        "sample_count": len(index_samples),
        "samples": index_samples,
    }
    index_path.write_bytes(canonical_bytes(index))
    print(json.dumps({"index": str(index_path), "samples": len(index_samples)}, sort_keys=True))


if __name__ == "__main__":
    main()

