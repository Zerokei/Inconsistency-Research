#!/usr/bin/env python3
"""Run the v2+lane extractor and materialize every capsule deterministically."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/18-evidence-lane-expansion"
PLAN_INDEX = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/plans/plan-index-v1.json"
)
PYTHON = Path("/private/tmp/exp15-control-path-venv/bin/python")
VIRTUAL_ENV = Path("/private/tmp/exp15-control-path-venv")
NODE_BIN = Path("/Users/chritch/.nvm/versions/node/v18.20.4/bin")
EXP17_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
COMPILER_ROOT = EXP17_DIR / "environment/solcjs/node_modules"
EXTRACTOR = EXP_DIR / "tools/extract_evidence_lanes_v1.py"
MATERIALIZER = (
    REPO_ROOT
    / "experiments/16-gt-evidence-sufficiency-audit/tools/materialize_capsule_v2.py"
)
DEVELOPMENT = EXP_DIR / "config/development-cases-v1.json"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def compiler_alias(version: str) -> Path:
    return COMPILER_ROOT / ("solc-" + version.replace(".", "-"))


def environment(plan: dict[str, Any]) -> tuple[dict[str, str], list[dict[str, str]]]:
    env = dict(os.environ)
    env["VIRTUAL_ENV"] = str(VIRTUAL_ENV)
    env["PATH"] = os.pathsep.join(
        [
            str(VIRTUAL_ENV / "bin"),
            str(NODE_BIN),
            str(EXP17_DIR / "tools"),
            "/usr/bin",
            "/bin",
            "/usr/sbin",
            "/sbin",
        ]
    )
    compilers: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for unit in plan["compilation_units"]:
        version = unit["compiler_version"]
        variable = unit["solcjs_module_env"]
        module = compiler_alias(version)
        env[variable] = str(module)
        key = (version, variable)
        if key not in seen:
            seen.add(key)
            compilers.append(
                {"version": version, "environment": variable, "module": str(module.relative_to(REPO_ROOT))}
            )
    return env, compilers


def run_command(command: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--development-only", action="store_true")
    parser.add_argument("--sample-id", action="append", default=[])
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not PYTHON.is_file():
        raise FileNotFoundError(PYTHON)
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    index = load_json(PLAN_INDEX)
    selected_ids = set(args.sample_id)
    if args.development_only:
        selected_ids.update(item["sample_id"] for item in load_json(DEVELOPMENT)["samples"])
    samples = [item for item in index["samples"] if not selected_ids or item["sample_id"] in selected_ids]
    records: list[dict[str, Any]] = []
    status_counts: dict[str, int] = {}
    for position, sample in enumerate(samples, start=1):
        sample_dir = output_dir / sample["sample_id"]
        sample_dir.mkdir(parents=True, exist_ok=True)
        plan_path = EXP17_DIR / sample["plan"]
        plan = load_json(plan_path)
        env, compilers = environment(plan)
        facts_path = sample_dir / "facts.json"
        completed = run_command(
            [str(PYTHON), str(EXTRACTOR), "--plan", str(plan_path), "--output", str(facts_path)],
            env,
        )
        if completed.returncode != 0:
            failure = {
                "schema_version": 1,
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "returncode": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
            failure_path = sample_dir / "failure.json"
            write_json(failure_path, failure)
            record = {
                "schema_version": 1,
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "status": "failed",
                "plan": str(plan_path.relative_to(REPO_ROOT)),
                "plan_sha256": sha256_file(plan_path),
                "failure": str(failure_path.relative_to(REPO_ROOT)),
                "failure_sha256": sha256_file(failure_path),
                "returncode": completed.returncode,
                "stderr": completed.stderr,
                "stdout": completed.stdout,
            }
        else:
            facts = load_json(facts_path)
            capsules: list[dict[str, Any]] = []
            for capsule_index, capsule in enumerate(facts["capsules"]):
                kind = "lane" if capsule["limits"].get("v3_lane_functions") else "baseline"
                capsule_path = sample_dir / f"capsule-{capsule_index}-{kind}.json"
                materialized = run_command(
                    [
                        str(PYTHON),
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
            record = {
                "schema_version": 1,
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "status": "success",
                "plan": str(plan_path.relative_to(REPO_ROOT)),
                "plan_sha256": sha256_file(plan_path),
                "compiler_modules": compilers,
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
        records.append(record)
        status_counts[record["status"]] = status_counts.get(record["status"], 0) + 1
        print(
            json.dumps(
                {
                    "position": position,
                    "total": len(samples),
                    "sample_id": sample["sample_id"],
                    "status": record["status"],
                },
                sort_keys=True,
            ),
            flush=True,
        )
    run_index = {
        "schema_version": 1,
        "plan_index": str(PLAN_INDEX.relative_to(REPO_ROOT)),
        "plan_index_sha256": sha256_file(PLAN_INDEX),
        "extractor": str(EXTRACTOR.relative_to(REPO_ROOT)),
        "extractor_sha256": sha256_file(EXTRACTOR),
        "config": str((EXP_DIR / "config/evidence-lanes-v1.json").relative_to(REPO_ROOT)),
        "config_sha256": sha256_file(EXP_DIR / "config/evidence-lanes-v1.json"),
        "materializer": str(MATERIALIZER.relative_to(REPO_ROOT)),
        "materializer_sha256": sha256_file(MATERIALIZER),
        "sample_count": len(records),
        "status_counts": dict(sorted(status_counts.items())),
        "samples": records,
    }
    write_json(output_dir / "run-index.json", run_index)
    print(json.dumps({"samples": len(records), "status_counts": status_counts}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
