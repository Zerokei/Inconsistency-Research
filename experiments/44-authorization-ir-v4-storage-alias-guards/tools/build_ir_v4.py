#!/usr/bin/env python3
"""Build authorization-program-ir-v4 from source and neutral static facts.

v4 is a successor to the immutable v3 validation run.  It adds two generic
source-semantic normalizations exposed by that run:

* member/index assignments through local ``storage`` aliases become WRITE;
* inline legacy ``throw`` branches become reverting guards.

No case identifier, finding label, report, fixed source or evaluation Oracle
is read by the production transformation.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import copy
import json
from pathlib import Path
import re
import sys
from typing import Any

from common44 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, relative, sha256_file, write_bytes


V3_TOOLS = REPO_ROOT / "experiments/43-authorization-ir-v3-expression-dataflow/tools"
sys.path.insert(0, str(V3_TOOLS))
import build_ir_v3 as v3  # noqa: E402


DATASET = REPO_ROOT / "datasets/manifest.json"
PLAN_INDEX = REPO_ROOT / "experiments/20-automatic-candidate-generation/config/candidate-lane-plan-index-v3.json"
SELECTION = EXP_DIR / "config/regression-v1.json"
SOURCE_SNAPSHOT = EXP_DIR / "config/source-snapshot-v1.json"
IR_ROOT = EXP_DIR / "results/ir-v4-regression-v1"
INPUT_ROOT = EXP_DIR / "inputs/ir-v4-regression-v1"
INDEX = EXP_DIR / "results/regression-input-index-v1.json"


STORAGE_ALIAS_RE = re.compile(
    r"\b(?:mapping\s*\([^;=]+\)|[A-Za-z_$][A-Za-z0-9_$.]*(?:\s*\[[^\]]*\])*)"
    r"\s+storage\s+(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*=",
    re.DOTALL,
)


def storage_aliases(frame: dict[str, Any], source: v3.v2.SourceView) -> set[str]:
    _, start, end = v3.v2.parse_anchor(frame["source_ref"])
    return {match.group("name") for match in STORAGE_ALIAS_RE.finditer(source.region(start, end))}


def storage_alias_writes(frame: dict[str, Any], source: v3.v2.SourceView) -> list[dict[str, Any]]:
    aliases = storage_aliases(frame, source)
    if not aliases:
        return []
    existing = {
        (record.get("source_ref"), v3.compact(record.get("target", ""), 1200))
        for record in frame["records"]
        if record.get("kind") == "WRITE"
    }
    principal_names = [item["name"] for item in frame.get("parameters", [])]
    output = []
    for record in frame["records"]:
        if record.get("kind") not in {"BIND", "READ"}:
            continue
        statement = record.get("statement") or record.get("source_context") or ""
        assignment = v3.top_level_assignment(statement)
        if assignment is None:
            continue
        lhs, operator, rhs = assignment
        lhs = v3.compact(lhs, 1200)
        rhs = v3.compact(rhs, 1200)
        root_match = re.match(r"(?P<root>[A-Za-z_$][A-Za-z0-9_$]*)", lhs)
        root = root_match.group("root") if root_match else None
        if root not in aliases or ("." not in lhs and "[" not in lhs):
            continue
        if (record["source_ref"], lhs) in existing:
            continue
        identifiers = sorted(set(v3.IDENTIFIER_RE.findall(rhs)))
        principals = sorted({
            name for name in principal_names
            if re.search(rf"\b{re.escape(name)}\b", rhs)
        })
        output.append({
            "kind": "WRITE",
            "effect_kind": "storage_alias_lvalue_write",
            "target": lhs,
            "operator": operator,
            "value_sources": [rhs],
            "value_identifiers": identifiers,
            "storage_roots": [root],
            "storage_alias": root,
            "source_ref": record["source_ref"],
            "statement": v3.compact(statement, 1200),
            "principal_refs": principals,
            "recovery_basis": "storage_alias_lvalue",
        })
    return output


def branch_after_if(value: str) -> str | None:
    match = re.search(r"\bif\s*\(", value)
    if not match:
        return None
    opening = value.find("(", match.start())
    closing = v3.matching_paren(value, opening)
    if closing is None:
        return None
    return value[closing + 1:].lstrip()


def normalize_legacy_terminator(record: dict[str, Any]) -> bool:
    if record.get("kind") != "CHECK" or record.get("enforcement") != "branch_only":
        return False
    body = record.get("branch_body") or record.get("source_context") or ""
    after = branch_after_if(body)
    if after is None or not re.match(r"^(?:\{\s*)?(?:throw\s*;|revert\b)", after):
        return False
    record.update({
        "enforcement": "reverting_guard",
        "on_true": "revert",
        "on_false": "continue",
        "continuation_condition": "condition_false",
        "normalization_basis": "inline_terminator",
    })
    return True


def frame_semantic_projection(frame: dict[str, Any]) -> dict[str, Any]:
    value = copy.deepcopy(frame)
    value.pop("id", None)
    for record in value.get("records", []):
        record.pop("check_id", None)
    for modifier in value.get("modifier_applications", []):
        modifier.pop("function_ref", None)
    return value


def frame_equivalence_groups(frames: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for frame in frames:
        grouped[(frame["name"], frame["source_ref"])].append(frame)
    output = []
    for (name, source_ref), values in sorted(grouped.items()):
        if len(values) < 2:
            continue
        projections = {
            json.dumps(frame_semantic_projection(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            for value in values
        }
        output.append({
            "name": name,
            "source_ref": source_ref,
            "frame_refs": sorted(value["id"] for value in values),
            "semantically_equivalent": len(projections) == 1,
        })
    return output


def enrich_v4(ir_v3: dict[str, Any], case: dict[str, Any], *, task_id: str) -> dict[str, Any]:
    ir = copy.deepcopy(ir_v3)
    ir["schema_version"] = "authorization-program-ir-v4"
    ir["task_id"] = task_id
    sources = v3.v2.source_views(case)
    alias_write_count = 0
    terminator_count = 0
    for frame in ir["frames"]:
        label, _, _ = v3.v2.parse_anchor(frame["source_ref"])
        writes = storage_alias_writes(frame, sources[label])
        frame["records"].extend(writes)
        for record in frame["records"]:
            terminator_count += int(normalize_legacy_terminator(record))
        frame["records"].sort(key=v3.record_sort_key)
        alias_write_count += len(writes)
        effective = [
            record for record in frame["records"]
            if record.get("kind") == "CHECK"
            and record.get("enforcement") in {"reverting_guard", "early_return_guard"}
        ]
        if frame.get("modifier_continuations"):
            frame["continuation_semantics"]["body_gate"] = "conditional" if effective else "unconditional"
            frame["continuation_semantics"]["effective_check_count"] = len(effective)

    ir["relations"]["frame_equivalence_groups"] = frame_equivalence_groups(ir["frames"])
    writers: dict[str, list[str]] = defaultdict(list)
    for frame in ir["frames"]:
        for record in frame["records"]:
            if record.get("kind") == "WRITE" and record.get("target"):
                writers[str(record["target"])].append(frame["id"])
    ir["relations"]["state_writers"] = [
        {"state": key, "writer_frame_refs": sorted(set(value))}
        for key, value in sorted(writers.items())
    ]
    ir["provenance"]["v3_parent"] = {
        "schema": "authorization-program-ir-v3",
        "builder": "experiments/43-authorization-ir-v3-expression-dataflow/tools/build_ir_v3.py",
    }
    ir["metrics"].update({
        "record_count": sum(len(frame["records"]) for frame in ir["frames"]),
        "storage_alias_write_count": alias_write_count,
        "inline_terminator_guard_count": terminator_count,
        "frame_equivalence_group_count": len(ir["relations"]["frame_equivalence_groups"]),
    })
    return ir


def rows(selection: dict[str, Any], split: str) -> list[dict[str, str]]:
    prefix = "dev" if split == "development" else "reg"
    return [
        {"case_id": item["case_id"], "task_id": f"{prefix}-{index:03d}", "split": split}
        for index, item in enumerate(selection[split], 1)
    ]


def build(*, split: str, ir_root: Path, input_root: Path, index_path: Path, check: bool) -> dict[str, Any]:
    selection = load_json(SELECTION)
    dataset = load_json(DATASET)
    cases = {item["case_id"]: item for item in dataset["cases"]}
    plans = {item["case_id"]: item for item in load_json(PLAN_INDEX)["samples"]}
    projects = []
    for selected in rows(selection, split):
        case = cases[selected["case_id"]]
        sample_id, store_root = v3.v2.store_binding(selected["case_id"], plans)
        v3.v2.v1.STORE_ROOT = store_root
        base, _, _ = v3.v2.v1.build_ir({"project_id": selected["task_id"], "sample_id": sample_id}, case)
        ir_v2 = v3.v2.enrich_ir(base, case, task_id=selected["task_id"], static_sample_id=sample_id, store_root=store_root)
        ir_v3 = v3.enrich_v3(ir_v2, case, task_id=selected["task_id"])
        ir = enrich_v4(ir_v3, case, task_id=selected["task_id"])
        ir_path = ir_root / f"{selected['case_id']}.json"
        text_path = input_root / f"{selected['task_id']}.txt"
        write_bytes(ir_path, canonical_bytes(ir), check=check)
        write_bytes(text_path, v3.render_ir(ir).replace("authorization-program-ir-v3", "authorization-program-ir-v4").encode(), check=check)
        projects.append({
            **selected,
            "static_sample_id": sample_id,
            "fact_store_root": relative(store_root),
            "ir_json": {"path": relative(ir_path), "sha256": sha256_file(ir_path), "bytes": ir_path.stat().st_size},
            "ir_text": {"path": relative(text_path), "sha256": sha256_file(text_path), "bytes": text_path.stat().st_size},
            "metrics": ir["metrics"],
        })
    index = {
        "schema_version": "authorization-ir-v4-input-index-v1",
        "dataset_manifest": {"path": relative(DATASET), "sha256": sha256_file(DATASET)},
        "selection": {"path": relative(SELECTION), "sha256": sha256_file(SELECTION)},
        "source_snapshot": {"path": relative(SOURCE_SNAPSHOT), "sha256": sha256_file(SOURCE_SNAPSHOT)},
        "projects": projects,
        "model_calls": 0,
    }
    write_bytes(index_path, canonical_bytes(index), check=check)
    return index


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("development", "regression"), default="development")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.split == "development":
        ir_root = EXP_DIR / "results/ir-v4-development-v1"
        input_root = EXP_DIR / "inputs/ir-v4-development-v1"
        index_path = EXP_DIR / "results/development-input-index-v1.json"
    else:
        ir_root, input_root, index_path = IR_ROOT, INPUT_ROOT, INDEX
    index = build(split=args.split, ir_root=ir_root, input_root=input_root, index_path=index_path, check=args.check)
    print(json.dumps({"split": args.split, "projects": len(index["projects"]), "model_calls": 0}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
