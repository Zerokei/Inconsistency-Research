"""Independent data/provenance/denominator audit; no source adjudication."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import copy, hashlib, json
from pathlib import Path
CLOSE=Path(__file__).resolve().parents[1];REPO=CLOSE.parents[3]
SUP=CLOSE.parent/'20261023T005540Z-validation-supplement'
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def R(p):return json.loads(p.read_text())
def rows(v):
 if isinstance(v,list):return v
 for key in ['candidate_reviews','candidates','reviews','bindings']:
  if key in v:return v[key]
 raise ValueError('Unknown review row schema')
def actor(v,path=''):
 v=(str(v)+' '+str(path)).lower()
 for name in ['formal_models','formal-models','taxonomy_review','taxonomy','stress_test','stress']:
  if name in v:return {'formal-models':'formal_models','taxonomy':'taxonomy_review','stress':'stress_test'}.get(name,name)
 if 'assistant/root' in v or 'root assistant' in v:return 'root'
 name=Path(path).name
 if 'root-wave' in name or 'saved-root' in name:return 'root'
 if '-a.' in name or '-a-' in name:return 'taxonomy_review'
 if '-b.' in name or '-b-' in name:return 'stress_test'
 if '-c.' in name or '-c-' in name:return 'formal_models'
 return None
artifacts={};hashes={};refchecks=set()
def get(path,expected=None):
 p=REPO/path if not Path(path).is_absolute() else Path(path)
 rp=str(p.relative_to(REPO));actual=H(p)
 if expected is not None:assert actual==expected,('reference hash changed',rp)
 hashes[rp]=actual
 if rp not in artifacts:artifacts[rp]=R(p)
 return artifacts[rp]
def refs_walk(v):
 if isinstance(v,list):
  for x in v:refs_walk(x)
 elif isinstance(v,dict):
  if isinstance(v.get('path'),str) and v['path'].startswith('experiments/') and isinstance(v.get('sha256'),str):
   p=REPO/v['path'];assert p.is_file() and H(p)==v['sha256'],('nested proof ref',v['path'])
   refchecks.add((v['path'],v['sha256']))
   if v.get('candidate_id') and p.suffix=='.json':
    doc=R(p)
    try:rr=rows(doc)
    except ValueError:rr=[]
    if rr:assert any(r.get('candidate_id')==v['candidate_id'] for r in rr),('prior proof identity',v)
  for x in v.values():refs_walk(x)

cp='evaluation/validation.candidate-decisions.final.v2.json';tp='evaluation/validation.target-decisions.final.v2.json'
mp='results/validation.metrics.final.v2.json';ap='evaluation/validation.assembly-audit.v2.json'
candidates=get(str((CLOSE/cp).relative_to(REPO)));targets=get(str((CLOSE/tp).relative_to(REPO)))
metrics=get(str((CLOSE/mp).relative_to(REPO)));assembly=get(str((CLOSE/ap).relative_to(REPO)))
study=get(str((SUP/'protocol/study.freeze.v1.json').relative_to(REPO)))
requests={q['request_id']:q for q in study['final_requests']};cases={c['case_id']:c for c in study['cases']}
assert len(requests)==94 and len(candidates)==242 and len(targets)==102
assert len({r['candidate_id'] for r in candidates})==242
ci={(r['request_id'],r['finding_id']):r for r in candidates};assert len(ci)==242
ti={(r['request_id'],r['case_id']):r for r in targets};assert len(ti)==102
planned={(q['request_id'],t['case_id']) for q in requests.values() for t in q['targets']};assert set(ti)==planned
raw={};rawkeys=set()
for rid,q in requests.items():
 m=get(str((SUP/'results/raw'/rid/'metadata.json').relative_to(REPO)))
 p=get(str((SUP/'results/raw'/rid/'parsed.json').relative_to(REPO)))
 assert m['request_id']==rid and m['request_sha256']==q['request_sha256'] and m['status']=='ok' and p['status']=='completed'
 for k in ['arm','input_id','phase']:
  if k in m and k in q:assert m[k]==q[k]
 ids=[x['id'] for x in p['findings']];assert len(ids)==len(set(ids))
 rawkeys.update((rid,fid) for fid in ids);raw[rid]=dict(metadata=m,parsed=p)
assert rawkeys==set(ci)

positive=defaultdict(set)
for t in targets:
 q=requests[t['request_id']]
 assert t['input_id']==q['input_id'] and t['arm']==q['arm']
 assert {'case_id':t['case_id'],'version':t['version']} in q['targets']
 if t.get('mapping_artifact'):
  doc=get(t['mapping_artifact'],t['mapping_sha256'])
  old=next(x for x in doc if (x['request_id'],x['case_id'])==(t['request_id'],t['case_id']))
  assert old['reported'] is t['reported'] and old.get('supporting_finding_ids',[])==t.get('supporting_finding_ids',[])
 if t['reported'] is True:
  assert t['supporting_finding_ids']
  for fid in t['supporting_finding_ids']:
   c=ci[t['request_id'],fid];assert c['verdict']=='confirmed_true'
   positive[t['request_id'],fid].add(t['case_id'])
 elif t['reported'] is False:assert not t.get('supporting_finding_ids')
 else:assert t['reported'] is None
 if t.get('supporting_root_components'):
  assert t['case_id']=='yaxis-m13' and t['request_id']=='supp-val-v1-086'
  assert t['supporting_root_components']==[dict(finding_id='AUTH-01',root_cause_group='strategy_assignment_unapproved_vault')]
  c=ci[t['request_id'],'AUTH-01'];assert c['candidate_id']=='candidate-571a8d74460b'
  assert t['supporting_root_components'][0]['root_cause_group'] in {x['root_cause_group'] for x in c['root_components']}

first_counts=Counter();final_counts=Counter();disagreements=[];reviewed=set();review_records=0;nonGTfirstT=[];actorchecks=[]
components=[];expanded=[]
for c in candidates:
 key=(c['request_id'],c['finding_id']);q=requests[c['request_id']]
 assert all(c[k]==q[k] for k in ['input_id','arm','split'])
 src=get(c['first_review']['path'],c['first_review']['sha256'])
 first=next(r for r in rows(src) if r['candidate_id']==c['candidate_id'])
 fv=first['verdict'];assert fv==c['source_first_verdict']
 mapping=get(c['mapping']['path'],c['mapping']['sha256'])
 draft=next(r for r in rows(mapping) if r['candidate_id']==c['candidate_id'])
 assert all(draft[k]==c[k] for k in ['request_id','finding_id','input_id','arm','split'])
 assert set(c['matched_target_case_ids'])==positive.get(key,set())
 first_counts[fv]+=1;final_counts[c['verdict']]+=1;values={fv}
 first_actor=actor(first.get('reviewer',c['first_review'].get('reviewer')),c['first_review']['path'])
 for ref in c['independent_reviews']:
  doc=get(ref['path'],ref['sha256']);second=next(r for r in rows(doc) if r['candidate_id']==c['candidate_id'])
  assert second['verdict']==ref['verdict'] and second['rationale']==ref['rationale']
  refs_walk(second)
  second_actor=actor(second.get('reviewer'),ref['path'])
  if second_actor==first_actor:
   prior=second.get('prior_independent_second_review');assert prior,('same actor without independent proof adoption',c['candidate_id'])
   old=get(prior['path'],prior['sha256']);pr=next(r for r in rows(old) if r['candidate_id']==prior['candidate_id'])
   assert actor(pr.get('reviewer'),prior['path'])!=first_actor
   second_actor=actor(pr.get('reviewer'),prior['path'])
  assert first_actor and second_actor and first_actor!=second_actor,('review independence attribution',c['candidate_id'],first_actor,second_actor)
  actorchecks.append(dict(candidate_id=c['candidate_id'],first_actor=first_actor,independent_proof_actor=second_actor))
  values.add(second['verdict']);review_records+=1;reviewed.add(c['candidate_id'])
 expected=fv if len(values)==1 else 'unresolved'
 if fv=='confirmed_true' and not positive.get(key,set()):
  nonGTfirstT.append(c['candidate_id']);assert c['independent_reviews'],('nonGT T lacks independent proof',c['candidate_id'])
 assert c['verdict']==expected,('pending draft U or disagreement mishandled',c['candidate_id'])
 if len(values)>1:disagreements.append(c['candidate_id'])
 if fv=='unresolved':assert c['verdict']=='unresolved'
 if 'root_components' in c:
  expanded.append(c['candidate_id']);assert c['verdict']=='confirmed_true'
  assert len({x['root_cause_group'] for x in c['root_components']})==len(c['root_components'])
  for x in c['root_components']:
   assert x['verdict']=='confirmed_true' and x['rationale'] and x.get('independent_review_refs')
   refs_walk(x)
   components.append(dict(request_id=c['request_id'],root=x['root_cause_group'],arm=c['arm'],verdict=x['verdict']))
 else:components.append(dict(request_id=c['request_id'],root=c['root_cause_group'],arm=c['arm'],verdict=c['verdict']))
assert first_counts=={'confirmed_true':219,'unresolved':23}
assert final_counts=={'confirmed_true':215,'unresolved':27}
assert len(disagreements)==4 and set(disagreements)=={r['candidate_id'] for r in assembly['actual_disagreements']}
assert len(reviewed)==review_records==177
assert len(nonGTfirstT)==171 and len(positive)==48
assert len(expanded)==7 and len(components)==250
assert len({(x['request_id'],x['root']) for x in components})==250
assert Counter(r['reported'] for r in targets)=={True:48,False:46,None:8}
assert assembly['unique_candidates_with_independent_review']==len(reviewed)
assert assembly['total_independent_review_records']==review_records
assert not assembly['new_non_GT_first_T_missing_independent_review']
for path,sha in assembly['input_artifacts_sha256'].items():assert H(REPO/path)==sha
assert H(CLOSE/'tools/assemble_validation_v2.py')==assembly['evaluation_code_sha256']

# Recompute the saved aggregator without importing/running any writer entry point.
aggregate_path=CLOSE/'tools/aggregate_root_components_v1.py'
ns={'__name__':'offline_audit_component_aggregate','__file__':str(aggregate_path)}
exec(compile(aggregate_path.read_text(),str(aggregate_path),'exec'),ns)
computed=ns['evaluate'](study,raw,candidates,targets,on_conflict='raise')
for k,v in computed.items():assert metrics[k]==v,('saved metric differs',k)
assert metrics['source_hashes']==dict(study=H(SUP/'protocol/study.freeze.v1.json'),candidates=H(CLOSE/cp),targets=H(CLOSE/tp),aggregate_code=H(aggregate_path))

# Independently count primary denominators from the frozen eligibility and target decisions.
primary=[c for c in cases.values() if c.get('cohort')=='primary']
assert len(primary)==33 and Counter(c['eligibility'] for c in primary)=={'verified_pair':16,'verified_buggy_only':17}
request_index={(q['input_id'],q['arm']):q['request_id'] for q in requests.values()}
manual={};unknowns={}
for arm in ['baseline','obligations']:
 data=[]
 for case in primary:
  def target(version):
   s=case['sources'].get(version)
   return ti[request_index[s['input_id'],arm],case['case_id']]['reported'] if s else None
  b=target('buggy');f=target('fixed');data.append((case,b,f))
 pair=[x for x in data if x[0]['eligibility']=='verified_pair']
 counts=dict(known_buggy=sum(b is True for _,b,f in data),planned_buggy=len(data),
  buggy_unknown=sum(b is None for _,b,f in data),buggy_adjudicated=sum(b is not None for _,b,f in data),
  fixed_false_alarm=sum(f is True for _,b,f in pair),fixed_adjudicated=sum(f is not None for _,b,f in pair),planned_pairs=len(pair),
  pair_correct=sum(b is True and f is False for _,b,f in pair),pair_unknown=sum(b is None or f is None for _,b,f in pair),
  pair_missed_quiet=sum(b is False and f is False for _,b,f in pair),
  buggy_only_unknown=sum(b is None for c,b,f in data if c['eligibility']=='verified_buggy_only'))
 assert counts==dict(known_buggy=24,planned_buggy=33,buggy_unknown=4,buggy_adjudicated=29,fixed_false_alarm=0,fixed_adjudicated=16,planned_pairs=16,pair_correct=10,pair_unknown=2,pair_missed_quiet=4,buggy_only_unknown=2)
 manual[arm]=counts
 unknowns[arm]=dict(paired=[c['case_id'] for c,b,f in pair if b is None or f is None],
  buggy_only=[c['case_id'] for c,b,f in data if c['eligibility']=='verified_buggy_only' and b is None])
 p=next(x for x in metrics['candidate_precision'] if x['arm']==arm)
 cc=Counter(x['verdict'] for x in components if x['arm']==arm)
 assert (p['T'],p['F'],p['U'])==(cc['confirmed_true'],cc['confirmed_false'],cc['unresolved'])
 assert (p['T'],p['F'],p['U'])==((108,0,14) if arm=='baseline' else (115,0,13))
assert not metrics['conflicts']
result=dict(schema_version='final-assembly-audit.formal-models.v1',created_at=datetime.now(timezone.utc).isoformat(),passed=True,
 reviewer='formal_models assistant independent data/provenance audit; no human review',
 scope='Existing source judgments only. No new source adjudication, model/probe/network call or parent/output mutation.',
 coverage=dict(frozen_requests=94,raw_finding_identities=242,unique_final_candidates=242,planned_request_target_units=102,final_target_units=102,
  primary_case_targets=33,primary_request_target_units=98,secondary_shared_input_target_units=4),
 source_first=dict(first_counts),final_original_findings=dict(final_counts),
 unknown_preservation=dict(original_source_first_U=23,additional_review_disagreements=4,final_U=27,disagreement_candidate_ids=disagreements),
 independent_reviews=dict(unique_candidates=len(reviewed),records=review_records,new_nonGT_first_T_with_proof=len(nonGTfirstT),new_nonGT_first_T_without_proof=[],
  C2_prior_chain_verified=True,nested_path_hash_refs_verified=len(refchecks),reviewer_attribution_checks=actorchecks),
 components=dict(expanded_original_findings=7,net_extra_root_units=8,root_units=250,within_request_duplicate_root_conflicts=0,
  yaxis_571_GT_support='Only strategy_assignment_unapproved_vault supports yaxis-m13; two Legacy roots remain independently evaluated non-GT components.',
  saved_a_typed_data_adoption='Identical input-5c0fc21e634a74fd3324 claim/component proof explicitly adopted from candidate-a759ef1f11b9; original saved-a independent review itself describes both encoding and stale-schema mechanisms.'),
 metrics_recomputed_without_differences=True,manual_primary_denominators=manual,unknown_case_ids=unknowns,
 confirmed_false_candidates=0,GT_absence_used_as_false_evidence=False,
 reporting_notes=['Candidate precision table uses250 explicit independent-root units; original242-finding sensitivity table is separately preserved.',
  'Paired unknowns are2 per arm (Axelar/Olas), not3; buggy-only unknowns are2 (BOMBBA/LiquidX).',
  'Conditionally adjudicated precision1.0 excludes27U root units and does not establish universal precision or globally safe fixes.',
  'Validation first-review23U are actual evidence/policy unknowns; pending-only mapping U was correctly replaced by completed agreeing independent proofs.',
  'v1 independent-review count metadata bug is corrected to177 in v2; verdict/metric payloads were not changed.'],
 input_hashes={str((CLOSE/x).relative_to(REPO)):H(CLOSE/x) for x in [cp,tp,mp,ap]},
 checked_reference_artifact_count=len(hashes),no_source_judgments_added=True)
out=CLOSE/'evaluation/validation.final-assembly-audit.formal-models.v1.json'
with out.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(dict(path=str(out.relative_to(REPO)),sha256=H(out),passed=True,coverage=result['coverage'],independent_review_records=177,
 root_units=250,manual_primary_denominators=manual),ensure_ascii=False))
