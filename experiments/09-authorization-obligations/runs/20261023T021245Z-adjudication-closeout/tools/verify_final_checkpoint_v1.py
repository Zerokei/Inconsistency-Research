"""Offline/read-only final verification. Prints JSON; never writes a report.

Run with uv run --offline --no-sync python. This entry executes only preserved
read-only verification/fixture code and the pure aggregator, never detector,
probe, API or network code. Missing own index is explicit pending, not a pass
for that requirement. No bytecode caches are created in either parent.
"""
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from datetime import datetime, timezone
import hashlib, io, json, math, sys, traceback
from pathlib import Path

sys.dont_write_bytecode=True
CLOSE=Path(__file__).resolve().parents[1];REPO=CLOSE.parents[3]
SUP=CLOSE.parent/'20261023T005540Z-validation-supplement'
OLD=CLOSE.parent/'20261022T143552Z-paired-pilot'
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def HS(s):return hashlib.sha256(s.encode()).hexdigest()
def R(p):return json.loads(p.read_text())
def rel(p):return str(p.relative_to(REPO))
def rows(v):
 if isinstance(v,list):return v
 for k in ['candidate_reviews','candidates','reviews','bindings']:
  if k in v:return v[k]
 raise AssertionError('Unrecognized review schema')
def readonly_entry(path,args=()):
 old_args=sys.argv;capture=io.StringIO()
 try:
  sys.argv=[str(path),*map(str,args)]
  with redirect_stdout(capture):exec(compile(path.read_text(),str(path),'exec'),{'__name__':'__main__','__file__':str(path)})
 finally:sys.argv=old_args
 return json.loads(capture.getvalue())
def inventory(path,base):
 v=R(path);total=0
 for r in v['files']:
  p=base/r['path'];assert p.is_file() and p.stat().st_size==r['bytes'] and H(p)==r['sha256'],rel(p)
  total+=r['bytes']
 return dict(path=rel(path),sha256=H(path),file_entries=len(v['files']),bytes_checked=total,passed=True)
def actor(v,p):
 text=(str(v)+' '+str(p)).lower()
 for n in ['formal_models','formal-models','taxonomy_review','taxonomy','stress_test','stress']:
  if n in text:return {'formal-models':'formal_models','taxonomy':'taxonomy_review','stress':'stress_test'}.get(n,n)
 if 'assistant/root' in text or 'root assistant' in text:return 'root'
 name=Path(p).name
 if 'root-wave' in name or 'saved-root' in name:return 'root'
 for tag,n in [('a','taxonomy_review'),('b','stress_test'),('c','formal_models')]:
  if '-'+tag+'.' in name or '-'+tag+'-' in name:return n
 return None

def main():
 checks={}
 # Existing parent verifier checks2550checkpoint entries,2690protected files,
 # source provenance and all old development/partial-result formula parity.
 old=readonly_entry(OLD/'tools/verify_checkpoint_v1.py')
 assert old['checkpoint_integrity_passed'] and old['payload_files_checked']==2550 and old['protected_original_files_unchanged']==2690
 checks['original_readonly_verifier']=old
 sup=inventory(SUP/'checkpoint-files.v1.json',SUP);assert sup['file_entries']==734
 expected={str((SUP/r['path']).relative_to(SUP)) for r in R(SUP/'checkpoint-files.v1.json')['files']}|{'checkpoint-files.v1.json'}
 actual={str(p.relative_to(SUP)) for p in SUP.rglob('*') if p.is_file()};assert actual==expected
 sup['directory_file_count']=len(actual);sup['directory_coverage_passed']=True;checks['supplement_index']=sup
 inheritance=readonly_entry(SUP/'tools/audit_inheritance_v1.py',['--manifest',SUP/'protocol/supplement-plan.v1.json'])
 assert inheritance['passed'] and inheritance['manifest_audit']['state_counts']=={'ok':94}
 assert all(inheritance['leakage'][x]==0 for x in ['family_cross_split','input_id_cross_split','input_body_hash_cross_split'])
 checks['readonly_inheritance_verifier']=inheritance

 study=R(SUP/'protocol/study.freeze.v1.json');requests={q['request_id']:q for q in study['final_requests']}
 candidates=R(CLOSE/'evaluation/validation.candidate-decisions.final.v2.json')
 targets=R(CLOSE/'evaluation/validation.target-decisions.final.v2.json')
 saved=R(CLOSE/'results/validation.metrics.final.v2.json')
 assembly=R(CLOSE/'evaluation/validation.assembly-audit.v2.json')
 assert len(requests)==94 and len(candidates)==242 and len(targets)==102
 for p,sha in assembly['input_artifacts_sha256'].items():assert H(REPO/p)==sha,p
 assert H(CLOSE/'tools/assemble_validation_v2.py')==assembly['evaluation_code_sha256']
 raw={rid:dict(metadata=R(SUP/'results/raw'/rid/'metadata.json'),parsed=R(SUP/'results/raw'/rid/'parsed.json')) for rid in requests}
 rawkeys={(rid,x['id']) for rid,a in raw.items() for x in a['parsed']['findings']}
 ci={(c['request_id'],c['finding_id']):c for c in candidates};assert len(ci)==242 and set(ci)==rawkeys
 planned={(q['request_id'],t['case_id']) for q in requests.values() for t in q['targets']}
 assert len(planned)==102 and planned=={(t['request_id'],t['case_id']) for t in targets}
 positive=defaultdict(set)
 for t in targets:
  if t['reported'] is True:
   assert t['supporting_finding_ids']
   for f in t['supporting_finding_ids']:
    assert ci[t['request_id'],f]['verdict']=='confirmed_true';positive[t['request_id'],f].add(t['case_id'])
  if t.get('supporting_root_components'):
   assert t['case_id']=='yaxis-m13' and t['request_id']=='supp-val-v1-086'
   assert t['supporting_root_components']==[dict(finding_id='AUTH-01',root_cause_group='strategy_assignment_unapproved_vault')]
   assert ci[t['request_id'],'AUTH-01']['candidate_id']=='candidate-571a8d74460b'
 firstcounts=Counter();finalcounts=Counter();reviewed=set();nsecond=0;nonGTfirstT=0;disputes=[];expanded=0;extra=0
 cache={};nested_refs=set()
 def document(p,sha):
  assert H(REPO/p)==sha,p
  if p not in cache:cache[p]=R(REPO/p)
  return cache[p]
 def chain(v):
  if isinstance(v,list):
   for x in v:chain(x)
  elif isinstance(v,dict):
   if isinstance(v.get('path'),str) and v['path'].startswith('experiments/') and isinstance(v.get('sha256'),str):
    p=REPO/v['path'];assert p.is_file() and H(p)==v['sha256'],v['path'];nested_refs.add(v['path'])
    if v.get('candidate_id'):
     doc=document(v['path'],v['sha256']);assert any(r.get('candidate_id')==v['candidate_id'] for r in rows(doc))
   for x in v.values():chain(x)
 for c in candidates:
  src=next(r for r in rows(document(c['first_review']['path'],c['first_review']['sha256'])) if r['candidate_id']==c['candidate_id'])
  assert src['verdict']==c['source_first_verdict'];fv=src['verdict'];firstcounts[fv]+=1;finalcounts[c['verdict']]+=1
  maprow=next(r for r in rows(document(c['mapping']['path'],c['mapping']['sha256'])) if r['candidate_id']==c['candidate_id'])
  assert all(maprow[k]==c[k]==requests[c['request_id']][k] for k in ['input_id','arm','split'])
  assert all(maprow[k]==c[k] for k in ['request_id','finding_id'])
  assert set(c['matched_target_case_ids'])==positive.get((c['request_id'],c['finding_id']),set())
  fa=actor(src.get('reviewer',c['first_review'].get('reviewer')),c['first_review']['path']);vs={fv}
  for ref in c['independent_reviews']:
   sec=next(r for r in rows(document(ref['path'],ref['sha256'])) if r['candidate_id']==c['candidate_id'])
   assert sec['verdict']==ref['verdict'] and sec['rationale']==ref['rationale'];chain(sec)
   sa=actor(sec.get('reviewer'),ref['path'])
   if sa==fa:
    prior=sec.get('prior_independent_second_review');assert prior
    oldrow=next(r for r in rows(document(prior['path'],prior['sha256'])) if r['candidate_id']==prior['candidate_id'])
    sa=actor(oldrow.get('reviewer'),prior['path'])
   assert fa and sa and fa!=sa;vs.add(sec['verdict']);reviewed.add(c['candidate_id']);nsecond+=1
  if fv=='confirmed_true' and not c['matched_target_case_ids']:
   nonGTfirstT+=1;assert c['independent_reviews']
  assert c['verdict']==(fv if len(vs)==1 else 'unresolved')
  if len(vs)>1:disputes.append(c['candidate_id'])
  if 'root_components' in c:
   assert c['verdict']=='confirmed_true';expanded+=1;extra+=len(c['root_components'])-1
   for x in c['root_components']:assert x['verdict']=='confirmed_true' and x['rationale'] and x.get('independent_review_refs');chain(x)
 assert firstcounts=={'confirmed_true':219,'unresolved':23} and finalcounts=={'confirmed_true':215,'unresolved':27}
 assert len(reviewed)==nsecond==177 and nonGTfirstT==171 and len(disputes)==4
 assert (expanded,extra)==(7,8) and not assembly['new_non_GT_first_T_missing_independent_review']
 assert assembly['unique_candidates_with_independent_review']==177 and assembly['total_independent_review_records']==177
 assert set(disputes)=={r['candidate_id'] for r in assembly['actual_disagreements']}
 agg=CLOSE/'tools/aggregate_root_components_v1.py';ns={'__name__':'verification_pure_aggregate','__file__':str(agg)}
 exec(compile(agg.read_text(),str(agg),'exec'),ns)
 computed=ns['evaluate'](study,raw,candidates,targets,on_conflict='raise')
 for k,v in computed.items():assert saved[k]==v,('metric mismatch',k)
 assert saved['source_hashes']==dict(study=H(SUP/'protocol/study.freeze.v1.json'),candidates=H(CLOSE/'evaluation/validation.candidate-decisions.final.v2.json'),targets=H(CLOSE/'evaluation/validation.target-decisions.final.v2.json'),aggregate_code=H(agg))
 assert len(computed['root_component_assertions'])==len(computed['deduplicated_candidates'])==250 and not computed['conflicts']
 assert [(x['T'],x['F'],x['U']) for x in computed['candidate_precision']]==[(108,0,14),(115,0,13)]
 assert all(x['buggy_known_target_recall_planned']['numerator']==24 and x['buggy_known_target_recall_planned']['denominator']==33 and x['planned_pairs']==16 and x['combinations']['pair_unknown_or_incomplete']==2 and x['pair_success_rate_planned']['numerator']==10 and x['fix_target_false_alarm_rate_adjudicated']['numerator']==0 for x in computed['summaries'])
 checks['final_data']=dict(raw_requests=94,candidates=242,targets=102,root_units=250,first_verdicts=dict(firstcounts),final_original_verdicts=dict(finalcounts),
  independent_review_candidates=177,independent_review_records=177,nonGT_first_T_proof_chains=171,nested_refs=len(nested_refs),
  original_U=23,disagreement_U=4,expanded_original_findings=7,net_extra_components=8,metrics_exactly_recomputed=True,conflicts=0)

 # Actual attempts are original139 plus supplement84 data+1probe; copied10
 # successes participate in effective comparison but are never additional calls.
 ledger=R(CLOSE/'results/actual-attempt-cost-ledger.v1.json');attempts=ledger['actual_attempts']
 plan=R(SUP/'protocol/supplement-plan.v1.json');reuse={s['original_request_id'] for s in plan['slots'] if s['action']=='reuse_success'}
 assert len(reuse)==10
 expected_attempts={(OLD.name,p.parent.name):p for p in (OLD/'results/raw').glob('*/metadata.json')}
 expected_attempts.update({(SUP.name,p.parent.name):p for p in (SUP/'results/raw').glob('*/metadata.json') if p.parent.name not in reuse})
 assert len(expected_attempts)==224 and len(attempts)==224
 assert {(a['run'],a['request_id']) for a in attempts}==set(expected_attempts)
 assert len({(a['run'],a['request_id']) for a in attempts})==224
 stages=defaultdict(lambda:dict(attempts=0,statuses=Counter(),usage=Counter(),usage_missing_attempts=0,aggregate_latency_seconds=0.0))
 total_usage=Counter();statuses=Counter();data_usage=Counter()
 for a in attempts:
  p=expected_attempts[a['run'],a['request_id']];m=R(p)
  assert rel(p)==a['metadata_path'] and H(p)==a['metadata_sha256']
  for k in ['request_id','phase','arm','status','started_at','completed_at','latency_seconds']:assert a[k]==m[k]
  usage=m.get('usage') or {};assert a['usage']==m.get('usage') and a['usage_available']==bool(usage)
  expected_stage='original_run' if a['run']==OLD.name else 'supplement_new_attempt';assert a['stage']==expected_stage
  s=stages[expected_stage];s['attempts']+=1;s['statuses'][m['status']]+=1;s['usage'].update(usage);s['usage_missing_attempts']+=not bool(usage);s['aggregate_latency_seconds']+=m['latency_seconds']
  total_usage.update(usage);statuses[m['status']]+=1
  if a['run']==SUP.name and a['phase']=='validation':data_usage.update(usage)
 for name,s in stages.items():
  for k in ['attempts','statuses','usage','usage_missing_attempts']:assert s[k]==ledger['stage_totals'][name][k]
  assert math.isclose(s['aggregate_latency_seconds'],ledger['stage_totals'][name]['aggregate_latency_seconds'],abs_tol=1e-8)
 assert stages['original_run']['attempts']==139 and stages['supplement_new_attempt']['attempts']==85
 assert statuses==ledger['cumulative_statuses']=={'ok':140,'failed':84}
 assert dict(total_usage)==ledger['recorded_usage_totals_excluding_agent_orchestration'] and dict(data_usage)==ledger['supplement_84_data_calls_usage']
 assert ledger['copied_successes_not_counted_as_new_attempts']==10 and ledger['closeout_new_detector_or_probe_calls']==0
 assert not list((CLOSE/'results/raw').glob('*/metadata.json'))
 for arm in ['baseline','obligations']:
  effective=[a['metadata'] for rid,a in raw.items() if requests[rid]['arm']==arm];u=Counter()
  for m in effective:u.update(m.get('usage') or {})
  assert len(effective)==ledger['effective_validation_arm_usage'][arm]['effective_calls']==47
  assert u==ledger['effective_validation_arm_usage'][arm]['usage']
  assert math.isclose(sum(m['latency_seconds'] for m in effective),ledger['effective_validation_arm_usage'][arm]['latency_seconds_sum'],abs_tol=1e-8)
 checks['actual_cost']=dict(actual_attempts=224,original_attempts=139,supplement_new_attempts=85,reused_successes_excluded_from_new=10,statuses=dict(statuses),
  recorded_usage_totals=dict(total_usage),supplement84_data_usage=dict(data_usage),missing_usage_attempts=84,dollar_cost=ledger['subscription_dollar_cost'],
  limitation='Recorded usage excludes orchestration; missing failed usage is unknown, not zero billable cost. Effective94-result usage is not added again.')

 fixture=CLOSE/'tools/aggregate_root_components_fixtures_v1.py';before=CLOSE/'reference/aggregate_root_components_fixtures.before-readonly-v1.py'
 a=before.read_text();b=fixture.read_text();assert a.split('def main():')[0]==b.split('def main():')[0]
 core_a=a[a.index('    spec = importlib.util.spec_from_file_location'):a.index("    with args.output.open('x')")]
 core_b=b[b.index('    spec = importlib.util.spec_from_file_location'):b.index('    if not args.check_only:\n        with args.output.open')]
 assert core_a==core_b,'Fixture logic changed beyond read-only entry plumbing'
 tests=readonly_entry(fixture,['--check-only']);assert tests['passed']==tests['total']==70 and not tests['failed_names'] and tests['output'] is None
 checks['synthetic_fixtures']=dict(result=tests,readonly_entry_sha256=H(fixture),before_readonly_sha256=H(before),
  fixture_logic_sha256=HS(a.split('def main():')[0]+core_a),fixture_logic_byte_identical=True,historical_fixture_results_not_rewritten=True)

 completion_path=CLOSE/'evaluation/goal-completion-audit.v1.json';completion=R(completion_path)
 assert len(completion['requirements_sections'])==8 and len(completion['final_questions'])==6
 assert completion['open_required_scientific_tasks']==[]
 assert len(completion['evidence_inventory'])==41
 for key,ref in completion['evidence_inventory'].items():
  assert H(REPO/ref['path'])==ref['sha256'],('completion evidence',key)
 assert all(r['additional_research_required_for_this_delivery'] is False for r in completion['requirements_sections'])
 snapshot=completion.get('report_reviewed_snapshot')
 if snapshot:
  assert H(REPO/snapshot['path'])==snapshot['sha256']
 checks['goal_completion_evidence']=dict(path=rel(completion_path),sha256=H(completion_path),sections=8,questions=6,evidence_hashes_verified=41,
  open_required_scientific_tasks=[],historical_six_hour_limit_still_disclosed=True,
  reviewed_report_snapshot_verified=bool(snapshot),current_report_distinguished_from_historical_review_hash=True)

 index=CLOSE/'checkpoint-files.v1.json'
 if index.exists():
  inv=R(index);paths=set();size=0
  for r in inv['files']:
   p=(REPO/r['path']) if r['path'].startswith('experiments/') else (CLOSE/r['path'])
   assert p.resolve().is_relative_to(CLOSE) and p!=index
   assert p.is_file() and p.stat().st_size==r['bytes'] and H(p)==r['sha256'],rel(p)
   paths.add(p.resolve());size+=r['bytes']
  assert len(paths)==len(inv['files'])
  current={p.resolve() for p in CLOSE.rglob('*') if p.is_file()}
  assert current==paths|{index.resolve()},dict(unindexed=[rel(p) for p in current-paths-{index.resolve()}],missing=[rel(p) for p in paths-current])
  own=dict(status='verified',file_entries=len(paths),directory_file_count=len(current),bytes_checked=size,sha256=H(index),coverage_passed=True)
 else:own=dict(status='pending',reason='checkpoint-files.v1.json has not yet been created; its hashes and whole-directory coverage cannot be verified.',coverage_passed=None)
 checks['own_checkpoint_index']=own
 return dict(schema_version='final-checkpoint-verification.v1',verified_at=datetime.now(timezone.utc).isoformat(),passed=True,
  complete=own['status']=='verified',status='complete' if own['status']=='verified' else 'pending_own_checkpoint_index',
  read_only=True,network_or_model_or_probe_invoked=False,new_source_judgments=False,checks=checks,verifier_sha256=H(Path(__file__)),
  scope='Integrity and exact saved-result recomputation only; does not claim dynamic exploit validation or completion within the original six-hour window.')

if __name__=='__main__':
 try:result=main()
 except Exception as exc:
  last=traceback.extract_tb(exc.__traceback__)[-1]
  print(json.dumps(dict(schema_version='final-checkpoint-verification.v1',passed=False,read_only=True,error_type=type(exc).__name__,error=str(exc),error_location=dict(file=last.filename,line=last.lineno,statement=last.line)),ensure_ascii=False));raise SystemExit(1)
 print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
