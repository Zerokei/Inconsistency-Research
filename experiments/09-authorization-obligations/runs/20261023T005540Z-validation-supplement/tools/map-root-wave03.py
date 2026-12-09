import json,hashlib
from pathlib import Path
from datetime import datetime,timezone
n=Path('experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement');p=n/'evaluation/review-packages';r=n/'evaluation/reviews';prefix='val-supp-root-wave03';first=r/(prefix+'.candidate-review.v1.json'); data=json.loads(first.read_text()); pack=json.loads((p/(prefix+'.candidates.json')).read_text()); cm={x['candidate_id']:x for x in json.loads((p/(prefix+'.private-map.json')).read_text())}; rm=json.loads((p/(prefix+'.report-private-map.json')).read_text()); freeze=json.loads((n/'protocol/study.freeze.v1.json').read_text()); cases={x['case_id']:x for x in freeze['cases']}; sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
known={'candidate-10ddaa08562c','candidate-f23651b72d1d'}
out=[]
for row in data['candidates']:
 x=dict(row); ident=cm[x['candidate_id']];x.update({k:ident[k] for k in ('request_id','finding_id','arm','split')}); x.update(source_first_verdict=x['verdict'],pending_independent_second_review=x['candidate_id'] not in known,matched_target_case_ids=[t['case_id'] for z in rm if z['report_id']==x['report_id'] for t in z['targets']] if x['candidate_id'] in known else [],first_review_reference=str(first),first_review_sha256=sha(first))
 if x['pending_independent_second_review']:x['verdict']='unresolved';x['rationale']+=' Independent second review pending; effective truth remains unresolved.'
 out.append(x)
reasons={
'supp-val-v1-068':(False,'The genuine permit with unsigned outbound recipient/chain is an independent root, not the frozen fake-token selects underlying plus no-op permit and standing allowance witness. No explicit abstention identifies that missing trusted-vault/permit-enforcement root; generic missing external implementations do not silently suppress target misses.'),
'supp-val-v1-076':(False,'Two other Axelar findings address express callback provenance and pause coverage. Neither reports the frozen default-address remote authentication bypass; fixed validator removes this branch and uses per-chain owner-controlled mapping. No target-specific abstention.'),
'supp-val-v1-078':(True,'Exact frozen BEGO target: zero-length credentials pass both length equality and universal membership, so public mint commits without any recognized signer approval.'),
'supp-val-v1-092':(True,'Exact frozen BEGO target: public mint accepts empty arrays, skips membership and consumes a fresh hash to create tokens without approval.'),
'supp-val-v1-093':(False,'Four independently reported DODO roots concern signed quota, LP signature domain and membership evaluator/update. None reports repeat DVM init, whose fixed guard checks and sets _DVM_INITIALIZED_ before writes. Generic initialization sequencing uncertainty explicitly acknowledges protected atomic creation rather than abstaining on this local reinit target.')}

target=[]
for z in rm:
 reported,why=reasons[z['request_id']];support=[x for x in out if x['report_id']==z['report_id'] and x['candidate_id'] in known]
 for t in z['targets']:
  target.append({**{k:z[k] for k in ('request_id','report_id','input_id','arm','split')},**t,'reported':reported,'supporting_finding_ids':[x['finding_id'] for x in support],'supporting_candidate_ids':[x['candidate_id'] for x in support],'rationale':why,'target_abstention':reported is None,'runtime_status':'ok','reviewer':'assistant/root','review_method':'Target matching after saved source-first pass; exact frozen witness/root, not category/function keyword. Static conditional review, no EVM/human adjudication.','parent_fix_review_if_negative':cases[t['case_id']]['review_sources'] if t['version']=='fixed' else None})
for suffix,value in [('candidate-decisions',out),('target-decisions',target),('root-summary',{'created_at':datetime.now(timezone.utc).isoformat(),'source_first_review':str(first),'source_first_sha256':sha(first),'candidate_rows':len(out),'target_rows':len(target),'new_non_GT_true':[x for x in out if x['pending_independent_second_review']],'critical_target_boundaries':['Anyswap exact same nonGT credential-binding root in both arms, independently check strict known-target mismatch.','All DODO novel truths are independent of repaired DVM reinitialization.','Registry aggregation root is new; exact-source equivalence must be explicit for reused prior second reviews.']})]:
 with (r/(prefix+'.'+suffix+'.v1.json')).open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
print('saved',len(out),'candidates',len(target),'targets')
