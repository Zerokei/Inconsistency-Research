#!/usr/bin/env python3
"""Validate experiment-21 views against the frozen schema and reference rules."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json
from run_path_fact_views import forbidden_fields


FORBIDDEN = {
    "expected_authorization",
    "observed_authorization",
    "violation",
    "direction",
    "severity",
    "vulnerability",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--schema", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def refs(records: Iterable[dict[str, Any]], key: str = "id") -> set[str]:
    return {item[key] for item in records}


def source_ref_errors(view: dict[str, Any]) -> list[str]:
    source_ids = refs(view["sources"])
    errors: list[str] = []
    collections: list[tuple[str, Iterable[dict[str, Any]]]] = [
        ("candidate", [view["candidate"]]),
        ("entrypoint", [view["entrypoint"]]),
        ("principal_candidates", view["principal_candidates"]),
        ("protected_object_candidates", view["protected_object_candidates"]),
        ("guards", view["guards"]),
        ("effects", view["effects"]),
        ("frames", view["execution_graph"]["frames"]),
        ("call_edges", view["execution_graph"]["call_edges"]),
        ("data_edges", view["data_edges"]),
        ("lifecycle_facts", view["lifecycle_facts"]),
        ("variables", view["variables"]),
        ("unresolved", view["unresolved"]),
    ]
    for collection, records in collections:
        for index, record in enumerate(records):
            source_ref = record.get("source_ref")
            if source_ref is not None and source_ref.get("source_id") not in source_ids:
                errors.append(f"{collection}[{index}].source_ref is not closed")
    return errors


def graph_ref_errors(view: dict[str, Any]) -> list[str]:
    principals = refs(view["principal_candidates"], "variable_ref")
    guards = refs(view["guards"])
    effects = refs(view["effects"])
    calls = refs(view["execution_graph"]["call_edges"])
    functions = refs(view["execution_graph"]["frames"], "function_ref")
    errors: list[str] = []
    if view["entrypoint"]["function_ref"] not in functions:
        errors.append("entrypoint function is absent from frames")
    if view["entrypoint"]["caller_principal_ref"] not in principals:
        errors.append("entrypoint caller principal is absent")
    for frame in view["execution_graph"]["frames"]:
        for key, known in (
            ("guard_refs", guards),
            ("effect_refs", effects),
            ("incoming_call_refs", calls),
            ("outgoing_call_refs", calls),
        ):
            missing = set(frame[key]) - known
            if missing:
                errors.append(
                    f"frame {frame['frame_id']} has missing {key}: {sorted(missing)}"
                )
    return errors


def main() -> int:
    args = parse_args()
    run_path = resolve(args.run_index)
    schema_path = resolve(args.schema)
    output_path = resolve(args.output)
    run = load_json(run_path)
    schema = load_json(schema_path)
    validator = Draft202012Validator(schema)
    failures: list[dict[str, Any]] = []
    checked = 0
    for sample in run["samples"]:
        if sample["status"] != "success":
            failures.append(
                {
                    "sample_id": sample["sample_id"],
                    "kind": "sample_status",
                    "error": sample.get("error", sample["status"]),
                }
            )
            continue
        for candidate in sample["candidates"]:
            for tier, record in candidate["tiers"].items():
                checked += 1
                path = repo_path(record["path"])
                view = load_json(path)
                errors = [
                    f"schema:{'.'.join(map(str, error.absolute_path))}:{error.message}"
                    for error in sorted(validator.iter_errors(view), key=str)
                ]
                if sha256_file(path) != record["sha256"]:
                    errors.append("saved sha256 does not match view")
                if path.stat().st_size != record["bytes"]:
                    errors.append("saved byte count does not match view")
                errors.extend(
                    f"forbidden:{item}" for item in forbidden_fields(view, FORBIDDEN)
                )
                errors.extend(source_ref_errors(view))
                errors.extend(graph_ref_errors(view))
                if errors:
                    failures.append(
                        {
                            "sample_id": sample["sample_id"],
                            "candidate_id": candidate["candidate_id"],
                            "tier": tier,
                            "path": record["path"],
                            "errors": errors,
                        }
                    )
    output = {
        "schema_version": 1,
        "purpose": "schema, source-reference, graph-reference, hash and information-isolation audit",
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "schema": rel(schema_path),
        "schema_sha256": sha256_file(schema_path),
        "checked_views": checked,
        "valid_views": checked - len(failures),
        "failure_count": len(failures),
        "failures": failures,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "checked_views": checked,
            "valid_views": output["valid_views"],
            "failure_count": len(failures),
        }
    )
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
