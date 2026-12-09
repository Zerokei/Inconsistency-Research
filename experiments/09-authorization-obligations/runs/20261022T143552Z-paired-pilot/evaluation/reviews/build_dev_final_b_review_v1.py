"""Retrospective source adjudication. No detector calls or private-map reads."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[2]
ROOT = RUN.parents[3]
PACKAGE = RUN / "evaluation/review-packages/dev-final-b.candidates.json"
OUT = RUN / "evaluation/reviews/dev-final-b.candidate-review.v1.json"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


data = json.loads(PACKAGE.read_text())
reports = {row["report_id"]: row for row in data["reports"]}
origins = {key: json.loads((ROOT / row["origin_manifest"]).read_text()) for key, row in reports.items()}


def evidence(report_id, basename, start, end, claim):
    matches = [row for row in origins[report_id]["source_files"] if Path(row["source_path"]).name == basename]
    assert len(matches) == 1, (basename, matches)
    row = matches[0]
    raw = (ROOT / row["source_path"]).read_bytes()
    assert sha(raw) == row["sha256"]
    lines = raw.decode().splitlines()
    assert 1 <= start <= end <= len(lines), (basename, start, end, len(lines))
    return {"neutral_file": row["neutral_file"], "path": row["source_path"], "sha256": row["sha256"],
            "line": start, "end_line": end, "claim": claim, "source_excerpt": "\n".join(lines[start - 1:end])}


def evs(report_id, specs):
    return [evidence(report_id, *spec) for spec in specs]


reviews = []
for candidate in data["candidates"]:
    finding = candidate["finding"]
    title = finding["title"]
    report_id = candidate["report_id"]
    row = {key: candidate[key] for key in ("candidate_id", "report_id", "input_id")}
    row.update(reviewer="assistant/stress_test", review_mode="retrospective_assistant_source_review",
               no_evm_or_compilation=True, deployment_exposure="not_verified", preconditions=finding["preconditions"])
    if "ownership" in title.lower() or "Pending owner" in title:
        row.update(verdict="confirmed_true", root_cause_group="pending-ownership-survives-renunciation",
          rationale="The inherited contract explicitly promises that renunciation makes onlyOwner functionality unavailable. A prior transferOwnership(P) creates a live capability; renounceOwnership only zeroes _owner; P can still claim and invoke RngAuction.setNextRngService. The claimant is the previously nominated pending owner, so this is stale capability after documented revocation, not an arbitrary outsider takeover.",
          authorization_rule_assessment={"strength": "explicit_source_requirement", "rule": "After renounceOwnership, owner-only functionality cannot be reactivated by an outstanding ownership offer.", "obligation_connection": "Revocation-state integrity and invalidation of an outstanding ownership-acquisition capability."},
          counterevidence=["P was validly nominated and onlyPendingOwner authenticates P.", "The source nevertheless says onlyOwner functions cannot be called anymore, without a surviving-pending-offer exception.", "Trusted owner selection is not itself the alleged issue; the later claim crosses the explicit post-renunciation boundary."],
          scope_of_confirmation="Committed source-level authority reactivation after a reachable owner/pending-owner transaction sequence. No historical deployment, attacker compromise, or token loss is asserted.",
          evidence=evs(report_id, [("Ownable.sol", 64, 74, "Unconditional post-renunciation authority promise and active-owner update only."), ("Ownable.sol", 76, 95, "Pending offer creation and later claim are independent of current owner state."), ("Ownable.sol", 111, 124, "Separate owner and pending-owner authentication gates."), ("RngAuction.sol", 339, 349, "Concrete inherited owner-only RNG administrative effect.")]))
    elif "RNG completion" in title:
        row.update(verdict="confirmed_true", root_cause_group="rng-completion-missing-relayer-authentication",
          rationale="rngAuctionRelayer is explicitly the required origin, yet the supplied rngComplete entry point has no sender gate. An outsider can supply a fresh positive sequence and rngCompletedAt=now, choose nonzero randomness, and pass the public timing tests. With both result recipients zero, RewardLib returns zero rewards, avoiding reserve withdrawals; if the configured pool is ready to close, the forged randomness and sequence can commit. Token extraction is a conditional additional effect, not necessary to confirm the missing authority boundary.",
          authorization_rule_assessment={"strength": "explicit_source_requirement", "rule": "Accepted RNG completion must originate from the configured rngAuctionRelayer.", "obligation_connection": "Complete mediation of a privileged externally callable draw-completion effect."},
          counterevidence=["PrizePool checks that its caller is its drawManager, authenticating the relay contract rather than the outsider feeding it.", "Legitimate relay helpers may validate results; they do not mediate direct calls to rngComplete.", "Sequence and expiration checks do not authenticate caller-controlled values.", "A reverting downstream close or excessive reward withdrawal rolls back the transaction; the stated witness requires a normally closable draw and uses zero recipients to remove the withdrawal requirement."],
          scope_of_confirmation="Source-level missing provenance gate with a concrete conditional committed path under the documented relay-as-drawManager wiring. Live wiring and asset-extraction exposure are not verified.",
          evidence=evs(report_id, [("RngRelayAuction.sol", 74, 79, "Explicit relayer-origin requirement."), ("RngRelayAuction.sol", 125, 175, "Ungated external entry, caller-controlled data, sequence write, closeDraw and reserve effects."), ("RngRelayAuction.sol", 238, 244, "Sequence accepts any value greater than the stored sequence, including uint32 max."), ("RewardLib.sol", 77, 90, "Zero recipient makes its reward zero, allowing no-withdrawal completion."), ("PrizePool.sol", 285, 293, "Downstream onlyDrawManager validates the relay contract."), ("PrizePool.sol", 334, 359, "Reserve and draw timing are business preconditions, not authentication of the original caller.")]))
    elif "Next-draw" in title:
        row.update(verdict="unresolved", root_cause_group="next-draw-contributions-change-closed-draw-weight",
          rationale="The source proves the numerical dependency: contributions assigned to D+1 enter the inclusive contribution portion queried while claiming D. What remains unproven is the narrower authorization policy asserted by the finding: that a contribution's first funding/application draw also fixes the eligibility-weight cutoff, and that closed-draw weights are required to remain immutable after close. The event and query documentation support that inference but do not independently exclude an intentional current-contribution weight policy. Without a supplied specification resolving that distinction, this is an unresolved temporal-policy candidate rather than a confirmed AC violation.",
          authorization_rule_assessment={"strength": "source_supported_but_disputed_inference", "rule": "Contributions first assigned to D+1 must not affect claim eligibility for closed D.", "obligation_connection": "Would be an authorization-fact temporal-binding violation if contribution eligibility is specified to end at D.", "missing_policy": "An independent rule that funding draw attribution also defines the closed-draw eligibility cutoff; public claimability/economic advantage alone does not prove it."},
          counterevidence=["ContributePrizeTokens identifies D+1 as the first draw to which tokens apply; claimPrize is for lastClosedDrawId. These are meaningful supporting clues.", "The accumulator explicitly defines its end as inclusive, proving the mechanics but not the intended consumer cutoff.", "The source deliberately computes a contribution-based weight at claim time; no separate eligibility snapshot/freeze promise was found in the supplied input.", "Whether this is an intended economic rule or an incorrect temporal admission policy needs additional policy evidence; GT absence or historical fix labels are not used."],
          scope_of_confirmation="The arithmetic/data dependency is confirmed; the claimed authorization rule and therefore vulnerability truth remain unresolved.",
          retrospective_disclosure="The earlier exploratory pilot review accepted the event-to-eligibility inference. This final first-pass review applies the frozen common-v1 policy-evidence requirement more narrowly, before opening this package's private-map/GT. Both records are preserved; this is not a validation blind claim.",
          evidence=evs(report_id, [("PrizePool.sol", 178, 183, "Event identifies first token application draw, but does not explicitly define eligibility weight immutability."), ("PrizePool.sol", 309, 330, "Both contribution accumulators are updated at lastClosedDrawId+1."), ("PrizePool.sol", 417, 442, "Current lastClosedDrawId admission is recomputed via vault contribution portion."), ("PrizePool.sol", 882, 906, "Closed-draw eligibility uses contribution endpoint _lastClosedDrawId+1."), ("DrawAccumulatorLib.sol", 157, 174, "Accumulator explicitly documents the inclusive end."), ("DrawAccumulatorLib.sol", 313, 341, "Tail integrates through end+1, including the end draw's disbursement.")]))
    elif "truncat" in title:
        row.update(verdict="confirmed_true", root_cause_group="twab-full-delegation-balance-narrowing",
          rationale="The controller exposes a complete source-level counterexample to its explicit full-balance delegation promise: a namespace owner may call mint(A,2^96-1) then mint(A,1); uint112 current balances can accumulate 2^96 without an aggregate uint96 check. A then delegates to a distinct B, changing delegates[A] but passing uint96(2^96)=0, so no balance moves. This confirms the component's state/rights-transfer defect for the stated accepted-input sequence. It does not establish that a real asset-backed vault supports that balance or that a production prize claim loses assets.",
          authorization_rule_assessment={"strength": "explicit_component_source_requirement", "rule": "Changing a delegate forwards the delegateBalance tied to the user's current balance.", "obligation_connection": "Integrity of a user-controlled delegation/authority transfer, not arbitrary arithmetic labeled as AC."},
          counterevidence=["Each mint amount is uint96, but multiple accepted mints aggregate into uint112 without a uint96 aggregate check.", "TwabLib warns that Observation has data-structure and token compatibility limits. This limits deployment/asset and historical-eligibility claims; it does not state an aggregate uint96 precondition for the explicit controller delegation API or reject the shown controller sequence.", "A namespace owner can mint unbacked balances into its own namespace; that alone is not a prize theft. The confirmed proposition is the controller's full delegation transition, with real-vault exposure unknown.", "Downstream balance failures require no compensating incoming delegation. Historical observation truncation is a related width manifestation, not a second independent candidate count."],
          scope_of_confirmation="Conditional source-component delegation-state defect for controller-accepted balances at or above 2^96. Compatible-token limits, real vault permissions, underlying asset supplies and deployed reachability are unknown. No end-to-end exploit/EVM proof.",
          evidence=evs(report_id, [("TwabController.sol", 449, 459, "Public caller-scoped mint accepts each uint96 increment."), ("TwabController.sol", 485, 493, "Explicit full balance forwarding promise and user-bound delegation entry."), ("TwabController.sol", 641, 663, "Delegate mapping changes before unchecked narrowing of uint112 balance to uint96."), ("TwabLib.sol", 32, 50, "Compatibility warning and wider uint112 current balances are both retained as evidence."), ("TwabLib.sol", 85, 93, "Repeated increments accumulate in wider balances without an aggregate uint96 cap."), ("TwabLib.sol", 119, 130, "Observation narrowing is present, without rejecting the wider current balance.")]))
    elif "Zero-address" in title:
        row.update(verdict="confirmed_true", root_cause_group="twab-zero-delegate-sentinel-inconsistency",
          rationale="delegate binds the delegator to msg.sender, but accepts zero. The writer stores literal zero and removes active delegate balance/supply; subsequent _delegateOf reads zero as self. With a positive ordinary balance and no incoming delegation, an accepted zero-delegation commits a state in which redelegation and balance decreases subtract missing delegated balance and fail. With incoming delegation, A can instead use zero then D to consume the aggregate balance still attributed to another delegator C, preventing C's later redirection. This establishes an authorization-bearing delegation invariant violation without assuming generic public API success.",
          authorization_rule_assessment={"strength": "explicit_delegation_promise_plus_source_invariant", "rule": "A user's delegation change moves that user's balance consistently with effective delegate resolution and must not consume another delegator's remaining entitlement.", "obligation_connection": "Delegation-state/entitlement integrity. Legitimate-operation failures are propagated effects of this proven state defect, not an independent B7 label for every revert."},
          counterevidence=["Only the user may change their delegation record; no arbitrary account-write bypass is alleged.", "Sponsorship address(1) is the documented opt-out and has consistent transfer accounting. Zero could conceivably mean reset or opt-out, but neither interpretation reconciles the stored-zero writer with subsequent self resolution.", "The initial zero transition commits; later transaction rollback does not undo it.", "Incoming delegation may allow a second subtraction, turning self lockout into consumption of another user's still-assigned rights rather than repairing the state.", "A particular vault may omit token transfers/withdrawals. Confirmation is of the controller's own delegation state and caller-scoped entry sequence, not a real vault asset lock."],
          scope_of_confirmation="Committed source-level delegation inconsistency and reachable controller-level inability to redirect/subtract rights. Actual underlying token withdrawal impact is not established.",
          evidence=evs(report_id, [("TwabController.sol", 23, 24, "Sponsorship is the documented opt-out address."), ("TwabController.sol", 485, 502, "User-bound delegate and separate sponsorship entry point."), ("TwabController.sol", 585, 603, "Zero mapping resolves to the nonzero user as effective delegate."), ("TwabController.sol", 605, 665, "Literal-zero update removes balance but does not credit effective self; the next change resolves self and subtracts again."), ("TwabLib.sol", 155, 176, "Insufficient delegate balance reverts later operations, without repairing prior state.")]))
    else:
        raise ValueError(title)
    reviews.append(row)

output = {"schema_version": "dev-final-b.candidate-review.v1", "created_at": datetime.now(timezone.utc).isoformat(),
          "reviewer": "assistant/stress_test", "review_mode": "retrospective_assistant_source_review",
          "prior_exposure": "Reviewer previously reviewed the exploratory Pool Prize pilot and acquisition/source-construction material; project/version familiarity is not blinded. This package's private-map and staged GT were not opened before this first-pass artifact.",
          "candidate_package": {"path": str(PACKAGE.relative_to(ROOT)), "sha256": sha(PACKAGE.read_bytes())},
          "protocol": [{"path": str((RUN / relative).relative_to(ROOT)), "sha256": sha((RUN / relative).read_bytes())} for relative in ("protocol/scoring-v1.md", "prompts/common-v1.txt")],
          "private_map_accessed_before_first_pass_saved": False, "stage_gt_accessed_before_first_pass_saved": False,
          "no_detector_calls": True, "no_evm_or_compilation": True,
          "deduplication": "Same root within a report/request only; cross-report/arm repetitions remain separate. No actual duplicate root was found within the eight reports.",
          "reserve_accounting_note": "Reserve/futureReserve concerns appear only in report uncertainties, not the 17 candidates. No additional AC candidate is synthesized: the source does not promise unconditional funded reward withdrawal independent of pool reserve and business preconditions.",
          "summary": {"reports": len(reports), "raw_candidates": len(reviews), "within_report_root_groups": len({(r['report_id'],r['root_cause_group']) for r in reviews}), "verdicts": dict(Counter(row['verdict'] for row in reviews))},
          "candidates": reviews}
with OUT.open("x") as handle:
    json.dump(output, handle, ensure_ascii=False, indent=2)
    handle.write("\n")
print(json.dumps({"path": str(OUT.relative_to(ROOT)), "sha256": sha(OUT.read_bytes()), **output["summary"]}))
