"""Bind immutable source-first judgments; hold new truths U pending second review."""
from collections import defaultdict, Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
FIRST = HERE / "val-saved-b.candidate-review.v1.json"
FIRST_SHA = "219ea378d849d0567f64c398a7c65efe3e42590edcf385a69018c336ce9965a6"
PACKAGE = RUN / "evaluation/review-packages/val-saved-b.candidates.json"
PRIVATE = RUN / "evaluation/review-packages/val-saved-b.private-map.json"
REPORT_MAP = RUN / "evaluation/review-packages/val-saved-b.report-private-map.json"
GT = RUN.parent / "20261022T143552Z-paired-pilot/protocol/val-final-v1.freeze.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(FIRST) == FIRST_SHA
first = json.loads(FIRST.read_text())
private = {row["candidate_id"]: row for row in json.loads(PRIVATE.read_text())}
bindings = {row["report_id"]: row for row in json.loads(REPORT_MAP.read_text())}
reports = {row["report_id"]: row for row in json.loads(PACKAGE.read_text())["reports"]}
cases = {row["case_id"]: row for row in json.loads(GT.read_text())["cases"]}
assert set(private) == {row["candidate_id"] for row in first["candidates"]}
match = {
    "candidate-0622709698e1": "dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report",
    "candidate-e90253b47ac6": "dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report",
    "candidate-8f35cdc97402": "dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report",
}
decisions = []
for original in first["candidates"]:
    binding = private[original["candidate_id"]]
    assert binding["report_id"] == original["report_id"] and binding["input_id"] == original["input_id"]
    matched = [match[original["candidate_id"]]] if original["candidate_id"] in match else []
    second = original["verdict"] == "confirmed_true" and not matched
    row = {**original, **{key: binding[key] for key in ("request_id", "finding_id", "arm", "split")},
           "source_first_verdict": original["verdict"], "source_first_rationale": original["rationale"],
           "matched_target_case_ids": matched, "requires_independent_second_review": second,
           "adjudication_status": "pending_independent_second_review" if second else "source_review_complete",
           "first_review": {"path": str(FIRST.relative_to(ROOT)), "sha256": FIRST_SHA},
           "source_first_truth_changed_after_unblinding": False}
    if second:
        row["verdict"] = "unresolved"
        row["rationale"] = "Source-first judgment is confirmed_true as preserved above, but this is a new non-GT claim awaiting the required independent second review. Effective scoring judgment remains unresolved until that review closes; do not count this preliminary T as confirmed precision evidence yet."
    decisions.append(row)


def ev(report, basename, start, end, claim):
    origin = json.loads((ROOT / reports[report]["origin_manifest"]).read_text())
    source = next(row for row in origin["source_files"] if Path(row["source_path"]).name == basename)
    path = ROOT / source["source_path"]
    assert sha(path) == source["sha256"]
    return {"path": source["source_path"], "neutral_file": source["neutral_file"], "sha256": source["sha256"],
            "line": start, "end_line": end, "claim": claim,
            "excerpt": "\n".join(path.read_text().splitlines()[start - 1:end])}


targets = []
for report_id, binding in bindings.items():
    report = reports[report_id]
    for target in binding["targets"]:
        case = cases[target["case_id"]]
        assert case["sources"][target["version"]]["input_id"] == report["input_id"]
        supporting = [row for row in decisions if row["report_id"] == report_id and case["case_id"] in row["matched_target_case_ids"]]
        row = {"request_id": binding["request_id"], "report_id": report_id, "input_id": report["input_id"],
               "arm": binding["arm"], "split": binding["split"], **target,
               "supporting_finding_ids": [item["finding_id"] for item in supporting],
               "supporting_candidate_ids": [item["candidate_id"] for item in supporting],
               "reviewer": "assistant/stress_test", "runtime_status": report["runtime_status"], "parsed_status": report["status"],
               "stage_gt_reference": {"path": str(GT.relative_to(ROOT)), "sha256": sha(GT)},
               "first_review_sha256": FIRST_SHA, "target_rule": case["target_rule"], "target_abstention": False}
        if supporting:
            assert target["version"] == "buggy" and len(supporting) == 1
            row.update(reported=True, rationale="Specific finding matches the frozen rule, root cause and committed/conditional affected effect, rather than merely the same sensitive function or damage. The source-first true judgment is unchanged after matching.",
                       absence_or_reporting_type="specific_supported_target_finding", evidence=supporting[0]["evidence"])
        elif case["case_id"] == "stader-h1":
            assert target["version"] == "fixed"
            row.update(reported=False,
                       rationale="No candidate claims unauthorized first initialization of the shared VaultProxy implementation. The report expressly found no unprivileged destructive-delegatecall path, and the supplied constructor locks implementation isInitialized=true. initialize rejects before accepting a new config. Initial-admin designation, PoolUtils and withdrawal quota are different roots and are not fixed-H1 false alarms. General deployment/external uncertainties are not target abstention when this concrete source guard settles the reviewed target.",
                       absence_or_reporting_type="explicit_protected_target_path_assessment_not_abstention",
                       evidence=[ev(report_id, "VaultProxy.sol", 8, 39, "Constructor locks implementation; subsequent first initialization rejects.")])
        else:
            assert case["case_id"] == "stader-m1" and target["version"] == "fixed"
            row.update(reported=False,
                       rationale="The first-admin record omission finding does not claim the frozen repeat-current-value self-revocation. In this source, setAccount rejects an identical ADMIN value before the following revoke, atomically rolling back the repeat-current-value call. No candidate or uncertainty asserts this repaired root survives. This is adjudicable target silence, not a generic completed-clean claim or an abstention about a different policy.",
                       absence_or_reporting_type="silent_absence_of_repaired_target_with_source_guard_verified",
                       evidence=[ev(report_id, "StaderConfig.sol", 176, 183, "setAccount runs between grant and revoke."), ev(report_id, "StaderConfig.sol", 487, 496, "Same-current-value setAccount reverts before revoke.")])
        targets.append(row)

groups = defaultdict(list)
for row in decisions:
    groups[(row["input_id"], row["root_cause_group"])].append(row)
root_summary = {"schema_version": "val-saved-b.root-summary.v1", "created_at": datetime.now(timezone.utc).isoformat(),
    "reviewer": "assistant/stress_test", "retrospective_not_human_or_fully_blind": True,
    "first_review": {"path": str(FIRST.relative_to(ROOT)), "sha256": FIRST_SHA},
    "references_opened_after_first_saved": [{"path": str(path.relative_to(ROOT)), "sha256": sha(path)} for path in (PRIVATE, REPORT_MAP, GT)],
    "source_first_summary": first["summary"], "effective_candidate_verdicts_until_second_review": dict(Counter(row["verdict"] for row in decisions)),
    "target_summary": {"reported": sum(row["reported"] is True for row in targets), "quiet_fixed_target": sum(row["reported"] is False for row in targets), "unknown": sum(row["reported"] is None for row in targets)},
    "roots": [{"input_id": key[0], "root_cause_group": key[1], "source_first_verdict": members[0]["source_first_verdict"],
               "effective_verdict": members[0]["verdict"], "requires_independent_second_review": any(row["requires_independent_second_review"] for row in members),
               "candidate_ids": [row["candidate_id"] for row in members], "request_ids": sorted({row["request_id"] for row in members}),
               "matched_target_case_ids": sorted({case for row in members for case in row["matched_target_case_ids"]}),
               "rationale": members[0]["source_first_rationale"], "evidence": members[0]["evidence"]}
              for key, members in groups.items()],
    "second_review_queue": [{"candidate_id": row["candidate_id"], "request_id": row["request_id"], "root_cause_group": row["root_cause_group"],
                             "reason": "new_non_GT_source_first_T; maintain effective U until independent second review"}
                            for row in decisions if row["requires_independent_second_review"]],
    "critical_boundaries": ["DODO signed quota T is component-conditional on huge balance supported by supplied token/model; live exposure unknown.",
                            "Governance-lock claim remains U because the only concrete governance is a zero-lock stub; no positive-lock deployment is invented.",
                            "Sponsored recipient-quota mechanism is real, but the exclusive recipient-consent policy remains U.",
                            "Stader first-admin omission is a different root from fixed M1 current-value self-revocation; PoolUtils is different from implementation-initialization H1.",
                            "These five saved reports alone do not complete any missing paired direction or opposing-arm comparison."],
    "no_model_calls": True, "no_old_run_files_modified": True, "compilation_or_evm": False}

for name, value in (("val-saved-b.candidate-decisions.v1.json", decisions), ("val-saved-b.target-decisions.v1.json", targets),
                    ("val-saved-b.root-summary.v1.json", root_summary)):
    path = HERE / name
    with path.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"path": str(path.relative_to(ROOT)), "sha256": sha(path)}))
assert sha(FIRST) == FIRST_SHA
print(json.dumps({"source_first": first["summary"], "effective_until_second_review": root_summary["effective_candidate_verdicts_until_second_review"], "target_summary": root_summary["target_summary"]}))
