"""Compose disjoint case updates into the latest review without lost updates."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import shutil

import judge_binary_screen_v1 as binary
from judge_screen_compat_v2 import read, require, sha


def write(path, value):
    binary.write_json(Path(path), value)


def seal(root):
    write(root / "integrity.json", {p.relative_to(root).as_posix(): sha(p)
                                   for p in sorted(root.rglob("*")) if p.is_file()})


def verify(root):
    root = Path(root)
    expected = read(root / "integrity.json")
    require(set(expected) == {p.relative_to(root).as_posix() for p in root.rglob("*")
                              if p.is_file() and p != root / "integrity.json"}, "Review inventory changed")
    for name, digest in expected.items():
        require(sha(root / name) == digest, f"Review file changed: {name}")


def refresh_entry(entry, result, path, protocol):
    row = deepcopy(entry)
    queues = binary.queues(result)
    pending = [d for d in result.get("disagreements", []) if d.get("review_status") != "reviewed"]
    unknown = [f for f in result["findings"] if f.get("status") in {
        "evaluation_incomplete", "alignment_unresolved", "screening_required"}]
    operational = bool(result.get("errors") or unknown or result.get("counting_conflicts")
                       or result.get("extraction_coverage_gaps")) or any(
        result[k] != "complete" for k in ("extraction_status", "alignment_status"))
    reasons = (["potential_new_tp"] if queues["possible_tp"] else []) + (
        ["strict_lenient_matching_disagreement"] if pending else []) + (
        ["operational_or_evidence_review"] if operational else [])
    for kind in queues:
        for finding in queues[kind]:
            finding.update(sample_id=row["sample_id"], project=row["project"],
                           result_path=str(path), matching_review_pending=bool(pending))
    row.update(reasons=reasons, possible_tp=queues["possible_tp"], errors=deepcopy(result.get("errors", [])),
               unresolved_findings=deepcopy(unknown), matching_disagreements=deepcopy(pending),
               matching_review_kinds=sorted({d["kind"] for d in pending}), result_path=str(path),
               effective_projection_protocol=protocol)
    return row, queues, operational


def compose(parent, replacements, output, *, protocol, provenance, new_usage):
    """Each replacement binds the exact current parent result by SHA-256."""
    parent, output = Path(parent).resolve(), Path(output).resolve()
    verify(parent)
    require(not output.exists(), "Effective review output must be new")
    original = read(parent / "human-review.json")
    entries = {r["sample_id"]: r for r in original["cases"]}
    require(set(replacements) <= set(entries), "A replaced case was already closed or is absent")
    checked = {}
    for sid, change in replacements.items():
        old_path = Path(entries[sid]["result_path"])
        require(sha(old_path) == change["expected_parent_sha256"], "Case changed since preparation")
        old, result = read(old_path), read(change["result_path"])
        require(result["case_id"] == entries[sid]["case_id"] == old["case_id"], "Case identity differs")
        for key in ("raw_matching", "references", "lenient_references", "matching_metrics",
                    "matching_review_history", "finding_review_history", "disagreement_resolutions",
                    "binary_review_history", "sources", "report_blocks", "identity"):
            require(result.get(key) == old.get(key), f"Protected matching/review changed: {key}")
        human = lambda value: {f["id"]: f["human_review"] for f in value["findings"] if f.get("human_review")}
        require(human(result) == human(old), "Individual finding human decisions changed")
        for key in ("known_tp", "known_fn", "strict_matching_final", "known_reference_total"):
            require(result["summary"].get(key) == old["summary"].get(key), "Reference metrics changed")
        checked[sid] = result
    queues = {k: read(parent / (k + ".json")) for k in ("possible_tp", "fp")}
    replaced_case_ids = {entries[sid]["case_id"] for sid in replacements}
    for value in queues.values():
        value["findings"] = [r for r in value["findings"] if r["case_id"] not in replaced_case_ids]
    remaining, closed, records = [], [], []
    for entry in original["cases"]:
        sid = entry["sample_id"]
        if sid not in replacements:
            remaining.append(entry)
            continue
        result = checked[sid]; path = Path(replacements[sid]["result_path"]).resolve()
        row, case_queues, operational = refresh_entry(entry, result, path, protocol)
        for kind in queues:
            queues[kind]["findings"].extend(case_queues[kind])
        if row["reasons"]:
            remaining.append(row)
        else:
            closed.append({"review_id": row["review_id"], "sample_id": sid, "case_id": row["case_id"],
                           "decision": "judge_pipeline_complete_no_candidate", "individual_human_reaudit": False,
                           "result_path": str(path), "previous_review_entry": entry})
        records.append({"sample_id": sid, "case_id": row["case_id"], "review_id": row["review_id"],
                        "project": row["project"], "result_path": str(path), "result_sha256": sha(path),
                        "possible_tp": len(case_queues["possible_tp"]), "fp": len(case_queues["fp"]),
                        "operational_issue_remaining": operational,
                        "previous_error_count": len(entry["errors"]), "current_error_count": len(row["errors"])})
    summary = deepcopy(original["summary"])
    summary.update(case_count=len(remaining),
                   reason_case_counts=dict(Counter(reason for r in remaining for reason in r["reasons"])),
                   possible_tp_finding_count=len(queues["possible_tp"]["findings"]),
                   matching_decision_disagreement_cases=sum(any(d["kind"] != "evidence_set_difference"
                       for d in r["matching_disagreements"]) for r in remaining),
                   matching_evidence_only_difference_cases=sum(bool(r["matching_disagreements"]) and all(
                       d["kind"] == "evidence_set_difference" for d in r["matching_disagreements"]) for r in remaining),
                   note="Versioned case updates; unrelated judgments and human decisions preserved. Candidates require human confirmation.")
    output.mkdir(parents=True)
    write(output / "human-review.json", {"summary": summary, "cases": remaining})
    write(output / "remaining-no-candidate-cases.json", {"cases": [r for r in remaining if not r["possible_tp"]]})
    history = read(parent / "closed-reviews.json"); history["cases"].extend(closed)
    write(output / "closed-reviews.json", history)
    write(output / "updated-cases.json", {"cases": records})
    for kind, value in queues.items():
        write(output / (kind + ".json"), value)
    shutil.copyfile(parent / "reference-metrics.json", output / "reference-metrics.json")
    aggregate = {"protocol_id": protocol, "parent_review": str(parent), "provenance": provenance,
                 "updated_cases": len(records), "closed_cases": len(closed), "pending_review": summary,
                 "operational_issues_resolved": sum(not r["operational_issue_remaining"] for r in records),
                 "operational_issues_remaining": sum(r["operational_issue_remaining"] for r in records),
                 "new_usage": new_usage, "reference_metrics": read(parent / "reference-metrics.json"),
                 "finding_queue_counts": {k: len(v["findings"]) for k, v in queues.items()},
                 "gt_or_categories_modified": False, "individual_human_reaudit": False}
    write(output / "summary.json", aggregate)
    (output / "REPORT.txt").write_text("\n".join([
        "ACTaint：当前有效评估清单", "", f"本次更新 {len(records)} 案；其余评估及人工裁决保留。",
        f"待复核 {len(remaining)} 案，可能 TP {summary['possible_tp_finding_count']} 条。",
        f"GT 参考指标保持不变：TP {aggregate['reference_metrics']['tp']} / FN {aggregate['reference_metrics']['fn']} / 待定 {aggregate['reference_metrics']['references_not_final']}。", "",
        *[f"{r['review_id']} {r['project']}：可能 TP {r['possible_tp']}，FP {r['fp']}，剩余流程错误 {r['current_error_count']}。" for r in records],
        "", "可能 TP 尚待人工确认，未自动新增 GT；原始失败调用和用量保留。", ""]))
    (output / "HUMAN-REVIEW.txt").write_text("\n".join([
        "ACTaint：最新人工复核清单", "", *[
            f"{r['review_id']} {r['project']} / {r['case_id']}\n可能 TP {len(r['possible_tp'])}；流程错误 {len(r['errors'])}；结果 {r['result_path']}"
            for r in remaining], ""]))
    verify(parent)
    write(output / "verification.json", {"parent_seal_verified": True, "protected_matching_unchanged": True,
        "reference_metrics_unchanged": sha(parent / "reference-metrics.json") == sha(output / "reference-metrics.json"),
        "unrelated_cases_unchanged": all(r == entries[r["sample_id"]] for r in remaining if r["sample_id"] not in replacements),
        "human_decisions_preserved": True})
    seal(output)
    return aggregate
