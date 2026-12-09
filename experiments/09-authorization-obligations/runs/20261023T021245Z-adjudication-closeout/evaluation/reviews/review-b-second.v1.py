"""Offline append-only adjudication, no inference/compiler/network execution."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

NEW = Path('experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement')
CLOSE = Path('experiments/09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout')
R = NEW / 'evaluation/reviews'
OUT = CLOSE / 'evaluation/reviews'

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def evidence(items):
    result = []
    for e in items:
        path = e.get('file', e.get('path'))
        digest = e.get('source_sha256', e.get('sha256'))
        start = e.get('line_start', e.get('line'))
        end = e.get('line_end', e.get('end_line', start))
        p = Path(path)
        assert sha(p) == digest, path
        lines = p.read_text().splitlines()
        assert 1 <= start <= end <= len(lines), (path, start, end, len(lines))
        result.append({'path':path,'sha256':digest,'line_start':start,'line_end':end,
                       'claim':e.get('evidence',e.get('claim'))})
    return result

def save(name, data):
    p=OUT/name
    with p.open('x') as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
        f.write('\n')
    print(str(p),sha(p))

INDEPENDENT = {
'candidate-213f9d19a4e4': (
 'The advertised collateral-backed/emergency authorization path calls governer.setEnforcement in its modifier while setDAO, including construction, deletes the cache. The body helper that could resolve the arbiter runs too late. With a valid DAO and a still-zero cache, an otherwise admissible configured caller cannot pass this authorization procedure. This is a local defect in the authorization mechanism, not a claim that every deployment is permanently unusable.',
 ['Valid configured DAO/arbiter; cache remains zero when the governed operation is invoked. Preconfiguration warm-up may avoid it, and another workflow may repair the cache.']),
'candidate-29b815c6f119': (
 'The source expressly permits a 1–100% slash. A successful amount-s proposal burns s but deletes the complete amount-D withdrawal entitlement. For 0<s<D the effect removes D-s more claimant entitlement than the quantified slash authorizes. Governance is trusted to choose s; the defect is execution of that choice, not governance misconduct.',
 ['Burnable collateral with an existing D deposit; valid approved partial-slash proposal and successful token burn. Full slash is not a counterexample.']),
'candidate-4254a812b4ba': (
 'The supplied approved proposal is explicitly the orderly errant-token recovery mechanism for DAO-configured Limbo. Its execute calls withdrawERC20, but full Limbo and its sole parent Governable supply neither this selector nor fallback dispatch. Thus this particular authorized recovery path cannot release the protected DAO-held tokens. No assertion is made that an arbitrary missing API is AC or that no differently authored recovery mechanism could exist.',
 ['DAO points to the supplied Limbo and this is a valid approved recovery proposal. An external different Limbo implementation is not assumed. The conclusion is limited to the expressly authorized protected-token recovery operation.']),
'candidate-461031e55876': (
 'Flash authority is expressly percentage bounded while approved proposals may bypass limits. adjustSoul and the signed helper normalize both operands to absolute magnitude. A nonzero d to -d change has zero tested difference but changes the signed parameter by 2*abs(d). With a positive tolerance, ordinary collateralized flash callers can commit a change outside their delegated numeric range.',
 ['Cache operational, contracts configured, valid deposit/epoch conditions, nonzero signed d away from int256 minimum. Keep the other nonzero fields unchanged so unrelated tolerance checks pass.']),
'candidate-65f91f5f22d7': (
 'redeemFrom checks the allowance of its first owner argument, then passes (owner,recipient) to _redeem(recipient,owner). The debit is therefore the unchecked recipient and payout goes to the checked owner. A caller may approve itself and name a victim with sufficient Pyro balance, redeeming that victim balance without its allowance. The normal reserve-update path does not rebind these subjects.',
 ['Initialized token and ordinary successful receiver drain/base-token transfer, adequate victim balance and reserve. Choose reserve/supply and amount with nonzero net payout; no deployed exposure is asserted.']),
'candidate-675d4668d9f9': (
 'successfulProposal recognizes the actual approved proposal address. The approved DAO wrapper calls Flan/Oracle from the DAO address, while their configured onlySuccessfulProposal guard tests that immediate sender as if it were the proposal. Under configured operation DAO!=proposal, so the explicitly routed approved mint-allowance/asset-registration actions revert. These entrypoints share one lost-principal propagation root.',
 ['Configured downstream contracts and a legitimate current approved proposal. Unconfigured setup calls can work but do not validate the postconfiguration route; complete rollback is preserved.']),
'candidate-68ac2e8fae8e': (
 'A matured but unwithdrawn deposit remains the depositor’s positive withdrawal entitlement. assertGovernanceApproved accepts a fresh collateral transfer after the old unlock and overwrites its only record instead of preserving or returning the previous amount. The contract now holds old+new collateral but withdrawGovernanceAsset can release only the new recorded amount. This is loss of a recorded ownership claim, independent of slashing.',
 ['Same target/sender, matured positive old deposit not yet withdrawn, sufficient fresh allowance/balance and valid epoch. No permanent lack of any governance remedy is claimed.']),
'candidate-6f3efd3e171c': (
 'The source explicitly retains indexed historic reward entitlements and claimReward selects the requested historic soul/user. updateSoul nevertheless obtains its closing timestamp from latestIndex. A newly started next round with unset end=0 and positive token balance makes an older completed soul with positive lastRewardTimestamp underflow before its owner can claim. The mismatch is between the authorized historic entitlement and the timestamp resource used to enforce it.',
 ['A previous completed nonstaking round with positive accrued/unclaimed entitlement; a later staking round with end=0 and positive token balance. This does not assert every historical claim always fails.']),
'candidate-9d942bfeb139': (
 'The same source previously independently reviewed requires an existing pool in updatePoolAddress and then rejects that exact existence condition in verifyNewPool. The explicit DEFAULT_ADMIN_ROLE replacement entitlement has no satisfying pool ID, regardless of matching new registry metadata. This is an erroneous admission predicate for the governed update.',
 ['Valid initialized PoolUtils, existing pool ID and legitimate admin. New address metadata may be completely valid; the contradictory existence condition still rejects it.']),
'candidate-a1f75f700a3e': (
 'Revision 7566 initializes the DEFAULT_ADMIN_ROLE for A but leaves accountsMap[ADMIN] zero. The first updateAdmin(B) grants B and records B but revokes zero rather than A. The outgoing-role revocation expressly implemented by the handover is not applied to its actual incumbent. This is not an inferred prohibition on multiple admins; the narrow stale-incumbent revocation defect suffices.',
 ['Fresh proxy initialized with nonzero A, followed by the first explicit updateAdmin to distinct B before canonical ADMIN designation is otherwise seeded. Constructor locking of the implementation does not initialize proxy storage.']),
'candidate-a2fe908077a5': (
 'claimSecondaryRewards is expressly for mistaken/unhandled tokens but sweeps the whole current token balance in calibration state. configureSoul can validly return a populated soul to calibration, and _unstake expressly permits withdrawing its recorded user principal there. A successful sweep therefore diverts withdrawable user backing into burn/reward flow without a user authorization. No malicious governance act or arbitrary helper implementation is required.',
 ['Populated soul legitimately returned to calibration with outstanding user stakes; functioning configured helper and ordinary liquid token/Flan pair. A failing swap rolls back, so actual pair/deployment availability is a condition.']),
'candidate-a3493a3d140b': (
 'For an approved LP asset, the caller-owned stake and signed net transfer implement principal withdrawal. Complete withdrawal requires finalAssetBalance=0, hence EYEEquivalent=0. finalEYEBalance=0 causes division by zero; any positive finalEYEBalance causes a 100% deviation and fails the 10% check. No final value satisfies this particular legitimate zero-principal redemption, even with the correct holder and otherwise-valid oracle.',
 ['Live DAO, approved LP strategy and positive caller stake; functioning oracle/pair. Partial withdrawal and direct EYE routes are not claimed impossible. Source explicitly anticipates LP unstaking, grounding an entitlement rather than general business availability.']),
'candidate-c4507526777c': (
 'The blacklist setter explicitly says blacklisted users cannot transfer funds, and direct transfer enforces both endpoints. transferFrom debits/credits the same balances after only balance/allowance checks, while approve remains available to a blacklisted holder. A holder can approve itself or a collaborator and transfer from a blacklisted endpoint, bypassing the explicit token-movement policy.',
 ['Positive balance, positive amount, valid allowance and a recipient without balance overflow. Both flattened and original implementations carry the same omission. This does not challenge owner authority to choose the blacklist.']),
'candidate-caa60615c813': (
 'The owner/delegated unstake path verifies the user stake but nests the principal debit/transfer inside pendingReward>0. A valid staker with zero reward therefore cannot redeem positive principal, and an approved delegate can even consume its stake allowance without receiving the authorized principal. Principal ownership and explicit ERC20-like delegation ground this as execution/availability of a protected entitlement.',
 ['Calibration/staking state and valid timestamps, positive stake/amount, zero pending (e.g. zero FPS or immediately after claim), sufficient delegate allowance if delegated. This does not depend on a revert or a nonexistent external vulnerability.']),
'candidate-e49fbfeea22a': (
 'Submission uniqueness and quorum are keyed by reporting block, but all accepted prices enter one global sdPrices array. With five trusted nodes, one malicious trusted node can contribute once in five older still-acceptable aligned cycles and once in the final cycle; three honest final-cycle nodes reach the four-node quorum. Six attacker values versus three honest values make the global median attacker-controlled although the final cycle has only one malicious voter. This violates the expressly per-cycle attestation/quorum boundary, not a trusted-admin threat model.',
 ['Five registered trusted nodes, six aligned past reporting blocks greater than last finalized block, enough elapsed blocks, ordinary finite low/high prices. Earlier cycles stay below quorum and do not clear the array; final quorum=4. No dynamic replay or on-chain occurrence is claimed.']),
'candidate-e7593e9ef3d3': (
 'Exact revision 4a source and same narrow handover claim were independently reviewed in saved-B v2: initialize grants A the role but leaves its canonical designation zero; first updateAdmin(B) revokes zero and retains A. Source identity is reverified here; no single-admin policy is inferred.',
 ['Fresh initialized proxy and first handover to distinct B; no previous canonical designation seed.']),
'candidate-e9d423ded4f9': (
 'Revision 7566 was separately reread: updatePoolAddress requires an existing pool ID but verifyNewPool rejects any existing pool ID. Whole-file hash differs from later revisions, so no whole-file equivalence is asserted; the contradictory admission predicates are directly present in this version.',
 ['Valid initialized module, existing pool ID and legitimate admin. A valid replacement node registry cannot satisfy both predicates.']),
'candidate-f757d9d7fded': (
 'transferFrom(holder,zero,amount) checks and consumes the holder-to-spender allowance but its _transfer zero-recipient branch invokes caller-based burn(amount). The burned subject is the spender, not the authorized holder. With sufficient spender balance the transaction commits this wrong-subject effect; with no spender balance it wrongly rejects an otherwise funded delegated burn. This is a concrete allowance-to-effect subject mismatch, not an appeal to a generic zero-recipient token convention.',
 ['Nonzero holder/spender, positive allowance and amount. For committed-effect witness give both holder and spender enough tokens. Burning one’s own balance elsewhere does not make execution of the holder’s grant correct.']),
}

def review_wave02():
    first=R/'val-supp-b-wave02.candidate-review.v1.json'
    summary=json.loads((R/'val-supp-b-wave02.root-summary.v1.json').read_text())
    rows=[]
    for q in summary['second_review_queue']:
        cid=q['candidate_id']; rationale,conditions=INDEPENDENT[cid]
        rows.append({'candidate_id':cid,'request_id':q['request_id'],'input_id':q['input_id'],
                     'verdict':'confirmed_true','root_cause_group':q['root_cause_group'],
                     'rationale':rationale,'preconditions':conditions,'evidence':evidence(q['evidence']),
                     'counterevidence_considered':q.get('qualifications',[]),
                     'reviewer':'assistant/taxonomy_review','independent_of_first_reviewer':True,
                     'method':'Independent assistant static source review; source locations and first claim known. No compiler, EVM replay, network or model calls.',
                     'prior_knowledge':'This reviewer inspected part of the Behodler source before the user stop; no completed B-wave02 verdict existed then. Stader saved-B second review was by this reviewer; identical relevant source is explicitly reusable, not a new blind review.'})
    assert len(rows)==18 and set(INDEPENDENT)=={x['candidate_id'] for x in rows}
    # Negative dispatch evidence is a complete-source search, not a compiler result.
    bh=Path('experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/shared/behodler/b887a1d4abcb4ea2d93a05597b24c1c61873bc81/contracts')
    import re
    for f in ['Limbo.sol','DAO/Governable.sol']:
        assert not re.search(r'function\s+withdrawERC20\b|fallback\s*\(|receive\s*\(', (bh/f).read_text())
    save('val-supp-b-wave02.second-review.taxonomy.v1.json',{
        'schema_version':'1','created_at':datetime.now(timezone.utc).isoformat(),
        'reviewer':'assistant/taxonomy_review','first_review':str(first),'first_review_sha256':sha(first),
        'counts':{'confirmed_true':18,'confirmed_false':0,'unresolved':0},
        'scope':'Only the 18 existing source-first non-GT T proposals. Independent of assistant/stress_test. No new detection or corpus expansion.',
        'limitations':['Assistant static adjudication, not human review, compilation, EVM execution or a deployed-exploit assertion.','Prior frozen inputs and all prior run files are read-only.','The evidence validator checks identities and line ranges, not truth; rationales contain the source-level reasoning.'],
        'candidate_reviews':rows})

if __name__=='__main__':
    review_wave02()
