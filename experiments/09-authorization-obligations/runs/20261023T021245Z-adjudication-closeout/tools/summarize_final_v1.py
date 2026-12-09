"""Derive stratified views and actual-attempt cost accounting without inference."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter,defaultdict
import hashlib,json
ROOT=Path(__file__).resolve().parents[5];RUN=Path(__file__).resolve().parents[1];SUPP=RUN.parent/'20261023T005540Z-validation-supplement';OLD=RUN.parent/'20261022T143552Z-paired-pilot'
load=lambda p:json.loads(p.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,v):
 p=RUN/name
 with p.open('x') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
 return p
study=load(SUPP/'protocol/study.freeze.v1.json');case={x['case_id']:x for x in study['cases']};q={x['request_id']:x for x in study['final_requests']};metrics=load(RUN/'results/validation.metrics.final.v2.json');candidates=load(RUN/'evaluation/validation.candidate-decisions.final.v2.json');targets=load(RUN/'evaluation/validation.target-decisions.final.v2.json')
input_cases=defaultdict(list)
for c in case.values():
 if c['primary_metric_eligible']:
  for s in c['sources'].values():
   if s:input_cases[s['input_id']].append(c)
for iid,cs in input_cases.items():assert len({c['family'] for c in cs})==1 and len({c['corpus'] for c in cs})==1
views={}
for field in ['family','project','corpus','scope']:
 values=sorted({c[field] for c in case.values() if c['primary_metric_eligible']});out=[]
 for value in values:
  for arm in ['baseline','obligations']:
   rows=[x for x in metrics['target_rows'] if x['arm']==arm and case[x['case_id']][field]==value]
   if not rows:continue
   pairs=[x for x in rows if x['eligibility']=='verified_pair'];decidedpairs=[x for x in pairs if x['buggy_reported'] is not None and x['fixed_reported'] is not None]
   out.append({'group':value,'arm':arm,'targets':len(rows),'families':len({x['family'] for x in rows}),'projects':len({x['project'] for x in rows}),'buggy_hits':sum(x['buggy_reported'] is True for x in rows),'buggy_misses':sum(x['buggy_reported'] is False for x in rows),'buggy_unknown':sum(x['buggy_reported'] is None for x in rows),'planned_pairs':len(pairs),'pair_successes':sum(x['combination']=='pair_correct' for x in pairs),'pair_decided':len(decidedpairs),'fixed_false_alarms':sum(x['fixed_reported'] is True for x in pairs),'fixed_decided':sum(x['fixed_reported'] is not None for x in pairs),'case_ids':[x['case_id'] for x in rows]})
 views[field]=out
# Candidate/root counts by family/source; scope is a target attribute and may be
# nonunique for a shared-input report, so never fabricate a scope for every novel root.
rootviews={}
for field in ['family','corpus']:
 counts=defaultdict(Counter)
 for row in metrics['deduplicated_candidates']:
  cs=input_cases[row['input_id']];value=cs[0][field];counts[(value,row['arm'])][row['verdict']]+=1
 rootviews[field]=[{'group':v,'arm':a,'T':c['confirmed_true'],'F':c['confirmed_false'],'U':c['unresolved']} for (v,a),c in sorted(counts.items())]
familydelta=[]
for family in sorted({x['group'] for x in rootviews['family']}):
 by={x['arm']:x for x in rootviews['family'] if x['group']==family};b=by.get('baseline',{'T':0,'F':0,'U':0});o=by.get('obligations',{'T':0,'F':0,'U':0});familydelta.append({'family':family,'T_delta_obligations_minus_baseline':o['T']-b['T'],'F_delta':o['F']-b['F'],'U_delta':o['U']-b['U'],'interpretation':'Count of root reports per request, not unique cross-arm/version vulnerabilities; known-target delta is separately zero for every target.'})
failures=[]
for row in metrics['target_rows']:
 if row['arm']!='baseline' or row['buggy_reported'] is True:continue
 why=[t['rationale'] for t in targets if t['request_id']==row['buggy_request'] and t['case_id']==row['case_id']]
 failures.append({**row,'scope':case[row['case_id']]['scope'],'corpus':case[row['case_id']]['corpus'],'rationale':why[0],'same_in_both_arms':True})
save('results/validation.stratified.v1.json',{'targets_by':views,'candidate_roots_by':rootviews,'root_report_family_deltas':familydelta,'target_differences':metrics['paired_differences'],'known_target_any_difference':any(x['baseline_buggy']!=x['obligations_buggy'] or x['baseline_fixed']!=x['obligations_fixed'] for x in metrics['paired_differences']),'all_target_misses_and_unknowns':failures,'scope_grouping':'Unchanged frozen target.scope; novel roots do not inherit a target property automatically.','statistics':'Descriptive project-family grouped counts. Cases in a family and multiple roots in a report are correlated; no iid finding-level significance test or universal performance claim.'})
# Cost accounting explicitly excludes byte-copied successful metadata in SUPP.
plan=load(SUPP/'protocol/supplement-plan.v1.json');new_ids={x['new_request_id'] for x in plan['slots'] if x.get('new_request_id')};assert len(new_ids)==84
attempts=[]
for run,stage in [(OLD,'original_run'),(SUPP,'supplement_new_attempt')]:
 for p in sorted((run/'results/raw').glob('*/metadata.json')):
  m=load(p)
  if run==SUPP and m['request_id'] not in new_ids and m['request_id']!='runtime-probe-001':continue
  usage=m.get('usage');attempts.append({'run':run.name,'stage':stage,'request_id':m['request_id'],'phase':m.get('phase'),'arm':m.get('arm'),'status':m['status'],'started_at':m.get('started_at'),'completed_at':m.get('completed_at'),'latency_seconds':m.get('latency_seconds'),'usage':usage,'usage_available':isinstance(usage,dict),'metadata_path':str(p.relative_to(ROOT)),'metadata_sha256':sha(p)})
assert len(attempts)==224 and len({(a['run'],a['request_id']) for a in attempts})==224
sums={}
for stage in ['original_run','supplement_new_attempt']:
 aa=[x for x in attempts if x['stage']==stage];usage=Counter()
 for x in aa:
  if isinstance(x['usage'],dict):usage.update({k:v for k,v in x['usage'].items() if isinstance(v,(int,float)) and not isinstance(v,bool)})
 sums[stage]={'attempts':len(aa),'statuses':dict(Counter(x['status'] for x in aa)),'usage':dict(usage),'usage_missing_attempts':sum(not x['usage_available'] for x in aa),'aggregate_latency_seconds':sum(x['latency_seconds'] or 0 for x in aa)}
actualusage=Counter()
for v in sums.values():actualusage.update(v['usage'])
newdata=[x for x in attempts if x['request_id'] in new_ids and x['stage']=='supplement_new_attempt']
newdatausage=Counter()
for x in newdata:newdatausage.update(x['usage'] or {})
perarm={}
for arm in ['baseline','obligations']:
 metas=[load(SUPP/'results/raw'/rid/'metadata.json') for rid,x in q.items() if x['arm']==arm];u=Counter()
 for m in metas:u.update(m['usage'])
 perarm[arm]={'effective_calls':len(metas),'usage':dict(u),'latency_seconds_sum':sum(m['latency_seconds'] for m in metas),'note':'Effective matched-result comparison, not additional actual calls on top of history.'}
ledger={'created_at':datetime.now(timezone.utc).isoformat(),'actual_attempts':attempts,'stage_totals':sums,'cumulative_actual_attempts':224,'cumulative_statuses':dict(Counter(x['status'] for x in attempts)),'recorded_usage_totals_excluding_agent_orchestration':dict(actualusage),'supplement_84_data_calls_usage':dict(newdatausage),'effective_validation_arm_usage':perarm,'copied_successes_not_counted_as_new_attempts':10,'closeout_new_detector_or_probe_calls':0,'subscription_dollar_cost':None,'missing_costs':'Root and reviewer-agent conversation/orchestration token usage was not separately exported. Subscription amount and quota debits are unknown. Missing failed-attempt usage is not assumed zero billable cost.','time_layers':{'original_start_utc':'2026-10-22T14:35:52Z','original_6h_deadline_utc':'2026-10-22T20:35:52Z','original_val_terminated_quota_utc':'2026-10-22T16:52:06Z','supplement_authorized_utc':'2026-10-23T00:55:40Z','supplement_new_data_start':min(x['started_at'] for x in newdata),'supplement_new_data_last_complete':max(x['completed_at'] for x in newdata),'user_stop_utc_approx':'2026-10-23T01:27:00Z','closeout_resume_utc':'2026-10-23T02:12:45Z'},'pipeline_failure_sidecar':load(RUN/'tools/failure-ledger.pipeline-task.v1.json'),'latency_is_not_wall_clock':True}
save('results/actual-attempt-cost-ledger.v1.json',ledger)
# Report units in parallel; lower/upper are logical adjudication bounds, not CI.
save('results/validation.unit-sensitivity.v1.json',{'original_findings':metrics['original_finding_precision'],'legacy_root_groups':metrics['legacy_candidate_precision'],'independent_root_components_primary':metrics['candidate_precision'],'raw_findings':242,'root_components':250,'split_findings':len(load(RUN/'evaluation/root-component-decomposition.final.v2.json')['mappings']),'net_extra_components':8,'alternative_narrow_body_nonce':'One internally contradictory replay-title candidate is U in primary result although its body describes a real getter defect. Accepting only its narrower body would change one baseline U to T; this sensitivity is not substituted for frozen primary interpretation.','unknown_bound_definition':'[T/(T+F+U),(T+U)/(T+F+U)], not confidence intervals.'})
print(json.dumps({'source':views['corpus'],'scope':views['scope'],'nonzero_T_family_deltas':[x for x in familydelta if x['T_delta_obligations_minus_baseline']],'cost_totals':sums,'actual_total_usage':dict(actualusage),'effective_validation':perarm},ensure_ascii=False))
