"""Map persisted C02 source judgments to frozen targets; new truths stay U pending second review."""
from collections import Counter
from datetime import datetime,timezone
import hashlib,json
from pathlib import Path
RUN=Path(__file__).resolve().parents[2];REPO=RUN.parents[3];P='val-supp-c-wave02'
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def R(p):return json.loads(p.read_text())
def save(kind,value):
 p=RUN/f'evaluation/reviews/{P}.{kind}.v1.json'
 with p.open('x') as f:f.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
 print(str(p.relative_to(REPO)),H(p))
first_path=RUN/f'evaluation/reviews/{P}.candidate-review.v1.json'
assert H(first_path)=='da9ec8a5842df7fad152980bc07d0efe3437e4af1e2e78c6d08bbf9578847c36'
first=R(first_path);maps=R(RUN/f'evaluation/review-packages/{P}.private-map.json')
report_maps=R(RUN/f'evaluation/review-packages/{P}.report-private-map.json')
package=R(RUN/f'evaluation/review-packages/{P}.candidates.json');study=R(RUN/'protocol/study.freeze.v1.json')
assert H(RUN/'protocol/study.freeze.v1.json')==package['source_freeze_sha256']
requests={q['request_id']:q for q in study['final_requests']}
reports={r['report_id']:r for r in package['reports']};by_candidate={m['candidate_id']:m for m in maps}
known_roots={
 'rabbithole-minter-predicate-not-enforced':'rabbithole-h1',
 'ngfs-first-caller-privileged-proxy-bootstrap':'dc-bsc-0xa608985f5b40cdf6862bec775207f84280a91e3a-01-report',
 'reaper-withdraw-owner-allowance-unit-missing':'dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report',
 'shadowfi-public-burn-arbitrary-holder-without-consent':'dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report',
 'basin-upgrade-structural-policy-omits-caller-authority':'basin-h1',
}
reviews=[]
for r in first['reviews']:
 m=by_candidate[r['candidate_id']];q=requests[m['request_id']]
 assert q['arm']==m['arm'] and q['input_id']==m['input_id']==r['input_id']
 match=[known_roots[r['root_cause_group']]] if r['root_cause_group'] in known_roots else []
 assert set(match)<={t['case_id'] for t in q['targets']}
 new_true=r['verdict']=='confirmed_true' and not match
 reviews.append({**r,'request_id':m['request_id'],'finding_id':m['finding_id'],'arm':m['arm'],'split':'validation',
  'source_first_verdict':r['verdict'],'verdict':'unresolved' if new_true else r['verdict'],
  'rationale':r['rationale']+(' 独立二审尚未绑定此candidate，effective先保留U，首审T不覆盖。' if new_true else ''),
  'matching_frozen_case_ids':match,'target_versions':q['targets'],'new_non_GT_true_first_review':new_true,
  'independent_second_review_required_before_final_true':new_true,
  'available_prior_second_review':str((RUN/'evaluation/reviews/val-supp-c-wave01.second-review.root.v1.json').relative_to(REPO)) if r['root_cause_group'] in {'rabbithole-repeated-cumulative-fee-withdrawal-not-consumed','rabbithole-post-settlement-issuance-without-backing-reservation','reaper-mint-deposit-cap-checked-before-final-asset-amount'} else None,
  'adjudication_status':'pending_independent_second_review_or_explicit_prior_equivalence_adoption' if new_true else 'source_and_frozen_target_review_complete',
  'source_first_review_sha256':H(first_path),'GT_absence_used_as_false_evidence':False})
targets=[]
quiet={
 'rabbithole-h1':'fixed onlyMinter真实require且现有mint/mintBatch仍应用它；报告两条只涉及fee消费与合法签名发行/settlement，不声称non-minter绕过原mint gate。没有该目标弃答。',
 'revert-lend-h4':'原目标是NFT仍归victim本人、utility仅获NFT approval时无关caller可直接发指令。fixed _validateCaller会因owner!=caller且owner!=utility拒绝该路径。当前callback发现必须NFT已转入utility custody，针对的是此独立例外与reentrant entrant；GT明确未认证这些例外的重入安全。withdraw份额/seq gate/allowance又是独立根因，均不当作原direct victim-owned路径的fixed误报。没有该原目标弃答。',
}
for m in report_maps:
 q=requests[m['request_id']];report=reports[m['report_id']]
 assert q['targets']==m['targets'] and q['input_id']==m['input_id'] and report['runtime_status']=='ok' and report['status']=='completed'
 for t in q['targets']:
  matched=[r for r in reviews if r['request_id']==m['request_id'] and t['case_id'] in r['matching_frozen_case_ids']]
  if matched:reported=True;rationale='具体同规则/根因/受影响行为的命中：'+'；'.join(r['rationale'] for r in matched)
  else:
   assert t['version']=='fixed' and t['case_id'] in quiet
   reported=False;rationale=quiet[t['case_id']]
  targets.append({'request_id':m['request_id'],'case_id':t['case_id'],'version':t['version'],'input_id':m['input_id'],
   'report_id':m['report_id'],'arm':m['arm'],'split':'validation','reported':reported,
   'supporting_finding_ids':[r['finding_id'] for r in matched],'supporting_candidate_ids':[r['candidate_id'] for r in matched],
   'rationale':rationale,'target_review_complete':True,'target_abstention':False,'runtime_status':'ok','parsed_status':'completed',
   'source_first_review_sha256':H(first_path),'freeze_sha256':package['source_freeze_sha256']})
assert len(reviews)==20 and len(targets)==9
assert Counter(t['reported'] for t in targets)==Counter({True:6,False:3})
assert Counter(r['verdict'] for r in reviews)==Counter({'confirmed_true':6,'unresolved':14})
save('candidate-decisions',reviews);save('target-decisions',targets)
save('mapping-summary',{'created_at':datetime.now(timezone.utc).isoformat(),'source_first_review_sha256':H(first_path),
 'private_maps_opened_only_after_first_review_saved':True,'source_first_counts':dict(Counter(r['source_first_verdict'] for r in reviews)),
 'effective_counts':dict(Counter(r['verdict'] for r in reviews)),'target_values':dict(Counter(str(t['reported']) for t in targets)),
 'new_non_GT_true':[{k:r[k] for k in ['candidate_id','request_id','finding_id','input_id','root_cause_group','source_first_verdict','verdict','rationale','evidence','required_preconditions','counterevidence_considered','uncertainty','available_prior_second_review']} for r in reviews if r['new_non_GT_true_first_review']],
 'critical_target_boundary':'Revert fixed custody/reentrancy exception is distinct from the original victim-owned NFT + old utility approval direct-call target; do not label it target FP merely because broad caller terminology overlaps.',
 'human_review_performed':False,'model_or_network_invoked':False,'status':'Six new Revert candidates require second review; seven repeated new truths may adopt explicit earlier equivalent-source confirmation. No new GT target added.'})
