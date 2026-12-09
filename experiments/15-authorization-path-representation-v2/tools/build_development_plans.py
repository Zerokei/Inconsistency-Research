#!/usr/bin/env python3
"""Build deterministic development plans from frozen experiment-11 contexts."""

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
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def registered_sources_sha256(repo_root: Path, paths: list[str]) -> str:
    digest = hashlib.sha256()
    for value in sorted(paths):
        relative = value.encode("utf-8")
        payload = (repo_root / value).read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--catalog",
        type=Path,
        default=Path("experiments/15-authorization-path-representation-v2/development/focus-catalog-v1.json"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("experiments/15-authorization-path-representation-v2/development/plans"),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    repo_root = args.repo_root.resolve()
    catalog_path = (repo_root / args.catalog).resolve()
    output_dir = (repo_root / args.output_dir).resolve()
    experiment_dir = catalog_path.parents[1]
    exp11_dir = repo_root / "experiments/11-actaint-buggy-batch"
    frozen_plan_path = exp11_dir / "plan.complete-v1.json"
    frozen_plan = load_json(frozen_plan_path)
    source_map_path = exp11_dir / frozen_plan["source_map"]
    source_map = load_json(source_map_path)
    catalog = load_json(catalog_path)

    context_by_alias = {entry["sample_id"]: entry for entry in frozen_plan["entries"]}
    source_by_case = {case["case_id"]: case for case in source_map["cases"]}
    output_dir.mkdir(parents=True, exist_ok=True)

    index_samples: list[dict[str, Any]] = []
    for sample in catalog["samples"]:
        if "existing_plan" in sample:
            relative_path = sample["existing_plan"]
            plan_path = experiment_dir / relative_path
            plan_bytes = plan_path.read_bytes()
            index_samples.append(
                {
                    "sample_id": sample["sample_id"],
                    "case_id": sample["case_id"],
                    "plan": relative_path,
                    "plan_sha256": sha256_bytes(plan_bytes),
                    "reused_smoke_plan": True,
                }
            )
            continue

        source_case = source_by_case[sample["case_id"]]
        alias = source_case["opaque_alias"]
        context = context_by_alias[alias]
        relative_path = f"development/plans/{sample['sample_id']}-plan-v1.json"
        source_aliases = {
            source["relative_path"]: source["original_path"]
            for source in sorted(source_case["sources"], key=lambda item: item["relative_path"])
        }
        unit_id = f"{sample['sample_id']}-main"
        compiler_env = "EXP15_SOLCJS_" + context["compiler_version"].replace(".", "_")
        source_mode = sample.get("source_mode", "frozen_experiment_11_context")
        if source_mode == "current_registered_source":
            if len(source_aliases) != 1:
                raise ValueError(f"{sample['sample_id']}: current source mode requires one registered source")
            registered_path = next(iter(source_aliases.values()))
            registered_file = repo_root / registered_path
            entrypoint_sha256 = sha256_bytes(registered_file.read_bytes())
            source_dir = "."
            entrypoint = registered_path
            source_tree_sha256 = registered_sources_sha256(repo_root, [registered_path])
            source_tree_basis = "registered_sources"
            emitted_aliases: dict[str, str] = {}
        elif source_mode == "frozen_experiment_11_context":
            entrypoint_sha256 = context["entrypoint_sha256"]
            source_dir = f"experiments/11-actaint-buggy-batch/{context['source_dir']}"
            entrypoint = context["entrypoint"]
            source_tree_sha256 = context["source_tree_sha256"]
            source_tree_basis = "frozen_directory"
            emitted_aliases = source_aliases
        else:
            raise ValueError(f"{sample['sample_id']}: unsupported source mode {source_mode!r}")
        plan = {
            "schema_version": 1,
            "case_id": sample["case_id"],
            "compiler_adapter": "experiments/15-authorization-path-representation-v2/tools/solcjs_standard_json.js",
            "compilation_units": [
                {
                    "unit_id": unit_id,
                    "source_dir": source_dir,
                    "entrypoint": entrypoint,
                    "entrypoint_sha256": entrypoint_sha256,
                    "source_tree_sha256": source_tree_sha256,
                    "source_tree_basis": source_tree_basis,
                    "compiler_version": context["compiler_version"],
                    "solcjs_module_env": compiler_env,
                    "remappings": context["remappings"],
                    "target_source_paths": sorted(source_aliases.values()),
                    "source_aliases": emitted_aliases,
                }
            ],
            "focus": [{"unit_id": unit_id, "function": sample["function"]}],
            "limits": DEFAULT_LIMITS,
        }
        plan_bytes = canonical_bytes(plan)
        plan_path = experiment_dir / relative_path
        plan_path.write_bytes(plan_bytes)
        index_samples.append(
            {
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "plan": relative_path,
                "plan_sha256": sha256_bytes(plan_bytes),
                "reused_smoke_plan": False,
            }
        )

    index = {
        "schema_version": 1,
        "catalog": str(catalog_path.relative_to(experiment_dir)),
        "catalog_sha256": sha256_bytes(catalog_path.read_bytes()),
        "frozen_context_plan": str(frozen_plan_path.relative_to(repo_root)),
        "frozen_context_plan_sha256": sha256_bytes(frozen_plan_path.read_bytes()),
        "frozen_source_map": str(source_map_path.relative_to(repo_root)),
        "frozen_source_map_sha256": sha256_bytes(source_map_path.read_bytes()),
        "sample_count": len(index_samples),
        "samples": index_samples,
    }
    index_path = experiment_dir / "development/plan-index-v1.json"
    index_path.write_bytes(canonical_bytes(index))
    print(json.dumps({"index": str(index_path), "sample_count": len(index_samples)}, sort_keys=True))


if __name__ == "__main__":
    main()
