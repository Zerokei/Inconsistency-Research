#!/usr/bin/env python3
"""Validate experiment-22 views, references, hashes, and information isolation."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, sha256_value, write_json
from query_on_demand_view import forbidden_fields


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
    variables = refs(view["variables"])
    errors: list[str] = []
    if view["entrypoint"]["function_ref"] not in functions:
        errors.append("entrypoint function is absent from frames")
    caller_ref = view["entrypoint"]["caller_principal_ref"]
    if caller_ref not in principals:
        errors.append("entrypoint caller principal is absent")
    else:
        caller = next(
            item
            for item in view["principal_candidates"]
            if item["variable_ref"] == caller_ref
        )
        if caller["expression"] != "msg.sender" or "entry_caller" not in caller["observed_roles"]:
            errors.append("entrypoint caller is not explicitly bound to msg.sender")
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
        parent = frame.get("parent_function_ref")
        if parent is not None and parent not in functions:
            errors.append(f"frame {frame['frame_id']} has missing parent")
    for relation in view["state_relations"]:
        if relation["variable_ref"] not in variables:
            errors.append(
                f"state relation variable is absent: {relation['variable_ref']}"
            )
        missing = (
            set(relation["selected_reader_function_refs"])
            | set(relation["selected_writer_function_refs"])
        ) - functions
        if missing:
            errors.append(f"state relation has missing functions: {sorted(missing)}")
    return errors


def main() -> int:
    args = parse_args()
    run_path = resolve(args.run_index)
    schema_path = resolve(args.schema)
    output_path = resolve(args.output)
    run = load_json(run_path)
    validator = Draft202012Validator(load_json(schema_path))
    failures: list[dict[str, Any]] = []
    checked = 0
    caller_complete = 0
    reference_closed = 0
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
            checked += 1
            view_path = repo_path(candidate["view"]["path"])
            state_path = repo_path(candidate["continuation"]["path"])
            view = load_json(view_path)
            state = load_json(state_path)
            schema_errors = [
                f"schema:{'.'.join(map(str, error.absolute_path))}:{error.message}"
                for error in sorted(validator.iter_errors(view), key=str)
            ]
            integrity_errors: list[str] = []
            if sha256_file(view_path) != candidate["view"]["sha256"]:
                integrity_errors.append("saved sha256 does not match view")
            if view_path.stat().st_size != candidate["view"]["bytes"]:
                integrity_errors.append("saved byte count does not match view")
            if sha256_file(state_path) != candidate["continuation"]["sha256"]:
                integrity_errors.append("saved sha256 does not match continuation")
            expected_token = sha256_value(state) if state["frontier"] else None
            if view["continuation"]["token"] != expected_token:
                integrity_errors.append("continuation token does not bind saved state")
            forbidden = [
                f"forbidden:{item}" for item in forbidden_fields(view, FORBIDDEN)
            ]
            source_errors = source_ref_errors(view)
            graph_errors = graph_ref_errors(view)
            reference_errors = source_errors + graph_errors
            if not reference_errors:
                reference_closed += 1
            caller_ref = view["entrypoint"]["caller_principal_ref"]
            if any(
                item["variable_ref"] == caller_ref
                and item["expression"] == "msg.sender"
                and "entry_caller" in item["observed_roles"]
                for item in view["principal_candidates"]
            ):
                caller_complete += 1
            errors = schema_errors + integrity_errors + forbidden + reference_errors
            if errors:
                failures.append(
                    {
                        "sample_id": sample["sample_id"],
                        "candidate_id": candidate["candidate_id"],
                        "path": candidate["view"]["path"],
                        "errors": errors,
                    }
                )
    output = {
        "schema_version": 1,
        "purpose": "schema, source/graph closure, continuation, caller, hash and isolation audit",
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "schema": rel(schema_path),
        "schema_sha256": sha256_file(schema_path),
        "checked_views": checked,
        "valid_views": checked - len([item for item in failures if "candidate_id" in item]),
        "entry_caller_complete_views": caller_complete,
        "reference_closed_views": reference_closed,
        "failure_count": len(failures),
        "failures": failures,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "checked_views": checked,
            "valid_views": output["valid_views"],
            "entry_caller_complete_views": caller_complete,
            "reference_closed_views": reference_closed,
            "failure_count": len(failures),
        }
    )
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
