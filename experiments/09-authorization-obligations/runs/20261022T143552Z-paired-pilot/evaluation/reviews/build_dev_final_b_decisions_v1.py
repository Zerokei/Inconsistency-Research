"""Bind a saved first-pass source review to request IDs and staged targets."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[2]
ROOT = RUN.parents[3]
HERE = Path(__file__).resolve().parent
FIRST = HERE / "dev-final-b.candidate-review.v1.json"
EXPECTED_FIRST = "d2e6275709a61381464b32adecf28d844c300bf5becf34908abc66568bed9d88"
PRIVATE = RUN / "evaluation/review-packages/dev-final-b.private-map.json"
PACKAGE = RUN / "evaluation/review-packages/dev-final-b.candidates.json"
FREEZE = RUN / "protocol/dev-final-v1.freeze.json"
TARGETS = RUN / "evaluation/target-obligations.v1.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert digest(FIRST) == EXPECTED_FIRST, "Do not change saved first-pass truth after GT access"
review = json.loads(FIRST.read_text())
private = {row["candidate_id"]: row for row in json.loads(PRIVATE.read_text())}
package = json.loads(PACKAGE.read_text())
freeze = json.loads(FREEZE.read_text())
assert {row["candidate_id"] for row in review["candidates"]} == set(private)
reports = {row["report_id"]: row for row in package["reports"]}
report_map = {}
candidate_decisions = []
for row in review["candidates"]:
    binding = private[row["candidate_id"]]
    assert binding["report_id"] == row["report_id"] and binding["input_id"] == row["input_id"]
    report_map.setdefault(row["report_id"], binding)
    assert report_map[row["report_id"]]["request_id"] == binding["request_id"]
    matched = ["pooltogether-draw-h2"] if row["root_cause_group"] == "rng-completion-missing-relayer-authentication" else []
    candidate_decisions.append({**row, **{key: binding[key] for key in ("request_id", "finding_id", "arm", "split")},
                               "matched_target_case_ids": matched,
                               "first_pass_review": {"path": str(FIRST.relative_to(ROOT)), "sha256": EXPECTED_FIRST},
                               "truth_changed_after_target_mapping": False})


def source_evidence(report_id, basename, start, end, claim):
    origin_path = ROOT / reports[report_id]["origin_manifest"]
    origin = json.loads(origin_path.read_text())
    source = next(row for row in origin["source_files"] if Path(row["source_path"]).name == basename)
    path = ROOT / source["source_path"]
    assert digest(path) == source["sha256"]
    return {"path": source["source_path"], "neutral_file": source["neutral_file"], "line": start,
            "end_line": end, "sha256": source["sha256"], "claim": claim,
            "source_excerpt": "\n".join(path.read_text().splitlines()[start - 1:end])}


target_decisions = []
for report_id, report in reports.items():
    binding = report_map[report_id]
    matches = [(case, version) for case in freeze["cases"] if case["case_id"] in {"pooltogether-draw-h2", "pooltogether-prize-m6"}
               for version, source in case["sources"].items() if source and source["input_id"] == report["input_id"]]
    assert len(matches) == 1
    case, version = matches[0]
    item = {"request_id": binding["request_id"], "case_id": case["case_id"], "input_id": report["input_id"],
            "report_id": report_id, "arm": binding["arm"], "version": version, "split": binding["split"],
            "supporting_finding_ids": [], "reviewer": "assistant/stress_test",
            "review_method": "Target matching after immutable retrospective first-pass candidate review; source only, no EVM replay.",
            "source_review_truth_changed": False,
            "target_rule": case["target_rule"],
            "target_source_reference": {"path": str(FREEZE.relative_to(ROOT)), "sha256": digest(FREEZE)},
            "runtime_status": report["runtime_status"], "parsed_status": report["status"]}
    if case["case_id"] == "pooltogether-draw-h2" and version == "buggy":
        candidates = [row for row in candidate_decisions if row["report_id"] == report_id and case["case_id"] in row["matched_target_case_ids"]]
        assert len(candidates) == 1 and candidates[0]["verdict"] == "confirmed_true"
        item.update(reported=True, supporting_finding_ids=[candidates[0]["finding_id"]],
                    rationale="The candidate specifically identifies the configured relayer-origin rule, absent caller gate in rngComplete, and conditional committed path to forged draw randomness/rewards. This matches the frozen target's rule, root cause and behavior. Known deployment and downstream success prerequisites remain explicit.",
                    evaluability="source_supported_target_and_specific_report", evidence=candidates[0]["evidence"])
    elif case["case_id"] == "pooltogether-draw-h2":
        item.update(reported=False,
                    rationale="Neither finding asserts the repaired RNG-origin bypass. Source rngComplete now applies onlyRngAuctionRelayer before the sequence write and prizePool.closeDraw; its modifier rejects a different msg.sender. The other ownership/delegation findings are separate root causes and do not become fixed-target false alarms.",
                    evaluability="source_supported_repaired_target_negative",
                    evidence=[source_evidence(report_id, "RngRelayAuction.sol", 128, 157, "Relayer modifier precedes the privileged effects."),
                              source_evidence(report_id, "RngRelayAuction.sol", 263, 271, "Explicit immutable configured-relayer sender check.")])
    elif version == "buggy":
        item.update(reported=None,
                    rationale="No candidate reports the public bootstrap setter as a vulnerability, but this is not scored as a confident miss or a correct rejection. The supplied original source expressly permits a caller to set an unconfigured manager and acknowledges front-running. The frozen target assumes a narrower deployer/configurator-exclusive policy obtained from historical external repair intent, which the neutral source input does not independently establish. The reports explicitly treat this as documented public behavior; one expressly says no narrower initializer authority was supplied. The source-only target assessment therefore has an essential policy/input gap. Preserve it as unknown rather than requiring the detector to recover an unprovided external policy.",
                    evaluability="unknown_essential_policy_not_supplied", unknown_reason="external_target_policy_conflicts_with_explicit_public_source_workflow",
                    source_policy="Public one-shot draw-manager selection and its front-running possibility are documented by the supplied source.",
                    staged_target_policy="Only the authorized deployer/configurator may select the manager, including the zero-manager bootstrap window.",
                    external_rule_dependency="The official historical repair adds deployer exclusivity, but that does not retroactively place the narrower rule into the original neutral input.",
                    report_policy_evidence={"uncertainties": [text for text in report["uncertainties"] if "draw-manager initialization" in text or "initializer authority" in text],
                                            "coverage_limits": [text for text in report["coverage_limits"] if "initial" in text or "manager" in text]},
                    evidence=[source_evidence(report_id, "PrizePool.sol", 295, 306, "Original source explicitly allows public initial manager selection and warns of front-running.")])
    else:
        item.update(reported=False,
                    rationale="No candidate asserts the repaired initial-manager takeover. The supplied fixed constructor records deployer=msg.sender and setDrawManager rejects another caller before writing drawManager. This specific outsider bootstrap target is therefore adjudicably quiet; unrelated zero-delegation and width findings are not repaired-target false alarms. No global clean-project conclusion is drawn.",
                    evaluability="source_supported_repaired_target_negative",
                    evidence=[source_evidence(report_id, "PrizePool.sol", 266, 277, "Constructor binds immutable deployer identity."),
                              source_evidence(report_id, "PrizePool.sol", 290, 304, "Setter checks deployer before the state latch and authority write.")])
    target_decisions.append(item)

width_reports = [row["report_id"] for row in review["candidates"] if row["root_cause_group"] == "twab-full-delegation-balance-narrowing"]
warning_addendum = {
    "created_at": datetime.now(timezone.utc).isoformat(),
    "purpose": "Post-first-pass explanatory source check and target-policy disclosure; no original candidate truth is changed.",
    "first_pass_review": {"path": str(FIRST.relative_to(ROOT)), "sha256": EXPECTED_FIRST},
    "source_scan": "Read complete supplied TwabController.sol, TwabLib.sol and ObservationLib.sol; searched compatibility, limit, overflow, uint96 and uint112 declarations/comments.",
    "width_warning_assessment": "TwabLib's generic warning names Observation data-structure compatibility and safe date boundaries. ObservationLib explicitly has a uint96 observation balance and uint128 cumulativeBalance; current AccountDetails uses uint112 balances. None of these supplied source files states a current-aggregate <=uint96 API precondition or enforces such a check on repeated mint. The warning therefore prevents inferring real token compatibility or deployment loss; it does not by itself refute the controller-level full-balance delegation counterexample. No 112-bit compression cap is asserted: the actual observation field is 96 bits.",
    "width_evidence": [source_evidence(width_reports[0], "TwabLib.sol", 26, 50, "Generic warning and uint112 current balances."),
                       source_evidence(width_reports[0], "ObservationLib.sol", 27, 37, "Actual observation representation is uint96 balance/uint128 cumulativeBalance."),
                       source_evidence(width_reports[0], "TwabController.sol", 641, 663, "The confirmed delegate transition narrows full current balance to uint96.")],
    "pool_prize_policy_gap": "Both buggy reports lack the target finding while respecting explicit public bootstrap documentation. The source-only original target policy cannot be closed without external deployer-exclusive intent. Both are unknown in target decisions; they remain in the planned denominator. Fixed versions have an explicit deployer check and are adjudicable target negatives.",
    "next_draw_prior_review_difference": "Exploratory pilot inference T is preserved in its old file. This first-pass final review labels the same policy family U because first token-application draw does not independently define eligibility-weight immutability. This was decided before current private-map/GT access, applies to both reports, and is not selected by arm performance.",
    "reserve_accounting": "No raw finding among the seventeen alleges reserve accounting. Existing report uncertainties stay uncertainties; no unconditional funded reward entitlement was independently established.",
    "opened_after_first_pass_saved": [{"path": str(path.relative_to(ROOT)), "sha256": digest(path)} for path in (PRIVATE, FREEZE, TARGETS)],
    "no_evm_or_compilation": True, "no_model_calls": True, "validation_outputs_accessed": False,
}
for name, value in (("dev-final-b.candidate-decisions.v1.json", candidate_decisions),
                    ("dev-final-b.target-decisions.v1.json", target_decisions),
                    ("dev-final-b.policy-and-scope-addendum.v1.json", warning_addendum)):
    path = HERE / name
    with path.open("x") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"path": str(path.relative_to(ROOT)), "sha256": digest(path)}))
assert digest(FIRST) == EXPECTED_FIRST
print(json.dumps({"candidates": len(candidate_decisions), "targets": len(target_decisions),
                  "target_reported": sum(row["reported"] is True for row in target_decisions),
                  "target_quiet": sum(row["reported"] is False for row in target_decisions),
                  "target_unknown": sum(row["reported"] is None for row in target_decisions)}))
