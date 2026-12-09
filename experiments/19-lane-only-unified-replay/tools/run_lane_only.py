#!/usr/bin/env python3
"""Run the frozen target-scoped lane-v3 extractor across the unified plan index."""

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


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP19 = REPO_ROOT / "experiments/19-lane-only-unified-replay"
PLAN_INDEX = EXP19 / "config/plan-index-v1.json"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"
EXTRACTOR = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/tools/extract_infrastructure_retest.py"
)
MATERIALIZER = (
    REPO_ROOT
    / "experiments/16-gt-evidence-sufficiency-audit/tools/materialize_capsule_v2.py"
)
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


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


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


def environment(sample: dict[str, Any], plan: dict[str, Any]) -> tuple[dict[str, str], list[dict[str, str]]]:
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
                    "module": relative(module),
                    "soljson_sha256": sha256_file(soljson),
                }
            )
    return env, modules


def run_command(
    command: list[str], env: dict[str, str], timeout_seconds: int
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout_seconds,
        check=False,
    )


def run_sample(
    sample: dict[str, Any],
    output_dir: Path,
    records: dict[str, dict[str, Any]],
    timeout_seconds: int,
) -> dict[str, Any]:
    sample_dir = output_dir / sample["sample_id"]
    sample_dir.mkdir(parents=True, exist_ok=True)
    plan_path = REPO_ROOT / sample["plan"]
    if sha256_file(plan_path) != sample["plan_sha256"]:
        raise ValueError(f"active plan changed: {sample['sample_id']}")
    plan = load_json(plan_path)
    scope_bindings = validate_target_scopes(plan, records)
    env, compiler_modules = environment(sample, plan)
    facts_path = sample_dir / "facts.json"
    try:
        completed = run_command(
            [sys.executable, str(EXTRACTOR), "--plan", str(plan_path), "--output", str(facts_path)],
            env,
            timeout_seconds,
        )
    except subprocess.TimeoutExpired as error:
        completed = None
        failure = {
            "schema_version": 1,
            "sample_id": sample["sample_id"],
            "case_id": sample["case_id"],
            "status": "timeout",
            "timeout_seconds": timeout_seconds,
            "stdout": error.stdout or "",
            "stderr": error.stderr or "",
        }
    else:
        if completed.returncode == 0:
            failure = None
        else:
            failure = {
                "schema_version": 1,
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "status": "failed",
                "returncode": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
    if failure is not None:
        failure_path = sample_dir / "failure.json"
        write_json(failure_path, failure)
        return {
            **{key: sample[key] for key in ("sample_id", "case_id", "finding_id", "source_cohort")},
            "schema_version": 1,
            "status": failure["status"],
            "plan": sample["plan"],
            "plan_sha256": sample["plan_sha256"],
            "target_scope_bindings": scope_bindings,
            "failure": relative(failure_path),
            "failure_sha256": sha256_file(failure_path),
        }

    facts = load_json(facts_path)
    capsules: list[dict[str, Any]] = []
    for capsule_index, capsule in enumerate(facts["capsules"]):
        if not capsule["limits"].get("v3_lane_functions"):
            continue
        capsule_path = sample_dir / f"capsule-{capsule_index}-lane.json"
        materialized = run_command(
            [
                sys.executable,
                str(MATERIALIZER),
                "--facts",
                str(facts_path),
                "--capsule-index",
                str(capsule_index),
                "--output",
                str(capsule_path),
            ],
            env,
            timeout_seconds,
        )
        if materialized.returncode != 0:
            raise RuntimeError(materialized.stderr or materialized.stdout)
        payload = load_json(capsule_path)
        capsules.append(
            {
                "index": capsule_index,
                "kind": "lane",
                "path": relative(capsule_path),
                "sha256": sha256_file(capsule_path),
                "bytes": capsule_path.stat().st_size,
                "metrics": payload["metrics"],
            }
        )
    if not capsules:
        raise ValueError(f"no lane capsule emitted: {sample['sample_id']}")
    unresolved_by_kind: dict[str, int] = {}
    for item in facts["unresolved"]:
        kind = item["kind"]
        unresolved_by_kind[kind] = unresolved_by_kind.get(kind, 0) + 1
    return {
        **{key: sample[key] for key in ("sample_id", "case_id", "finding_id", "source_cohort")},
        "schema_version": 1,
        "status": "success",
        "plan": sample["plan"],
        "plan_sha256": sample["plan_sha256"],
        "target_scope_bindings": scope_bindings,
        "compiler_modules": compiler_modules,
        "facts": {
            "path": relative(facts_path),
            "sha256": sha256_file(facts_path),
            "bytes": facts_path.stat().st_size,
            "metrics": facts["metrics"],
        },
        "capsules": capsules,
        "unresolved_by_kind": dict(sorted(unresolved_by_kind.items())),
        "stdout": completed.stdout if completed is not None else "",
        "stderr": completed.stderr if completed is not None else "",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir", type=Path, default=EXP19 / "results/lane-only-v1"
    )
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout-seconds", type=int, default=900)
    parser.add_argument("--sample-id", action="append", default=[])
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.jobs < 1:
        raise ValueError("--jobs must be positive")
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"refusing to overwrite non-empty output directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    index = load_json(PLAN_INDEX)
    if sha256_file(DATASET_MANIFEST) != index["dataset_manifest_sha256"]:
        raise ValueError("dataset manifest differs from frozen plan index")
    if sha256_file(EXTRACTOR) != index["extractor_sha256"]:
        raise ValueError("extractor differs from frozen plan index")
    selected_ids = set(args.sample_id)
    samples = [
        item for item in index["samples"] if not selected_ids or item["sample_id"] in selected_ids
    ]
    if selected_ids - {item["sample_id"] for item in samples}:
        raise ValueError("unknown sample ID requested")
    order = {item["sample_id"]: position for position, item in enumerate(samples)}
    records = manifest_source_records()
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = {
            executor.submit(run_sample, sample, output_dir, records, args.timeout_seconds): sample
            for sample in samples
        }
        for future in concurrent.futures.as_completed(futures):
            sample = futures[future]
            try:
                result = future.result()
            except Exception as error:
                result = {
                    **{key: sample[key] for key in ("sample_id", "case_id", "finding_id", "source_cohort")},
                    "schema_version": 1,
                    "status": "runner_error",
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            results.append(result)
            print(
                json.dumps(
                    {
                        "position": len(results),
                        "total": len(samples),
                        "sample_id": sample["sample_id"],
                        "status": result["status"],
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
    results.sort(key=lambda item: order[item["sample_id"]])
    status_counts: dict[str, int] = {}
    for result in results:
        status = result["status"]
        status_counts[status] = status_counts.get(status, 0) + 1
    run_index = {
        "schema_version": 1,
        "scope": "frozen lane-v3 only; known focus; unified 117-case replay",
        "plan_index": relative(PLAN_INDEX),
        "plan_index_sha256": sha256_file(PLAN_INDEX),
        "dataset_manifest": relative(DATASET_MANIFEST),
        "dataset_manifest_sha256": sha256_file(DATASET_MANIFEST),
        "extractor": relative(EXTRACTOR),
        "extractor_sha256": sha256_file(EXTRACTOR),
        "materializer": relative(MATERIALIZER),
        "materializer_sha256": sha256_file(MATERIALIZER),
        "sample_count": len(results),
        "status_counts": dict(sorted(status_counts.items())),
        "samples": results,
    }
    run_path = output_dir / "run-index.json"
    write_json(run_path, run_index)
    print(json.dumps({"run_index": relative(run_path), "status_counts": status_counts}, sort_keys=True))
    return 0 if status_counts == {"success": len(results)} else 1


if __name__ == "__main__":
    raise SystemExit(main())

