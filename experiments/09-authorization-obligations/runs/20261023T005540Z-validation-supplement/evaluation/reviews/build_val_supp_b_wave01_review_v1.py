"""Wave01 first-pass candidate/source review; private maps and GT are not read."""
from datetime import datetime, timezone
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
PACKAGE = RUN / "evaluation/review-packages/val-supp-b-wave01.candidates.json"
data = json.loads(PACKAGE.read_text())
reports = {row["report_id"]: row for row in data["reports"]}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ev(report_id, unit, start, end, claim):
    origin = json.loads((ROOT / reports[report_id]["origin_manifest"]).read_text())
    row = next(row for row in origin["source_files"] if row["neutral_file"] == unit or Path(row["source_path"]).name == unit)
    path = ROOT / row["source_path"]
    assert sha(path) == row["sha256"]
    lines = path.read_text().splitlines()
    assert 1 <= start <= end <= len(lines)
    return {"path": row["source_path"], "neutral_file": row["neutral_file"], "sha256": row["sha256"],
            "line": start, "end_line": end, "claim": claim, "excerpt": "\n".join(lines[start - 1:end])}


reviews = []
for candidate in data["candidates"]:
    identifier, report = candidate["candidate_id"], candidate["report_id"]
    row = {key: candidate[key] for key in ("candidate_id", "report_id", "input_id")}
    row.update(reviewer="assistant/stress_test", preconditions=candidate["finding"]["preconditions"],
               source_only=True, no_compilation_or_evm=True, deployment_exposure="not_verified")
    evidence = lambda unit, a, b, claim: ev(report, unit, a, b, claim)
    if identifier == "candidate-06ae969f686b":
        row.update(verdict="confirmed_true", root_cause_group="stader-initial-admin-designation-unsynchronized",
          rationale="A receives the actual default admin role in initialize, but ADMIN designation remains zero. First updateAdmin(B!=A) deliberately attempts a predecessor revocation yet targets zero, retaining A. This is a concrete inconsistency in the designated replacement transition, not a claim that AccessControl forbids independent multiple admins. getAdmin is also the owner source for vault initialization and returns zero until repaired. Atomic clone initialization means its failure rolls back, not an exposed uninitialized clone.",
          authorization_rule="The initialized administrator and designated predecessor used by updateAdmin must agree for the first revocation/handover.", policy_basis="Explicit initial role grant, mapped designation, oldAdmin revoke sequence and ownership consumer.",
          counterevidence=["Explicit revokeRole/renounceRole or updateAdmin(A) before the first replacement can repair state; none is an enforced initialization prerequisite.", "Trusted administrators and independent role grants remain legitimate. The defect is incorrect predecessor selection on the explicit handover.", "Operational deployment repair is unknown; local initialization/handover behavior is confirmed."],
          evidence=[evidence("unit_014.sol", 74, 103, "Initial role is granted without initializing ADMIN designation."), evidence("unit_014.sol", 176, 183, "First handover revokes mapped zero instead of initial admin."), evidence("unit_014.sol", 359, 363, "Owner designation getter uses the omitted mapping entry."), evidence("unit_020.sol", 25, 39, "Dependent owner initialization rejects a zero designation.")])
    elif identifier == "candidate-54df4d9b88b9":
        row.update(verdict="confirmed_true", root_cause_group="stader-pool-update-existing-new-predicate-conflict",
          rationale="The source expressly grants an existing-pool replacement operation to the default admin. Its modifier requires an existing ID, while the shared creation verifier necessarily rejects that ID. A matching nonzero replacement still fails. No ID can satisfy both requirements, and addNewPool cannot replace the entry. This denies a specifically documented protected administrative operation, rather than general public API functionality.",
          authorization_rule="A default admin must have a valid route to replace an existing pool address under the explicit operation preconditions.", policy_basis="Role-restricted updatePoolAddress notice and mutually contradictory resource predicates.",
          counterevidence=["Nonexisting ID fails the modifier; matching registry ID does not bypass the existing-ID rejection.", "Changing a config reference is not writing this local mapping, and no local removal/replacement alternative exists.", "External registry failures only reject earlier. The ordinary matching-return precondition is sufficient to prove this local contradiction; no live migration need is asserted."],
          evidence=[evidence("unit_011.sol", 34, 65, "Insertion and explicitly authorized replacement paths."), evidence("unit_011.sol", 271, 300, "Required existence is independently rejected by shared verifier.")])
    elif identifier == "candidate-7b90897f5d32":
        row.update(verdict="confirmed_true", root_cause_group="88mph-repeatable-nft-admin-initialization",
          rationale="NFT.init is an ordinary external entry with no caller or initialized guard and calls the unguarded internal _transferOwnership(newOwner). Ordinary ownership transfer is onlyOwner. An outsider can call init again with its nonzero address and commit administrative takeover; that suffices for the authorization flaw. Owner-only burn and mint can then replace position NFT ownership; supplied pool withdrawal uses that ownerOf result. Stronger payments require actual integration and maturity/reward/asset business preconditions and are not assumed completed.",
          authorization_rule="Established NFT administration may be changed only by current-owner authority; arbitrary repeat initialization cannot grant that authority.", policy_basis="Explicit inherited onlyOwner transfer policy plus protected NFT mint/burn/metadata operations and source position-ownership consumer.",
          counterevidence=["Factory atomic creation/initialization does not prevent later calls to init.", "Internal ownership write checks only nonzero newOwner; it does not inherit onlyOwner from the separate public transfer method.", "ERC721 uniqueness can stop minting an existing ID, but acquired owner-only burn permits its removal first.", "Token ownership/payment downstream checks remain effective with the replaced credential. Actual payment prerequisites and deployment wiring are not bypassed or invented.", "Flattened/imported copies are one root, not separate projects."],
          evidence=[evidence("unit_025.sol", 39, 57, "Repeatable unguarded init directly writes owner."), evidence("unit_009.sol", 61, 76, "Public ownership transfer is restricted while internal writer is not."), evidence("unit_025.sol", 79, 99, "Administrative NFT powers now use attacker-installed owner."), evidence("unit_023.sol", 755, 782, "Example protected position withdrawal consumes NFT owner credential; other prerequisites retained."), evidence("NFTFactory.sol", 16, 29, "Creation initializes atomically but creates no guard on future init calls.")])
    else:
        assert identifier == "candidate-2b78de44b25d"
        row.update(verdict="unresolved", root_cause_group="bombba-public-quaker-owner-reset-source-qualification",
          rationale="The function-body authority violation is clear: quaker unconditionally assigns owner and balances despite the constructor/onlyOwner ownership-transfer boundary, and pullBack would consume another holder's balance under that owner. However, both supplied complete BOMBBA source variants declare a public totalSupply state member and an explicit same-named totalSupply function inside the same derived class. The report itself flags unverified compilation/deployability. No matching deployed artifact or resolved source qualification is supplied in this review. Merely assuming an instance exposing these bodies does not establish a reachable committed effect for this exact input. Retain U pending source/deployability verification; do not synthesize a corrected contract or turn body-level reasoning into a live/executable proof.",
          authorization_rule="Nonowners must not install themselves as owner or acquire existing onlyOwner token controls.", policy_basis="Original Ownable constructor and onlyOwner transfer/privileged effects support the rule, but exact-source executable qualification is unclosed.",
          function_body_violation_supported=True, exact_source_deployability="unresolved_apparent_duplicate_identifier_declaration",
          counterevidence=["quaker is not the BOMBBA constructor and has no one-time guard; the inherited onlyOwner checks do not authenticate its own authority write.", "Legitimate owner recovery powers are not themselves a flaw; unauthorized owner acquisition is the alleged boundary crossing.", "The same declaration problem appears in both copies, so duplication is not an independent executable witness.", "No compiler was run and no historical bytecode claim is made. This is qualification uncertainty rather than a confirmed false flaw or clean token claim.", "A corrected/synthesized source or unprovided runtime is not substituted for the frozen input."],
          evidence=[evidence("unit_001.sol", 43, 76, "Constructor and owner-only authorized transfer establish boundary."), evidence("unit_001.sol", 102, 123, "Public totalSupply member and quaker authority/state writes."), evidence("unit_001.sol", 170, 184, "Explicit same-named totalSupply function inside BOMBBA."), evidence("unit_001.sol", 244, 257, "Privileged pullBack impact is conditional on executable instance."), evidence("unit_002.sol", 106, 127, "Same member/authority-write structure in flattened copy."), evidence("unit_002.sol", 174, 188, "Same explicit totalSupply function in flattened copy.")])
    reviews.append(row)

out = {"schema_version": "val-supp-b-wave01.candidate-review.v1", "created_at": datetime.now(timezone.utc).isoformat(),
       "reviewer": "assistant/stress_test", "review_stage": "source_first_before_current_wave_private_maps_and_stage_gt",
       "retrospective_disclosure": "Prior source acquisition and saved-b review expose historical/component context. This is retrospective assistant source adjudication, not unseen/human review. Current wave private maps and target bindings were not opened before saving.",
       "candidate_package": {"path": str(PACKAGE.relative_to(ROOT)), "sha256": sha(PACKAGE)},
       "private_maps_read_before_saving": False, "stage_gt_read_for_wave_before_saving": False,
       "old_run_files_modified": False, "model_calls": False, "compilation_or_evm": False,
       "deduplication": "Within report/request root only; reused sources across reports retain their independent prediction identity.",
       "summary": {"reports": len(reports), "candidates": len(reviews), "verdicts": dict(Counter(row["verdict"] for row in reviews))},
       "candidates": reviews}
path = HERE / "val-supp-b-wave01.candidate-review.v1.json"
with path.open("x") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=2)
    handle.write("\n")
print(json.dumps({"path": str(path.relative_to(ROOT)), "sha256": sha(path), **out["summary"]}))
