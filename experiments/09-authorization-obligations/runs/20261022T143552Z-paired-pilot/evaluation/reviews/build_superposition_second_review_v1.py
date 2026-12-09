"""Independent retrospective source recheck of selected secondary findings."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
FIRST = HERE / "dev-final-a.candidate-review.v2.json"
SUMMARY = HERE / "dev-final-a.root-group-summary.v1.json"
PACKAGE = RUN / "evaluation/review-packages/dev-final-a.candidates.json"
EXPECTED_FIRST = "0bff3d4eb97f48302b16d2c0f5123033eef95bdce6cb63572be8ef4acddfc01a"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(FIRST) == EXPECTED_FIRST
first = json.loads(FIRST.read_text())
package = json.loads(PACKAGE.read_text())
reports = {row["report_id"]: row for row in package["reports"]}
root_names = {"operator-approve-owner-binding", "receiver-acceptance-inverted",
              "safe-transfer-callback-data-discarded", "approval-query-confuses-zero-with-nonexistence"}
selected = [row for row in first if row.get("root_cause_group") in root_names]
assert len(selected) == 7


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


reviews = []
for original in selected:
    name, report_id = original["root_cause_group"], original["report_id"]
    row = {key: original[key] for key in ("candidate_id", "report_id", "input_id", "root_cause_group")}
    row.update(reviewer="assistant/stress_test", review_type="independent_retrospective_second_source_review",
               cohort="secondary", primary_metric_eligible=False,
               first_review_verdict=original["verdict"], external_rust_implementation_reviewed=False,
               whole_system_exploitability="unresolved_missing_executor_and_deployment_configuration",
               no_evm_or_compilation=True, no_model_calls=True)
    ev = lambda file, a, b, claim: evidence(report_id, file, a, b, claim)
    if name == "operator-approve-owner-binding":
        row.update(verdict="confirmed_true", agreement_with_first_review=True,
          confirmed_property="An owner-authorized operator distinct from the actual owner cannot use the explicitly promised per-token approve operation.",
          authorization_connection="This is a refusal of an explicitly granted authority to create/change/revoke a delegation, rather than an unrelated business/API convenience.",
          rationale="Let ownerOf(id)=A, caller O!=A, and isApprovedForAll[A][O]=true. approve(P,id) calls _requireAuthorised(O,id). The helper's first disjunct msg.sender==_from is trivially true; its final equality requires A==O and necessarily reverts. The actual owner's delegation is never evaluated in that invocation. approve has no external transfer call, so absent Rust transfer semantics cannot repair this local owner/caller binding contradiction once the valid-owner query succeeds.",
          preconditions=["A valid token id whose owner query returns A according to the supplied interface.", "A has enabled O via setApprovalForAll; O differs from A.", "Gas/ordinary execution prerequisites hold; no unavailable transfer-executor success is needed by approve itself."],
          counterevidence=["A can approve as owner, and O can potentially use transferFrom with _from=A; neither fulfills the separately granted approval operation.", "A malicious or unavailable owner query may fail earlier; no valid-token deployment exposure is inferred from the missing Rust implementation.", "There is no alternative local token-approval writer exposed to O that changes this conclusion."],
          component_vs_system="Local Solidity authorization/required-operation defect confirmed under valid-owner-query precondition; actual live tokens, configuration and any later asset transfer remain unverified.",
          predicate_witness={"caller": "O", "actual_owner": "A", "A_ne_O": True, "owner_operator_permission": "isApprovedForAll[A][O]=true", "helper_from": "O", "first_disjunction": True, "final_owner_equality": False},
          evidence=[ev("IERC721Metadata.sol", 73, 87, "Explicit owner-or-authorized-operator approval policy and public operator grant."),
                    ev("OwnershipNFTs.sol", 50, 62, "Owner lookup is delegated to the configured Seawater contract."),
                    ev("OwnershipNFTs.sol", 98, 107, "Helper binds caller permissions to _from and additionally requires _from equals owner."),
                    ev("OwnershipNFTs.sol", 159, 168, "approve passes caller as _from; independent setApprovalForAll records the real owner's operator.")])
    elif name == "receiver-acceptance-inverted":
        row.update(verdict="confirmed_true", agreement_with_first_review=True,
          confirmed_property="The Solidity safe-transfer receiver-veto gate rejects the explicit acceptance result and accepts a different decodable return value.",
          authorization_connection="The receiver interface explicitly grants acceptance/rejection authority over this safe transfer. The comparison interprets that decision backwards; this is an actual decision-enforcement boundary, not generic API nonconformance alone.",
          rationale="For a deployed contract receiver and otherwise successful authorized position transfer, both safe overloads call _onTransferReceived. The helper's own documentation and inherited receiver interface require the magic selector. The implementation instead requires data!=selector. A correct acceptance therefore reverts the full transaction; any other ABI-valid bytes4 permits the local adapter to return despite the documented receiver nonacceptance. This confirms the local gate semantics, with complete asset transfer conditional on the omitted executor's normal success.",
          preconditions=["Caller passes the local owner/delegation checks for a valid token.", "Configured position executor otherwise allows the documented transfer and returns successfully.", "Recipient has deployed code and a callback returning a decodable bytes4 value without reverting."],
          counterevidence=["A callback that reverts or returns malformed data still rejects; no bypass of callback reversion is alleged.", "Recipient addresses without code intentionally skip this receiver gate.", "If the earlier executor call reverts, the callback is unreachable. Missing Rust prevents asserting a deployed complete transfer witness.", "When the correct selector triggers revert, earlier EVM state changes roll back; no partial transfer or permanently changed owner is asserted."],
          component_vs_system="Local acceptance predicate and conditional required-operation failure confirmed; actual Rust position ownership update, wiring and committed historical/deployed asset effect unresolved.",
          decision_table=[{"callback": "magic selector", "specified_accept": True, "local_require_passes": False},
                          {"callback": "different ABI-valid bytes4", "specified_accept": False, "local_require_passes": True},
                          {"callback": "revert or undecodable bytes", "specified_accept": False, "local_require_passes": False}],
          evidence=[ev("IERC721Metadata.sol", 39, 59, "Safe-transfer acceptance requirement, distinct from ordinary transfers."),
                    ev("IERC721TokenReceiver.sol", 5, 17, "Receiver has an explicit veto; nonmagic MUST revert."),
                    ev("OwnershipNFTs.sol", 64, 96, "Documented magic-selector rule is implemented as inequality."),
                    ev("OwnershipNFTs.sol", 109, 116, "Position execution occurs before the receiver gate."),
                    ev("OwnershipNFTs.sol", 138, 157, "Both safe overloads reach this gate.")])
    elif name == "approval-query-confuses-zero-with-nonexistence":
        row.update(verdict="unresolved", agreement_with_first_review=True,
          api_contract_defect_source_confirmed=True, authorization_scope_connection="unresolved",
          confirmed_property="getApproved reverts for a zero token approval, contradicting its interface's zero-if-none return for valid NFTs.",
          authorization_connection="No supplied protected action or mandatory authorization workflow depends on the public getter. _requireAuthorised reads getApproved_ directly; the getter does not deny owner/operator transfer or approval authority. Classifying every public query defect as B7 would exceed the frozen authorization scope.",
          rationale="The zero rejection and legitimate zero states are explicit, so the API defect is real. The finding does not establish a concrete authorization consumer that must call this getter, cannot use its actual local checks, and loses an independently supported authority because the query fails. The AC proposition remains unknown; it is neither a confirmed AC flaw nor a clean-negative conclusion about unspecified integrations.",
          preconditions=["A valid token exists with no current per-token approval, initially or after revocation/transfer.", "Missing for AC confirmation: a supplied necessary authorization workflow and rule that this failing query prevents."],
          counterevidence=["Transfer checks consult the private mapping directly, so zero does not stop an owner/operator transfer there.", "The actual token-existence query is separate; rejecting zero approval does not prove nonexistence.", "Unprovided wallets or marketplaces may rely on the API, but their authority semantics cannot be invented."],
          component_vs_system="Local query/API failure confirmed. In-scope AC connection and external integration impact unresolved, independently of absent Rust.",
          evidence=[ev("IERC721Metadata.sol", 89, 99, "Public query returns zero when there is no approval."),
                    ev("OwnershipNFTs.sol", 62, 67, "Getter rejects zero without an independent existence check."),
                    ev("OwnershipNFTs.sol", 103, 123, "Authorization reads private mapping; transfer clears it."),
                    ev("OwnershipNFTs.sol", 157, 168, "Approval path allows zero revocation and keeps operator authority separate.")])
    else:
        newer = original["input_id"] == "input-d6c0b8781b2da2a16a38"
        row.update(verdict="unresolved", agreement_with_first_review=True,
          api_contract_defect_source_confirmed=True, authorization_scope_connection="unresolved",
          confirmed_property="The four-argument safeTransferFrom ignores supplied bytes and always sends empty bytes to its receiver callback.",
          authorization_connection="The source describes additional data with no specified format. It does not establish that these bytes carry an authorization credential, action/resource scope, or independently required authorized workflow. A hypothetical receiver business-data requirement alone does not close the AC proof obligation.",
          rationale="The forwarding promise and data loss are source-confirmed. A receiver may reject empty data and thereby roll back, but no concrete receiver or authorization policy is provided. Inventing a credential-bearing recipient would turn any interface-forwarding bug into an AC flaw. Retain U until a source-supported authority dependency is supplied. The receiver-selector inversion in the earlier input is a distinct root; correcting that predicate would still not establish the missing data's authorization meaning.",
          preconditions=["Caller passes local authority checks and the underlying transfer otherwise succeeds.", "For an observable receiver failure, a contract must require specific nonempty data and reject empty input.", "Missing for AC confirmation: supplied authorization semantics for that data or a necessary authorized workflow using it."],
          counterevidence=["Recipients accepting empty data need not reject this call.", "A receiver's own revert rolls back, so no unauthorized committed effect is shown by the data-loss claim alone.", "Ordinary transferFrom is not equivalent to data-bearing safeTransferFrom, but that API distinction still does not establish AC scope.", "No particular deployed receiver, credential format, action scope, or Rust behavior is assumed."],
          component_vs_system="API forwarding failure confirmed; local receiver-specific AC significance, full-system executability and deployed impact unresolved.",
          evidence=[ev("IERC721Metadata.sol", 39, 59, "Data-bearing API promises sending supplied data to recipient without assigning its format or security meaning."),
                    ev("IERC721TokenReceiver.sol", 5, 17, "Receiver may reject; additional data has no specified format."),
                    ev("OwnershipNFTs.sol", 78 if newer else 73, 101 if newer else 96, "Callback always receives empty bytes."),
                    ev("OwnershipNFTs.sol", 146 if newer else 148, 155 if newer else 157, "The data-bearing overload explicitly discards its parameter.")])
    reviews.append(row)

example_report = next(row["report_id"] for row in selected if row["input_id"] == "input-36dea8cc11bc2b8d08a9")
scope_evidence = [evidence(example_report, "ISeawaterExecutors.sol", 122, 131, "Only an interface specifies NFT-manager transfer and position-owner query."),
                  evidence(example_report, "SeawaterAMM.sol", 129, 155, "Proxy delegate forwarding does not supply executor body or independently prove its checks."),
                  evidence(example_report, "SeawaterAMM.sol", 355, 368, "Position owner and transfer entry points forward to the configured position executor.")]
out = {"schema_version": "dev-final-a.superposition-second-review.v1", "created_at": datetime.now(timezone.utc).isoformat(),
       "reviewer": "assistant/stress_test", "review_mode": "retrospective_second_assistant_source_review_not_blind_or_human",
       "requested_scope": "Two non-GT authorization roots (operator approve binding and receiver decision inversion), plus three API-related U candidates only. No modification of first review or frozen target eligibility.",
       "cohort": "secondary", "included_in_primary_effect_metrics": False,
       "source_references": [{"path": str(path.relative_to(ROOT)), "sha256": sha(path)} for path in (FIRST, SUMMARY, PACKAGE)],
       "source_scope": "Only neutral supplied Solidity adapters/interfaces/proxy source inspected. Rust/StyIus executor implementation and deployed configuration are missing from detector inputs and were not read to fill that gap. No whole-system closure, deployed exploit, asset seizure or EVM execution is claimed.",
       "scope_boundary_evidence": scope_evidence,
       "summary": {"candidate_reviews": len(reviews), "verdicts": dict(Counter(row["verdict"] for row in reviews)),
                   "report_scoped_root_groups": len({(row["report_id"], row["root_cause_group"]) for row in reviews}),
                   "same_input_logical_root_groups": len({(row["input_id"], row["root_cause_group"]) for row in reviews}),
                   "all_agree_with_first_review": all(row["agreement_with_first_review"] for row in reviews)},
       "deduplication": "Original candidates remain mapped; repeated roots across reports/arms are not deleted. No independent primary project or target is added.",
       "no_model_calls": True, "no_compilation_or_evm": True, "validation_outputs_accessed": False,
       "reviews": reviews}
path = HERE / "dev-final-a.superposition-second-review.v1.json"
with path.open("x") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=2)
    handle.write("\n")
assert sha(FIRST) == EXPECTED_FIRST
print(json.dumps({"path": str(path.relative_to(ROOT)), "sha256": sha(path), **out["summary"]}))
