"""Neutral source-first review with explicit, byte-verified prior-proof reuse."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[6]
RUN=ROOT/'experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement'
HERE=RUN/'evaluation/reviews'
PACKAGE=RUN/'evaluation/review-packages/val-supp-b-wave03.candidates.json'
OUT=HERE/'val-supp-b-wave03.candidate-review.v1.json'


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def rel(p): return str(p.relative_to(ROOT))


pkg=json.loads(PACKAGE.read_text())
reports={r['report_id']:r for r in pkg['reports']}
origins={rid:json.loads((ROOT/r['origin_manifest']).read_text()) for rid,r in reports.items()}
for rid,r in reports.items(): assert sha(ROOT/r['source_path'])==origins[rid]['prompt_sha256']
old_reviews={}
for prefix,key in [('val-saved-b','candidates'),('val-supp-b-wave01','candidates'),('val-supp-b-wave02','candidate_reviews')]:
    p=HERE/(prefix+'.candidate-review.v1.json')
    a=json.loads(p.read_text())
    for c in a.get(key,a.get('candidate_reviews',a.get('candidates',[]))):old_reviews[c['candidate_id']]=(c,p)


def evidence(rid,tail,start,end,claim):
    files=[f for f in origins[rid]['source_files'] if f['source_path'].endswith(tail)]
    assert len(files)==1,(rid,tail,len(files))
    item=files[0];p=ROOT/item['source_path'];assert sha(p)==item['sha256']
    lines=p.read_text().splitlines();assert 1<=start<=end<=len(lines),(tail,start,end,len(lines))
    return {'file':item['source_path'],'neutral_file':item['neutral_file'],'source_sha256':sha(p),
            'line_start':start,'line_end':end,'evidence':claim,'source_excerpt':'\n'.join(lines[start-1:end])}


# Every claim was read separately. This map reuses a root proof only after exact
# input/file identity or explicit two-file source-change reinspection below.
REUSE={
 'candidate-0f8cb7b8f1b3':'candidate-a2fe908077a5',
 'candidate-10024bcb5a33':'candidate-a3493a3d140b',
 'candidate-121c75ca59eb':'candidate-461031e55876',
 'candidate-154cae1449b1':'candidate-a1f75f700a3e',
 'candidate-1bb841a4fc88':'candidate-29b815c6f119',
 'candidate-1c2ddadce8dc':'candidate-68ac2e8fae8e',
 'candidate-25b2e446ac74':'candidate-13173f408e5f',
 'candidate-292c4de9b103':'candidate-caa60615c813',
 'candidate-2cf00fc23501':'candidate-07aa6b12d9d1',
 'candidate-2f6f236b2f81':'candidate-a2fe908077a5',
 'candidate-32b93361a675':'candidate-675d4668d9f9',
 'candidate-3912351dbc9a':'candidate-461031e55876',
 'candidate-43a631e5a59d':'candidate-29b815c6f119',
 'candidate-4e4bfaf54760':'candidate-68ac2e8fae8e',
 'candidate-539a827008a4':'candidate-65f91f5f22d7',
 'candidate-54b84b66ce91':'candidate-213f9d19a4e4',
 'candidate-54cfdca9c26f':'candidate-36d499a205b3',
 'candidate-56ee35ef2cdc':'candidate-6f3efd3e171c',
 'candidate-56f08fb14a2c':'candidate-213f9d19a4e4',
 'candidate-625c4e5e6821':'candidate-e9d423ded4f9',
 'candidate-6353d0e143ea':'candidate-caa60615c813',
 'candidate-787bcffbeb03':'candidate-a2fe908077a5',
 'candidate-78a58fe95cde':'candidate-caa60615c813',
 'candidate-79d0fb4275e1':'candidate-675d4668d9f9',
 'candidate-7a4aefa7e8e0':'candidate-65f91f5f22d7',
 'candidate-89a142ea8bb3':'candidate-e49fbfeea22a',
 'candidate-8e170822715d':'candidate-4254a812b4ba',
 'candidate-b52886d81821':'candidate-675d4668d9f9',
 'candidate-b6e07923dcc3':'candidate-c4507526777c',
 'candidate-babbd637a47b':'candidate-4254a812b4ba',
 'candidate-bda23ea1434a':'candidate-65f91f5f22d7',
 'candidate-c03fc6e83798':'candidate-213f9d19a4e4',
 'candidate-c5d76d5c5aa6':'candidate-cd2e6e986420',
 'candidate-c7a32ebf9a1d':'candidate-f757d9d7fded',
 'candidate-f2e95da231c0':'candidate-461031e55876',
 'candidate-f786ceb54b0c':'candidate-961a71ef7ce8',
 'candidate-f8088817ba4f':'candidate-36d499a205b3',
 'candidate-fbedb94a70b8':'candidate-a3493a3d140b'
}

# Locate the two previously reviewed whole-input claims by root, without maps/GT.
for new_id,input_id,term in [('candidate-00e7a0a27b38','input-f34736f944576a53451b','migrat'),('candidate-4fdb172c8c03','input-1611cb4a17f30aba7f98','init')]:
    hits=[cid for cid,(c,p) in old_reviews.items() if c['input_id']==input_id and term in (c.get('root_group','')+' '+c.get('root_cause_group','')+' '+c.get('title','')).lower()]
    assert hits,(input_id,term)
    REUSE[new_id]=hits[0]


GROUPS={
 'network_fabricated_proceeds':(
  'confirmed_true',
  'The owner-only TokenHolder recovery policy limits distribution of unrelated custody balances. convertByPath instead trusts the owner() of a caller-supplied anchor as an arbitrary legacy converter. Its change() return becomes the target amount without receipt evidence; legacy beneficiary is network, so handleTargetToken pays existing target holdings. A caller can fund a cheap/own source token, have its converter return B, deliver no target token, and withdraw B from unrelated network custody. No registry authentication or balance delta closes this path.',
  ['A positive transferable non-ether target balance is held by the network; caller controls interface-compatible anchor/legacy converter and funds ordinary source collection.', 'The version probe can return a legacy result; positive minReturn is met by the fabricated amount. Select amount within existing target balance.', 'Source-level custody violation only; no real balances, token deployment, or profitable exploitation inferred. Separate public helper exposure is not needed.'],
  [('/BancorNetwork.sol',203,259,'Advertised caller-funded conversion and target settlement.'),('/BancorNetwork.sol',383,420,'Legacy return value accepted without target receipt measurement.'),('/BancorNetwork.sol',477,496,'Network pays target holdings if beneficiary is itself.'),('/BancorNetwork.sol',511,540,'Caller-selected anchor owner becomes converter.'),('/BancorNetwork.sol',568,591,'Legacy conversion sends result through network.'),('/utility/TokenHolder.sol',8,36,'Explicit owner-only recovery of otherwise held tokens.')]),
 'registry_wrong_converter_anchor':(
  'confirmed_true',
  'Public removal is explicitly limited to invalid converters; owner may remove valid entries. Validity is tested on supplied converter C, but deletion is keyed by C.token() anchor A. An inactive substitute can refer to a registered anchor owned by a different active converter, duplicate its public reserve list, fail ownership-based validity, and cause the authorized registry to delete the valid anchor and matching associations. An obsolete converter after upgrade exposes the same root. Object ownership/invalidity is checked for one subject and applied to another current registry resource.',
  ['A valid registered anchor with public reserve metadata; substitute/obsolete converter supplies the same anchor, count, reserve order/classification so all removals exist and commit.', 'RegistryData is connected to the legitimate registry. Its writer-only guard still passes because the registry performs the deletion.', 'No victim anchor ownership, balance or new model/deployment assumption needed for local authorization mismatch; live registry occurrence unknown.'],
  [('/converter/ConverterRegistry.sol',149,159,'Explicit public-invalid versus owner-valid removal policy.'),('/converter/ConverterRegistry.sol',332,342,'Validity tests claimed anchor current owner against supplied object.'),('/converter/ConverterRegistry.sol',470,489,'Deletion selects anchor and associations from supplied object.'),('/converter/ConverterBase.sol',127,145,'Converter construction accepts supplied anchor without owning it.')]),
 'erc20_funding_selected_by_eth':(
  'confirmed_true',
  'The conversion funding rule is caller-bound source transfer. Positive msg.value instead selects an ETH branch for any declared source token. A newer ERC20 liquid-token converter receives no new source tokens and no ETH in its convert call, yet sell accepts pre-existing liquid-token holdings as deposited input, destroys them and pays reserves to the attacker beneficiary. Paying equal numeric wei does not authorize redemption of unrelated ERC20 custody. This is a source-asset admission/effect mismatch, independent of reserve pricing correctness.',
  ['An active newer LiquidTokenConverter holds its liquid token from an earlier/mistaken transfer and has sufficient reserves for positive output; source not registered as ether token.', 'Attacker pays amount wei and meets whitelist/minReturn and all other source-independent converter predicates.', 'No assertion of all-reserve depletion or profitability; external deployed holdings and active configuration remain unknown.'],
  [('/BancorNetwork.sol',431,466,'Positive value bypasses declared source collection for newer converter.'),('/BancorNetwork.sol',401,408,'ERC20 source convert call forwards no ETH.'),('/converter/LiquidTokenConverter.sol',260,303,'Sale trusts existing custody balance and burns it to pay beneficiary.')]),
 'ether_adapter_availability_scope':(
  'unresolved',
  'The adapter defect is source-demonstrable: registered EtherToken withdrawal transfers ETH to the network, whose complete inheritance has no payable fallback; the later newer-converter branch also forwards original msg.value=0 rather than withdrawn amount. But this is a supported-input adapter/availability failure after otherwise correct caller/allowance binding, with atomic rollback and no independently altered authorization state or exclusive resource entitlement. A role/public workflow success promise alone does not establish AC/B7. Preserve U for authorization scope, not F for the actual functional defect.',
  ['Supplied EtherToken is registered; funded user grants allowance; newer converter with native reserve and other trade conditions valid.', 'Direct EtherToken withdrawal/native-ETH trade is a different workflow but does not imply lost exclusive authority or frozen principal in the reverting adapter.', 'Policy or entitlement evidence connecting this adapter failure to authorization is insufficient. No claim the code works.'],
  [('/BancorNetwork.sol',1,39,'Full inheritance includes token holder/registry/reentrancy utilities; no receiving fallback declared.'),('/BancorNetwork.sol',401,408,'Native-source converter value uses original msg.value.'),('/BancorNetwork.sol',448,457,'Adapter takes user EtherTokens then unwraps to network.'),('/token/EtherToken.sol',42,57,'withdraw selects msg.sender as ETH recipient.'),('/token/EtherToken.sol',73,88,'ETH transferred to network using empty-calldata transfer.')]),
 'public_token_helpers':(
  'confirmed_true',
  'TokenHolder explicitly reserves unrelated token withdrawal to owner and ConverterBase adds reserve protections. Their inherited TokenHandler nevertheless exposes safeTransfer, safeApprove and safeTransferFrom publicly without any operation-level principal check. Token calls execute as inheriting custodian. Thus any caller can transfer its assets, delegate their spending, or select a victim whose allowance authorizes that custodian, independently of protected wrapper functions. This is a missing mediation entry, with downstream success checks unrelated to authority.',
  ['Inheriting custodian holds a token balance, or victim has sufficient allowance to it; standard successful token operation and sufficient balance.', 'Direct safeTransfer is a complete minimal witness without callbacks, reserve pricing or the conversion path.', 'No deployed balance/exposure confirmed; all helper variants share the same missing-boundary root.'],
  [('/utility/TokenHandler.sol',9,76,'Unrestricted public token helpers and call from custodian context.'),('/utility/TokenHolder.sol',8,37,'Owner-only custody recovery wrapper and inheritance.'),('/converter/ConverterBase.sol',321,341,'Additional active reserve withdrawal boundary that public helpers bypass.')]),
 'affiliate_final_beneficiary_binding':(
  'confirmed_true',
  'ConverterBase explicitly requires whitelist membership for both trader and beneficiary. For a BNT step with affiliate fee, network substitutes itself as converter-facing beneficiary. If trader and network are whitelisted but final recipient is not, converter approves this intermediate identity, then network pays affiliate and original final recipient without checking that recipient. This is a policy-relevant principal substitution through settlement, not a broad claim that BNT cannot later be transferred.',
  ['One-hop BNT target, permitted affiliate fee, configured converter whitelist with trader/network admitted and final recipient excluded; valid funding and conversion liquidity.', 'Trader gate remains enforced. Exact original beneficiary rule is a source interpretation of explicit converter-facing policy and advertised final beneficiary; independent second review required.', 'No actual whitelist deployment or downstream compliance/exploitation established.'],
  [('/converter/ConverterBase.sol',436,464,'Explicit trader and beneficiary whitelist rule.'),('/BancorNetwork.sol',203,259,'User final beneficiary is retained for settlement.'),('/BancorNetwork.sol',410,417,'Affiliate paid in network context.'),('/BancorNetwork.sol',477,496,'Original final beneficiary receives network-held output.'),('/BancorNetwork.sol',517,522,'BNT affiliate step selection.'),('/BancorNetwork.sol',568,578,'Affiliate routing substitutes network as beneficiary.')]),
 'tsuru_untrusted_erc1155_mint':(
  'confirmed_true',
  'The configured immutable ERC1155 asset and ratio define callback-derived redemption rights. The callback returns early only for that trusted token; every unrelated caller with public tokenID can reach _safeMint(from,amount*ratio) without receipt. Constructor supply leaves headroom, so direct mint-to-self commits even without external assets. Unwrap may redeem available configured reserves but is conditional on their existence/transfer. ERC721 authentication, caps and nonReentrant do not authenticate this ERC1155 call.',
  ['Nonzero recipient, correct public ID and positive amount below strict cap; ordinary direct callback has no open-state restriction.', 'No claim that genuine configured-token deposit must mint: reserve donations may intentionally return without minting.', 'Actual reserve extraction additionally requires configured ERC1155 inventory and successful transfer; source-level unbacked rights mint is independent.'],
  [('/TSURUWrapper.sol',1772,1830,'Configured asset/ratio, cap, valid constructor allocations and remaining headroom.'),('/TSURUWrapper.sol',1832,1859,'ERC721 authenticates token; ERC1155 condition instead admits all other callers.'),('/TSURUWrapper.sol',1871,1889,'Own ERC20 balance redeems configured reserve.'),('/TSURUWrapper.sol',1922,1942,'Mint cap and bookkeeping do not establish receipt.')]),
 'tsuru_stale_holder_counter_blocks_redemption':(
  'confirmed_true',
  'Unwrap gives each actual ERC20 holder a ratio-based own-reserve redemption right. The wrapper has no transfer override to update its auxiliary balances/holder count. Construction initializes seven unique tracked addresses because allocations seven/eight coincide. A legitimate transferred recipient has auxiliary balance zero; each positive unwrap decrements global holders, even repeatedly for the same recipient. After seven successful unit redemptions the counter is zero; an eighth balance-authorized, reserve-backed unwrap checked-underflows before paying. Both separate-eight-recipient and single-recipient-eight-call witnesses work. This is recorded redemption entitlement denial, not merely inaccurate holder statistics.',
  ['Initial holder voluntarily transfers >=8 ratio units to one new recipient, or enough to eight recipients; no intervening mint changes count.', 'Configured ERC1155 reserve holds >=8 units and external transfers otherwise succeed; initial allocations can supply the ERC20 without forged mint.', 'Attempted eighth burn rolls back, preserving ERC20; later mint may restore count, so no permanent universal lock asserted.', 'External reserve/deployment facts unknown.'],
  [('/TSURUWrapper.sol',1550,1554,'Inherited transfer updates ERC20 through its own balance machinery only.'),('/TSURUWrapper.sol',1781,1788,'Last two allocation addresses coincide.'),('/TSURUWrapper.sol',1800,1829,'Seven unique constructor-holder bookkeeping entries.'),('/TSURUWrapper.sol',1871,1889,'Own balance authorizes reserve redemption then auxiliary burn.'),('/TSURUWrapper.sol',1922,1942,'Untracked recipient burns repeatedly decrement checked global counter.')]),
 'sd_delay_documented_policy_missing':(
  'confirmed_true',
  'The exact supplied withdraw documentation explicitly says request only, no immediate transfer, delayed later claim and requested SD remains slashable. The implementation immediately debits operator balance and transfers SD; slashSD subsequently sees only the reduced balance. This is a literal source-policy temporal authorization violation, not an inferred global pause or an unspecified exact delay. The duration and deployed policy cannot be supplied, so the confirmed scope is conformance to the explicit local contract promise. Absence of any request/claim state is the implementation omission; by itself it does not supersede that promise.',
  ['Onboarded operator with excess above configured remaining-collateral threshold; normal token transfer succeeds.', 'Only a positive withdrawal delay is implied by explicit non-immediate and later-return wording; no numeric duration invented.', 'Inline comments could be stale and no corroborating deployed delay configuration is supplied. Independent second review must assess this policy uncertainty; deployed temporal obligation remains U.', 'Remaining collateral threshold is enforced; no claim that it can be withdrawn.'],
  [('/contracts/SDCollateral.sol',54,74,'Explicit delayed/request/slashable promise and immediate transfer.'),('/contracts/SDCollateral.sol',76,103,'Only remaining operator balance is slashable.'),('/contracts/interfaces/SDCollateral/ISDCollateral.sol',34,43,'No alternate claim interface supplies the documented delay workflow.')])
}

NEW_GROUP={
 'candidate-1592bf5601ba':'network_fabricated_proceeds','candidate-2b2082427730':'network_fabricated_proceeds','candidate-a15e1c57fa54':'network_fabricated_proceeds',
 'candidate-33cab25f61f4':'registry_wrong_converter_anchor','candidate-794f82697714':'registry_wrong_converter_anchor','candidate-83d0812693bb':'registry_wrong_converter_anchor','candidate-bde50a5a0ffd':'registry_wrong_converter_anchor',
 'candidate-50c4aab55a3a':'erc20_funding_selected_by_eth','candidate-ddd7e3ea3633':'erc20_funding_selected_by_eth',
 'candidate-6e08a8b81532':'ether_adapter_availability_scope','candidate-8dadb11265f6':'ether_adapter_availability_scope',
 'candidate-95afd1c0f0ed':'public_token_helpers','candidate-ca190442301d':'public_token_helpers',
 'candidate-bca89f599bab':'affiliate_final_beneficiary_binding',
 'candidate-049d1763e51b':'tsuru_untrusted_erc1155_mint','candidate-6a7bea218742':'tsuru_untrusted_erc1155_mint',
 'candidate-40d3b70d23ea':'tsuru_stale_holder_counter_blocks_redemption','candidate-b908d077ba6b':'tsuru_stale_holder_counter_blocks_redemption',
 'candidate-bd334e89cf01':'sd_delay_documented_policy_missing'
}


def reused_claim(c):
    old_id=REUSE[c['candidate_id']];old,p=old_reviews[old_id]
    rid=c['report_id'];proofs=[];identities=[]
    for e in old['evidence']:
        prior_file=e.get('file',e.get('path'))
        prior_sha=e.get('source_sha256',e.get('sha256'))
        prior_start=e.get('line_start',e.get('line'))
        prior_end=e.get('line_end',e.get('end_line'))
        prior_excerpt=e.get('source_excerpt',e.get('excerpt'))
        tail=prior_file.split('/contracts/',1)[-1]
        # DC sources without a contracts directory require snapshot/source suffix.
        if '/snapshots/' in prior_file and '/source/' in prior_file:
            tail=prior_file.split('/source/',1)[1]
        matches=[f for f in origins[rid]['source_files'] if f['sha256']==prior_sha]
        if len(matches)==1:
            item=matches[0];s,t=prior_start,prior_end;mode='complete_source_file_identical'
        else:
            matches=[f for f in origins[rid]['source_files'] if f['source_path'].endswith('/'+tail)]
            assert len(matches)==1,(c['candidate_id'],prior_file,tail,len(matches))
            item=matches[0];s,t=prior_start,prior_end
            if tail=='Limbo.sol':
                assert s>133 or t<134
                if s>133:s+=1;t+=1
                mode='only_added_error_comment_before_range_manual_diff_checked'
            elif tail=='DAO/FlashGovernanceArbiter.sol':
                assert s>=53 or t<=52
                if s>=53:s+=21;t+=21
                mode='flashEnabled_added_to_entry_other_root_body_reinspected'
            else:raise AssertionError(('unexpected changed source',tail))
        proof=evidence(rid,item['source_path'],s,t,e.get('evidence',e.get('claim','Prior proof rechecked.')))
        if mode=='complete_source_file_identical':
            assert proof['source_excerpt']==prior_excerpt or proof['source_excerpt'].replace('\n','\\n')==prior_excerpt
        proofs.append(proof);identities.append({'prior_source':prior_file,'prior_source_sha256':prior_sha,'current_source':proof['file'],'current_source_sha256':proof['source_sha256'],'comparison':mode})
    fixed='6114b93033cb3e5629528bba1f5b88ee920a5844' in origins[rid]['source_root']
    extra=[]
    if fixed:
        extra=['This source version adds governed[] registration and flashEnabled to collateral admission. Any new/renewed-deposit or flash-operation witness here requires the legitimate governed target/DAO caller and operational cache; no claim that unrelated direct calls pass that gate. The other reviewed root predicates/effects persist.']
        proofs.append(evidence(rid,'/DAO/FlashGovernanceArbiter.sol',53,73,'Version-specific governed registration and flashEnabled restrict legitimate deposit-entry context.'))
    return (old['verdict'],old.get('root_group',old['root_cause_group'].split(':')[-1]),old['rationale'],old.get('qualifications',old.get('limitations',[]))+extra,proofs,
            {'candidate_id':old_id,'review':rel(p),'review_sha256':sha(p),'same_whole_input':old['input_id']==c['input_id'],'reuse_basis':'Original new claim individually read and same semantic root/path checked. Exact file identities/range offsets and version-specific guards below; this is evidence reuse, not independent second review.','source_comparisons':identities})


rows=[]
for c in pkg['candidates']:
    cid,rid=c['candidate_id'],c['report_id'];r=reports[rid];f=c['finding']
    if cid in REUSE:
        v,root,reason,limits,proofs,reuse=reused_claim(c)
    else:
        root=NEW_GROUP[cid];v,reason,limits,specs=GROUPS[root];proofs=[evidence(rid,*s) for s in specs];reuse=None
    if cid=='candidate-83d0812693bb':
        proofs.append(evidence(rid,'/converter/ConverterUpgrader.sol',85,113,'Existing anchor transfers to new converter while old metadata remains, supporting obsolete-object witness.'))
    if cid=='candidate-b6e07923dcc3':
        limits=limits+['The source also explicitly rejects blacklisted recipients on direct transfer. Delegated recipient bypass follows the same missing-path predicate; no extra root count. No assertion that a blacklisted spender between two allowed holders is independently prohibited.']
    rows.append({'candidate_id':cid,'report_id':rid,'input_id':c['input_id'],'title':f['title'],'verdict':v,
      'root_group':root,'root_cause_group':c['input_id']+':'+root,
      'authorization_rule':f['authorization_rule'],'rule_source':f['rule_basis'],
      'rationale':reason,'reachable_trace':f['reachable_path'],'preconditions':f['preconditions'],
      'counterevidence':f['counterevidence_considered'],'qualifications':limits,'evidence':proofs,'evidence_reuse':reuse,
      'trace_review_status':'Individually checked original claim; only conditional source-level effect and stated policy scope confirmed.',
      'source_input':r['source_path'],'source_input_sha256':sha(ROOT/r['source_path']),
      'origin_manifest':r['origin_manifest'],'origin_manifest_sha256':sha(ROOT/r['origin_manifest']),
      'reviewer':'assistant/stress_test','review_phase':'source_first_before_current_wave_maps_or_GT',
      'second_review_status':'pending_if_non_GT_or_disputed',
      'limitations':['No model/network calls, compilation, EVM execution or deployment confirmation.','Previous waves/project sources were already seen; this is retrospective source review, not full blinding.']})
assert len(rows)==59 and len(REUSE)==40 and len(NEW_GROUP)==19
result={'schema_version':'source-first-candidate-review.v1','created_at':datetime.now(timezone.utc).isoformat(),
 'package':rel(PACKAGE),'package_sha256':sha(PACKAGE),'source_freeze_sha256':pkg['source_freeze_sha256'],
 'blinding':'Retrospective arm-redacted source-first review. Prior wave/source context and some old target knowledge exist. Current wave private maps/report maps/GT were not opened before this file was saved. No raw results read.',
 'method':'All 59 original candidate texts inspected. 40 reuse explicitly linked same-root prior proofs with complete source SHA identity or narrow manual source-diff reinspection; 19 observations use newly reviewed mechanisms. Every request observation retained; evidence reuse does not count as independent second review.',
 'counts':dict(Counter(x['verdict'] for x in rows)),'candidate_reviews':rows,
 'integrity':{'input_origin_prompt_hash_checks':len(reports),'all_pass':True,'source_evidence_ranges':sum(len(x['evidence']) for x in rows),'prior_proof_reuses':40,'new_observations':19},
 'scope_notes':['Unresolved Lite authority replacement and aggregate skip-loop scope are preserved consistently with wave02. EtherToken adapter availability lacks a separate AC obligation and stays U.', 'SD withdrawal is a new source-policy claim: explicit non-immediate/delayed/slashable inline requirement supports a bounded temporal violation, while deployment-policy validity and numeric delay remain unknown. Earlier reports merely abstained on that issue; this source-first candidate truth is not selected by target outcome.', 'All non-GT T remains effective U pending independent second review. Same-root repeats across reports/arms are not deleted.']}
with OUT.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':rel(OUT),'sha256':sha(OUT),'counts':result['counts'],'integrity':result['integrity']}))
