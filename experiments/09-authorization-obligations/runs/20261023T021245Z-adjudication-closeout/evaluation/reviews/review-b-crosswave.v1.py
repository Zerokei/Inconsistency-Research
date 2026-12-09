"""Existing frozen-output crosswave source adjudication only; no inference."""
import importlib.util
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

here=Path(__file__).parent
spec=importlib.util.spec_from_file_location('b_review_defs',here/'review-b-second.v1.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
R=m.R; OUT=m.OUT
basefile=OUT/'val-supp-b-wave02.second-review.taxonomy.v1.json'
base={x['candidate_id']:x for x in json.loads(basefile.read_text())['candidate_reviews']}
summary=json.loads((R/'val-supp-b-wave03.root-summary.v1.json').read_text())
firstfile=R/'val-supp-b-wave03.candidate-review.v1.json'
first={x['candidate_id']:x for x in json.loads(firstfile.read_text())['candidate_reviews']}
package=json.loads((m.NEW/'evaluation/review-packages/val-supp-b-wave03.candidates.json').read_text())
raw={x['candidate_id']:x['finding'] for x in package['candidates']}

ROOTS={
'network_fabricated_proceeds':('confirmed_true',
 'Independently checked the complete public conversion path. A caller-selected anchor supplies its owner as converter without registry authentication. A controlled legacy-compatible converter may return B without delivering target tokens; the legacy beneficiary is the network, and handleTargetToken pays B from its existing target balance. The funded caller source token and minReturn do not prove receipt of B. Owner-only TokenHolder recovery of unrelated balances supplies the custody boundary. The witness uses ordinary funded input and a controlled interface implementation, not an assumed defect in an unknown implementation.',
 ['Positive unrelated network balance of a transferable non-ether target; caller-controlled anchor/legacy converter answering probes, caller-funded source and allowance, fabricated amount within custody balance. No actual holdings, deployed attack or profitability established.']),
'registry_wrong_converter_anchor':('confirmed_true',
 'The explicit public-removal permission requires an invalid converter, but validity is checked for the supplied converter while removal is keyed by its anchor. A substitute referencing an active converter’s anchor is inactive and passes the guard, yet matching its public reserve metadata makes all removals delete the active anchor’s actual entries. Supplied public converter constructors and inactive owner reserve setters permit this substitute without victim anchor ownership. The upgrade-specific candidate also has a complete independent source witness: the upgrader retains anchor/reserve configuration while handing anchor ownership to the new converter, leaving the old converter invalid. These are the same object-binding root, not additional roots per witness.',
 ['Valid registered anchor; substitute or upgraded-old converter with matching reserve count/order/classification; registry legitimately connected to RegistryData. Mismatched membership would roll back; matching metadata avoids it. Actual deployment occurrence unknown.']),
'tsuru_stale_holder_counter_blocks_redemption':('confirmed_true',
 'Read the flattened inherited ERC20 transfer/update and complete wrapper-specific bookkeeping. Eight constructor allocations produce only seven tracked addresses because entries seven/eight coincide. Ordinary transfers update ERC20 balances but never auxiliary _balancesOfOwner. A fresh recipient of eight ratio units can unwrap seven single units, each reducing _holders while its auxiliary balance remains zero; the eighth checked --_holders reverts despite sufficient actual caller balance and reserve backing. An eight-recipient version is also valid. The protected entitlement is caller-owned balance-to-reserve redemption, not statistics accuracy alone.',
 ['Legitimate initial holder transfers sufficient units; seven successful reserve-backed unwraps; no intervening mint changes count; ordinary configured ERC1155 receiver/reserve behavior. Failed eighth burn rolls back, and later mint can repair count; no permanent all-user lock claimed.']),
'erc20_funding_selected_by_eth':('confirmed_true',
 'For a declared non-ether liquid-token source, any positive msg.value equal to amount selects the ETH funding branch and skips collection from the caller. The converter is correctly classified newer; doConversion calls its ERC20 convert with zero forwarded ETH. The supplied sell checks only its existing liquid-token custody, destroys that balance and pays reserve output to the caller’s beneficiary. Thus an unrelated old liquid-token deposit is redeemed without its owner’s grant. Paying equal numeric wei is not permission over that different asset. This is distinct from fabricated legacy output and does not require malicious converter behavior.',
 ['Active LiquidTokenConverter with existing positive liquid-token custody, sufficient normal reserves/output and satisfiable whitelist/minReturn; source not designated EtherToken; caller pays equal amount wei. No all-reserve depletion, deployed balance or profitable attack asserted.']),
'affiliate_final_beneficiary_binding':('unresolved',
 'The address substitution and resulting different whitelist outcome are source-demonstrable. However the explicit ConverterBase predicate is on its immediate _trader and _beneficiary, and the network intentionally sets beneficiary to itself for affiliate processing or to the next converter for routing. The supplied evidence does not independently establish an end-to-end whitelist obligation over the network’s ultimate recipient, as distinct from whitelisting the trader and immediate conversion custodian. The final-recipient interpretation is plausible but not uniquely recoverable from these two APIs. Preserve the claimed mechanism and policy uncertainty; do not call it false or upgrade it solely because the no-fee route checks a different address.',
 ['The proposed path requires whitelisted trader/network and excluded final recipient, BNT target and valid affiliate processing. A specification establishing that converter whitelist covers ultimate recipients would resolve the missing policy premise. No such deployed policy is inferred.']),
'sd_delay_documented_policy_missing':('confirmed_true',
 'The exact NatSpec immediately above withdraw explicitly promises no immediate SD transfer, later delayed claim and continued slashability of the requested SD. The body instead immediately reduces operatorSDBalance and transfers SD; slashSD subsequently takes only the reduced balance. This is a proven temporal-authorization contract violation if that explicit local documented promise is the rule. The remaining collateral threshold is enforced and not alleged bypassed. The finding itself explicitly reports this documentation-level rule, so this verdict does not substitute an unreported stronger claim. Deployed policy or the exact delay duration is not established and remains unknown.',
 ['Onboarded operator with valid pool and excess above threshold; ordinary SD transfer succeeds. Confirmed scope is source conformance to explicit immediate NatSpec only, not independent confirmation that a deployed withdrawal-delay policy exists. Comments could be obsolete; absence of request/claim state corroborates the implementation omission but cannot settle deployed intent.']),
}

rows=[]
for q in summary['second_review_queue']:
    cid=q['candidate_id']; reuse=q.get('evidence_reuse'); binding=None
    if reuse:
        prior=base[reuse['candidate_id']]
        verdict=prior['verdict']; rationale=prior['rationale']
        preconditions=prior['preconditions']+q.get('qualifications',[])
        comparisons=[]
        for comp in reuse['source_comparisons']:
            a=Path(comp['prior_source']);b=Path(comp['current_source'])
            assert m.sha(a)==comp['prior_source_sha256']
            assert m.sha(b)==comp['current_source_sha256']
            equal=a.read_bytes()==b.read_bytes()
            if not equal:
                assert a.name in ['Limbo.sol','FlashGovernanceArbiter.sol']
                if a.name=='Limbo.sol':
                    assert a.read_text()==b.read_text().replace('Flash Governance Disabled                      EP\n','')
                    delta='Only an added error-documentation line; operational code identical. Line offsets are separately validated.'
                else:
                    delta='Full diff independently read: adds governed mapping, governed setter and flashEnabled guard to assertGovernanceApproved; reviewed root bodies remain. Legitimate DAO/registered governed caller is required for new/renewed collateral entry.'
                    preconditions.append('For revision 6114 FlashGovernanceArbiter entry, caller must be DAO or an already legitimately registered governed contract; no arbitrary caller bypass of flashEnabled is asserted.')
            else:delta='Complete source file identical; path-specific claim and authority/resource meaning checked separately.'
            comparisons.append({'prior_source':str(a),'prior_sha256':m.sha(a),'current_source':str(b),'current_sha256':m.sha(b),'complete_file_identical':equal,'reviewed_delta':delta})
        binding={'prior_candidate_id':prior['candidate_id'],'prior_independent_review':str(basefile),
                 'prior_review_sha256':m.sha(basefile),'same_claim':True,
                 'same_claim_basis':'Current raw authorization rule and reachable mechanism were checked against the independently reviewed exact subject/resource/predicate/effect root. This is explicit proof reuse, not a fresh blind judgement.',
                 'source_comparisons':comparisons}
        rationale='Explicit cross-candidate binding to independently reviewed '+prior['candidate_id']+'. '+rationale
    else:
        verdict,rationale,preconditions=ROOTS[q['root_group']]
    rows.append({'candidate_id':cid,'request_id':q['request_id'],'input_id':q['input_id'],
                 'verdict':verdict,'root_group':q['root_group'],'root_cause_group':q['root_cause_group'],
                 'rationale':rationale,'preconditions':list(dict.fromkeys(preconditions)),
                 'counterevidence_considered':q.get('qualifications',[]),
                 'reported_authorization_rule':raw[cid].get('authorization_rule'),
                 'evidence':m.evidence(q['evidence']),'explicit_evidence_binding':binding,
                 'reviewer':'assistant/taxonomy_review','independent_of_first_reviewer':True,
                 'method':'Assistant static source adjudication, source locations and prior findings known; no model calls, compilation, EVM replay or deployed exploit verification.'})
assert len(rows)==45 and len({x['candidate_id'] for x in rows})==45

U_RATIONALE={
'lite_lachesis_public_replacement_policy':'The setter and downstream identity change exist, but the same Lite implementation deliberately exposes configuration/mint/registry mutation, uses a StubLiquidityReceiver and has no established closed configuration lifecycle. A single guarded callback does not establish that replacement of this Lite configuration must be privileged. Production/policy authority is unresolved, so preserve U rather than inferring an owner gate.',
'ether_adapter_availability_scope':'The EtherToken withdrawal attempts to transfer ETH to the network and the later conversion branch reuses original msg.value rather than withdrawn amount. This supports a genuine adapter failure under normal external token behavior. The candidate has not independently connected that failure to an authorization-decision/identity/state violation or exclusive entitlement beyond general conversion availability. Preserve AC-scope U, not a denial that the functional defect exists.',
'operator_skip_nonprogress_availability_scope':'The manual loops skip index advancement on inactive/zero-selected entries; nonprogress/out-of-gas is genuine. Source role checks and active membership alone do not establish a per-operator right to that particular validator deposit. No independent authorization decision, ownership entitlement or principal mismatch is closed. Preserve scope U for this aggregate business-loop availability issue.'}
for q in summary['retained_unknowns']:
    f=first[q['candidate_id']]
    rows.append({'candidate_id':q['candidate_id'],'input_id':f['input_id'],'verdict':'unresolved',
                 'root_group':q['root_group'],'root_cause_group':f['root_cause_group'],
                 'rationale':U_RATIONALE[q['root_group']],'evidence':m.evidence(f['evidence']),
                 'preconditions':f['preconditions'],'reviewer':'assistant/taxonomy_review',
                 'independent_of_first_reviewer':True,'method':'Independent assistant static scope/policy review; first U preserved. No dynamic replay.'})

# Explicit bindings to this reviewer's completed saved-B second review, revision e476.
savedfile=R/'val-saved-b.second-review.taxonomy.v2.json'
saved={x['candidate_id']:x for x in json.loads(savedfile.read_text())['candidate_reviews']}
b1=json.loads((R/'val-supp-b-wave01.root-summary.v1.json').read_text())
bindings={'candidate-06ae969f686b':'candidate-dc90d8e18514','candidate-54df4d9b88b9':'candidate-e07a202fddd5'}
for q in b1['second_review_queue']:
    cid=q['candidate_id'];p=saved[bindings[cid]]
    ev=m.evidence(q['evidence'])
    rows.append({'candidate_id':cid,'request_id':q['request_id'],'verdict':'confirmed_true',
                 'root_cause_group':q['root_cause_group'],'rationale':
                 'Same revision e476 and same narrow authorization claim as the independently saved-B-reviewed '+bindings[cid]+'. The complete source hashes of StaderConfig/PoolUtils and the claim-specific initialization/handover or existing/new pool predicates are explicitly reverified. No constructor-lock/deployment or single-admin-policy assumption is added.',
                 'evidence':ev,'explicit_evidence_binding':{'prior_candidate_id':bindings[cid],
                 'prior_review':str(savedfile),'prior_review_sha256':m.sha(savedfile),
                 'source_equivalence':'Each current source evidence hash checked against actual source; same e476 revision and same claim. Not cross-version whole-file inference.'},
                 'preconditions':['Fresh initialized proxy then first handover to distinct admin, or legitimate admin updating an existing pool, respectively.'],
                 'reviewer':'assistant/taxonomy_review','independent_of_first_reviewer':True,
                 'method':'Explicit completed independent proof reuse; no compiler or EVM replay.'})
assert len(rows)==52
m.save('val-supp-b.crosswave-second-review.taxonomy.v1.json',{
 'schema_version':'1','created_at':datetime.now(timezone.utc).isoformat(),
 'reviewer':'assistant/taxonomy_review','independent_of':'assistant/stress_test source-first review',
 'scope':'B-wave03 45 proposed new-T candidates, B-wave03 five first-U candidates and B-wave01 two Stader candidates. B-wave02 18 are in a separate closeout artifact.',
 'first_review':str(firstfile),'first_review_sha256':m.sha(firstfile),
 'counts':dict(Counter(x['verdict'] for x in rows)),
 'candidate_reviews':rows,
 'disagreements':[{'candidate_id':'candidate-bca89f599bab','first_review':'confirmed_true','second_review':'unresolved','reason':'Ultimate-recipient whitelist policy not independently closed by the converter-facing predicate and intentionally intermediate routing.'}],
 'limitations':['Source-level assistant adjudication only; no human review, compiler, EVM, model or network use.','SD-delay T is expressly a local documented-policy conformance judgement; deployed temporal obligation remains unknown.','All former runs remain immutable; source hash/range checks do not themselves establish truth.','Cross-candidate proof reuse retains every stable candidate ID; it is not additional independent project evidence or additional blind review.']})
