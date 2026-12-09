#!/usr/bin/env python3
"""Build a compact source review packet for every uncovered successful anchor."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def compact_excerpt(path: Path, start: int, end: int) -> dict[str, Any]:
    lines = path.read_text(encoding="utf-8").splitlines()
    selected = [(line, lines[line - 1]) for line in range(start, end + 1)]
    truncated = len(selected) > 30
    if truncated:
        selected = selected[:20] + [(0, "… omitted …")] + selected[-8:]
    return {
        "line_count": end - start + 1,
        "truncated": truncated,
        "text": "\n".join(f"{line:>6}  {text}" if line else text for line, text in selected),
    }


def main() -> int:
    coverage = load_json(EXP_DIR / "evaluation/coverage-v1.json")
    run = load_json(EXP_DIR / "results/registry-remainder-v2/run-index.json")
    run_by_sample = {item["sample_id"]: item for item in run["samples"]}
    records: list[dict[str, Any]] = []
    for case in coverage["cases"]:
        if case["status"] != "evaluated":
            continue
        missing = [
            item for item in case["anchor_results"] if not item["capsule_union_hits"]
        ]
        if not missing:
            continue
        facts = load_json(REPO_ROOT / run_by_sample[case["sample_id"]]["facts"]["path"])
        omissions = sorted(
            {
                omission
                for capsule in facts["capsules"]
                for omission in capsule.get("omissions", [])
            }
        )
        for anchor in missing:
            path = REPO_ROOT / anchor["source_path"]
            hit_functions = [
                {
                    "id": hit["id"],
                    "canonical_name": next(
                        item["canonical_name"]
                        for item in facts["function_index"]
                        if item["id"] == hit["id"]
                    ),
                }
                for hit in anchor["function_index_hits"]
            ]
            records.append(
                {
                    "sample_id": case["sample_id"],
                    "case_id": case["case_id"],
                    "anchor_id": anchor["anchor_id"],
                    "supports": anchor["supports"],
                    "source_path": anchor["source_path"],
                    "line_start": anchor["line_start"],
                    "line_end": anchor["line_end"],
                    "source_present": anchor["source_present"],
                    "indexed_functions": hit_functions,
                    "omissions": omissions,
                    "excerpt": compact_excerpt(path, anchor["line_start"], anchor["line_end"]),
                }
            )
    output = {"schema_version": 1, "gap_count": len(records), "gaps": records}
    path = EXP_DIR / "evaluation/gap-review-source-v1.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"gaps": len(records), "cases": len({item['case_id'] for item in records})}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
