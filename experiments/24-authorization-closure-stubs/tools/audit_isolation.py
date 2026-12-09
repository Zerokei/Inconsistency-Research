#!/usr/bin/env python3
"""Audit production code and saved outputs for evaluation-data leakage."""

from __future__ import annotations

import argparse
import ast
from pathlib import Path
import re
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


PRODUCTION_FILES = (
    EXP_DIR / "tools/closure_stubs.py",
    EXP_DIR / "tools/run_development.py",
    EXP_DIR / "tools/expand_stub.py",
)
FORBIDDEN_SUBSCRIPT_KEYS = {
    "evaluation_facts",
    "focus_function_ref",
    "entrypoint_refs",
    "known_focus",
    "oracle",
    "expected_authorization",
    "finding",
    "category",
}
FORBIDDEN_OUTPUT_KEYS = {
    "evaluation_facts",
    "focus_function_ref",
    "entrypoint_refs",
    "oracle",
    "expected_authorization",
    "finding",
    "category",
}
FUNCTION_REF_LITERAL = re.compile(r"fn-[0-9a-f]{20}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def absolute(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def subscript_keys(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    keys: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Subscript):
            continue
        slice_node = node.slice
        if isinstance(slice_node, ast.Constant) and isinstance(slice_node.value, str):
            keys.add(slice_node.value)
    return keys


def walk_keys(value: Any) -> set[str]:
    output: set[str] = set()
    if isinstance(value, dict):
        output.update(str(key) for key in value)
        for item in value.values():
            output.update(walk_keys(item))
    elif isinstance(value, list):
        for item in value:
            output.update(walk_keys(item))
    return output


def main() -> int:
    args = parse_args()
    run_path = absolute(args.run_index)
    output_path = absolute(args.output)
    run = load_json(run_path)
    code_checks = []
    violations: list[str] = []
    for path in PRODUCTION_FILES:
        text = path.read_text(encoding="utf-8")
        keys = subscript_keys(path)
        forbidden_keys = sorted(keys & FORBIDDEN_SUBSCRIPT_KEYS)
        function_literals = sorted(set(FUNCTION_REF_LITERAL.findall(text)))
        code_checks.append(
            {
                "path": rel(path),
                "sha256": sha256_file(path),
                "forbidden_subscript_keys": forbidden_keys,
                "hard_coded_function_refs": function_literals,
            }
        )
        violations.extend(f"{rel(path)}:subscript:{item}" for item in forbidden_keys)
        violations.extend(
            f"{rel(path)}:function_literal:{item}" for item in function_literals
        )

    output_checks = []
    for row in run["samples"]:
        if row["status"] != "success":
            continue
        path = repo_path(row["output"]["path"])
        payload = load_json(path)
        keys = walk_keys(payload)
        forbidden_keys = sorted(keys & FORBIDDEN_OUTPUT_KEYS)
        isolation = payload.get("production_isolation", {})
        false_flags = {
            key: isolation.get(key)
            for key in (
                "reads_gt",
                "reads_reports",
                "reads_fixed",
                "reads_categories",
                "reads_known_focus",
                "reads_evaluation_facts",
            )
        }
        flags_valid = all(value is False for value in false_flags.values())
        output_checks.append(
            {
                "sample_id": row["sample_id"],
                "path": rel(path),
                "sha256": sha256_file(path),
                "forbidden_output_keys": forbidden_keys,
                "isolation_flags": false_flags,
                "isolation_flags_valid": flags_valid,
            }
        )
        violations.extend(
            f"{row['sample_id']}:output_key:{item}" for item in forbidden_keys
        )
        if not flags_valid:
            violations.append(f"{row['sample_id']}:invalid_isolation_flags")

    audit = {
        "schema_version": 1,
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "production_code_checks": code_checks,
        "production_output_checks": output_checks,
        "violation_count": len(violations),
        "violations": violations,
        "passed": not violations,
    }
    write_json(output_path, audit)
    print(rel(output_path))
    print({"passed": audit["passed"], "violations": len(violations)})
    return int(bool(violations))


if __name__ == "__main__":
    raise SystemExit(main())
