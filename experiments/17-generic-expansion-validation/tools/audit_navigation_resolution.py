#!/usr/bin/env python3
"""Record where generic identity fallback corrected drifted navigation metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    index = load_json(EXP_DIR / "plans/plan-index-v1.json")
    run = load_json(EXP_DIR / "results/registry-remainder-v2/run-index.json")
    run_by_sample = {item["sample_id"]: item for item in run["samples"]}
    records: list[dict[str, Any]] = []
    for item in index["samples"]:
        result = run_by_sample[item["sample_id"]]
        if result["status"] != "success":
            continue
        plan = load_json(EXP_DIR / item["plan"])
        facts = load_json(REPO_ROOT / result["facts"]["path"])
        sources = {source["id"]: source["path"] for source in facts["sources"]}
        functions = {function["id"]: function for function in facts["function_index"]}
        actual: list[dict[str, Any]] = []
        for capsule in facts["capsules"]:
            function = functions[capsule["focus_function_ref"]]
            ref = function.get("source_ref") or {}
            actual.append(
                {
                    "canonical_name": function["canonical_name"],
                    "contract": function["contract"],
                    "source_path": sources.get(ref.get("source_id")),
                    "line_start": ref.get("line_start"),
                    "line_end": ref.get("line_end"),
                }
            )
        navigation_results: list[dict[str, Any]] = []
        for focus in plan["focus"]:
            exact = any(
                function["source_path"] == focus["source_path"]
                and function["line_start"] is not None
                and function["line_end"] is not None
                and function["line_start"] <= focus["line_start"] <= function["line_end"]
                for function in actual
            )
            identity = any(
                (focus.get("contract") and function["contract"] == focus["contract"])
                or (
                    focus.get("function_hint")
                    and function["canonical_name"].split(".")[-1].split("(")[0]
                    == focus["function_hint"].split("(")[0].strip().split()[-1]
                )
                for function in actual
            )
            navigation_results.append(
                {
                    "requested": focus,
                    "exact_source_containment": exact,
                    "compiled_identity_match": identity,
                }
            )
        fallback = any(not nav["exact_source_containment"] for nav in navigation_results)
        records.append(
            {
                "sample_id": item["sample_id"],
                "case_id": item["case_id"],
                "used_identity_or_nearest_fallback": fallback,
                "navigation": navigation_results,
                "resolved_focuses": actual,
            }
        )
    output = {
        "schema_version": 1,
        "evaluated_cases": len(records),
        "exact_only_cases": sum(not item["used_identity_or_nearest_fallback"] for item in records),
        "fallback_cases": sum(item["used_identity_or_nearest_fallback"] for item in records),
        "cases": records,
    }
    path = EXP_DIR / "evaluation/navigation-resolution-v2.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: output[key] for key in ("evaluated_cases", "exact_only_cases", "fallback_cases")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
