"""Binary extra-finding verdicts, with frozen v9 matching and offline projection.

This module never dispatches a model on its own. Historical screen responses are
preserved in their original files; a projection is explicitly not a new review.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
BASELINE_TOOLS = EXPERIMENT.parent / "10-actaint-baseline/tools"
if str(BASELINE_TOOLS) not in sys.path:
    sys.path.insert(0, str(BASELINE_TOOLS))

import judge_core as legacy
import judge_core_v9 as v9

PROTOCOL_ID = "actaint-evaluation-binary-v1"
DECISIONS = {"possible_tp", "fp"}
LABELS = {"possible_tp": "可能是 TP（待人工确认）", "fp": "FP"}
PROTOCOL = EXPERIMENT / "evaluation/protocol-screen-local-read-v5.json"
# An old lack-of-support decision is not affirmative evidence of falsehood.
LEGACY_DECISIONS = {
    "supported_serious": "possible_tp",
    "apparently_invalid": "fp",
    "no_supported_serious_harm": "possible_tp",
    "insufficient_evidence": "possible_tp",
}
SCREEN_FIELDS = ("decision reason authorization_boundary guard_analysis attack_path "
                 "impact preconditions source_evidence")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def validate_screening(reply: dict, sources: list[dict]) -> dict:
    legacy.keys(reply, SCREEN_FIELDS)
    legacy.require(reply["decision"] in DECISIONS, "Screen verdict must be possible_tp or fp")
    for key in ("reason", "authorization_boundary", "guard_analysis", "attack_path", "impact"):
        legacy.text(reply[key])
    legacy.array(reply["preconditions"])
    for item in reply["preconditions"]:
        legacy.text(item)
    legacy.array(reply["source_evidence"])
    if reply["decision"] == "fp":
        legacy.require(bool(reply["source_evidence"]), "FP needs source evidence that rejects the claim")
    legacy.validate_source_evidence(reply["source_evidence"], sources)
    return reply


def _as_legacy_reply(reply: dict) -> dict:
    """Private compatibility boundary; never the new model's output vocabulary."""
    out = deepcopy(reply)
    out["decision"] = "apparently_invalid" if reply["decision"] == "fp" else "insufficient_evidence"
    return out


def _checked_sources(result: dict) -> list[dict]:
    sources = result.get("sources", [])
    legacy.require(isinstance(sources, list), "Missing frozen sources")
    names = set()
    for source in sources:
        legacy.require(isinstance(source, dict) and isinstance(source.get("path"), str)
                       and isinstance(source.get("text"), str), "Invalid frozen source")
        legacy.require(source["path"] not in names, "Duplicate frozen source path")
        names.add(source["path"])
        legacy.require(hashlib.sha256(source["text"].encode()).hexdigest() == source.get("sha256"),
                       "Frozen source hash differs from result")
    return sources


def summarize(result: dict) -> dict:
    """Known-reference metrics stay fixed; possible_tp never becomes extra TP."""
    old = result.get("summary", {})
    out = {key: deepcopy(value) for key, value in old.items()
           if key.startswith(("known_", "strict_", "lenient_"))
           or key in {"primary_rubric", "auxiliary_rubric", "gt_readiness_status",
                      "accepted_reference_count", "withheld_reference_count", "ready_subset_metrics"}}
    rows = [f for f in result.get("findings", []) if f.get("in_scope")
            and f.get("status") != "known_tp"]
    counts = Counter(f.get("status") for f in rows)
    judge_counts = Counter(f["screening"]["decision"] for f in rows
                           if f.get("screening", {}).get("decision") in DECISIONS)
    incomplete = [f for f in rows if f.get("status") not in {"possible_tp", "fp", "extra_tp", "out_of_scope"}]
    attributed = (result.get("gt_readiness_status") == "ready"
                  and result.get("extraction_status") == result.get("alignment_status") == "complete"
                  and not result.get("counting_conflicts")
                  and not result.get("extraction_coverage_gaps")
                  and not any(r["relation"] in {"mixed", "unresolved"}
                              for r in result.get("alignment", [])))
    matching_complete = out.get("known_recall_status") == "complete"
    complete = (attributed and matching_complete and not result.get("errors") and not incomplete
                and not any(d.get("review_status") != "reviewed" for d in result.get("disagreements", [])))
    pending = counts["possible_tp"]
    tp = out.get("known_tp", 0) + counts["extra_tp"]
    denominator = tp + counts["fp"]
    precision_final = complete and pending == 0 and denominator > 0
    out.update(possible_tp=pending, fp=counts["fp"], extra_tp=counts["extra_tp"],
               judge_verdict_counts={k: judge_counts[k] for k in ("possible_tp", "fp")},
               human_confirmed_fp=sum(f.get("human_review", {}).get("decision") == "fp" for f in rows),
               operational_incomplete_count=len(incomplete), evaluation_error_count=len(result.get("errors", [])),
               screening_complete=complete, precision_is_final=precision_final,
               status="completed" if complete else "evaluation_incomplete",
               precision=tp / denominator if precision_final else None,
               precision_basis="fixed known GT + human-confirmed extras + Judge/human FP; candidates excluded until reviewed")
    return out


def project_result(result: dict, *, screen_replies: dict[str, dict] | None = None) -> dict:
    """Make a new binary result without changing a parent or re-judging its code."""
    legacy.require(result.get("protocol_id") == v9.PROTOCOL_ID, "Projection needs a frozen v9 result")
    sources = _checked_sources(result)
    out = deepcopy(result)
    out.update(protocol_id=PROTOCOL_ID, matching_protocol_id=v9.PROTOCOL_ID,
               screen_protocol_id="actaint-screen-local-read-v5", schema_version=1,
               verdict_labels=deepcopy(LABELS))
    attribution = {r["finding_id"]: r["relation"] for r in out.get("alignment", [])}
    supplied = screen_replies or {}
    consumed = set()
    for finding in out.get("findings", []):
        # A failed/withheld/ambiguous evaluation never receives a semantic verdict.
        if (not finding.get("in_scope") or attribution.get(finding["id"]) != "unmatched"
                or finding.get("status") in {"known_tp", "evaluation_incomplete", "alignment_unresolved"}
                or out.get("gt_readiness_status") != "ready"):
            finding.pop("screening", None)
            finding.pop("screening_status", None)
            continue
        reply = supplied.get(finding["id"])
        if reply is not None:
            validate_screening(reply, sources)
            consumed.add(finding["id"])
            screening = deepcopy(reply)
        elif "screening" in finding:
            original = finding["screening"]
            legacy.validate_screening(original, sources)
            screening = deepcopy(original)
            screening["decision"] = LEGACY_DECISIONS[original["decision"]]
        else:
            continue
        finding["screening"] = screening
        finding["screening_status"] = screening["decision"]
        finding["status"] = screening["decision"]
        finding["verdict_label"] = LABELS[screening["decision"]]
        human = finding.get("human_review")
        if human:
            decision = {"extra_tp": "tp", "tp": "tp", "fp": "fp",
                        "out_of_scope": "out_of_scope", "unresolved": "possible_tp"}.get(human["decision"])
            legacy.require(decision is not None, "Unknown historical human decision")
            human["decision"] = decision
            finding["status"] = "extra_tp" if decision == "tp" else decision
    legacy.require(consumed == set(supplied), "A screen reply was not associated with an evaluable unmatched finding")
    out["summary"] = summarize(out)
    return out


def evaluate(bundle: dict, ask) -> dict:
    """Reuse v9 matching/extraction/attribution without mutating its modules."""
    screens = {}

    def compatible_ask(stage, payload):
        reply = ask(stage, payload)
        if stage != "screen":
            return reply
        validate_screening(reply, bundle["sources"])
        fid = payload["finding"]["id"]
        legacy.require(fid not in screens, "Duplicate screen dispatch")
        screens[fid] = deepcopy(reply)
        return _as_legacy_reply(reply)

    return project_result(v9.evaluate(bundle, compatible_ask), screen_replies=screens)


def apply_reviews(result: dict, review: dict) -> dict:
    """Only an explicit human confirmation can promote an extra report to TP."""
    legacy.require(result.get("protocol_id") == PROTOCOL_ID, "Human review needs a binary result")
    legacy.keys(review, "review_type reviewer case_id decisions")
    legacy.require(review["review_type"] == "human" and review["case_id"] == result["case_id"],
                   "Review must identify the human and the same case")
    legacy.text(review["reviewer"])
    decisions = legacy.unique_ids(review["decisions"], "finding_id")
    legacy.require(bool(decisions), "Empty human review")
    legacy.require(result["summary"].get("screening_complete") is True,
                   "Resolve operational/matching issues before human adjudication")
    out = deepcopy(result)
    findings = {f["id"]: f for f in out["findings"]}
    attribution = {r["finding_id"]: r["relation"] for r in out["alignment"]}
    for fid, row in decisions.items():
        legacy.keys(row, "finding_id decision reason")
        legacy.text(row["reason"])
        legacy.require(row["decision"] in {"tp", "fp"}, "Human decision must be tp or fp")
        legacy.require(fid in findings and attribution.get(fid) == "unmatched"
                       and findings[fid].get("screening", {}).get("decision") in DECISIONS,
                       "Human review may only adjudicate a screened extra finding")
        finding = findings[fid]
        finding["human_review"] = {**deepcopy(row), "reviewer": review["reviewer"]}
        finding["status"] = "extra_tp" if row["decision"] == "tp" else "fp"
    out.setdefault("binary_review_history", []).append(deepcopy(review))
    out["summary"] = summarize(out)
    return out


def queues(result: dict) -> dict:
    """Expose exactly two Judge verdict lists; errors are operational records."""
    out = {key: [] for key in ("possible_tp", "fp")}
    for finding in result.get("findings", []):
        decision = finding.get("screening", {}).get("decision")
        if decision not in DECISIONS or finding.get("status") not in DECISIONS:
            continue
        row = {"case_id": result["case_id"], "finding_id": finding["id"],
               "summary": finding["summary"], "root_cause": finding["root_cause"],
               "decision": finding["status"], "label": LABELS[finding["status"]],
               **{k: deepcopy(v) for k, v in finding["screening"].items() if k != "decision"}}
        if "human_review" in finding:
            row["human_review"] = deepcopy(finding["human_review"])
            row["judge_reason"] = row["reason"]
            row["reason"] = finding["human_review"]["reason"]
        out[finding["status"]].append(row)
    return out


def write_queues(output: Path, result: dict) -> None:
    for decision, rows in queues(result).items():
        write_json(output / f"{decision}.json", {"protocol_id": PROTOCOL_ID,
                   "label": LABELS[decision], "findings": rows,
                   "result_sha256": digest(output / "result.json")})


def _checked_ref(roots: dict, ref: dict) -> Path:
    root = Path(roots[ref["root_id"]]["path"]).resolve(strict=True)
    relative = Path(ref["path"])
    legacy.require(not relative.is_absolute() and ".." not in relative.parts, "Unsafe parent reference")
    path = (root / relative).resolve(strict=True)
    legacy.require(path.is_relative_to(root) and path.is_file(), "Parent reference escaped its root")
    legacy.require(digest(path) == ref["sha256"] and path.stat().st_size == ref["bytes"],
                   "Parent artifact identity changed")
    return path


def project_pilot(index: Path, output: Path) -> dict:
    """Offline projection of technically completed cases; pending cases stay pending."""
    index_bytes = index.read_bytes()
    data = json.loads(index_bytes)
    legacy.require(data.get("protocol_id") == "actaint-pilot-effective-stages-v1", "Unknown pilot index")
    legacy.require(not output.exists(), "Binary output directory must be new")
    roots = data["roots"]
    checked = []
    for root in roots.values():
        for ref in root["identity_files"]:
            path = _checked_ref(roots, ref)
            checked.append((path, ref["sha256"]))
    results, cases, excluded = [], [], []
    seen = set()
    for case in data["effective_cases"]:
        legacy.require(case["sample_id"] not in seen, "Duplicate sample in index")
        seen.add(case["sample_id"])
        if not case["case_status"].startswith("completed"):
            excluded.append({"sample_id": case["sample_id"], "case_status": case["case_status"]})
            continue
        path = _checked_ref(roots, case["result_ref"])
        checked.append((path, case["result_ref"]["sha256"]))
        parent = json.loads(path.read_text())
        legacy.require(parent["summary"].get("status") == "completed", "Index result is not completed")
        result = project_result(parent)
        result["derivation"] = {"kind": "offline_legacy_projection_not_new_judgment",
                                "parent_path": str(path), "parent_sha256": digest(path),
                                "new_model_calls": 0}
        results.append((case["sample_id"], result))
        cases.append({"sample_id": case["sample_id"], "case_id": result["case_id"],
                      "parent_result": deepcopy(case["result_ref"]), "summary": result["summary"]})
    output.mkdir(parents=True)
    (output / "index.snapshot.json").write_bytes(index_bytes)
    all_queues = {key: [] for key in ("possible_tp", "fp")}
    for sample, result in results:
        directory = output / "cases" / sample
        write_json(directory / "result.json", result)
        for decision, rows in queues(result).items():
            all_queues[decision].extend(rows)
    summary = {"protocol_id": PROTOCOL_ID, "model_calls": 0,
               "completed_cases": len(cases), "unstarted_or_incomplete_cases": excluded,
               "known_tp": sum(c["summary"].get("known_tp", 0) for c in cases),
               "known_fn": sum(c["summary"].get("known_fn", 0) for c in cases),
               "possible_tp": len(all_queues["possible_tp"]), "fp": len(all_queues["fp"]),
               "extra_tp": sum(c["summary"]["extra_tp"] for c in cases),
               "precision_is_final": False, "precision": None,
               "note": "Two-way projection of old screens, not a fresh model/human decision. Only explicit human review confirms extra TP. Old lack-of-support decisions remain possible_tp; FP is the Judge verdict, not a claim of human confirmation.",
               "cases": cases}
    write_json(output / "summary.json", summary)
    for decision, rows in all_queues.items():
        write_json(output / f"{decision}.json", {"label": LABELS[decision], "findings": rows})
    lines = ["GT 外发现：两类 Judge 结果", "", f"已完成案例：{len(cases)}；未启动或未完成：{len(excluded)}",
             f"已知 GT：TP {summary['known_tp']}，FN {summary['known_fn']}",
             f"可能是 TP（待人工确认）：{summary['possible_tp']}；FP（Judge 判定）：{summary['fp']}",
             "本文件由历史结果离线转换，不是新增模型判断。原判断理由和源码证据保持原样。",
             "旧记录中未能证明严重危害的报告保守归为可能是 TP；这不表示已证明漏洞成立。",
             "当前 precision 尚未定稿；可能是 TP 不计入已确认 TP。", ""]
    for decision, rows in all_queues.items():
        lines.extend([LABELS[decision], ""])
        for row in rows:
            lines.extend([f"{row['case_id']} / {row['finding_id']}", row["summary"],
                          "理由：" + row["reason"], "影响：" + row["impact"],
                          "前提：" + "；".join(row["preconditions"]), ""])
    with (output / "REPORT.txt").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines))
    write_json(output / "protocol.snapshot.json", json.loads(PROTOCOL.read_text()))
    snapshots = [Path(__file__), TOOLS / "judge_local_read_v5.py", PROTOCOL,
                 EXPERIMENT / "evaluation/prompts/screen-local-read-v5.txt",
                 EXPERIMENT / "evaluation/schemas-screen-v5/screen.json"]
    for source in snapshots:
        destination = output / "implementation" / source.relative_to(EXPERIMENT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write(source.read_bytes())
    legacy.require(all(digest(path) == expected for path, expected in checked), "A historical parent changed")
    write_json(output / "verification.json", {
        "protocol_id": PROTOCOL_ID, "new_model_calls": 0, "parent_artifacts_unchanged": True,
        "verified_parent_file_count": len(checked), "input_index_sha256": hashlib.sha256(index_bytes).hexdigest(),
        "implementation_sha256": digest(Path(__file__)), "policy_sha256": digest(PROTOCOL),
        "output_sha256": {p.relative_to(output).as_posix(): digest(p)
                          for p in output.rglob("*") if p.is_file()}})
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    project = sub.add_parser("project-pilot", help="Offline only; no inference")
    project.add_argument("--index", type=Path, required=True)
    project.add_argument("--output", type=Path, required=True)
    review = sub.add_parser("review", help="Apply an explicitly supplied human decision")
    review.add_argument("--result", type=Path, required=True)
    review.add_argument("--decisions", type=Path, required=True)
    review.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "project-pilot":
        summary = project_pilot(args.index, args.output)
        print(json.dumps({k: v for k, v in summary.items() if k != "cases"}, ensure_ascii=False))
    else:
        legacy.require(not args.output.exists(), "Review output must be new")
        result = apply_reviews(json.loads(args.result.read_text()), json.loads(args.decisions.read_text()))
        result["review_parent"] = {"path": str(args.result.resolve()), "sha256": digest(args.result)}
        write_json(args.output / "result.json", result)
        write_queues(args.output, result)
        print(json.dumps(result["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
