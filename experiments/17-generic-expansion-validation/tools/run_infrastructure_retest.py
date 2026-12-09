#!/usr/bin/env python3
"""Run the four-case infrastructure retest without overwriting frozen runs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
PLAN_INDEX = EXP_DIR / "plans/infrastructure-retest-plan-index-v1.json"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"
EXTRACTOR = EXP_DIR / "tools/extract_infrastructure_retest.py"
MATERIALIZER = (
    REPO_ROOT
    / "experiments/16-gt-evidence-sufficiency-audit/tools/materialize_capsule_v2.py"
)
COMPILER_ROOT = EXP_DIR / "environment/solcjs/node_modules"
EXACT_081 = EXP_DIR / "environment/solcjs-exact/0.8.1"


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


def compiler_module(version: str) -> Path:
    if version == "0.8.1":
        return EXACT_081
    return COMPILER_ROOT / ("solc-" + version.replace(".", "-"))


def run_command(command: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def manifest_source_records() -> dict[str, dict[str, Any]]:
    manifest = load_json(DATASET_MANIFEST)
    result: dict[str, dict[str, Any]] = {}
    for case in manifest["cases"]:
        for source in case.get("source_files", []):
            result[source["path"]] = source
    return result


def validate_target_scopes(plan: dict[str, Any], records: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    for unit in plan["compilation_units"]:
        scoped = []
        for path in unit["target_source_paths"]:
            if path not in records:
                raise ValueError(f"unregistered target source: {path}")
            role = records[path].get("target_scope")
            resolved.append(
                {
                    "unit_id": unit["unit_id"],
                    "source_path": path,
                    "target_scope": role,
                }
            )
            if role is not None:
                scoped.append((path, role))
        if len(scoped) > 1:
            raise ValueError(f"{unit['unit_id']}: multiple scoped flattened sources are unsupported")
        if scoped:
            path, role = scoped[0]
            if unit.get("target_scope_source_path") != path or unit.get("target_scope") != role:
                raise ValueError(f"{unit['unit_id']}: registered target scope was not passed exactly")
        elif unit.get("target_scope") is not None or unit.get("target_scope_source_path") is not None:
            raise ValueError(f"{unit['unit_id']}: plan invents a target scope")
    return resolved


def environment(plan: dict[str, Any]) -> dict[str, str]:
    env = dict(os.environ)
    analysis_bin = str(Path(sys.executable).parent)
    env["VIRTUAL_ENV"] = sys.prefix
    env["PATH"] = os.pathsep.join(
        [analysis_bin, str(EXP_DIR / "tools"), env.get("PATH", "")]
    )
    for unit in plan["compilation_units"]:
        module = compiler_module(unit["compiler_version"])
        if not (module / "soljson.js").is_file():
            raise FileNotFoundError(f"missing compiler module: {module}")
        env[unit["solcjs_module_env"]] = str(module)
    return env


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=EXP_DIR / "results/infrastructure-retest-v1",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"refusing to overwrite non-empty retest directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    index = load_json(PLAN_INDEX)
    if sha256_file(DATASET_MANIFEST) != index["current_dataset_manifest_sha256"]:
        raise ValueError("current dataset manifest differs from the prepared retest")
    if sha256_file(EXTRACTOR) != index["extractor_sha256"]:
        raise ValueError("retest extractor differs from the prepared plan index")
    records = manifest_source_records()
    samples: list[dict[str, Any]] = []
    status_counts: dict[str, int] = {}

    for position, selected in enumerate(index["samples"], start=1):
        sample_dir = output_dir / selected["sample_id"]
        sample_dir.mkdir(parents=True, exist_ok=True)
        plan_path = REPO_ROOT / selected["active_plan"]
        if sha256_file(plan_path) != selected["active_plan_sha256"]:
            raise ValueError(f"active plan hash differs: {selected['sample_id']}")
        plan = load_json(plan_path)
        scope_bindings = validate_target_scopes(plan, records)
        env = environment(plan)
        facts_path = sample_dir / "facts.json"
        completed = run_command(
            [sys.executable, str(EXTRACTOR), "--plan", str(plan_path), "--output", str(facts_path)],
            env,
        )
        if completed.returncode != 0:
            failure = {
                "schema_version": 1,
                "sample_id": selected["sample_id"],
                "case_id": selected["case_id"],
                "returncode": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
            failure_path = sample_dir / "failure.json"
            write_json(failure_path, failure)
            result = {
                "schema_version": 1,
                "sample_id": selected["sample_id"],
                "case_id": selected["case_id"],
                "finding_id": selected["finding_id"],
                "status": "failed",
                "plan": selected["active_plan"],
                "plan_sha256": selected["active_plan_sha256"],
                "target_scope_bindings": scope_bindings,
                "failure": str(failure_path.relative_to(REPO_ROOT)),
                "failure_sha256": sha256_file(failure_path),
                "returncode": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        else:
            facts = load_json(facts_path)
            capsules: list[dict[str, Any]] = []
            for capsule_index, capsule in enumerate(facts["capsules"]):
                kind = "lane" if capsule["limits"].get("v3_lane_functions") else "baseline"
                capsule_path = sample_dir / f"capsule-{capsule_index}-{kind}.json"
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
                )
                if materialized.returncode != 0:
                    raise RuntimeError(materialized.stderr or materialized.stdout)
                payload = load_json(capsule_path)
                capsules.append(
                    {
                        "index": capsule_index,
                        "kind": kind,
                        "path": str(capsule_path.relative_to(REPO_ROOT)),
                        "sha256": sha256_file(capsule_path),
                        "bytes": capsule_path.stat().st_size,
                        "metrics": payload["metrics"],
                    }
                )
            compiler_modules = [
                {
                    "unit_id": unit["unit_id"],
                    "version": unit["compiler_version"],
                    "long_version": unit["compiler_long_version"],
                    "soljson_sha256": unit["compiler_module_sha256"],
                }
                for unit in facts["compilation_units"]
            ]
            result = {
                "schema_version": 1,
                "sample_id": selected["sample_id"],
                "case_id": selected["case_id"],
                "finding_id": selected["finding_id"],
                "status": "success",
                "plan": selected["active_plan"],
                "plan_sha256": selected["active_plan_sha256"],
                "target_scope_bindings": scope_bindings,
                "compiler_modules": compiler_modules,
                "facts": {
                    "path": str(facts_path.relative_to(REPO_ROOT)),
                    "sha256": sha256_file(facts_path),
                    "bytes": facts_path.stat().st_size,
                    "metrics": facts["metrics"],
                },
                "capsules": capsules,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        samples.append(result)
        status_counts[result["status"]] = status_counts.get(result["status"], 0) + 1
        print(
            json.dumps(
                {
                    "position": position,
                    "total": len(index["samples"]),
                    "sample_id": selected["sample_id"],
                    "status": result["status"],
                },
                sort_keys=True,
            ),
            flush=True,
        )

    run_index = {
        "schema_version": 1,
        "scope": "four-case infrastructure retest; historical experiment-17 results unchanged",
        "plan_index": str(PLAN_INDEX.relative_to(REPO_ROOT)),
        "plan_index_sha256": sha256_file(PLAN_INDEX),
        "dataset_manifest": str(DATASET_MANIFEST.relative_to(REPO_ROOT)),
        "dataset_manifest_sha256": sha256_file(DATASET_MANIFEST),
        "compiler_provenance": index["compiler_provenance"],
        "compiler_provenance_sha256": index["compiler_provenance_sha256"],
        "extractor": str(EXTRACTOR.relative_to(REPO_ROOT)),
        "extractor_sha256": sha256_file(EXTRACTOR),
        "materializer": str(MATERIALIZER.relative_to(REPO_ROOT)),
        "materializer_sha256": sha256_file(MATERIALIZER),
        "sample_count": len(samples),
        "status_counts": dict(sorted(status_counts.items())),
        "samples": samples,
    }
    write_json(output_dir / "run-index.json", run_index)
    print(json.dumps({"samples": len(samples), "status_counts": status_counts}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
