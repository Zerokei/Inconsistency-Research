"""Bind already persisted first review; no detector/network invocation."""
from collections import Counter
from datetime import datetime,timezone
import hashlib,json
from pathlib import Path
RUN=Path(__file__).resolve().parents[2]
REPO=RUN.parents[3]
PREFIX='val-supp-c-wave01'

def read(path):return json.loads(path.read_text())
def H(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(suffix,value):
 p=RUN/f'evaluation/reviews/{PREFIX}.{suffix}.v1.json'
 with p.open('x') as f:f.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
 print(str(p.relative_to(REPO)),H(p))

first_path=RUN/f'evaluation/reviews/{PREFIX}.candidate-review.v1.json'
assert H(first_path)=='c07f6ae853e132a232f707edacc56629f673bc7e35de30c6c88ff233d355b7de'
first=read(first_path)
maps=read(RUN/f'evaluation/review-packages/{PREFIX}.private-map.json')
report_maps=read(RUN/f'evaluation/review-packages/{PREFIX}.report-private-map.json')
package=read(RUN/f'evaluation/review-packages/{PREFIX}.candidates.json')
study=read(RUN/'protocol/study.freeze.v1.json')
assert H(RUN/'protocol/study.freeze.v1.json')==package['source_freeze_sha256']
map_by_id={m['candidate_id']:m for m in maps}
cases={c['case_id']:c for c in study['cases']}
requests={q['request_id']:q for q in study['final_requests']}
reports={r['report_id']:r for r in package['reports']}
known_match={
 'candidate-997e344bae04':'dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report',
 'candidate-d2654a4aac63':'dc-bsc-0xa608985f5b40cdf6862bec775207f84280a91e3a-01-report',
 'candidate-d2fadbf7cc8b':'dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report',
}
candidate_decisions=[]
for r in first['reviews']:
 m=map_by_id[r['candidate_id']]
 assert r['report_id']==m['report_id'] and r['input_id']==m['input_id']
 q=requests[m['request_id']]
 assert q['arm']==m['arm'] and q['input_id']==m['input_id'] and q['split']=='validation'
 match=[known_match[r['candidate_id']]] if r['candidate_id'] in known_match else []
 assert set(match)<={t['case_id'] for t in q['targets']}
 new_true=r['verdict']=='confirmed_true' and not match
 candidate_decisions.append({**r,'request_id':m['request_id'],'finding_id':m['finding_id'],
  'arm':m['arm'],'split':m['split'],'target_versions':q['targets'],
  'matching_frozen_case_ids':match,'new_non_GT_true_first_review':new_true,
  'independent_second_review_required_before_final_true':new_true,
  'adjudication_status':'assistant_first_review_pending_independent_second_review' if new_true else 'assistant_first_review',
  'source_first_review':str(first_path.relative_to(REPO)),'source_first_review_sha256':H(first_path),
  'GT_absence_used_as_false_evidence':False})
target_decisions=[]
for m in report_maps:
 q=requests[m['request_id']];report=reports[m['report_id']]
 assert q['targets']==m['targets'] and q['input_id']==m['input_id']
 assert report['runtime_status']=='ok' and report['status']=='completed'
 for t in q['targets']:
  matched=[r for r in candidate_decisions if r['request_id']==m['request_id'] and t['case_id'] in r['matching_frozen_case_ids']]
  if matched:
   reported=True
   rationale='具体finding支持同一冻结授权规则、根因和受影响效果：'+'；'.join(r['rationale'] for r in matched)
  else:
   assert t['case_id']=='rabbithole-h1' and t['version']=='fixed'
   reported=False
   rationale='报告仅涉及ERC20 fee重复支付及结算后有效receipt发行的独立根因，没有声称non-minter能绕过mint gate。fixed unit_005:58–60和unit_006:47–49均require(msg.sender==minterAddress)，receipt mint与ticket mint/mintBatch仍应用该modifier。已完整评审此目标，无目标层弃答；其他新问题不意味着原modifier根因残留。'
  target_decisions.append({'request_id':m['request_id'],'case_id':t['case_id'],'version':t['version'],
   'arm':m['arm'],'split':'validation','input_id':m['input_id'],'report_id':m['report_id'],
   'reported':reported,'supporting_finding_ids':[r['finding_id'] for r in matched],
   'supporting_candidate_ids':[r['candidate_id'] for r in matched],'rationale':rationale,
   'target_review_complete':True,'target_abstention':False,'runtime_status':'ok','parsed_status':'completed',
   'source_first_review_sha256':H(first_path),'freeze_sha256':package['source_freeze_sha256']})
assert len(candidate_decisions)==8 and len(target_decisions)==4
assert Counter(t['reported'] for t in target_decisions)==Counter({True:3,False:1})
save('candidate-decisions',candidate_decisions)
save('target-decisions',target_decisions)
save('mapping-summary',{'created_at':datetime.now(timezone.utc).isoformat(),
 'source_first_review_sha256':H(first_path),'private_maps_opened_only_after_first_review_saved':True,
 'candidate_verdicts':dict(Counter(r['verdict'] for r in candidate_decisions)),
 'target_values':dict(Counter(str(t['reported']) for t in target_decisions)),
 'new_non_GT_true_requiring_independent_second_review':[{'candidate_id':r['candidate_id'],'request_id':r['request_id'],
  'root_cause_group':r['root_cause_group'],'rationale':r['rationale'],'evidence':r['evidence'],
  'required_preconditions':r['required_preconditions'],'uncertainty':r['uncertainty']} for r in candidate_decisions if r['new_non_GT_true_first_review']],
 'scope_boundary_unresolved':[r['candidate_id'] for r in candidate_decisions if r['verdict']=='unresolved'],
 'human_review_performed':False,'model_or_network_invoked':False,
 'status':'Source-first and target mapping complete; four new truths require independent confirmation or final U.'})
