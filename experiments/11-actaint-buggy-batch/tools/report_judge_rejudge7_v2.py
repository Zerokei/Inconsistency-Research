"""Finalize seven retries against the current view, preserving disjoint updates."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge_effective_review_v2 as view
import report_judge_rejudge7_v1 as original
from judge_screen_compat_v2 import read, require, sha


def report(prepared, run, parent_review, output):
    prepared, run, parent_review, output = [Path(p).resolve() for p in (prepared, run, parent_review, output)]
    require(not output.exists(), "New finalization output required")
    # Keep the original sealed-run checks and independent original-parent report.
    base = output.with_name(output.name + "-base-v1")
    if base.exists():
        view.verify(base)
        base_summary = read(base / "summary.json")
        require(base_summary["run"] == str(run) and base_summary["prepared"] == str(prepared),
                "Existing base report belongs to another run")
    else:
        original.report(prepared, run, base)
    plan = read(prepared / "plan.json")
    results = {r["sample_id"]: r for r in read(base / "retry-cases.json")["cases"]}
    replacements = {}
    for row in plan["selected_cases"]:
        sid = row["sample_id"]
        require(read(row["parent_result"]) == read(prepared / "parents" / (sid + ".json")),
                "Frozen retry parent differs")
        replacements[sid] = {"result_path": results[sid]["result_path"],
                              "expected_parent_sha256": sha(row["parent_result"])}
    usage = read(run / "usage-ledger.json")
    return view.compose(parent_review, replacements, output,
                        protocol="actaint-seven-case-retry-composition-v2",
                        provenance={"sealed_seven_case_report": str(base), "run": str(run), "prepared": str(prepared)},
                        new_usage={k: v for k, v in usage.items() if k != "metas"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--parent-review", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(report(args.prepared, args.run, args.parent_review, args.output), ensure_ascii=False))
