#!/usr/bin/env python3
"""Audit whether each closure contains a complete relation-level source witness."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import build_closure as v1
from common30 import EXP_DIR, load_json, rel, repo_path, sha256_bytes, sha256_file, write_json


REQUIREMENTS = EXP_DIR / "evaluation/requirements-v1.json"
OUTPUT = EXP_DIR / "evaluation/evidence-v1.json"
VERSIONS = {
    "v1": EXP_DIR / "results/closures-v1/index.json",
    "v2": EXP_DIR / "results/closures-v2/index.json",
    "v3": EXP_DIR / "results/closures-v3/index.json",
}


def contexts() -> dict[str, Any]:
    config = v1.load_config()
    return {ctx.sample_id: ctx for ctx in v1.load_contexts(config)}


def validate_source_unit(ctx: Any, unit: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    source_ref = unit.get("source_ref", {})
    source_id = source_ref.get("source_id")
    if source_id not in ctx.project.source_bytes:
        return ["source_id_not_registered"]
    payload = ctx.project.source_bytes[source_id]
    record = ctx.project.source_records[source_id]
    if sha256_bytes(payload) != unit.get("source_sha256"):
        errors.append("registered_source_sha256_mismatch")
    if record.get("sha256") != unit.get("source_sha256"):
        errors.append("catalog_source_sha256_mismatch")
    start = int(source_ref.get("start", -1))
    length = int(source_ref.get("length", -1))
    if start < 0 or length < 0:
        errors.append("invalid_source_slice")
        return errors
    try:
        text = payload[start : start + length].decode("utf-8")
    except UnicodeDecodeError:
        errors.append("source_slice_not_utf8")
        return errors
    if text != unit.get("source_text"):
        errors.append("source_slice_text_mismatch")
    if sha256_bytes(text.encode("utf-8")) != unit.get("text_sha256"):
        errors.append("source_slice_sha256_mismatch")
    return errors


def audit_relation(
    requirement: dict[str, Any], task: dict[str, Any], ctx: Any
) -> dict[str, Any]:
    units_by_name: dict[str, list[dict[str, Any]]] = {}
    source_reference_errors: list[dict[str, Any]] = []
    for unit in task.get("source_units", []):
        units_by_name.setdefault(unit["canonical_name"], []).append(unit)
        errors = validate_source_unit(ctx, unit)
        if errors:
            source_reference_errors.append(
                {"source_unit_ref": unit.get("source_unit_ref"), "errors": errors}
            )

    entries = {item["canonical_name"] for item in task.get("entrypoints", [])}
    missing_entries = sorted(set(requirement["required_entrypoints"]) - entries)
    unit_results = []
    matched_keys: dict[str, str] = {}
    for expected in requirement["required_units"]:
        candidates = units_by_name.get(expected["canonical_name"], [])
        best: dict[str, Any] | None = None
        for unit in candidates:
            text = unit.get("source_text", "")
            roles = set(unit.get("roles", []))
            missing_markers = [
                marker for marker in expected.get("markers_all", []) if marker not in text
            ]
            present_forbidden = [
                marker for marker in expected.get("markers_absent", []) if marker in text
            ]
            roles_any = set(expected.get("roles_any", []))
            role_match = not roles_any or bool(roles_any & roles)
            result = {
                "key": expected["key"],
                "canonical_name": expected["canonical_name"],
                "source_unit_ref": unit.get("source_unit_ref"),
                "missing_markers": missing_markers,
                "present_forbidden_markers": present_forbidden,
                "roles_any": sorted(roles_any),
                "observed_roles": sorted(roles),
                "role_match": role_match,
                "complete": not missing_markers and not present_forbidden and role_match,
            }
            if best is None or (result["complete"], -len(missing_markers)) > (
                best["complete"],
                -len(best["missing_markers"]),
            ):
                best = result
        if best is None:
            best = {
                "key": expected["key"],
                "canonical_name": expected["canonical_name"],
                "source_unit_ref": None,
                "missing_markers": expected.get("markers_all", []),
                "present_forbidden_markers": [],
                "roles_any": expected.get("roles_any", []),
                "observed_roles": [],
                "role_match": False,
                "complete": False,
            }
        if best["complete"]:
            matched_keys[expected["key"]] = best["source_unit_ref"]
        unit_results.append(best)

    relation_results = []
    for relation in requirement["required_relations"]:
        source = matched_keys.get(relation["from"])
        target = matched_keys.get(relation["to"])
        relation_results.append(
            {
                **relation,
                "from_source_unit_ref": source,
                "to_source_unit_ref": target,
                "same_task": source is not None and target is not None,
            }
        )
    complete = (
        not missing_entries
        and not source_reference_errors
        and all(item["complete"] for item in unit_results)
        and all(item["same_task"] for item in relation_results)
    )
    return {
        "relation_id": requirement["relation_id"],
        "sample_id": requirement["sample_id"],
        "case_id": requirement["case_id"],
        "protocol": requirement["protocol"],
        "task_id": task["task_id"],
        "complete": complete,
        "missing_entrypoints": missing_entries,
        "unit_results": unit_results,
        "relation_results": relation_results,
        "source_reference_errors": source_reference_errors,
        "task_metrics": task.get("metrics", {}),
    }


def evaluate() -> dict[str, Any]:
    requirements = load_json(REQUIREMENTS)
    context_by_sample = contexts()
    versions = []
    for version, index_path in VERSIONS.items():
        index = load_json(index_path)
        rows = {
            (item["sample_id"], item["protocol"]): item for item in index["tasks"]
        }
        audits = []
        for requirement in requirements["relations"]:
            key = (requirement["sample_id"], requirement["protocol"])
            if key not in rows:
                audits.append(
                    {
                        "relation_id": requirement["relation_id"],
                        "sample_id": requirement["sample_id"],
                        "case_id": requirement["case_id"],
                        "protocol": requirement["protocol"],
                        "task_id": None,
                        "complete": False,
                        "error": "task_missing",
                    }
                )
                continue
            row = rows[key]
            task_path = repo_path(row["task"]["path"])
            if sha256_file(task_path) != row["task"]["sha256"]:
                raise RuntimeError(f"task binding changed: {row['task']['path']}")
            task = load_json(task_path)
            audits.append(
                audit_relation(requirement, task, context_by_sample[requirement["sample_id"]])
            )
        complete_count = sum(item["complete"] for item in audits)
        versions.append(
            {
                "version": version,
                "index": {"path": rel(index_path), "sha256": sha256_file(index_path)},
                "complete_relations": complete_count,
                "relation_count": len(audits),
                "gate_passed": complete_count == len(audits),
                "relations": audits,
            }
        )
    result = {
        "schema_version": "caller-context-evidence-evaluation-v1",
        "status": "evaluated_without_model_calls",
        "requirements": {"path": rel(REQUIREMENTS), "sha256": sha256_file(REQUIREMENTS)},
        "versions": versions,
        "model_calls": 0,
        "v3_model_gate": next(item for item in versions if item["version"] == "v3")[
            "gate_passed"
        ],
    }
    write_json(OUTPUT, result)
    return result


def main() -> int:
    result = evaluate()
    print(
        " ".join(
            f"{item['version']}={item['complete_relations']}/{item['relation_count']}"
            for item in result["versions"]
        )
    )
    print(f"v3_model_gate={str(result['v3_model_gate']).lower()}")
    return 0 if result["v3_model_gate"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
