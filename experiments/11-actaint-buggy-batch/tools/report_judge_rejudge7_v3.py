"""Finalize seven retries, then apply the approved Gro test-code scope exclusion."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge_effective_review_v2 as view
import judge_source_scope_v1 as scope
import report_judge_rejudge7_v2 as previous
from judge_screen_compat_v2 import read, require, sha


def report(prepared, run, parent_review, pruning_run, output):
    prepared, run, parent_review, pruning_run, output = [Path(p).resolve() for p in
        (prepared, run, parent_review, pruning_run, output)]
    require(not output.exists(), "New finalization output required")
    plan = read(pruning_run / "plan.json")
    applied = read(pruning_run / "applied.json")
    require(applied["event"]["sha256"] == plan["sha256"], "Pruning transaction not applied")
    base = output.with_name(output.name + "-base-v2")
    if base.exists():
        view.verify(base)
        summary = read(base / "summary.json")
        require(summary["parent_review"] == str(parent_review)
                and summary["provenance"]["run"] == str(run), "Existing finalization parent differs")
    else:
        previous.report(prepared, run, parent_review, base)
    original = read(base / "human-review.json")
    entries = [c for c in original["cases"] if c["case_id"] == plan["case_id"]]
    require(len(entries) == 1, "Expected Gro entry missing from retry report")
    entry = entries[0]
    projection_root = output.with_name(output.name + "-scope-projection")
    require(not projection_root.exists(), "Scope projection output already exists")
    result = scope.project(read(entry["result_path"]), plan)
    result_path = projection_root / "result.json"
    view.write(result_path, result)
    view.write(projection_root / "policy.json", {"pruning_run": str(pruning_run),
        "plan_sha256": sha(pruning_run / "plan.json"), "applied_sha256": sha(pruning_run / "applied.json"),
        "parent_result": entry["result_path"], "parent_result_sha256": sha(entry["result_path"])})
    cases = read(base / "updated-cases.json")["cases"]
    for case in cases:
        if case["case_id"] == plan["case_id"]:
            case.update(possible_tp=result["summary"]["possible_tp"], fp=result["summary"]["fp"],
                        operational_issue_remaining=False, current_error_count=0,
                        result_path=str(result_path), result_sha256=sha(result_path),
                        excluded_mock_findings=result["summary"]["source_scope_excluded_findings"])
    view.write(projection_root / "seven-case-effective-summary.json", {
        "cases": cases, "case_count": len(cases),
        "completed": sum(not c["operational_issue_remaining"] for c in cases),
        "still_incomplete": sum(c["operational_issue_remaining"] for c in cases),
        "possible_tp": sum(c["possible_tp"] for c in cases), "fp": sum(c["fp"] for c in cases),
        "excluded_mock_findings": len(result["source_scope_projection"]["excluded_findings"])})
    view.seal(projection_root)
    usage = read(run / "usage-ledger.json")
    return view.compose(base, {entry["sample_id"]: {"result_path": str(result_path),
                        "expected_parent_sha256": sha(entry["result_path"])}}, output,
        protocol="actaint-seven-case-retry-with-mock-scope-v3",
        provenance={"sealed_seven_case_report": str(base), "original_parent_review": str(parent_review),
                    "run": str(run), "prepared": str(prepared), "pruning_run": str(pruning_run),
                    "scope_projection": str(projection_root), "excluded_mock_findings": len(result["source_scope_projection"]["excluded_findings"]),
                    "clean_input_detection_rerun": False},
        new_usage={k: v for k, v in usage.items() if k != "metas"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prepared", "run", "parent-review", "pruning-run", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(report(args.prepared, args.run, args.parent_review, args.pruning_run, args.output), ensure_ascii=False))
