#!/usr/bin/env python3
"""Run focus-free project fact-store extraction over frozen neutral plans."""

from __future__ import annotations

import argparse
import concurrent.futures
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


PLAN_INDEX = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/config/neutral-plan-index-v1.json"
)
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"
EXTRACTOR = EXP_DIR / "tools/extract_project_fact_store.py"
COMPILER16 = (
    REPO_ROOT
    / "experiments/16-gt-evidence-sufficiency-audit/environment/solcjs/node_modules"
)
COMPILER17 = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/environment/solcjs/node_modules"
)
EXACT_081 = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/environment/solcjs-exact/0.8.1"
)


def compiler_module(cohort: str, version: str) -> Path:
    if version == "0.8.1":
        return EXACT_081
    root = COMPILER16 if cohort == "experiment_16" else COMPILER17
    return root / ("solc-" + version.replace(".", "-"))


def manifest_source_records() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for case in load_json(DATASET_MANIFEST)["cases"]:
        for source in case.get("source_files", []):
            result[source["path"]] = source
    return result


def validate_target_scopes(
    plan: dict[str, Any], records: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    for unit in plan["compilation_units"]:
        scoped: list[tuple[str, Any]] = []
        for path in unit["target_source_paths"]:
            if path not in records:
                raise ValueError(f"unregistered target source: {path}")
            role = records[path].get("target_scope")
            resolved.append(
                {"unit_id": unit["unit_id"], "source_path": path, "target_scope": role}
            )
            if role is not None:
                scoped.append((path, role))
        if len(scoped) > 1:
            raise ValueError(f"{unit['unit_id']}: multiple scoped flattened sources")
        if scoped:
            path, role = scoped[0]
            if unit.get("target_scope_source_path") != path or unit.get("target_scope") != role:
                raise ValueError(f"{unit['unit_id']}: target scope was not passed exactly")
        elif unit.get("target_scope") is not None or unit.get("target_scope_source_path") is not None:
            raise ValueError(f"{unit['unit_id']}: plan invents a target scope")
    return resolved


def environment(
    sample: dict[str, Any], plan: dict[str, Any]
) -> tuple[dict[str, str], list[dict[str, str]]]:
    env = dict(os.environ)
    env["VIRTUAL_ENV"] = sys.prefix
    env["PATH"] = os.pathsep.join([str(Path(sys.executable).parent), env.get("PATH", "")])
    modules: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for unit in plan["compilation_units"]:
        version = unit["compiler_version"]
        variable = unit["solcjs_module_env"]
        module = compiler_module(sample["source_cohort"], version)
        soljson = module / "soljson.js"
        if not soljson.is_file():
            raise FileNotFoundError(f"missing compiler module: {module}")
        env[variable] = str(module)
        key = (version, variable)
        if key not in seen:
            seen.add(key)
            modules.append(
                {
                    "version": version,
                    "environment": variable,
                    "module": rel(module),
                    "soljson_sha256": sha256_file(soljson),
                }
            )
    return env, modules


def run_sample(
    sample: dict[str, Any],
    output_dir: Path,
    records: dict[str, dict[str, Any]],
    timeout_seconds: int,
) -> dict[str, Any]:
    sample_dir = output_dir / sample["sample_id"]
    store_dir = sample_dir / "store"
    plan_path = repo_path(sample["plan"])
    if sha256_file(plan_path) != sample["plan_sha256"]:
        raise ValueError(f"neutral plan changed: {sample['sample_id']}")
    plan = load_json(plan_path)
    if "focus" in plan:
        raise ValueError(f"focus leaked into neutral plan: {sample['sample_id']}")
    scope_bindings = validate_target_scopes(plan, records)
    env, compiler_modules = environment(sample, plan)
    try:
        completed = subprocess.run(
            [
                sys.executable,
                str(EXTRACTOR),
                "--plan",
                str(plan_path),
                "--output-dir",
                str(store_dir),
            ],
            cwd=REPO_ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        return {
            **{
                key: sample[key]
                for key in (
                    "sample_id",
                    "case_id",
                    "source_cohort",
                    "evaluation_partition",
                )
            },
            "status": "timeout",
            "timeout_seconds": timeout_seconds,
            "stdout": error.stdout or "",
            "stderr": error.stderr or "",
        }
    if completed.returncode != 0:
        return {
            **{
                key: sample[key]
                for key in (
                    "sample_id",
                    "case_id",
                    "source_cohort",
                    "evaluation_partition",
                )
            },
            "status": "failed",
            "returncode": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    catalog_path = store_dir / "catalog.json"
    catalog = load_json(catalog_path)
    return {
        **{
            key: sample[key]
            for key in (
                "sample_id",
                "case_id",
                "source_cohort",
                "evaluation_partition",
                "context_conditioning",
            )
        },
        "status": "success",
        "plan": sample["plan"],
        "plan_sha256": sample["plan_sha256"],
        "target_scope_bindings": scope_bindings,
        "compiler_modules": compiler_modules,
        "catalog": {
            "path": rel(catalog_path),
            "sha256": sha256_file(catalog_path),
            "bytes": catalog_path.stat().st_size,
            "metrics": catalog["metrics"],
        },
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan-index", type=Path, default=PLAN_INDEX)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--partition",
        choices=("development", "context_neutral_validation", "context_conditioned"),
    )
    parser.add_argument("--sample-id", action="append", default=[])
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout-seconds", type=int, default=1200)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    plan_index_path = (
        args.plan_index if args.plan_index.is_absolute() else REPO_ROOT / args.plan_index
    )
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"refusing to overwrite non-empty output directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    index = load_json(plan_index_path)
    selected_ids = set(args.sample_id)
    samples = [
        item
        for item in index["samples"]
        if (args.partition is None or item["evaluation_partition"] == args.partition)
        and (not selected_ids or item["sample_id"] in selected_ids)
    ]
    if selected_ids - {item["sample_id"] for item in samples}:
        raise ValueError("unknown or out-of-partition sample requested")
    order = {item["sample_id"]: position for position, item in enumerate(samples)}
    records = manifest_source_records()
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = {
            executor.submit(
                run_sample, item, output_dir, records, args.timeout_seconds
            ): item
            for item in samples
        }
        for future in concurrent.futures.as_completed(futures):
            sample = futures[future]
            try:
                result = future.result()
            except Exception as error:  # pragma: no cover - persisted in run index
                result = {
                    **{
                        key: sample[key]
                        for key in (
                            "sample_id",
                            "case_id",
                            "source_cohort",
                            "evaluation_partition",
                        )
                    },
                    "status": "runner_error",
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            results.append(result)
            print(json.dumps({"sample_id": sample["sample_id"], "status": result["status"]}))
    results.sort(key=lambda item: order[item["sample_id"]])
    status_counts = Counter(item["status"] for item in results)
    run_index = {
        "schema_version": 1,
        "scope": "focus-free sharded project fact stores",
        "plan_index": rel(plan_index_path),
        "plan_index_sha256": sha256_file(plan_index_path),
        "dataset_manifest": rel(DATASET_MANIFEST),
        "dataset_manifest_sha256": sha256_file(DATASET_MANIFEST),
        "extractor": rel(EXTRACTOR),
        "extractor_sha256": sha256_file(EXTRACTOR),
        "selected_partition": args.partition,
        "sample_count": len(results),
        "status_counts": dict(sorted(status_counts.items())),
        "store_bytes": sum(
            item.get("catalog", {}).get("metrics", {}).get("store_bytes", 0)
            for item in results
        ),
        "samples": results,
    }
    index_path = output_dir / "run-index.json"
    write_json(index_path, run_index)
    print(rel(index_path))
    print(
        json.dumps(
            {
                "samples": len(results),
                "status_counts": run_index["status_counts"],
                "store_bytes": run_index["store_bytes"],
            },
            sort_keys=True,
        )
    )
    return int(any(item["status"] != "success" for item in results))


if __name__ == "__main__":
    raise SystemExit(main())
