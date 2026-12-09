#!/usr/bin/env python3
"""Verify revision-3 registry, source and frozen fact-store bindings before execution."""

from __future__ import annotations

import json

import build_ir_v2 as frozen
from common42 import EXP_DIR, REPO_ROOT, load_json, sha256_file


def main() -> int:
    selection = load_json(EXP_DIR / "config/selection-v3.json")
    dataset = load_json(REPO_ROOT / "datasets/manifest.json")
    cases = {item["case_id"]: item for item in dataset["cases"]}
    plans = {
        item["case_id"]: item
        for item in load_json(frozen.PLAN_INDEX)["samples"]
    }
    problems: list[str] = []
    totals = {"cases": 0, "source_files": 0, "source_lines": 0}
    for selected in frozen.selected_rows(selection):
        case_id = selected["case_id"]
        case = cases[case_id]
        sample_id, root = frozen.store_binding(case_id, plans)
        catalog = load_json(root / sample_id / "store/catalog.json")
        catalog_sources = {item["path"]: item for item in catalog["sources"]}
        totals["cases"] += 1
        for source in case["source_files"]:
            totals["source_files"] += 1
            totals["source_lines"] += source["line_count"]
            current = sha256_file(REPO_ROOT / source["path"])
            stored = catalog_sources.get(source["path"], {}).get("sha256")
            if current != source["sha256"]:
                problems.append(f"registry/current mismatch: {source['path']}")
            if stored != source["sha256"]:
                problems.append(f"registry/store mismatch: {source['path']}")
    if totals != {"cases": 18, "source_files": 23, "source_lines": 55988}:
        problems.append(f"unexpected totals: {totals}")
    result = {"status": "pass" if not problems else "fail", "totals": totals, "problems": problems}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
