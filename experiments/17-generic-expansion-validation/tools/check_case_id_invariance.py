#!/usr/bin/env python3
"""Metamorphic check that changing case_id cannot change extracted facts."""

from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
PYTHON = Path("/private/tmp/exp15-control-path-venv/bin/python")
EXTRACTOR = EXP_DIR / "tools/extract_with_location_focus_v2.py"
SOLC_ROOT = EXP_DIR / "environment/solcjs/node_modules"
SAMPLES = ("sample-001", "sample-054", "sample-068")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def normalize(payload: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(payload)
    result.pop("case_id", None)
    result.get("provenance", {}).pop("plan_sha256", None)
    result.get("metrics", {}).pop("serialized_bytes", None)
    return result


def main() -> int:
    if not PYTHON.is_file():
        raise FileNotFoundError(PYTHON)
    index = load_json(EXP_DIR / "plans/plan-index-v1.json")
    by_sample = {item["sample_id"]: item for item in index["samples"]}
    run = load_json(EXP_DIR / "results/registry-remainder-v2/run-index.json")
    run_by_sample = {item["sample_id"]: item for item in run["samples"]}
    records: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="exp17-invariance-") as temp:
        temp_dir = Path(temp)
        for sample_id in SAMPLES:
            item = by_sample[sample_id]
            plan = load_json(EXP_DIR / item["plan"])
            anonymous = copy.deepcopy(plan)
            anonymous["case_id"] = "anonymous-case"
            anonymous_path = temp_dir / f"{sample_id}-anonymous-plan.json"
            anonymous_path.write_text(json.dumps(anonymous, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            output_path = temp_dir / f"{sample_id}-facts.json"
            environment = os.environ.copy()
            environment["VIRTUAL_ENV"] = str(PYTHON.parent.parent)
            for unit in anonymous["compilation_units"]:
                version = unit["compiler_version"]
                environment[unit["solcjs_module_env"]] = str(
                    SOLC_ROOT / ("solc-" + version.replace(".", "-"))
                )
            completed = subprocess.run(
                [
                    str(PYTHON),
                    str(EXTRACTOR),
                    "--plan",
                    str(anonymous_path),
                    "--output",
                    str(output_path),
                ],
                cwd=REPO_ROOT,
                env=environment,
                text=True,
                capture_output=True,
                check=False,
                timeout=900,
            )
            if completed.returncode != 0:
                records.append(
                    {
                        "sample_id": sample_id,
                        "case_id": item["case_id"],
                        "passed": False,
                        "error": completed.stderr,
                    }
                )
                continue
            original = load_json(REPO_ROOT / run_by_sample[sample_id]["facts"]["path"])
            changed = load_json(output_path)
            original_normalized = normalize(original)
            changed_normalized = normalize(changed)
            records.append(
                {
                    "sample_id": sample_id,
                    "case_id": item["case_id"],
                    "anonymous_case_id": "anonymous-case",
                    "original_normalized_sha256": digest(original_normalized),
                    "anonymous_normalized_sha256": digest(changed_normalized),
                    "passed": original_normalized == changed_normalized,
                }
            )
    output = {
        "schema_version": 1,
        "status": "passed" if all(item["passed"] for item in records) else "failed",
        "normalization": ["case_id", "provenance.plan_sha256", "metrics.serialized_bytes"],
        "samples": records,
    }
    path = EXP_DIR / "evaluation/case-id-invariance-v1.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": output["status"], "samples": len(records)}, sort_keys=True))
    return 0 if output["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
