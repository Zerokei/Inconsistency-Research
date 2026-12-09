#!/usr/bin/env python3
"""Check registry/current/fact-store equality before validation is frozen."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys

from common43 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, relative, sha256_file, write_bytes


V2_TOOLS = REPO_ROOT / "experiments/42-authorization-ir-v2-check-semantics/tools"
sys.path.insert(0, str(V2_TOOLS))
import build_ir_v2 as v2  # noqa: E402


SELECTION = EXP_DIR / "config/validation-candidates-v1.json"
RESULT = EXP_DIR / "results/validation-preflight-v1.json"


def resolve_selection(path: Path) -> dict:
    selection = load_json(path)
    if "parent" not in selection:
        return selection
    parent_path = REPO_ROOT / selection["parent"]["path"]
    if sha256_file(parent_path) != selection["parent"]["sha256"]:
        raise RuntimeError("validation selection parent hash differs")
    resolved = copy.deepcopy(resolve_selection(parent_path))
    replacement = selection["replacement"]
    matches = [
        index for index, item in enumerate(resolved["frozen_validation"])
        if item["case_id"] == replacement["remove"]
    ]
    if len(matches) != 1:
        raise RuntimeError("validation replacement is not unique")
    resolved["frozen_validation"][matches[0]] = replacement["add"]
    resolved["schema_version"] = selection["schema_version"] + "-resolved"
    resolved["status"] = "resolved_from_hash_bound_delta"
    return resolved


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--selection", type=Path, default=SELECTION)
    parser.add_argument("--result", type=Path, default=RESULT)
    args = parser.parse_args()
    selection_path = args.selection.resolve()
    result_path = args.result.resolve()
    selection = resolve_selection(selection_path)
    dataset_path = REPO_ROOT / "datasets/manifest.json"
    dataset = load_json(dataset_path)
    cases = {item["case_id"]: item for item in dataset["cases"]}
    plans = {item["case_id"]: item for item in load_json(v2.PLAN_INDEX)["samples"]}
    rows = []
    problems: list[str] = []
    totals = {"cases": 0, "source_files": 0, "source_lines": 0}
    for selected in selection["frozen_validation"]:
        case_id = selected["case_id"]
        case = cases[case_id]
        if case_id not in plans:
            problems.append(f"no frozen fact-store plan: {case_id}")
            rows.append({
                "case_id": case_id,
                "sample_id": None,
                "fact_store_root": None,
                "catalog": None,
                "source_files": [
                    {"path": item["path"], "sha256": item["sha256"], "line_count": item["line_count"]}
                    for item in case["source_files"]
                ],
                "compatible": False,
            })
            totals["cases"] += 1
            totals["source_files"] += len(case["source_files"])
            totals["source_lines"] += sum(item["line_count"] for item in case["source_files"])
            continue
        sample_id, root = v2.store_binding(case_id, plans)
        catalog_path = root / sample_id / "store/catalog.json"
        catalog = load_json(catalog_path)
        catalog_sources = {item["path"]: item for item in catalog["sources"]}
        source_rows = []
        for source in case["source_files"]:
            current_sha = sha256_file(REPO_ROOT / source["path"])
            stored_sha = catalog_sources.get(source["path"], {}).get("sha256")
            current_match = current_sha == source["sha256"]
            store_match = stored_sha == source["sha256"]
            if not current_match:
                problems.append(f"registry/current mismatch: {source['path']}")
            if not store_match:
                problems.append(f"registry/store mismatch: {source['path']}")
            source_rows.append({
                "path": source["path"],
                "sha256": source["sha256"],
                "line_count": source["line_count"],
                "current_match": current_match,
                "store_match": store_match,
            })
            totals["source_files"] += 1
            totals["source_lines"] += source["line_count"]
        rows.append({
            "case_id": case_id,
            "sample_id": sample_id,
            "fact_store_root": relative(root),
            "catalog": {"path": relative(catalog_path), "sha256": sha256_file(catalog_path)},
            "source_files": source_rows,
            "compatible": all(item["current_match"] and item["store_match"] for item in source_rows),
        })
        totals["cases"] += 1
    result = {
        "schema_version": "authorization-ir-v3-validation-preflight-v1",
        "status": "pass" if not problems else "fail",
        "model_calls": 0,
        "dataset_manifest": {"path": relative(dataset_path), "sha256": sha256_file(dataset_path)},
        "selection": {"path": relative(selection_path), "sha256": sha256_file(selection_path)},
        "totals": totals,
        "cases": rows,
        "problems": problems,
    }
    write_bytes(result_path, canonical_bytes(result), check=args.check)
    print(json.dumps({"status": result["status"], "totals": totals, "problems": problems}, indent=2, sort_keys=True))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
