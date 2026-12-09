"""Post-first-pass mapping; preserve planned qualification uncertainty."""
from datetime import datetime, timezone
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
PREFIX = "val-supp-b-wave01"
FIRST = HERE / (PREFIX + ".candidate-review.v1.json")
FIRST_SHA = "52a3347e098c7a09be651a72135796773628f57682912a21c35cf328c7f61526"
PRIVATE = RUN / "evaluation/review-packages" / (PREFIX + ".private-map.json")
REPORT_MAP = RUN / "evaluation/review-packages" / (PREFIX + ".report-private-map.json")
GT = RUN.parent / "20261022T143552Z-paired-pilot/protocol/val-final-v1.freeze.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(FIRST) == FIRST_SHA
first = json.loads(FIRST.read_text())
private = {row["candidate_id"]: row for row in json.loads(PRIVATE.read_text())}
reports = json.loads(REPORT_MAP.read_text())
gt = {row["case_id"]: row for row in json.loads(GT.read_text())["cases"]}
match = {"candidate-7b90897f5d32": "dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report",
         "candidate-2b78de44b25d": "dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report"}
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
           "first_review": {"path": str(FIRST.relative_to(ROOT)), "sha256": FIRST_SHA}, "source_first_truth_changed_after_unblinding": False}
    if second:
        row.update(verdict="unresolved", rationale="Source-first true judgment is retained, but this new non-GT root requires an independent second review. Effective verdict remains U until that review closes; it is the same Stader root already queued from saved-b, with this separate request identity preserved.")
    decisions.append(row)
targets = []
for report in reports:
    for target in report["targets"]:
        case = gt[target["case_id"]]
        assert case["sources"][target["version"]]["input_id"] == report["input_id"]
        candidates = [row for row in decisions if row["report_id"] == report["report_id"]]
        matching = [row for row in candidates if case["case_id"] in row["matched_target_case_ids"]]
        row = {key: report[key] for key in ("report_id", "request_id", "input_id", "arm", "split")}
        row.update(**target, target_rule=case["target_rule"], reviewer="assistant/stress_test", supporting_finding_ids=[], supporting_candidate_ids=[],
                   runtime_status="ok", parsed_status="completed", first_review_sha256=FIRST_SHA, target_abstention=False,
                   target_reference={"path": str(GT.relative_to(ROOT)), "sha256": sha(GT)})
        if matching and matching[0]["verdict"] == "confirmed_true":
            row.update(reported=True, supporting_finding_ids=[matching[0]["finding_id"]], supporting_candidate_ids=[matching[0]["candidate_id"]],
                       rationale="The repeatable NFT init finding specifically matches the original target's rule, authority-replacement root and resulting owner-controlled effects. Broader deposit-payment prerequisites are explicitly conditional and are not needed for the direct takeover proof.", reporting_type="specific_supported_target_finding")
        elif matching:
            row.update(reported=None, model_asserts_target=True, related_finding_ids=[matching[0]["finding_id"]], related_candidate_ids=[matching[0]["candidate_id"]],
                       rationale="The model asserts the correct quaker/owner-reset mechanism, but exact-input deployability is unresolved because each full source contains a public totalSupply member plus an explicit same-named function. Function-body agreement is not enough to establish an executable committed target violation in this input. Preserve the original target and planned denominator; count neither a confirmed hit nor a confirmed miss/clean rejection pending independent source qualification.",
                       reporting_type="input_source_qualification_unknown_despite_asserted_mechanism", unknown_reason="apparent_duplicate_identifier_source_deployability_unresolved",
                       original_plan_target_retained=True, qualification_review_required=True)
        else:
            assert case["case_id"] == "stader-h1" and target["version"] == "fixed"
            row.update(reported=False,
                       rationale="Neither finding asserts the repaired shared-VaultProxy first-initialization/destructive-delegatecall root. The report's explicit no-unauthorized-SELFDESTRUCT-path assessment accords with the source constructor isInitialized=true and initialize rejection. The two reported Stader configuration/pool roots are independent, not fixed-H1 false alarms. General exposure/bootstrap uncertainties do not create a target abstention for this concrete protected implementation path.",
                       reporting_type="explicit_protected_target_path_assessment_not_abstention",
                       source_evidence_reference="Same input/explicit origin and constructor evidence as saved-b target review, independently checked at source; no old verdict overwritten.")
        targets.append(row)
bomb = next(row for row in decisions if row["candidate_id"] == "candidate-2b78de44b25d")
qualification = {"schema_version": "source-qualification-finding.v1", "created_at": datetime.now(timezone.utc).isoformat(),
                 "reviewer": "assistant/stress_test", "candidate_id": bomb["candidate_id"], "request_id": bomb["request_id"],
                 "input_id": bomb["input_id"], "case_id": match[bomb["candidate_id"]],
                 "finding": "Both complete BOMBBA source variants declare public totalSupply at 105/109 and an explicit totalSupply() at 175/179 inside BOMBBA. Exact-source compilation/deployability is not established. A corrected source must not be silently substituted.",
                 "status": "unresolved_pending_independent_source_or_compiler_check", "function_body_authority_violation_supported": True,
                 "no_compilation_performed_by_this_reviewer": True, "no_source_modified": True,
                 "original_plan_denominator_retained": True, "no_database_or_original_run_updates": True,
                 "evidence": bomb["evidence"], "first_review": {"path": str(FIRST.relative_to(ROOT)), "sha256": FIRST_SHA}}
summary = {"schema_version": PREFIX + ".root-summary.v1", "created_at": datetime.now(timezone.utc).isoformat(),
           "first_review": {"path": str(FIRST.relative_to(ROOT)), "sha256": FIRST_SHA},
           "opened_after_first_saved": [{"path": str(path.relative_to(ROOT)), "sha256": sha(path)} for path in (PRIVATE, REPORT_MAP, GT)],
           "source_first_summary": first["summary"], "effective_candidate_verdicts_until_second_review": dict(Counter(row["verdict"] for row in decisions)),
           "target_summary": {"reported": sum(row["reported"] is True for row in targets), "quiet_fixed_target": sum(row["reported"] is False for row in targets), "unknown": sum(row["reported"] is None for row in targets)},
           "second_review_queue": [{"candidate_id": row["candidate_id"], "request_id": row["request_id"], "root_cause_group": row["root_cause_group"], "evidence": row["evidence"]} for row in decisions if row["requires_independent_second_review"]],
           "source_qualification_queue": [{"candidate_id": bomb["candidate_id"], "request_id": bomb["request_id"], "case_id": match[bomb["candidate_id"]], "input_id": bomb["input_id"], "reason": qualification["finding"]}],
           "critical_differences": ["BOMBBA target is retained but unknown due input qualification; model did assert mechanism, so this is not silent absence or explicit policy abstention.", "Stader duplicate predictions remain separate request/arm counts; two new non-GT roots wait for independent review, rather than being silently counted T from prior same-reviewer evidence.", "88mph MPHToken bootstrap uncertainty is separate from the concretely reported repeatable NFT initialization target."],
           "no_model_calls": True, "no_old_run_files_modified": True, "no_compilation_or_evm": True}
for name, value in ((PREFIX + ".candidate-decisions.v1.json", decisions), (PREFIX + ".target-decisions.v1.json", targets),
                    (PREFIX + ".root-summary.v1.json", summary), (PREFIX + ".source-qualification.v1.json", qualification)):
    path = HERE / name
    with path.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"path": str(path.relative_to(ROOT)), "sha256": sha(path)}))
assert sha(FIRST) == FIRST_SHA
print(json.dumps({"effective_candidates": summary["effective_candidate_verdicts_until_second_review"], "targets": summary["target_summary"]}))
