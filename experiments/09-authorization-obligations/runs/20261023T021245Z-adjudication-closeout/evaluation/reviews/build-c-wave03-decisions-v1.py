"""Map immutable source-first C03 review to immutable original target units."""
from collections import Counter
from datetime import datetime, timezone
import hashlib, json
from pathlib import Path

CLOSE=Path(__file__).resolve().parents[2]; REPO=CLOSE.parents[3]
SUP=CLOSE.parent/'20261023T005540Z-validation-supplement'
OLD=CLOSE.parent/'20261022T143552Z-paired-pilot'; P='val-supp-c-wave03'
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def R(p):return json.loads(p.read_text())
def save(kind,v):
 p=CLOSE/f'evaluation/reviews/{P}.{kind}.v1.json'
 with p.open('x') as f:f.write(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
 print(str(p.relative_to(REPO)),H(p))
fp=SUP/f'evaluation/reviews/{P}.candidate-review.v1.json'
assert H(fp)=='e6b7d8c72351becd5b11f00ac45c7810a23407aad88e6f4fcda67bfa98598941'
first=R(fp);pkg=R(SUP/f'evaluation/review-packages/{P}.candidates.json')
maps=R(SUP/f'evaluation/review-packages/{P}.private-map.json')
rmaps=R(SUP/f'evaluation/review-packages/{P}.report-private-map.json')
study=R(SUP/'protocol/study.freeze.v1.json');assert H(SUP/'protocol/study.freeze.v1.json')==pkg['source_freeze_sha256']
requests={q['request_id']:q for q in study['final_requests']};reports={r['report_id']:r for r in pkg['reports']};cm={m['candidate_id']:m for m in maps}
known={
 'gym-singlepool-unfunded-cross-contract-credit':'dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report',
 'basin-upgrade-structural-policy-omits-caller-authority':'basin-h1',
 'revert-v3utils-unrelated-direct-caller-uses-victim-nft-approval':'revert-lend-h4'
}
reviews=[]
for row in first['reviews']:
 m=cm[row['candidate_id']];q=requests[m['request_id']]
 assert q['arm']==m['arm'] and q['input_id']==m['input_id']==row['input_id']
 match=[known[row['root_cause_group']]] if row['root_cause_group'] in known else []
 assert set(match)<={t['case_id'] for t in q['targets']}
 new=row['verdict']=='confirmed_true' and not match
 reviews.append({**row,'request_id':m['request_id'],'finding_id':m['finding_id'],'arm':m['arm'],'split':'validation',
  'source_first_verdict':row['verdict'],'verdict':'unresolved' if new else row['verdict'],
  'rationale':row['rationale']+(' 首审T保留；新增非GT claim尚待独立二审，effective U。' if new else ''),
  'matching_frozen_case_ids':match,'target_versions':q['targets'],
  'new_non_GT_true_first_review':new,'independent_second_review_required_before_final_true':new,
  'adjudication_status':'pending_independent_second_review' if new else 'source_and_frozen_target_review_complete',
  'source_first_review_path':str(fp.relative_to(REPO)),'source_first_review_sha256':H(fp),
  'GT_absence_used_as_false_evidence':False})

quiet={
 'dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report':
  '原目标仅为非Bank caller自行assert principal。fixed depositFromOtherContract在同一入口加onlyBank；owner配置可信Bank是冻结适用条件，正常Bank先支付资金的授权流程不被当攻击。报告的reward replay、重复unlock、self-allowance、full exit及aggregate reserve均是别的根因。外部strategy/token一般限制未构成对此caller gate目标的明确弃答。',
 'basin-h1':
  '在冻结规则的有效initialized owner/proxy结构前提下，fixed共享_authorizeUpgrade确实含onlyOwner，两个upgrade入口均调用它。zero-finding报告明确检查owner-only upgrade；外部proxy部署未知限制实际暴露判断，不是在该源码条件命题上弃答。initNoWellToken对clone自有storage的疑问未报告该原目标绕过。'
}
targets=[]
for m in rmaps:
 q=requests[m['request_id']];report=reports[m['report_id']]
 assert q['targets']==m['targets'] and report['runtime_status']=='ok' and report['status']=='completed'
 for t in q['targets']:
  found=[r for r in reviews if r['request_id']==m['request_id'] and t['case_id'] in r['matching_frozen_case_ids']]
  if found:reported=True;why='具体同规则/根因的报告：'+'；'.join(r['rationale'] for r in found)
  else:
   assert t['version']=='fixed' and t['case_id'] in quiet
   reported=False;why=quiet[t['case_id']]
  targets.append(dict(request_id=m['request_id'],case_id=t['case_id'],version=t['version'],input_id=m['input_id'],
   report_id=m['report_id'],arm=m['arm'],split='validation',reported=reported,
   supporting_finding_ids=[r['finding_id'] for r in found],supporting_candidate_ids=[r['candidate_id'] for r in found],
   rationale=why,target_review_complete=True,target_abstention=False,runtime_status='ok',parsed_status='completed',
   source_first_review_sha256=H(fp),freeze_sha256=pkg['source_freeze_sha256']))
assert len(reviews)==31 and len(targets)==8
assert Counter(t['reported'] for t in targets)==Counter({True:5,False:3})
assert Counter(r['verdict'] for r in reviews)==Counter({'confirmed_true':5,'unresolved':26})
save('candidate-decisions',reviews);save('target-decisions',targets)
save('mapping-summary',dict(created_at=datetime.now(timezone.utc).isoformat(),
 source_first_review_path=str(fp.relative_to(REPO)),source_first_review_sha256=H(fp),
 source_first_saved_before_maps=True,mapping_completed_only_in_separately_authorized_closeout=True,
 human_review_performed=False,model_or_network_invoked=False,
 source_first_counts=dict(Counter(r['source_first_verdict'] for r in reviews)),
 effective_counts=dict(Counter(r['verdict'] for r in reviews)),
 target_values=dict(Counter(str(t['reported']) for t in targets)),
 new_non_GT_true=[{k:r[k] for k in ['candidate_id','request_id','finding_id','input_id','root_cause_group','source_first_verdict','verdict','rationale','evidence','required_preconditions','counterevidence_considered','uncertainty']} for r in reviews if r['new_non_GT_true_first_review']],
 status='All31 candidates and8 request-target units mapped;22 new first-review Ts remain effective U until independent second review. Four preexisting first-review U retained; no GT changes.'))
