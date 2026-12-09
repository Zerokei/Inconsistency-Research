"""Restore each failed finding independently, then publish a new review view."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import shutil

import judge_binary_screen_v1 as binary
import judge_effective_review_v2 as review
import judge_screen_compat_v2 as compat
from llm_judge_v9 import verify_prepared

TARGETS = {
    "sample-94a3af0f3d62468bcaba": ("F-5", "F-2"),
    "sample-0d3e01406192306dbc8e": ("F-6", "F-7", "F-8", "F-9", "F-22", "F-35"),
}
FINDING_FIELDS = ("id", "summary", "root_cause", "in_scope", "evidence")


def find_call(calls, finding, sources):
    matches = []
    for path in sorted(calls.glob("*.stage.json")):
        if compat.read(path).get("stage") != "screen":
            continue
        prefix = path.with_name(path.name.replace(".stage.json", ""))
        job = compat.read(prefix.with_suffix(".codex-job.json"))
        payload = json.loads(job["payload"]["messages"][1]["content"])
        if payload["finding"]["id"] != finding["id"]:
            continue
        compat.require(payload["finding"] == {k: finding[k] for k in FINDING_FIELDS},
                       "Screen finding identity differs")
        compat.require(payload["source_files"] == [{"path": s["path"], "line_count": len(s["text"].splitlines())}
                                                   for s in sources], "Source inventory differs")
        matches.append(prefix)
    compat.require(len(matches) == 1, "Need one unambiguous saved screen call")
    return matches[0]


def apply_findings(result, replies, proofs):
    """Only successful target screens change; other failures remain pending."""
    out = deepcopy(result)
    findings = {f["id"]: f for f in out["findings"]}
    alignment = {a["finding_id"]: a for a in out["alignment"]}
    errors = {e.get("finding_id") for e in out["errors"] if e.get("stage") == "screen"}
    for fid, reply in replies.items():
        f = findings[fid]
        compat.require(f["status"] == "evaluation_incomplete" and not f.get("human_review")
                       and f.get("in_scope") is True and alignment[fid]["relation"] == "unmatched"
                       and fid in errors, "Finding was changed or is not an incomplete unmatched screen")
        binary.validate_screening(reply, out["sources"])
        f.update(screening=deepcopy(reply), screening_status=reply["decision"], status=reply["decision"],
                 verdict_label=binary.LABELS[reply["decision"]],
                 recovery={"protocol_id": compat.PROTOCOL_ID, "proof": proofs[fid],
                           "new_model_calls": 0, "individual_human_reaudit": False})
    removed = [e for e in out["errors"] if e.get("stage") == "screen" and e.get("finding_id") in replies]
    out["errors"] = [e for e in out["errors"] if e not in removed]
    out.setdefault("screen_recovery_history", []).append({"protocol_id": compat.PROTOCOL_ID,
        "recovered_findings": list(replies), "superseded_errors": removed, "new_model_calls": 0})
    out["summary"] = binary.summarize(out)
    for key in result:
        if key not in {"findings", "errors", "summary", "screen_recovery_history"}:
            compat.require(out[key] == result[key], f"Protected case field changed: {key}")
    for before, after in zip(result["findings"], out["findings"], strict=True):
        if before["id"] not in replies:
            compat.require(before == after, "Non-target finding changed")
    return out


def restore(parent, output):
    parent, output = Path(parent).resolve(), Path(output).resolve()
    exp = Path(__file__).resolve().parents[1]
    prepared = exp / "evaluation/judge-tranches/20261031-remaining-all-v1-prepared"
    run = exp / "evaluation/judge-tranches/20261031-remaining-all-v1-run"
    review.verify(parent)
    compat.require(not output.exists(), "Recovery output must be new")
    entries = {r["sample_id"]: r for r in compat.read(parent / "human-review.json")["cases"]}
    historical = {}; cases = {}
    run_seal = compat.read(run / "finalization.json")["files_sha256"]
    for sid in TARGETS:
        result_path = Path(entries[sid]["result_path"])
        result = compat.read(result_path)
        bundle = verify_prepared(prepared / "inputs" / sid)
        compat.require(result["sources"] == bundle["sources"] and result["report_blocks"] == bundle["report_blocks"],
                       "Frozen case input differs")
        for path in (run / "cases" / sid).rglob("*"):
            if path.is_file():
                digest = compat.sha(path)
                compat.require(run_seal.get(path.relative_to(run).as_posix()) == digest, "Original case seal differs")
                historical[str(path)] = digest
        historical[str(result_path)] = compat.sha(result_path)
        cases[sid] = (result_path, result, bundle)
    output.mkdir(parents=True)
    review.write(output / "plan.json", {
        "protocol_id": compat.PROTOCOL_ID, "parent_review": str(parent), "target_findings": TARGETS,
        "user_instruction": "按 finding 恢复这 6 条，再针对另外 2 条修正兼容机制，仅在仍无法恢复时重新执行 screen",
        "workflow": ["recover_existing_compatibility", "recover_new_narrow_compatibility", "rerun_only_still_unrecoverable_screen"],
        "this_command_model_calls": 0, "raw_verdicts_preserved": True,
        "matching_and_successful_screens_unchanged": True})
    accepted = {sid: {} for sid in TARGETS}; proofs = {sid: {} for sid in TARGETS}
    attempts = []; unresolved = []
    # Complete the six already-valid recoveries before trying the new rules.
    for allow_new in (False, True):
        for sid, targets in TARGETS.items():
            _, result, bundle = cases[sid]
            findings = {f["id"]: f for f in result["findings"]}
            for fid in targets:
                if fid in accepted[sid]:
                    continue
                prefix = find_call(run / "cases" / sid / "calls", findings[fid], bundle["sources"])
                try:
                    reply, proof = compat.checked_call(prefix, bundle["sources"], allow_new_compat=allow_new)
                    proof_path = output / "findings" / sid / (fid + ".json")
                    review.write(proof_path, {"finding_id": fid, "response": reply, "proof": proof,
                                             "phase": "new_compatibility" if allow_new else "existing_compatibility"})
                    accepted[sid][fid] = reply; proofs[sid][fid] = str(proof_path)
                    attempts.append({"sample_id": sid, "finding_id": fid, "phase": allow_new,
                                     "status": "recovered", "decision": reply["decision"]})
                except ValueError as error:
                    record = {"sample_id": sid, "finding_id": fid, "phase": allow_new,
                              "status": "not_recoverable", "reason": str(error)}
                    attempts.append(record)
                    if allow_new:
                        unresolved.append(record)
    replacements = {}
    for sid, (path, result, _) in cases.items():
        projected = apply_findings(result, accepted[sid], proofs[sid])
        destination = output / "cases" / sid / "result.json"
        review.write(destination, projected)
        binary.write_queues(destination.parent, projected)
        replacements[sid] = {"result_path": str(destination), "expected_parent_sha256": compat.sha(path)}
    aggregate = review.compose(parent, replacements, output / "effective-review", protocol=compat.PROTOCOL_ID,
                               provenance={"finding_proofs": str(output / "findings")},
                               new_usage={"cli_tasks_started": 0, "tokens_observed": 0,
                                          "historical_usage_retained_in_original_runs": True})
    counts = dict(Counter(reply["decision"] for values in accepted.values() for reply in values.values()))
    summary = {"protocol_id": compat.PROTOCOL_ID, "recovered_findings": sum(map(len, accepted.values())),
               "existing_compatibility_recoveries": sum(a["status"] == "recovered" and not a["phase"] for a in attempts),
               "new_compatibility_recoveries": sum(a["status"] == "recovered" and a["phase"] for a in attempts),
               "recovered_verdicts": counts, "unresolved_findings": unresolved, "new_model_calls": 0,
               "new_tokens": 0, "effective_review": str(output / "effective-review"),
               "pending_review": aggregate["pending_review"], "reference_metrics_unchanged": True}
    review.write(output / "summary.json", summary)
    review.write(output / "attempts.json", attempts)
    review.write(output / "replacements.json", replacements)
    review.write(output / "historical-files.json", historical)
    for path, digest in historical.items():
        compat.require(compat.sha(path) == digest, "Historical case files changed during recovery")
    review.write(output / "verification.json", {"historical_files_unchanged": len(historical),
        "other_findings_unchanged": True, "model_verdicts_unchanged": True,
        "matching_unchanged": True, "new_model_calls": 0, "pending_screens": len(unresolved)})
    (output / "REPORT.txt").write_text("\n".join([
        "ACTaint：HPAY / Holograph 按 finding 恢复", "",
        f"已恢复 {summary['recovered_findings']}/8 条；原兼容 {summary['existing_compatibility_recoveries']} 条，新兼容 {summary['new_compatibility_recoveries']} 条。",
        f"恢复出的原判断：可能 TP {counts.get('possible_tp', 0)}，FP {counts.get('fp', 0)}；仍未完成 {len(unresolved)}。",
        "新增模型调用 0，新增 tokens 0。原失败调用、响应与已消耗用量全部保留。",
        "新搜索兼容要求同任务中存在等价成功字面搜索；新引文兼容仅允许同起点的完整逐字引文结束行 +1，并验证实际读取覆盖。",
        "按 finding 接纳，不因另一条不能恢复而丢弃已经通过的答复。未改变 GT、strict/lenient 匹配及其他成功核查。",
        "可能 TP 仍需用户确认，本次为程序兼容恢复，不是人工裁决或重新推理。",
        f"当前有效队列：{output / 'effective-review/HUMAN-REVIEW.txt'}", ""]))
    snapshot = output / "code"; snapshot.mkdir()
    for name in ("judge_screen_compat_v2.py", "judge_screen_finding_recovery_v2.py", "judge_effective_review_v2.py"):
        shutil.copyfile(exp / "tools" / name, snapshot / name)
    shutil.copyfile(exp / "evaluation/protocol-screen-finding-compat-v2.json", output / "protocol.json")
    review.seal(output)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-review", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(restore(args.parent_review, args.output), ensure_ascii=False))
