#!/usr/bin/env python3
"""Upgrade the frozen experiment-42 cohort to authorization IR v4."""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

from common49 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, relative, sha256_bytes, sha256_file


P42 = REPO_ROOT / "experiments/42-authorization-ir-v2-check-semantics"
PARENT_INDEX = P42 / "results/input-index-v2-r4.json"
PARENT_ORACLE = P42 / "evaluation/oracle-v4.json"
PARENT_SELECTION = P42 / "config/selection-v4.json"
DATASET = REPO_ROOT / "datasets/manifest.json"
V4_TOOLS = REPO_ROOT / "experiments/44-authorization-ir-v4-storage-alias-guards/tools"
V4_BUILDER = V4_TOOLS / "build_ir_v4.py"
IR_ROOT = EXP_DIR / "results/ir-v4-expanded-v1"
INDEX = EXP_DIR / "results/ir-index-v1.json"


EXPECTED = {
    PARENT_INDEX: "6d0e118586c8f00d0f7f5ad8f4c7b3102cbe712e09395480d2da1419a25d2195",
    PARENT_ORACLE: "b32f630c8dffb3c187042574578f4fe67044dbcb3419fcd504ff234b4ff048dd",
    PARENT_SELECTION: "b1f2af663daf81c99033602fd67a320579157263e5ac7884b1f207cd97c70022",
    DATASET: "05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9",
    V4_BUILDER: "514baf5796f85fae7345652ff72284b3cde011a9e90b5a92b4a432a6ea602163",
}


def load_v4() -> Any:
    sys.path.insert(0, str(V4_TOOLS))
    spec = importlib.util.spec_from_file_location("experiment44_build_ir_v4", V4_BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load frozen v4 builder")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def emit(path: Path, value: Any, check: bool) -> None:
    payload = canonical_bytes(value)
    if check:
        if not path.is_file() or path.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, expected in EXPECTED.items():
        if sha256_file(path) != expected:
            raise RuntimeError(f"frozen dependency changed: {relative(path)}")
    parent = load_json(PARENT_INDEX)
    oracle = load_json(PARENT_ORACLE)
    expected_cases = [item["case_id"] for item in oracle["findings"]]
    if len(expected_cases) != 18 or len(set(expected_cases)) != 18:
        raise RuntimeError("expanded finding cohort changed")
    parent_rows = {row["case_id"]: row for row in parent["projects"]}
    if set(parent_rows) != set(expected_cases):
        raise RuntimeError("parent IR cohort and Oracle differ")
    dataset = load_json(DATASET)
    cases = {case["case_id"]: case for case in dataset["cases"]}
    v4 = load_v4()
    rows = []
    for order, case_id in enumerate(expected_cases, start=1):
        parent_row = parent_rows[case_id]
        source_rows = []
        for source in parent_row["registered_sources"]:
            path = REPO_ROOT / source["path"]
            if sha256_file(path) != source["sha256"]:
                raise RuntimeError(f"registered source changed: {source['path']}")
            source_rows.append({
                **source,
                "line_count": len(path.read_text(encoding="utf-8").splitlines()),
            })
        ir_path = REPO_ROOT / parent_row["ir_json"]["path"]
        if sha256_file(ir_path) != parent_row["ir_json"]["sha256"]:
            raise RuntimeError(f"parent IR changed: {case_id}")
        ir_v2 = load_json(ir_path)
        task_id = f"expanded49-{order:03d}"
        ir_v3 = v4.v3.enrich_v3(copy.deepcopy(ir_v2), cases[case_id], task_id=task_id)
        ir = v4.enrich_v4(ir_v3, cases[case_id], task_id=task_id)
        output = IR_ROOT / f"{case_id}.json"
        emit(output, ir, args.check)
        payload = canonical_bytes(ir)
        rows.append({
            "order": order,
            "task_id": task_id,
            "case_id": case_id,
            "split": next(item["split"] for item in oracle["findings"] if item["case_id"] == case_id),
            "parent_ir": parent_row["ir_json"],
            "ir": {"path": relative(output), "sha256": sha256_bytes(payload), "bytes": len(payload)},
            "registered_sources": source_rows,
            "metrics": ir["metrics"],
        })
    index = {
        "schema_version": "expanded-authorization-ir-v4-index-v1",
        "model_calls": 0,
        "dataset_manifest": {"path": relative(DATASET), "registry_version": dataset["registry_version"], "sha256": sha256_file(DATASET)},
        "parent_input_index": {"path": relative(PARENT_INDEX), "sha256": sha256_file(PARENT_INDEX)},
        "parent_oracle": {"path": relative(PARENT_ORACLE), "sha256": sha256_file(PARENT_ORACLE)},
        "v4_builder": {"path": relative(V4_BUILDER), "sha256": sha256_file(V4_BUILDER)},
        "projects": rows,
        "summary": {
            "cases": len(rows),
            "source_files": sum(len(row["registered_sources"]) for row in rows),
            "source_lines": sum(source["line_count"] for row in rows for source in row["registered_sources"]),
            "frames": sum(row["metrics"]["frame_count"] for row in rows),
            "records": sum(row["metrics"]["record_count"] for row in rows),
        },
    }
    emit(INDEX, index, args.check)
    print(json.dumps(index["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
