#!/usr/bin/env python3
"""Run bounded control-path fact extraction for the 13-case development set."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--index",
        type=Path,
        default=Path("experiments/15-authorization-path-representation-v2/development/plan-index-v1.json"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("experiments/15-authorization-path-representation-v2/development/results/control-path-facts-v1"),
    )
    parser.add_argument("--solcjs-root", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout-seconds", type=int, default=600)
    return parser.parse_args()


def run_sample(
    *,
    repo_root: Path,
    experiment_dir: Path,
    sample: dict[str, Any],
    output_dir: Path,
    solcjs_root: Path,
    timeout_seconds: int,
) -> dict[str, Any]:
    sample_id = sample["sample_id"]
    sample_dir = output_dir / sample_id
    sample_dir.mkdir(parents=True, exist_ok=True)
    for generated in [sample_dir / "facts.json", sample_dir / "failure.json", *sample_dir.glob("capsule-*.json")]:
        if generated.is_file():
            generated.unlink()
    plan_path = experiment_dir / sample["plan"]
    plan = load_json(plan_path)
    environment = os.environ.copy()
    compiler_modules: list[dict[str, str]] = []
    for unit in plan["compilation_units"]:
        version = unit["compiler_version"]
        module_path = solcjs_root / "node_modules" / ("solc-" + version.replace(".", "-"))
        package_path = module_path / "package.json"
        soljson_path = module_path / "soljson.js"
        if not package_path.exists() or not soljson_path.exists():
            raise FileNotFoundError(f"missing exact solc-js module for {version}: {module_path}")
        package = load_json(package_path)
        environment[unit["solcjs_module_env"]] = str(module_path)
        compiler_modules.append(
            {
                "version": version,
                "package_version": package["version"],
                "soljson_sha256": sha256_file(soljson_path),
            }
        )

    facts_path = sample_dir / "facts.json"
    extractor = experiment_dir / "tools/extract_control_path_facts.py"
    command = [
        sys.executable,
        str(extractor),
        "--plan",
        str(plan_path),
        "--output",
        str(facts_path),
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=repo_root,
            env=environment,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        failure = {
            "schema_version": 1,
            "sample_id": sample_id,
            "case_id": sample["case_id"],
            "status": "timeout",
            "plan": sample["plan"],
            "plan_sha256": sample["plan_sha256"],
            "timeout_seconds": timeout_seconds,
            "stdout": error.stdout or "",
            "stderr": error.stderr or "",
        }
        failure_path = sample_dir / "failure.json"
        failure_path.write_bytes(canonical_bytes(failure))
        return {**failure, "failure_sha256": sha256_file(failure_path)}

    if completed.returncode != 0:
        failure = {
            "schema_version": 1,
            "sample_id": sample_id,
            "case_id": sample["case_id"],
            "status": "failed",
            "plan": sample["plan"],
            "plan_sha256": sample["plan_sha256"],
            "returncode": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
        failure_path = sample_dir / "failure.json"
        failure_path.write_bytes(canonical_bytes(failure))
        return {**failure, "failure_sha256": sha256_file(failure_path)}

    facts = load_json(facts_path)
    capsule_records: list[dict[str, Any]] = []
    materializer = experiment_dir / "tools/materialize_capsule.py"
    for capsule_index, _ in enumerate(facts["capsules"]):
        capsule_path = sample_dir / f"capsule-{capsule_index}.json"
        capsule_command = [
            sys.executable,
            str(materializer),
            "--facts",
            str(facts_path),
            "--capsule-index",
            str(capsule_index),
            "--output",
            str(capsule_path),
        ]
        materialized = subprocess.run(
            capsule_command,
            cwd=repo_root,
            env=environment,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
        if materialized.returncode != 0:
            raise RuntimeError(
                f"capsule materialization failed for {sample_id}/{capsule_index}: {materialized.stderr}"
            )
        capsule = load_json(capsule_path)
        capsule_records.append(
            {
                "index": capsule_index,
                "path": relative(capsule_path, repo_root),
                "sha256": sha256_file(capsule_path),
                "bytes": capsule_path.stat().st_size,
                "metrics": capsule["metrics"],
            }
        )

    unresolved_by_kind: dict[str, int] = {}
    for unresolved in facts["unresolved"]:
        kind = unresolved["kind"]
        unresolved_by_kind[kind] = unresolved_by_kind.get(kind, 0) + 1
    return {
        "schema_version": 1,
        "sample_id": sample_id,
        "case_id": sample["case_id"],
        "status": "success",
        "plan": sample["plan"],
        "plan_sha256": sample["plan_sha256"],
        "compiler_modules": sorted(compiler_modules, key=lambda item: item["version"]),
        "facts": {
            "path": relative(facts_path, repo_root),
            "sha256": sha256_file(facts_path),
            "bytes": facts_path.stat().st_size,
            "metrics": facts["metrics"],
        },
        "capsules": capsule_records,
        "unresolved_by_kind": dict(sorted(unresolved_by_kind.items())),
    }


def main() -> int:
    args = parse_args()
    if args.jobs < 1:
        raise ValueError("--jobs must be positive")
    repo_root = args.repo_root.resolve()
    index_path = args.index if args.index.is_absolute() else repo_root / args.index
    index = load_json(index_path)
    experiment_dir = index_path.parents[1]
    output_dir = args.output_dir if args.output_dir.is_absolute() else repo_root / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    solcjs_root = args.solcjs_root.resolve()

    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = {
            executor.submit(
                run_sample,
                repo_root=repo_root,
                experiment_dir=experiment_dir,
                sample=sample,
                output_dir=output_dir,
                solcjs_root=solcjs_root,
                timeout_seconds=args.timeout_seconds,
            ): sample["sample_id"]
            for sample in index["samples"]
        }
        for future in concurrent.futures.as_completed(futures):
            sample_id = futures[future]
            try:
                result = future.result()
            except Exception as error:  # keep all cases represented in the index
                result = {
                    "schema_version": 1,
                    "sample_id": sample_id,
                    "case_id": next(
                        sample["case_id"] for sample in index["samples"] if sample["sample_id"] == sample_id
                    ),
                    "status": "runner_error",
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            results.append(result)
            print(json.dumps({"sample_id": sample_id, "status": result["status"]}, sort_keys=True), flush=True)

    ordered = sorted(results, key=lambda item: int(item["sample_id"].split("-")[1]))
    status_counts: dict[str, int] = {}
    for result in ordered:
        status_counts[result["status"]] = status_counts.get(result["status"], 0) + 1
    run_index = {
        "schema_version": 1,
        "plan_index": relative(index_path, repo_root),
        "plan_index_sha256": sha256_file(index_path),
        "sample_count": len(ordered),
        "status_counts": dict(sorted(status_counts.items())),
        "samples": ordered,
    }
    run_index_path = output_dir / "run-index.json"
    run_index_path.write_bytes(canonical_bytes(run_index))
    print(json.dumps({"run_index": str(run_index_path), "status_counts": status_counts}, sort_keys=True))
    return 0 if status_counts == {"success": len(ordered)} else 1


if __name__ == "__main__":
    raise SystemExit(main())
