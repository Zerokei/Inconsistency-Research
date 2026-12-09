"""Source-first review of neutral candidates; no maps, ground truth or model calls."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
RUN = ROOT / 'experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement'
PACKAGE = RUN / 'evaluation/review-packages/val-supp-b-wave02.candidates.json'
OUT = RUN / 'evaluation/reviews/val-supp-b-wave02.candidate-review.v1.json'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p):
    return str(p.relative_to(ROOT))


pkg = json.loads(PACKAGE.read_text())
reports = {r['report_id']: r for r in pkg['reports']}
origins = {rid: json.loads((ROOT / r['origin_manifest']).read_text()) for rid, r in reports.items()}
units = {rid: {f['neutral_file']: f for f in o['source_files']} for rid, o in origins.items()}
for rid, r in reports.items():
    assert sha(ROOT / r['source_path']) == origins[rid]['prompt_sha256']


def ev(rid, unit, start, end, claim):
    item = units[rid][unit]
    p = ROOT / item['source_path']
    assert sha(p) == item['sha256']
    lines = p.read_text().splitlines()
    assert 1 <= start <= end <= len(lines), (unit, start, end)
    return {'file': item['source_path'], 'neutral_file': unit,
            'source_sha256': sha(p), 'line_start': start, 'line_end': end,
            'evidence': claim, 'source_excerpt': '\n'.join(lines[start-1:end])}


# Entries: truth, independent root, independent reasoning, qualifications, proofs.
S = {
 'candidate-07aa6b12d9d1': ('confirmed_true','flash_collateral_spoofed_actor',
  'The arbiter spends sender collateral and creates sender-specific pending state, while the documented actor is the decision maker. The intended Governable wrapper supplies the actual actor and target, but the public arbiter function authenticates neither. A separate caller can use an existing arbiter allowance to create a fabricated emergency decision and lock victim collateral without a victim governance operation. Withdrawal remains victim-bound, so theft is not claimed.',
  ['Positive standard collateral balance/allowance and an empty or expired selected slot are needed; choose emergency=true to satisfy epoch condition.', 'This is caller-to-actor binding at a delegated spender, not treating every allowance as an unrestricted public right to move the holder funds.', 'Only conditional source reachability; deployed allowances and configuration unknown.'],
  [('unit_001.sol',15,28,'Collateral belongs to the user making the governance decision.'),('unit_001.sol',53,86,'Arbitrary sender/target/emergency govern transfer and pending entitlement.'),('unit_002.sol',46,53,'Normal entry binds actor and affected target correctly.'),('unit_001.sol',143,159,'Withdrawals remain depositor-specific.')]),
 'candidate-13173f408e5f': ('confirmed_true','public_owned_role_overwrite',
  'Owned is capitalized but its ordinary public owned() function is lower-case and always writes owner=caller. The token constructor separately assigns deployer ownership; onlyOwner guards ownership transfer, minting and blacklisting. Thus an outsider can rewrite the authority used by those checks. The flattened unit pins compiler 0.4.18, where ordinary differently named functions are not constructors; the second variant repeats the body.',
  ['An executable instance of the supplied implementation; no external contract call or balance condition prevents the ownership write.', 'Subsequent minting/blacklisting are consequences of the same root and are not counted separately.'],
  [('unit_001.sol',4,31,'Compiler and unrestricted owner write versus onlyOwner transfer.'),('unit_001.sol',173,211,'Token initialization and admin-only roles.'),('unit_002.sol',8,27,'Second variant repeats role overwrite.'),('unit_002.sol',182,207,'Second token constructor and admin functions.')]),
 'candidate-213f9d19a4e4': ('confirmed_true','governor_cache_not_resolved_before_check',
  'Governable constructs/changes DAO by clearing governer. The authorization modifier calls cached governer directly, before any function body can invoke flashGoverner() to resolve it. Once configured, an otherwise collateralized caller hits zero-address contract-call failure; successful proposals hit the same unresolved dependency even without the configured branch. The source expressly offers both governance routes. This is a failure inside authorization enforcement, not merely a later business operation.',
  ['Cache remains zero after configuration or an authorized setDAO; new DAO must itself be valid.', 'Pre-configuration calls that initialize the cache avoid the issue; source-T does not assert all deployments begin in this bad state.', 'No permanent irrecoverability claim: alternate successful workflows may populate cache.'],
  [('unit_002.sol',10,26,'Advertised governance routes and explicit configuration boundary.'),('unit_002.sol',46,79,'Authorization uses cached zero dependency; only separate body helper resolves it.'),('unit_020.sol',342,365,'Emergency disabling and parameter adjustment route through modifier before body.')]),
 'candidate-29b815c6f119': ('confirmed_true','partial_slash_deletes_full_entitlement',
  'The protocol explicitly allows slashing between 1 and 100 percent of flash collateral. burnFlashGovernanceAsset burns the proposal-specified amount then deletes the complete deposit entitlement, so a smaller approved slash has the withdrawal effect of full forfeiture. This is an execution exceeding a quantified governance decision and removing depositor entitlement, not judging whether governance should have slashed.',
  ['Existing positive deposit D and successful proposal authorizing 0<s<D; burnable asset burn(s) must succeed.', 'Full slash is not a counterexample; nonburnable collateral deliberately accumulates but that does not justify deleting an unslashed remainder on a partial slash.', 'Actual proposal/deployment and asset behavior are not confirmed.'],
  [('unit_020.sol',79,89,'Explicit 1-to-100-percent slash semantics.'),('unit_001.sol',123,159,'Amount-limited burn followed by full record deletion, and record-based withdrawal.')]),
 'candidate-36d499a205b3': ('unresolved','lite_lachesis_public_replacement_policy',
  'The local replacement mechanism is real: public setLachesis can select the caller or zero, and setValidToken/onlyValidToken then accept that state. However this Lite scope also deliberately exposes configuration, minting and the LachesisLite registry without governance, includes a StubLiquidityReceiver and development-console behavior, and the candidate supplies no independent rule for who may replace the Lite authority or a closed configuration lifecycle. The require against lachesis alone is insufficient to infer that this intentionally open configuration surface must become privileged. Preserve U for policy/production scope rather than converting guard disparity into T or declaring it harmless.',
  ['Narrower fixed-authority policy for this Lite implementation is missing.', 'Candidate explicitly limits itself to the supplied Lite body; do not substitute the production Behodler policy or infer live deployment.', 'No original scope or denominator is changed.'],
  [('unit_040.sol',28,42,'Lite base configuration is explicitly public.'),('unit_040.sol',280,320,'Stub receiver and public LachesisLite measurement/configuration.'),('unit_040.sol',323,370,'Public replacement plus authority check and multiple other public setup setters.')]),
 'candidate-4254a812b4ba': ('confirmed_true','approved_recovery_path_missing_selector',
  'WithdrawERC20Proposal explicitly exists to authorize orderly recovery of errant tokens from the DAO-configured Limbo. Its approved execution invokes withdrawERC20(address,address), declared by LimboLike. Full supplied Limbo and inherited Governable define neither this method nor a fallback, so the designated approved proposal has no executable recovery path and reverts before returning success. This concerns the sole named approved recovery operation; it does not infer that any interface mismatch is an access-control defect.',
  ['The DAO is configured with this supplied Limbo and a valid whitelisted/current approved WithdrawERC20Proposal.', 'Alternative external Limbo implementation could have the selector; none is assumed.', 'Ordinary proposal execution rollback prevents partial effects. No impossibility of a separately developed recovery proposal is claimed.'],
  [('unit_013.sol',7,38,'Explicit recovery intent and missing-selector call.'),('unit_032.sol',46,58,'Interface declares withdrawal operation.'),('unit_020.sol',321,349,'Actual Limbo implementation and governance functions, whose complete source hash is recorded.'),('unit_003.sol',152,173,'Approved proposal orchestration must complete before advancing.')]),
 'candidate-461031e55876': ('confirmed_true','signed_tolerance_discards_sign',
  'Flash authority is explicitly percentage-bounded while formal proposals are unrestricted. Both adjustSoul and enforceToleranceInt compare absolute magnitudes. With positive tolerance and a nonzero signed delta d, replacing d by -d compares equal magnitudes and commits although the signed movement is 2*abs(d). The current caller is not a successful proposal and the enforcement flag is true. This is a range of delegated authority failure, not merely inaccurate incentive arithmetic.',
  ['Governance cache initialized; relevant contracts configured; valid collateral deposit and epoch; tolerance in 1..99; safe finite nonzero d.', 'Other changes may be held constant; choose values avoiding overflow and unrelated zero-denominator checks.', 'This does not bypass collateral/slashing or establish an actual profitable manipulation.'],
  [('unit_001.sol',41,46,'Numeric movement limitation is explicit governance policy.'),('unit_002.sol',46,53,'Flash caller sets enforcement true, proposals false.'),('unit_001.sol',162,190,'Signed comparison removes sign before percentage test.'),('unit_020.sol',352,376,'Reachable delta assignment after absolute magnitude comparisons.'),('unit_020.sol',180,198,'Crossing parameter update uses signed-tolerance helper.')]),
 'candidate-65f91f5f22d7': ('confirmed_true','pyro_redeem_owner_recipient_swapped',
  'redeemFrom authorizes owner->caller allowance, but calls _redeem(owner,recipient,amount) while _redeem declares recipient first and owner second. Taking owner=attacker and recipient=victim consumes attacker self-allowance, debits victim balance and pays attacker. Direct redeem passes parameters in the correct order. The resource-subject mismatch is independent of valuation defects.',
  ['Victim has shares, attacker has self-allowance, checked arithmetic and reserve update/payout all succeed with functioning supplied receiver/base token configuration.', 'Actual external token and deployed reserve state remain unknown; source claim is conditional, not observed theft.', 'Balance checks and rollback do not supply missing victim consent on a successful complete path.'],
  [('unit_044.sol',499,535,'Allowance owner and actual redemption owner are reversed; balance reduction and payout.'),('unit_044.sol',320,328,'Allowance is keyed by actual approving owner.')]),
 'candidate-675d4668d9f9': ('confirmed_true','dao_forwarding_changes_proposal_principal',
  'LimboDAO only accepts its actual current successful proposal. That proposal can pass the DAO forwarding entry but Flan/Oracle then receive DAO as msg.sender. Their configured Governable check asks whether DAO itself equals the proposal; it does not. Thus the supplied proposal-authorized mint-allowance and registration workflows reject because execution changes principal without delegation. The fault is directly in authorization principal propagation.',
  ['Downstream configured=true, using this DAO; current proposal approved and all non-authorization preconditions valid.', 'Open-configuration bypass can allow setup calls; it does not establish a post-configuration delegation rule.', 'A replacement proposal directly calling downstream may work but is a different path.'],
  [('unit_003.sol',141,149,'successfulProposal matches exact approved proposal address.'),('unit_003.sol',314,323,'DAO asset-approval entry.'),('unit_003.sol',417,420,'Minting authority forwards as DAO.'),('unit_003.sol',495,513,'Asset approval forwards registration as DAO.'),('unit_002.sol',29,33,'Downstream modifier uses msg.sender.'),('unit_002.sol',61,63,'Configured downstream validates exact successful proposal.'),('unit_017.sol',52,58,'Flan mint-allowance change has proposal guard.'),('unit_046.sol',51,56,'Oracle registration has proposal guard.')]),
 'candidate-68ac2e8fae8e': ('confirmed_true','new_flash_deposit_overwrites_old_claim',
  'The source preserves terms per decision and explicitly permits withdrawal after the lock. New flash decision eligibility checks only expiration, transfers a new deposit, then overwrites the one slot. With old D still unwithdrawn and new D deposited, withdrawal can pay only one D. The prior unslashed claim disappears even for legitimate repeated decisions. This is a recorded resource entitlement update, distinct from actor spoofing.',
  ['Positive expired old deposit, another successful deposit for same user/target and epoch/emergency conditions met.', 'Withdrawing first avoids the issue but is not required or refunded by the contract.', 'No assertion of theft by a third party or aggregate solvency failure is needed.'],
  [('unit_001.sol',53,86,'Decision terms preserved in one key but expiration allows overwriting after new transfer.'),('unit_001.sol',143,159,'Withdrawal reads and deletes only current entitlement.')]),
 'candidate-6f3efd3e171c': ('confirmed_true','historical_reward_uses_current_index',
  'The source expressly isolates indexed staking rewards and says late claimants have no artificial time constraint. claimReward selects the historical soul/user, but updateSoul selects latestIndex crossing timestamp. After a completed old round and newly staking latest round with zero end timestamp, a positive token balance triggers checked subtraction 0-oldTimestamp and rejects the old holder claim. This directly mixes separate recorded entitlement resources; it is not a claim that every reward calculation bug is authorization.',
  ['Old soul non-staking, old lastRewardTimestamp>0 and positive accrued reward; latest newly staking soul has end timestamp zero and token balance positive.', 'Protocol enabled; no outside actor impersonation or expired policy is needed.', 'Governance may later change state; not a claim of permanent global reward loss.'],
  [('unit_020.sol',261,271,'Reward resources are explicitly indexed and separated.'),('unit_020.sol',304,318,'Historical soul reads latest-index end timestamp.'),('unit_020.sol',379,403,'Explicit late-claim policy and creation of new staking round.'),('unit_020.sol',504,517,'Claim reads historical user and soul.')]),
 'candidate-961a71ef7ce8': ('unresolved','operator_skip_nonprogress_availability_scope',
  'The nonprogress defects are source-demonstrable: all three continue branches skip manual advancement, so an inactive or zero-allocation entry causes repeated execution until out-of-gas. But the claim establishes aggregate deposit-loop availability rather than an independent per-operator right to a particular deposit, authorization decision, identity binding or ownership entitlement. Existing active/permissioned status and a role-guarded caller alone do not make every subsequent business-loop defect AC/B7. Preserve U for authorization scope, while recording the real general-correctness mechanism.',
  ['Funding/selection and other active queued keys can be valid; out-of-gas still rolls back.', 'Need an independent admission/deposit entitlement rule connecting exclusion of one operator to protected authority/rights of another before classifying AC.', 'No claim that manager-authorized deactivation is itself improper.'],
  [('unit_006.sol',183,241,'Documented allocation; inactive skips prevent index advancement.'),('unit_007.sol',85,125,'Zero-allocation skip prevents deposit loop index advancement.'),('unit_017.sol',180,208,'Public manager workflow calls permissioned pool with selected funded capacity.')]),
 'candidate-9d942bfeb139': ('confirmed_true','existing_pool_update_creation_predicate',
  'The explicitly administrator-authorized replacement of an existing pool requires existing(poolId), then verifyNewPool rejects that identical existing predicate. Matching registry and nonzero address cannot satisfy the contradictory checks. This is a lifecycle authorization transition with an explicit role and resource, not a generic API success promise.',
  ['Existing pool; authorized default administrator; valid replacement with matching pool ID.', 'New/unregistered ID fails the outer guard; alternative state-management actions do not implement this designated replacement.'],
  [('unit_011.sol',49,64,'Explicit existing-pool admin replacement.'),('unit_011.sol',281,300,'Creation validation contradicts existing-pool guard.')]),
 'candidate-a1f75f700a3e': ('confirmed_true','initial_admin_canonical_mapping_missing',
  'Initialization grants DEFAULT_ADMIN_ROLE to A but leaves canonical ADMIN mapping zero. getAdmin therefore disagrees with the initialized authority; VaultProxy records getAdmin as owner, and first replacement revokes zero rather than A. This is source-level inconsistent authorization state. Granting several independent admin roles is permitted by AccessControl, but does not explain failure of this function to revoke its recorded outgoing admin.',
  ['No intervening updateAdmin(A) or other canonical-admin population/revocation.', 'Vault ownership impact is conditional on clone initialization before canonical ADMIN repair; cannot assert live deployment sequencing.', 'First replacement A->B is a concrete trace even without a vault.'],
  [('unit_014.sol',85,103,'Initialization grants role without account designation.'),('unit_014.sol',174,183,'Replacement reads missing identity and revokes it.'),('unit_014.sol',359,363,'Canonical admin getter.'),('unit_020.sol',19,36,'Vault ownership derives from canonical admin getter.')]),
 'candidate-a2fe908077a5': ('confirmed_true','secondary_sweep_includes_withdrawable_principal',
  'claimSecondaryRewards is explicitly scoped to mistaken/unhandled or secondary tokens, yet calibration is used as its entire eligibility test and the full contract balance is sold. configureSoul can validly move a populated soul to calibration, where _unstake still recognizes existing holder principal. Thus public sweep can consume backing of separately recorded withdrawal entitlements. The public incentive itself is intentional; sweeping encumbered principal exceeds that scope.',
  ['Existing recorded stake and actual token principal remain when authorized governance returns a soul to calibration.', 'Configured helper and token/Flan pair must allow swap/burn completion; failed helper transaction rolls back the initial transfer.', 'External AMM deployment/liquidity not proven; actual chain loss remains unknown.'],
  [('unit_020.sol',385,403,'Populated existing soul can transition into calibration.'),('unit_020.sol',480,500,'Calibration still recognizes holder principal withdrawal.'),('unit_020.sol',549,559,'Public secondary-only intent but whole-balance sweep.'),('unit_023.sol',217,238,'Supplied helper moves sold input and distributes caller reward/burn.')]),
 'candidate-a3493a3d140b': ('confirmed_true','lp_zero_withdrawal_rejected',
  'Existing staker principal and the signed net-transfer withdrawal path establish the entitlement; source explicitly anticipates LP unstaking. For a zero final LP stake, the oracle conversion is zero. finalEYEBalance=0 divides by zero; any positive finalEYEBalance implies 100% relative deviation and fails <=10%. There is no final input for complete LP withdrawal even while other guards/permission conditions hold.',
  ['Live DAO, approved indirectTwoRootEye LP with a positive caller stake and working nonzero-valued oracle/pair.', 'Partial withdrawals and direct EYE strategy may work; no global or permanent impossibility via an externally altered contract is claimed.', 'This is zero-balance principal redemption, not merely a wrong read-only valuation.'],
  [('unit_003.sol',332,385,'Caller-owned stake, zero-state invariant, deviation check and signed withdrawal.'),('unit_003.sol',460,469,'Zero units implies zero EYE equivalent under functioning oracle.'),('unit_003.sol',516,525,'Explicit LP unstaking support intent.')]),
 'candidate-a9b6db079b43': ('unresolved','bombba_quaker_deployability_unknown',
  'The function-body authorization flaw is clear: public quaker replaces owner without prior authority, then owner-gated pullBack can debit a holder. However the exact supplied sources each declare totalSupply as a state variable and an explicit same-named function in BOMBBA, leaving executable-source/deployability qualification unresolved. The report itself conditions runtime on an executable artifact. Do not substitute corrected code, infer a deployment, remove the target, or count a confirmed hit from non-executable-looking source.',
  ['Need evidence connecting a compilable or deployed artifact to these exact body semantics; no compiler/EVM validation performed here.', 'This is qualification U, not refutation of the body-level authority overwrite.', 'Original planned sample denominator retained.'],
  [('unit_001.sol',43,82,'Ownable initialization and guarded ownership transfer.'),('unit_001.sol',100,135,'Same contract declares totalSupply state variable and public quaker writes owner.'),('unit_001.sol',170,181,'Explicit totalSupply function conflicts with declared name.'),('unit_001.sol',245,261,'Owner-gated holder confiscation.'),('unit_002.sol',104,139,'Second variant repeats declaration and unrestricted owner write.'),('unit_002.sol',174,185,'Second variant same-name function conflict.')]),
 'candidate-c4507526777c': ('confirmed_true','blacklist_missing_delegated_path',
  'Administrator documentation explicitly states blacklisted users cannot transfer funds; direct transfer enforces source/destination blacklist. transferFrom moves source balance without any blacklist check and does not call transfer. A blacklisted holder can still approve itself or a collaborator, so valid allowance does not supply an exemption from the independent admin restriction. This is complete-mediation failure, not arbitrary balance theft.',
  ['Positive blacklisted holder balance, positive valid transfer amount and allowance (self-approval is allowed).', 'No unauthorized owner takeover is required; blacklist restriction is independently bypassed.'],
  [('unit_001.sol',70,124,'Direct check versus unchecked delegated path and holder approval.'),('unit_001.sol',194,201,'Explicit blacklist prohibition.'),('unit_002.sol',66,120,'Second variant equivalent delegated bypass.'),('unit_002.sol',190,197,'Second explicit prohibition.')]),
 'candidate-caa60615c813': ('confirmed_true','unstake_principal_reward_coupling',
  'The source establishes a holder stake, permitted staking/calibration withdrawal states, and a bounded delegated unstake approval. After consuming a delegate allowance and checking stake, it places the principal debit/transfer entirely inside pending>0. A zero-reward holder cannot redeem principal, while a delegate can consume withdrawal authority with no corresponding withdrawal. This violates principal and delegated-quantity entitlements directly; it is not merely absence of a reward.',
  ['Positive stake, allowed state and amount; pending reward zero, e.g. after claiming in calibration or a valid zero-emission pool.', 'In calibration updateSoul can use a valid nonzero matching end timestamp; choose a state avoiding unrelated historical-index underflow.', 'Positive future rewards may allow a later withdrawal; permanent lock is conditional on no later rewards, not universal.'],
  [('unit_020.sol',463,501,'Principal withdrawal, holder/delegate checks and erroneous reward condition.'),('unit_020.sol',504,517,'Reward claim can clear pending independently.'),('unit_020.sol',587,611,'Explicit bounded unstake delegation and pending calculation.')]),
 'candidate-cd2e6e986420': ('confirmed_true','vault_shared_implementation_public_initialization',
  'Factory initializes clone instances atomically but deploys the separate VaultProxy implementation with an empty constructor and isInitialized=false. An attacker can initialize that address using a configuration implementing the required getters, choose delegated destructive code and call fallback. Under supplied legacy EVM semantics this removes shared implementation code. Clones delegate to that fixed address; changing factory pointer affects future clones only. This breaks a structural authority boundary over code needed for existing authorized vault operations.',
  ['Shared implementation not separately locked, at least one existing clone, supplied pre-EIP-6780 SELFDESTRUCT semantics.', 'Attacker can deploy configuration with getAdmin/getNodeELRewardVaultImplementation and a SELFDESTRUCT delegate target; no production role or config replacement required.', 'No modern-EVM deletion assertion; no dynamic reproduction or chain deployment confirmed.'],
  [('unit_021.sol',18,42,'Factory deploys separate unlocked implementation; clone initialized atomically.'),('unit_020.sol',7,49,'Empty constructor, public one-time initializer, attacker-configurable fallback delegatecall.'),('unit_053.sol',22,40,'Clones embed fixed implementation address.')]),
 'candidate-e49fbfeea22a': ('confirmed_true','oracle_cross_block_votes_shared_median',
  'An SD-price quorum is block-specific and counts distinct trusted senders, but all accepted prices across eligible blocks enter one shared sdPrices array. With five trusted nodes, one malicious node can submit five older eligible distinct blocks plus the final quorum block, then three honest nodes reach quorum four for that final block. Six attacker entries versus three honest entries select attacker median, although only one final-block vote is theirs. This is subject/quorum authorization aggregation bound to the wrong context.',
  ['At least five trusted nodes and sufficient unfinalized past aligned blocks; one malicious trusted node and legitimate later final-block quorum.', 'Attacker cannot submit as an untrusted caller or satisfy final-block quorum alone.', 'Choose finite identical malicious prices avoiding median addition overflow; no collateral price deployment or profit established.'],
  [('unit_016.sol',25,48,'Minimum five nodes, distinct attestation keys and one shared price list.'),('unit_016.sol',270,315,'Block-qualified acceptance/quorum but global array median.'),('unit_016.sol',620,630,'Duplicate and vote count keyed by caller-supplied block keys.'),('unit_016.sol',703,716,'Trusted-node and minimum-count modifiers.')]),
 'candidate-e7593e9ef3d3': ('confirmed_true','initial_admin_canonical_mapping_missing',
  'In this separately hashed version, initialize grants admin A but never fills ADMIN. First updateAdmin(B) reads oldAdmin=0, grants B, writes canonical B and revokes 0; A remains an administrator. The source explicitly tries to replace/revoke its outgoing admin, so multiple-admin support does not negate the mismatch. This is the same root as another report but not deleted across requests/inputs.',
  ['First update is to a different nonzero address; no prior canonical account repair and no separate revoke/renounce of A.', 'Deployment sequencing and real role assignment remain unknown.'],
  [('unit_014.sol',85,103,'Initial role assignment without canonical account.'),('unit_014.sol',176,183,'Wrong outgoing identity revoked.'),('unit_051.sol',240,259,'Revocation only changes supplied account membership.')]),
 'candidate-e9d423ded4f9': ('confirmed_true','existing_pool_update_creation_predicate',
  'This input also documents and guards an existing-pool administrator replacement, then reuses creation validation that requires that same ID not exist. Both predicates cannot hold. The matching replacement address and current administrator cannot complete the permitted resource-management transition.',
  ['Existing pool, default administrator and matching nonzero replacement.', 'Unregistered ID fails outer guard.'],
  [('unit_011.sol',49,64,'Explicit admin update of existing pool.'),('unit_011.sol',281,300,'Contradictory validation and existing guard.')]),
 'candidate-f757d9d7fded': ('confirmed_true','pyro_delegated_zero_transfer_wrong_burn_owner',
  'transferFrom validates sender allowance but its zero-recipient path invokes burn(amount), which always debits msg.sender. Thus H approves S, S calls transferFrom(H,0,a): either S lacks balance and the supported delegated operation reverts, or S balance is burned while H allowance is consumed and H balance remains. The defect is exact authorized-subject/effect disagreement, not a generic zero-address ERC20 standard claim.',
  ['Holder and spender differ; holder has balance and allowance, positive amount.', 'For committed mismatch, spender also has enough own balance; otherwise rollback causes bounded workflow denial.', 'Direct transfer to zero and separate burnFrom may work; they do not repair this particular delegated operation.'],
  [('unit_044.sol',331,338,'Public burn destroys caller tokens.'),('unit_044.sol',537,555,'Delegated transfer uses sender then consumes that sender allowance.'),('unit_044.sol',596,612,'Zero-recipient branch ignores sender and calls caller burn.')])
}

rows=[]
for c in pkg['candidates']:
    cid, rid = c['candidate_id'], c['report_id']
    verdict, root, rationale, qualifications, specs = S[cid]
    f=c['finding']; report=reports[rid]
    rows.append({'candidate_id':cid,'report_id':rid,'input_id':c['input_id'],
        'title':f['title'],'verdict':verdict,'root_group':root,
        'root_cause_group':c['input_id']+':'+root,
        'authorization_rule':f['authorization_rule'],'rule_source':f['rule_basis'],
        'rationale':rationale,
        'reachable_trace':f['reachable_path'],
        'trace_review_status':'Checked against cited complete sources; conditional and scope limits stated in rationale and qualifications.',
        'preconditions':f['preconditions'],
        'counterevidence':f['counterevidence_considered'],
        'qualifications':qualifications,
        'evidence':[ev(rid,*s) for s in specs],
        'source_input':report['source_path'],'source_input_sha256':sha(ROOT/report['source_path']),
        'origin_manifest':report['origin_manifest'],'origin_manifest_sha256':sha(ROOT/report['origin_manifest']),
        'limitations':['Assistant static source review only. No compilation, EVM execution, external state or confirmed live exploitation.', 'No private map, request/arm mapping or current stage GT opened before this review was saved.'],
        'reviewer':'assistant/stress_test','review_phase':'source_first_before_private_map_or_GT',
        'second_review_status':'pending_if_non_GT_or_disputed'})

assert len(rows)==24 and len(S)==24
data={'schema_version':'source-first-candidate-review.v1',
 'created_at':datetime.now(timezone.utc).isoformat(),
 'package':rel(PACKAGE),'package_sha256':sha(PACKAGE),
 'source_freeze_sha256':pkg['source_freeze_sha256'],
 'blinding':'Retrospective arm-redacted source-first assistant review, not fully blind. Prior work exposed some project sources and saved-b/wave01 results, but no wave02 private maps/GT/raw output opened before saving.',
 'method':'Original neutral candidate claims checked against source origin files and exact byte hashes; source policy, call/state traces, counterevidence and qualification limits recorded before matching to targets. Root dedup is per request; same roots in other requests/versions retained.',
 'counts':dict(Counter(x['verdict'] for x in rows)),
 'candidate_reviews':rows,
 'integrity':{'all_5_input_sha256_verified_against_origin':True,'all_24_candidates_reviewed':True,'source_evidence_ranges':sum(len(x['evidence']) for x in rows)},
 'scope_notes':['BOMBBA executable-source qualification unknown retained; do not delete the original target/denominator.', 'BehodlerLite authority-replacement policy and Stader aggregate skip-loop AC nexus remain U; real mechanism does not automatically prove AC scope.', 'All other T decisions are source-level and bounded by stated preconditions. Non-GT T remains effective U until independent second review.']}
assert not OUT.exists(),OUT
with OUT.open('x') as f:
    json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':rel(OUT),'sha256':sha(OUT),'counts':data['counts'],'integrity':data['integrity']}))
