"""Assemble immutable, explicit source judgments; never infer truth from GT absence."""
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict,Counter
import hashlib,json,importlib.util,copy
ROOT=Path(__file__).resolve().parents[5];RUN=Path(__file__).resolve().parents[1]
SUPP=RUN.parent/'20261023T005540Z-validation-supplement'
load=lambda p:json.loads(p.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,value):
 name=name.replace('.final.v1.json','.final.v2.json').replace('validation.assembly-audit.v1.json','validation.assembly-audit.v2.json')
 p=RUN/name
 with p.open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
 return p
refs={}
def read(p):
 refs[str(p.relative_to(ROOT))]=sha(p);return load(p)
def rows(j):
 if isinstance(j,list):return j
 for key in ['candidate_reviews','candidates','reviews','bindings']:
  if key in j:return j[key]
 raise ValueError('Unknown review container')
freeze_path=SUPP/'protocol/study.freeze.v1.json';study=read(freeze_path);requests={q['request_id']:q for q in study['final_requests']};cases={c['case_id']:c for c in study['cases']}
# Explicit original/source-first records, rather than pending-only verdicts, control first truth.
first={};local={};targets=[]
for p in sorted((SUPP/'evaluation/reviews').glob('*candidate-review.v1.json')):
 chosen=p.with_name(p.name.replace('.v1.json','.v2.json')) if p.name=='val-supp-a-wave02.candidate-review.v1.json' else p
 for x in rows(read(chosen)):
  cid=x['candidate_id'];assert cid not in first;first[cid]=(x,chosen)
for p in sorted((SUPP/'evaluation/reviews').glob('*candidate-decisions.v1.json'))+[RUN/'evaluation/reviews/val-supp-c-wave03.candidate-decisions.v1.json']:
 for x in rows(read(p)):
  cid=x['candidate_id'];assert cid not in local;local[cid]=(x,p)
for p in sorted((SUPP/'evaluation/reviews').glob('*target-decisions.v1.json'))+[RUN/'evaluation/reviews/val-supp-c-wave03.target-decisions.v1.json']:
 for x in rows(read(p)):targets.append({**x,'mapping_artifact':str(p.relative_to(ROOT)),'mapping_sha256':sha(p)})
assert len(first)==len(local)==242 and first.keys()==local.keys()
assert len(targets)==102 and len({(x['request_id'],x['case_id']) for x in targets})==102
planned={(q['request_id'],t['case_id']) for q in study['final_requests'] for t in q['targets']};assert planned=={(x['request_id'],x['case_id']) for x in targets}
old_names=['val-saved-a.second-review.stress.v1.json','val-saved-b.second-review.taxonomy.v2.json','val-supp-a-wave01.second-review.root.v1.json','val-supp-c-wave01.second-review.root.v1.json','val-supp-c-wave02.second-review.root.v1.json','val-supp-root-wave01.second-review.formal-models.v1.json']
new_names=['val-supp-b-wave02.second-review.taxonomy.v1.json','val-supp-b.crosswave-second-review.taxonomy.v1.json','val-supp-root-wave02.second-review.formal-models.v1.json','val-supp-root-wave03.second-review.formal-models.v1.json','val-supp-c-wave02.prior-second-review-bindings.formal-models.v1.json','val-supp-c-wave03.second-review.root.v1.json','val-supp-a-waves02-03.second-review.root.v1.json']
seconds=defaultdict(list)
for base,names in [(SUPP,old_names),(RUN,new_names)]:
 for name in names:
  p=base/'evaluation/reviews'/name
  for x in rows(read(p)):
   assert x['candidate_id'] in local
   seconds[x['candidate_id']].append((x,p))
raw={}
for rid,q in requests.items():
 p=SUPP/'results/raw'/rid;metadata=read(p/'metadata.json');parsed=read(p/'parsed.json');assert metadata['status']=='ok' and metadata['request_sha256']==q['request_sha256'];assert metadata['request_id']==rid
 raw[rid]={'metadata':metadata,'parsed':parsed}
rawkeys={(rid,x['id']) for rid,a in raw.items() for x in a['parsed']['findings']};assert len(rawkeys)==242
assert rawkeys=={(x['request_id'],x['finding_id']) for x,_ in local.values()}
matched=defaultdict(list)
for t in targets:
 if t['reported'] is True:
  for fid in t['supporting_finding_ids']:matched[(t['request_id'],fid)].append(t['case_id'])
final=[];missing=[];disagreements=[];decompositions=[];known=0
for cid,(draft,dp) in sorted(local.items()):
 src,sp=first[cid];fv=src['verdict'];assert fv in ['confirmed_true','confirmed_false','unresolved'];key=(draft['request_id'],draft['finding_id']);gt=matched[key];ss=seconds.get(cid,[])
 for x,p in ss:assert x['verdict'] in ['confirmed_true','confirmed_false','unresolved']
 # Actual first-U versus second-T would require an explicit new-evidence resolution;
 # a pending-only U in draft is not such a first-U and never masks completed review.
 if fv=='confirmed_true' and not gt and not ss:missing.append(cid)
 values={fv}|{x['verdict'] for x,p in ss}
 verdict=fv if len(values)==1 else 'unresolved'
 if fv=='confirmed_true' and not gt and not ss:verdict='unresolved'
 if len(values)>1:disagreements.append({'candidate_id':cid,'first':fv,'seconds':[x['verdict'] for x,p in ss],'effective':'unresolved'})
 if gt:known+=1
 rationale='Original source-first: '+src.get('rationale',draft['rationale'])
 if ss:rationale+=' Independent review: '+' | '.join(x['rationale'] for x,p in ss)
 if len(values)>1:rationale+=' Actual review disagreement is preserved as unresolved; no pending flag is treated as evidence against a completed review.'
 comps=[]
 for x,p in ss:
  if x.get('root_components'):
   assert not comps or comps==x['root_components'];comps=copy.deepcopy(x['root_components'])
 # Saved-a typed-data bundle has the identical source/claim as the explicitly
 # decomposed A02 record, independently checked by the original second reviewer.
 if cid=='candidate-862b59423ecc':
  ref=next(x for x,p in seconds['candidate-a759ef1f11b9'] if x.get('root_components'))
  comps=copy.deepcopy(ref['root_components'])
  assert src.get('root_group')=='typed_data_schema_and_encoding'
  rationale+=' Component decomposition explicitly adopts same-source typed-data proof recorded for candidate-a759ef1f11b9; independent dynamic/schema witnesses also recorded in immutable compound-root-accounting sidecar.'
 if comps:
  assert verdict=='confirmed_true','Do not infer component truth from a conflicted original'
  for comp in comps:
   assert comp['verdict']=='confirmed_true' and comp['rationale'];comp['component_id']=comp['root_cause_group'];comp['independent_review_refs']=[{'path':str(p.relative_to(ROOT)),'sha256':sha(p)} for x,p in ss]
  decompositions.append({'candidate_id':cid,'request_id':draft['request_id'],'finding_id':draft['finding_id'],'root_components':comps,'original_finding_preserved':True})
 out={'candidate_id':cid,'request_id':draft['request_id'],'finding_id':draft['finding_id'],'input_id':draft['input_id'],'arm':draft['arm'],'split':draft['split'],'root_cause_group':draft['root_cause_group'],'verdict':verdict,'source_first_verdict':fv,'rationale':rationale,'matched_target_case_ids':gt,'first_review':{'path':str(sp.relative_to(ROOT)),'sha256':sha(sp),'reviewer':src.get('reviewer')},'mapping':{'path':str(dp.relative_to(ROOT)),'sha256':sha(dp)},'independent_reviews':[{'path':str(p.relative_to(ROOT)),'sha256':sha(p),'verdict':x['verdict'],'reviewer':x.get('reviewer'),'rationale':x['rationale']} for x,p in ss],'adjudication_status':'review_disagreement' if len(values)>1 else 'first_pass_scope_or_evidence_unknown' if fv=='unresolved' else 'known_target_source_confirmed' if gt else 'independently_reviewed','scope':'Conditional static source/component adjudication; no human or dynamic/deployed exploitation assertion.'}
 if comps:out['root_components']=comps
 final.append(out)
assert not missing,missing
# Every positive target must still have confirmed actual finding/root support.
index={(x['request_id'],x['finding_id']):x for x in final}
for t in targets:
 if t['reported'] is True:
  assert all(index[t['request_id'],fid]['verdict']=='confirmed_true' for fid in t['supporting_finding_ids'])
  for fid in t['supporting_finding_ids']:
   if index[t['request_id'],fid].get('root_components'):
    assert t['case_id']=='yaxis-m13'
    t['supporting_root_components']=[{'finding_id':fid,'root_cause_group':'strategy_assignment_unapproved_vault'}]
# No historical draw is silently substituted: cost ledger is written separately.
cp=save('evaluation/validation.candidate-decisions.final.v1.json',final)
tp=save('evaluation/validation.target-decisions.final.v1.json',sorted(targets,key=lambda x:(x['request_id'],x['case_id'])))
save('evaluation/root-component-decomposition.final.v1.json',{'definition':'Independent-root counting frozen before detection; explicit expansions retain original-finding and legacy-root sensitivity tables. No detection or truth criteria changed.','mappings':decompositions})
spec=importlib.util.spec_from_file_location('aggregate_components',RUN/'tools/aggregate_root_components_v1.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
metrics=module.evaluate(study,raw,final,targets,on_conflict='raise');assert metrics['audit']['complete_without_conflicts']
metrics['source_hashes']={'study':sha(freeze_path),'candidates':sha(cp),'targets':sha(tp),'aggregate_code':sha(RUN/'tools/aggregate_root_components_v1.py')};metrics['generated_at']=datetime.now(timezone.utc).isoformat();metrics['cost_semantics']='Usage in this effective-results view includes the ten copied successful results; actual new/original call accounting is separately deduplicated in cost ledger. Never add the effective-view usage to historical attempts.'
save('results/validation.metrics.final.v1.json',metrics)
save('evaluation/validation.assembly-audit.v1.json',{'created_at':datetime.now(timezone.utc).isoformat(),'all_frozen_request_ids_covered':len(raw)==94,'all_raw_candidate_identities_covered':len(final)==242,'all_planned_request_target_pairs_covered':len(targets)==102,'source_first_proposals':dict(Counter(x[0]['verdict'] for x in first.values())),'final_raw_finding_verdicts':dict(Counter(x['verdict'] for x in final)),'positive_target_supporting_candidates':known,'unique_candidates_with_independent_review':sum(bool(v) for v in seconds.values()),'total_independent_review_records':sum(map(len,seconds.values())),'new_non_GT_first_T_missing_independent_review':missing,'actual_disagreements':disagreements,'component_expansions':len(decompositions),'metric_audit':metrics['audit'],'input_artifacts_sha256':refs,'evaluation_code_sha256':sha(Path(__file__)),'no_detector_or_network_model_calls':True,'original_classification_writes':False})
print(json.dumps({'raw_findings':len(final),'verdicts':dict(Counter(x['verdict'] for x in final)),'second_reviewed':len(seconds),'disagreements':disagreements,'precision':metrics['candidate_precision'],'summaries':metrics['summaries'],'audit':metrics['audit']},ensure_ascii=False))
