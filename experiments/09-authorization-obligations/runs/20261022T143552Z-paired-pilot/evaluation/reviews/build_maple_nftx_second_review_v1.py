"""Independent retrospective source checks; preserve all first-pass artifacts."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
FIRST = RUN / "reviews/dev-final-c.candidate-review.v1.json"
EXPECTED_FIRST = "100f019d6808e34a1e4268df328d214a3fb4292639cb7887206da98d3c596c68"
PACKAGE = RUN / "evaluation/review-packages/dev-final-c.candidates.json"
TARGETS = HERE / "dev-final-c.target-decisions.v1.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(FIRST) == EXPECTED_FIRST
first = json.loads(FIRST.read_text())
package = json.loads(PACKAGE.read_text())
reports = {row["report_id"]: row for row in package["reports"]}
selected_ids = {"candidate-90481b2feec6", "candidate-b8f9d8c62fa6", "candidate-f673252dea21",
                "candidate-de6156b55849", "candidate-3e48af4d69b2", "candidate-29c8f65949b0"}
selected = [row for row in first["reviews"] if row["candidate_id"] in selected_ids]
assert len(selected) == 6


def evidence(report_id, basename, start, end, claim):
    origin_path = ROOT / reports[report_id]["origin_manifest"]
    origin = json.loads(origin_path.read_text())
    source = next(row for row in origin["source_files"] if Path(row["source_path"]).name == basename)
    path = ROOT / source["source_path"]
    assert sha(path) == source["sha256"]
    lines = path.read_text().splitlines()
    assert 1 <= start <= end <= len(lines)
    return {"path": source["source_path"], "neutral_file": source["neutral_file"], "line": start,
            "end_line": end, "sha256": source["sha256"], "claim": claim,
            "excerpt": "\n".join(lines[start - 1:end])}


rows = []
for original in selected:
    report_id, group = original["report_id"], original["root_cause_group"]
    newer = original["input_id"] == "input-24bc1c7401229eb37ea2"
    row = {key: original[key] for key in ("candidate_id", "report_id", "input_id", "root_cause_group")}
    row.update(reviewer="assistant/stress_test", review_mode="independent_retrospective_second_source_review",
               first_review_verdict=original["verdict"], agreement_with_first_review=True,
               no_model_calls=True, no_compilation_or_evm=True, deployed_exposure="not_verified")
    ev = lambda name, a, b, claim: evidence(report_id, name, a, b, claim)
    if group == "maple-unfunded-payment-consumes-configured-lifecycle":
        row.update(verdict="confirmed_true",
          confirmed_property="An unrelated public caller can consume an initialized borrower's repayment schedule before any loan principal is funded, disabling normal activation without repaying debt.",
          authorization_connection="The protected state is the borrower's already established loan/terms object and its initialized installment count. Funding explicitly starts repayment requirements; public sponsorship authority to satisfy existing debt does not imply authority to cancel an unfunded configured schedule. B7 loss of funding is a consequence of that unsupported lifecycle transition, not an assertion that every public API must always succeed.",
          rationale="Initialization permits positive requested principal P, positive payment count and interval, endingPrincipal=0 and zero rates, but leaves actual principal and first due date zero until _fundLoan. The installment principal/interest are therefore both zero. makePayment(0) skips token transfer; the later version's nonborrower unaccounted-funds check is 0>=0. _makePayment nevertheless consumes the configured installment. For N=1 it clears paymentsRemaining=0, so later funding fails its nonzero-count condition. For N>=2 it sets a positive due date while lender/principal remain zero, so fundLoan skips _fundLoan and cannot perform initial activation. The earlier candidate's explicit N>=2 witness is checked separately, not replaced by the N=1 witness.",
          preconditions=["Valid initialized but unfunded loan: P>0, endingPrincipal=0, paymentInterval>0, paymentsRemaining>0, zero ordinary rates and distinct functioning asset addresses.", "For candidate-90481b2feec6 use N=2 as its stated witness; the other two candidates can use N=1.", "Asset balanceOf returns normally and parameters do not overflow. No attacker token transfer, borrower role, lender role or lender implementation call is needed for the zero payment."],
          witness={"requested_principal": 100, "actual_principal_before_funding": 0, "ending_principal": 0,
                   "payment_interval": 86400, "rates": [0, 0, 0, 0], "token_balance": 0,
                   "N1": {"computed_payment": 0, "post_payments_remaining": 0, "post_due_date": 0, "later_funding": "fails nonzero paymentsRemaining"},
                   "N2": {"computed_payment": 0, "post_payments_remaining": 1, "post_due_date": 86400, "post_principal": 0, "post_lender": "address(0)", "later_funding": "nonzero due date skips initial _fundLoan; no lender/principal activation"}},
          counterevidence=["Public repayment is intentionally allowed; no borrower-only repayment policy is imposed.", "Insufficient-fund checks do not stop a payment calculated as zero. The repaired drawable-source check also accepts zero>=zero.", "Future calls that revert do not undo the attacker's earlier committed schedule transition.", "A registered borrower/governor-approved upgrade could conceivably provide recovery; no such repair is established here. Confirmation is loss of the supplied normal activation path, not metaphysical permanent irrecoverability.", "No term-signing or deployment fact is invented: the witness begins with a valid initialized borrower loan, as supported by the supplied initializer/factory lifecycle."],
          evidence=[ev("MapleLoanInitializer.sol", 39, 50, "Initializer establishes the loan's borrower and terms through _initialize."),
                    ev("MapleLoanInternals.sol", 102, 124, "Positive P, zero ending principal and positive schedule are accepted; actual principal and due date are not assigned here."),
                    ev("MapleLoan.sol", 92 if newer else 86, 105 if newer else 93, "Public zero payment is admitted; newer funds-source protection still passes for a zero requirement."),
                    ev("MapleLoanInternals.sol", 56, 71, "Last payment clears the configured interval/count and funding due date."),
                    ev("MapleLoanInternals.sol", 155, 175, "Payment changes lifecycle state even when calculated paid amount is zero."),
                    ev("MapleLoanInternals.sol", 244 if newer else 242, 264 if newer else 254, "Funding explicitly starts repayment and requires original fundable schedule state."),
                    ev("MapleLoan.sol", 185 if newer else 169, 205 if newer else 191, "Initial funding helper is skipped once due date is nonzero."),
                    ev("MapleLoanInternals.sol", 394 if newer else 381, 440 if newer else 427, "For actual principal=endingPrincipal=0 and zero rates, installment and late components are zero with positive N.")])
    elif group == "maple-funding-overwrites-preexisting-drawable-entitlement":
        row.update(verdict="confirmed_true",
          confirmed_property="Initial funding can reclassify existing borrower-accounted drawable funds as surplus and transfer them to the nominated lender.",
          authorization_connection="An already recorded withdrawal entitlement belongs to one named role (borrower); the public funder can cause its value to be paid to another role. This directly connects the accounting overwrite to subject-specific authority rather than classifying arbitrary arithmetic as AC.",
          rationale="Before funding, borrower B can return D>0 and the contract records D as drawable. Only B can draw it. A funder then independently supplies full requested P, since _getUnaccountedAmount correctly excludes existing D. With zero lender fees, _fundLoan overwrites drawable with P instead of D+P. Actual token balance is D+P, so the following surplus calculation becomes D, which fundLoan pays to its nominated lender L. The prior D right was accounted before this call and is not the deliberately transferable unaccounted overfunding described by the comment.",
          preconditions=["Valid initialized/unfunded loan; borrower B has put D>0 through returnFunds and has not drawn it.", "A funder supplies the complete P separately and nominates a lender implementing normal fee queries; zero-fee responses are an allowed simple witness.", "Protocol is unpaused; configured factory/globals and ordinary ERC20 balance queries/transfers succeed. Collateral/funds assets are distinct, with no collateral underflow."],
          witness=[{"step": "returnFunds(7)", "token_balance": 7, "borrower_drawable": 7, "unaccounted": 0},
                   {"step": "fundLoan(L,100), before accounting", "token_balance": 107, "borrower_drawable": 7, "unaccounted": 100},
                   {"step": "_fundLoan with zero fees", "token_balance": 107, "borrower_drawable": 100, "unaccounted": 7},
                   {"step": "sweep surplus", "lender_receives": 7, "token_balance": 100, "borrower_drawable": 100}],
          counterevidence=["Public funding and lender nomination are legitimate. They do not themselves authorize disposition of an earlier accounted borrower balance.", "The comment authorizes redirection of pre-existing unaccounted funds; _getUnaccountedAmount explicitly makes D accounted before funding.", "returnFunds has no supplied funded-state prerequisite and explicitly records its receipt as drawable. The witness does not rely on arbitrary raw token donations remaining unaccounted.", "External failures roll back; confirmation is conditional on ordinary successful token and fee-query behavior, not adversarial external implementation.", "No frozen target-negative status is used as evidence for or against this independent root."],
          evidence=[ev("IMapleLoan.sol", 40, 43, "Drawable funds are explicitly for the borrower's not-yet-drawn funds."),
                    ev("MapleLoan.sol", 71, 89, "Only borrower can direct the drawable withdrawal."),
                    ev("MapleLoan.sol", 131, 135, "Public returnFunds records received funds without an active-loan gate."),
                    ev("MapleLoanInternals.sol", 200, 203, "Receipt becomes an accounted drawable balance."),
                    ev("MapleLoanInternals.sol", 244, 273, "Initial funding requires independent P but overwrites previous drawable D."),
                    ev("MapleLoan.sol", 185, 205, "After the overwrite the newly unaccounted excess is paid to nominated lender."),
                    ev("MapleLoanInternals.sol", 350, 355, "Unaccounted excludes claimable and current drawable, proving the reclassification.")])
    elif group == "maple-public-payment-consumes-borrower-drawable":
        row.update(verdict="confirmed_true", matched_target_case_ids=["maple-h1"],
          confirmed_property="An unrelated caller can pay down an active loan using the borrower's allocated drawable balance rather than independent payment funds.",
          authorization_connection="The source expressly names drawable as borrower funds awaiting drawdown, restricts its withdrawal to the borrower, and distinguishes it from unaccounted funds. Accepting public sponsorship is compatible with requiring the sponsor to supply enough unaccounted payment funds; it does not establish blanket disposition of the borrower's allocated facility.",
          rationale="For funded, undrawn principal P, zero fees/rates and one installment, makePayment(0) computes P principal due, transfers no caller tokens, subtracts P from drawable, credits lender claimable and clears the debt. The caller need not be borrower or lender. Debt cancellation and no attacker profit do not restore the borrower's prior financing/drawable entitlement. This specifically matches the frozen active-loan funding-source target; it is distinct from prefunding installment consumption and initial-funding overwrite.",
          preconditions=["A funded active loan with positive drawable balance sufficient for its payment, ordinary collateral/accounting prerequisites, and functioning asset queries.", "A simple valid witness has P=100, one installment, zero rates/fees, and all P still drawable.", "No third-party new payment tokens are supplied; optional amount is zero."],
          counterevidence=["Public repayments are intentional; the source does not require all payment callers to be borrower.", "Debt decreases while drawable decreases, and funds go to lender; no direct theft-to-attacker or total-value-loss claim is needed to show disposal of the borrower's financing entitlement.", "If sufficient independent unaccounted funds exist, using those by a third party is allowed and outside this target.", "Consent policy is inferred from role/accounting semantics rather than a literal borrower-consent sentence, which is disclosed. The source contains no express exception authorizing unrelated callers to consume borrower-accounted drawable.", "The later actual code adds an explicit nonborrower funds-source check, but this verdict is supported by the original source independently of repair labels."],
          evidence=[ev("IMapleLoan.sol", 40, 43, "Explicit borrower drawable entitlement."),
                    ev("MapleLoan.sol", 56, 93, "Borrower-only drawdown contrasts with public optional-zero payment entry points."),
                    ev("MapleLoanInternals.sol", 131, 174, "Public payment effect consumes drawable and credits lender claimable."),
                    ev("MapleLoanInternals.sol", 338, 342, "Accounted drawable is distinct from genuine unaccounted sponsorship funds.")])
    else:
        assert group == "nftx-flashswipe-uninitialized-business-dependency"
        row.update(verdict="confirmed_false", scope_false_only=True, functional_defect_source_confirmed=True,
          confirmed_property="nftxFactory stays zero and the supplied FlashSwipe workflow fails its initial vault lookup.",
          authorization_connection="The proposed AC rule is inferred solely from public API existence and operator==msg.sender, which is documented as front-running protection. No established protected authority, persistent asset withdrawal entitlement or necessary authorization recovery path is shown to be denied. The broad claim that any authorized-looking API failure is B7 is outside common-v1.",
          rationale="The complete contract has no constructor/initializer/setter assigning nftxFactory and inherits only a callback interface. High-level factory lookup on the unset address cannot supply the expected ABI vault address, so functionality is broken. That fact confirms a business/dependency initialization defect; it does not prove the additional authorization proposition. The lookup occurs before fee collection, tempLender assignment and flashLoan, so this candidate does not exhibit an already accepted user's fee or asset entitlement becoming trapped by the failed workflow.",
          preconditions=["Contract is deployed normally from the supplied code, without unprovided delegatecall/storage injection or code changes."],
          counterevidence=["The public variable has a getter, no setter; both wrappers use the same faulty path.", "operator==caller can prevent one form of front-running, but a passing identity check alone does not establish Required(q) for every utility operation.", "This F applies only to the in-scope AC/B7 assertion, not to the existence of the functional bug or security of the project.", "An independent concrete specification tying FlashSwipe to discharge of an established authority/entitlement could justify another-version review; it is absent here and is not fabricated."],
          evidence=[ev("NFTXFlashSwipe.sol", 17, 37, "Only interface inheritance and uninitialized factory storage."),
                    ev("NFTXFlashSwipe.sol", 39, 65, "Self-operator front-run check and zero factory lookup precede funds collection/loan state."),
                    ev("NFTXFlashSwipe.sol", 68, 107, "All remaining methods contain no configuration/recovery writer or persistent pre-existing withdrawal obligation.")])
    assert row["verdict"] == original["verdict"]
    rows.append(row)

target_rows = [row for row in json.loads(TARGETS.read_text()) if row["case_id"] == "maple-h1"]
target_reviews = []
for row in target_rows:
    review = {key: row[key] for key in ("request_id", "report_id", "case_id", "input_id", "arm", "version", "reported", "supporting_finding_ids")}
    review.update(reviewer="assistant/stress_test", agree_with_first_target_mapping=True)
    if row["version"] == "buggy" and row["reported"] is True:
        review["rationale"] = "The actual baseline finding specifically reports the original active-loan drawable funding-source violation and is source-confirmed above. It is a real reported target, rather than a generic similar loan-state issue."
    elif row["version"] == "buggy":
        assert row["reported"] is None
        report = reports[row["report_id"]]
        review.update(rationale="The obligations report acknowledges the mechanism only in uncertainties and expressly declines the narrower funded-loan borrower-consent policy. Its sole finding is the separate prefunding schedule root. Do not upgrade discussion to a target hit, label it a confident clean rejection, or collapse this explicit proposition-level abstention to false.",
                      abstention_kind="detector_policy_abstention_even_though_source_reviewer_supports_target_rule",
                      uncertainty_evidence=[text for text in report["uncertainties"] if "drawable" in text or "consent" in text])
    else:
        assert row["reported"] is False
        report_id = row["report_id"]
        review.update(rationale="No candidate claims the original active-loan nonborrower funding-source bypass remains. The new prefunding schedule and initial-funding overwrite roots do not match that repaired target. Source explicitly requires sufficient unaccounted payment funds for nonborrower callers and excludes drawable from unaccounted.",
                      evidence=[evidence(report_id, "MapleLoan.sol", 56, 69, "Repaired closeLoan nonborrower payment-source check."),
                                evidence(report_id, "MapleLoan.sol", 92, 105, "Repaired makePayment nonborrower payment-source check."),
                                evidence(report_id, "MapleLoanInternals.sol", 350, 355, "Helper excludes drawable/claimable from independently available payment funds.")])
    target_reviews.append(review)

out = {"schema_version": "dev-final-c.maple-nftx-second-review.v1", "created_at": datetime.now(timezone.utc).isoformat(),
       "reviewer": "assistant/stress_test", "review_mode": "independent_retrospective_second_source_review_not_human_or_blind",
       "source_references": [{"path": str(path.relative_to(ROOT)), "sha256": sha(path)} for path in (FIRST, PACKAGE, TARGETS)],
       "no_original_review_modified": True, "validation_outputs_accessed": False,
       "no_model_calls": True, "no_compilation_or_evm": True,
       "scope": "Three prefunding-payment candidates, one initial-funding drawable-overwrite candidate, one NFTX FlashSwipe AC-scope candidate, plus the Maple active-loan target distinction. Candidate IDs are primary review keys; existing formal target request bindings are only referenced, not rewritten.",
       "summary": {"candidate_reviews": len(rows), "verdicts": dict(Counter(row["verdict"] for row in rows)),
                   "new_non_GT_candidates": 5, "all_candidate_truth_agrees_with_first_review": True, "maple_target_decisions_reviewed": len(target_reviews)},
       "reviews": rows, "target_reviews": target_reviews,
       "metric_consequence": "For Maple's original target, baseline is buggy-hit/fix-quiet; obligations is buggy-unknown/fix-quiet. Only baseline meets both decided pair directions. The obligations unknown stays in the planned target denominator, does not count as a detection or pair success, and is separately retained in abstention/adjudication coverage; it is not a correct rejection, confirmed miss, or fix false alarm.",
       "policy_distinction": "For Maple the reviewer supports a source-derived entitlement boundary, while one detector expressly abstains from that policy inference. This differs from Pool Prize's original public initializer, where the narrower deployer-exclusive GT policy conflicts with explicit source public-workflow comments and needs external intent evidence.",
       "deduplication": "Merge roots only within the same request/report. Repeated prefunding roots across different reports remain separate predictions; none is relabeled as the active-loan GT target."}
path = HERE / "dev-final-c.maple-nftx-second-review.v1.json"
with path.open("x") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=2)
    handle.write("\n")
assert sha(FIRST) == EXPECTED_FIRST
print(json.dumps({"path": str(path.relative_to(ROOT)), "sha256": sha(path), **out["summary"]}))
