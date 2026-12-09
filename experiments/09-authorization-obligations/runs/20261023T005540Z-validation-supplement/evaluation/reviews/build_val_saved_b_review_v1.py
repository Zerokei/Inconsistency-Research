"""Source-first saved-validation review; no private maps, GT or raw reads."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
PACKAGE = RUN / "evaluation/review-packages/val-saved-b.candidates.json"
data = json.loads(PACKAGE.read_text())
reports = {row["report_id"]: row for row in data["reports"]}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ev(report, unit, start, end, claim):
    origin = json.loads((ROOT / reports[report]["origin_manifest"]).read_text())
    source = next(row for row in origin["source_files"] if row["neutral_file"] == unit or Path(row["source_path"]).name == unit)
    path = ROOT / source["source_path"]
    assert sha(path) == source["sha256"]
    lines = path.read_text().splitlines()
    assert 1 <= start <= end <= len(lines), (unit, start, end, len(lines))
    return {"neutral_file": source["neutral_file"], "path": source["source_path"], "sha256": source["sha256"],
            "line": start, "end_line": end, "claim": claim, "excerpt": "\n".join(lines[start - 1:end])}


rows = []
for candidate in data["candidates"]:
    identifier, report = candidate["candidate_id"], candidate["report_id"]
    row = {key: candidate[key] for key in ("candidate_id", "report_id", "input_id")}
    row.update(reviewer="assistant/stress_test", preconditions=candidate["finding"]["preconditions"],
               no_compilation_or_evm=True, deployment_exposure="not_verified")
    evidence = lambda unit, a, b, claim: ev(report, unit, a, b, claim)
    if identifier == "candidate-0622709698e1":
        row.update(verdict="confirmed_true", root_cause_group="ercdda-public-owner-replacement",
          rationale="Both complete sources have a separately initialized owner and onlyOwner administrative operations. owned() is an ordinary public function, not the named contract constructor; an outsider can replace owner, then commit minting or freezing. Later legitimate-owner reclamation does not reverse those effects. Transfers remain caller-bound and burn spends only the current owner's balance.",
          authorization_rule="An unrelated caller cannot install itself as the authority guarding mint/freeze after constructor initialization.", policy_basis="Constructor role initialization and explicit onlyOwner guards, not historical labels.",
          counterevidence=["The guard exists, but reads an attacker-replaceable owner.", "The duplicate flattened source is the same root, not an independent deployment or candidate.", "No asset extraction, arbitrary holder debit, or live instance is assumed."],
          evidence=[evidence("unit_001.sol", 15, 33, "Public authority write separate from constructor and guard."), evidence("unit_001.sol", 52, 68, "Concrete owner-only freeze/mint effects."), evidence("unit_002.sol", 19, 37, "Same root in duplicate source."), evidence("unit_002.sol", 56, 72, "Duplicate source's protected effects.")])
    elif identifier == "candidate-e90253b47ac6":
        row.update(verdict="confirmed_true", root_cause_group="temple-unverified-incoming-stake-migration",
          rationale="The ordinary path pulls staking tokens before issuing stake credit. Incoming migrateStake instead trusts an arbitrary oldStaking address's successful no-return call and credits the caller unconditionally. A caller-controlled no-op implementation satisfies that call without transferring stake; the credited balance then satisfies withdraw's actual pooled-token authorization. Outgoing onlyMigrator on genuine old contracts does not authenticate this caller-chosen source.",
          authorization_rule="Withdrawable stake credit must originate from a deposit or authenticated/actually received migrated stake.", policy_basis="Deposit-before-credit implementation, migration's documented transfer of existing stake, and balance-gated withdrawals.",
          counterevidence=["Permissionless migration can be intended; the unsupported step is trusting arbitrary call success as funding evidence.", "Credit/recipient are caller-scoped, but an invented entitlement still withdraws pooled principal.", "External no-op migrator is attacker-controlled input, not an assumed bug in a trusted absent contract. Existing pooled liquidity/reward arithmetic and ordinary token success are required."],
          evidence=[evidence("unit_009.sol", 121, 159, "Funded staking, balance credit and pooled-token withdrawal."), evidence("unit_009.sol", 232, 261, "Arbitrary incoming source; only outgoing migration is authenticated."), evidence("unit_008.sol", 1124, 1153, "Flattened source preserves the same migration root.")])
    elif identifier == "candidate-8f35cdc97402":
        row.update(verdict="confirmed_true", root_cause_group="dodo-repeatable-active-pool-initialization",
          rationale="DVM.init has no initialization latch or sender gate and directly replaces established pool assets/configuration. Factory initialization is atomic but cannot prevent later direct calls. flashLoan transfers original assets, runs a callback, then reloads the mutable token pointers for repayment checks; unguarded init can be called during that callback despite flashLoan's own guard. Substitute token balances covering recorded reserves can satisfy the checks. Even apart from extraction, arbitrary committed active-asset replacement violates the established pool/LP resource binding.",
          authorization_rule="Established pool assets and repayment objects cannot be arbitrarily replaced after pool creation.", policy_basis="Factory initialization, asset-backed share operation and explicit flash-loan repayment constraint.",
          counterevidence=["Token inequality and numerical bounds constrain values, not authority.", "init has no preventReentrant modifier; flashLoan's guard alone does not cover it.", "Substitute tokens must implement required decimals/balance methods; the supplied MintableERC20 provides a concrete compatible local source. Historical asset losses/deployment wiring are not claimed.", "Unresolved imports belong to separate archive units 001–005; their protections are not inferred or used for this DVM path."],
          evidence=[evidence("unit_037.sol", 24, 74, "Repeatable external initialization changes active token pointers/config."), evidence("unit_040.sol", 89, 145, "Callback before repayment reads and sync."), evidence("unit_045.sol", 70, 100, "Factory creates and initializes pool, without controlling future direct init calls."), evidence("unit_071.sol", 11, 32, "Concrete token methods and decimal metadata."), evidence("unit_071.sol", 75, 77, "Concrete ability to supply substitute balances.")])
    elif identifier == "candidate-66a2c86f79e2":
        row.update(verdict="confirmed_true", root_cause_group="dodo-finite-quota-signed-reinterpretation",
          rationale="With global quota q>=0 finite, no quota proxy, feeAddr=0 and valid fee-model wiring, input=2^255 and prior shares=0 pass unsigned SafeMath but cast to int256 min, so the explicit quota predicate succeeds. CPFunding fee is zero, mints 2^255 shares without multiplication overflow, and sync keeps a uint256 reserve. Supplied MintableERC20 can mint and transfer this amount, yielding a component-source counterexample rather than assuming an impossible ordinary-token supply. Production exposure remains unknown and the enormous-balance precondition is essential.",
          authorization_rule="A finite configured participation quota bounds existing shares plus new input; -1 remains the legitimate unlimited exception.", policy_basis="Explicit EXCEED_YOUR_QUOTA predicate and owner-configured finite quota.",
          counterevidence=["SafeMath prevents uint overflow, not unsigned-to-signed reinterpretation.", "Ordinary fixed-supply deployed quote tokens may make the path unreachable; no deployed balance or integration configuration is established.", "A zero fee avoids overflow in input*fee; CP shares and quote reserve are uint256 and sync does not narrow to uint112.", "Administrative setup of a supported token/model/quota is a stated compatibility condition, not assumed malicious administrator conduct."],
          component_confirmation="Local finite-quota admission and committed share issuance under the supplied compatible token/model configuration only; asset loss and production reachability unresolved.",
          evidence=[evidence("unit_011.sol", 40, 78, "Finite quota setup and signed conversion predicate."), evidence("unit_007.sol", 32, 62, "Allowed bid invokes fee check then mints input-fee uint256 shares."), evidence("unit_007.sol", 183, 212, "Input calculation and reserve sync use the full quote balance."), evidence("CPStorage.sol", 35, 52, "Quote reserve and share accounting are uint256."), evidence("unit_086.sol", 24, 32, "Configured fee model binds the calling pool and user."), evidence("unit_071.sol", 33, 77, "Supplied token supports large transfer and unrestricted mint.")])
    elif identifier == "candidate-2a4f0329470d":
        row.update(verdict="unresolved", root_cause_group="dodo-full-redemption-lock-amount-drift",
          rationale="The check/execution amount mismatch is real: redeem(0,true) validates zero availability but computes the entire position. Confirming a governance-lock violation additionally needs a configured governance returning a positive supported lock and an otherwise successful full redemption. The only provided Governance implementation returns zero unconditionally. No actual positive-lock implementation/state is supplied, so the essential external authorization semantics remain unclosed; do not infer deployment or declare a confirmed lock bypass from the interface alone.",
          authorization_rule="If governance locks exist, full redemption must not consume their locked balance.", policy_basis="availableBalanceOf subtracts the externally reported lock; full-redemption branch ignores checked amount.",
          counterevidence=["A zero-amount check passes only if availableBalanceOf itself succeeds; locked>balance would revert during subtraction.", "The supplied governance stub gives no locks, so it has no violation of this claimed boundary.", "_redeem has no independent governance lock check, supporting the conditional mechanism but not supplying the missing positive-lock authority.", "No GT absence is used as falsity; this remains U, not F."],
          evidence=[evidence("unit_036.sol", 85, 95, "Balance gate checks only the submitted amount."), evidence("unit_036.sol", 176, 209, "Full branch computes a different amount and transfers redeem proceeds."), evidence("unit_036.sol", 292, 299, "Positive lock semantics are external."), evidence("unit_036.sol", 365, 390, "Internal redemption has no independent governance-lock predicate."), evidence("Governance.sol", 12, 18, "Provided implementation is a zero-lock stub.")])
    elif identifier in {"candidate-45f589b9a8cd", "candidate-dc90d8e18514"}:
        row.update(verdict="confirmed_true", root_cause_group="stader-initial-admin-designation-unsynchronized",
          rationale="initialize grants A DEFAULT_ADMIN_ROLE but never writes accountsMap[ADMIN]. The first explicit updateAdmin(B) reads oldAdmin=0, grants/records B, and revokes zero rather than A. This contradicts the replacement operation's own predecessor-revocation transition; it does not impose a single-admin policy on all AccessControl grants. A retains authority after the handover unless separately revoked. getAdmin also remains zero until an update; dependent vault initialization rejects this zero, a related conditional manifestation rather than another independent root.",
          authorization_rule="The designated predecessor selected for revocation by updateAdmin must be the initialized administrator on the first handover.", policy_basis="Explicit grant/update/revoke sequence and shared getAdmin designation, not generic expiration of all admin roles.",
          counterevidence=["Multiple independent administrators can be legitimate; only the designated outgoing initialization admin is at issue.", "revokeRole/renounceRole or an initial updateAdmin(A) can repair/synchronize state, but no supplied setup enforces that prerequisite and the failing handover itself does not revoke A.", "This is a proxy initialization/component transition witness, not a claim that the locked implementation contract can itself be reinitialized or any historical deployment used this sequence."],
          evidence=[evidence("unit_014.sol", 74, 103, "Role grant occurs with no ADMIN mapping initialization."), evidence("unit_014.sol", 174, 183, "First replacement revokes mapped zero instead of initial A."), evidence("unit_014.sol", 359, 363, "getAdmin reads that same independent designation.")])
        if identifier == "candidate-dc90d8e18514":
            row["evidence"].append(evidence("unit_020.sol", 25, 39, "Vault initialization depends on a nonzero designated admin."))
    elif identifier in {"candidate-610a580b3ed0", "candidate-e07a202fddd5"}:
        row.update(verdict="confirmed_true", root_cause_group="stader-pool-update-existing-new-predicate-conflict",
          rationale="A pool-address replacement is expressly assigned to DEFAULT_ADMIN_ROLE and requires an existing ID. The same operation invokes verifyNewPool, which always rejects an existing ID even when the replacement registry's ID matches. Nonexisting IDs are rejected by the outer modifier. Thus no ID can reach the replacement write through this explicitly authorized administrative operation. The failed external registry call case also rejects; choosing an ordinary matching replacement establishes the local contradiction without inventing missing behavior.",
          authorization_rule="An authorized administrator must have a valid route to perform the explicitly documented address replacement for an existing pool.", policy_basis="Concrete administrative operation and role grant, not liveness of arbitrary public business API.",
          counterevidence=["addNewPool rejects existing IDs and cannot overwrite the mapping.", "Changing config or replacing an entire deployment does not complete this specified operation.", "The conclusion is the local resource-admission contradiction; deployment exposure and urgency of a real migration are not claimed."],
          evidence=[evidence("unit_011.sol", 34, 65, "Separate new-pool insertion and existing-pool administrative replacement."), evidence("unit_011.sol", 271, 300, "Existing predicate required externally and negated in shared verifier.")])
    elif identifier == "candidate-9f9bebad077c":
        row.update(verdict="unresolved", root_cause_group="stader-sponsored-withdrawal-recipient-quota-policy",
          rationale="A funded caller can indeed name another owner, append requests to that owner's bounded list and cause its next request to fail until slots are redeemed. However, arbitrary-recipient sponsorship and recipient-owned claims are explicitly supported; the source does not independently promise that unused request slots are an exclusive entitlement controllable only by the recipient or define a separate sponsorship capacity. A useful anti-griefing policy is plausible but cannot be imposed solely from a per-recipient cap. Mechanism confirmed; the narrower consent/authorization rule remains unresolved.",
          authorization_rule="Claimed rule: only an owner's consent may consume that owner's scarce request capacity, even for fully funded gifts.", policy_basis="Per-owner cap plus owner-only claims support the concern, but do not close the narrower consent entitlement against the documented arbitrary-owner sponsorship workflow.",
          counterevidence=["Caller supplies its own ETHx and the target receives the final proceeds; no unauthorized token spending is shown.", "Owner may eventually redeem and recover capacity, although finalization delays prevent immediate unconditional cleanup.", "A bounded array/quota is not automatically an independently owned authorization resource; explicit intended sponsorship policy would resolve this candidate.", "Do not mark as false merely because no GT matches it, or as true merely because the funded denial trace works."],
          evidence=[evidence("unit_018.sol", 31, 45, "Recipient request cap and claim-owner meaning."), evidence("unit_018.sol", 89, 109, "Public sponsored request charges arbitrary _owner while taking caller tokens."), evidence("unit_018.sol", 160, 184, "Only recipient claims after finalization and removes request slots.")])
    else:
        raise ValueError(identifier)
    rows.append(row)

out = {"schema_version": "val-saved-b.candidate-review.v1", "created_at": datetime.now(timezone.utc).isoformat(),
       "review_stage": "source_first_before_current_package_private_maps_and_stage_gt", "reviewer": "assistant/stress_test",
       "retrospective_disclosure": "Reviewer previously acquired/built some original sources and reviewed historical development material. This is not unseen, human or fully blind adjudication. No current saved-validation raw output, current private maps or stage GT was opened before saving this first pass.",
       "candidate_package": {"path": str(PACKAGE.relative_to(ROOT)), "sha256": sha(PACKAGE)},
       "private_map_read_before_saving": False, "report_private_map_read_before_saving": False, "stage_gt_read_before_saving": False,
       "model_calls": False, "compilation_or_evm": False, "old_run_files_modified": False,
       "deduplication": "Roots grouped within report/request only; duplicate flattened/source manifestations are one root, cross-report repeats preserved.",
       "summary": {"reports": len(reports), "raw_candidates": len(rows), "verdicts": dict(Counter(row["verdict"] for row in rows)),
                   "report_scoped_root_groups": len({(row["report_id"],row["root_cause_group"]) for row in rows})}, "candidates": rows}
path = HERE / "val-saved-b.candidate-review.v1.json"
with path.open("x") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=2)
    handle.write("\n")
print(json.dumps({"path": str(path.relative_to(ROOT)), "sha256": sha(path), **out["summary"]}))
