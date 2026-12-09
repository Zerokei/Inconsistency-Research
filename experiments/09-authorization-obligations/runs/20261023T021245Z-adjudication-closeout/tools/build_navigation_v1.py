"""Join existing provenance, frozen conditions and final results into a navigation index."""
from pathlib import Path
import json,hashlib
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[5];RUN=Path(__file__).resolve().parents[1];OLD=RUN.parent/'20261022T143552Z-paired-pilot';SUPP=RUN.parent/'20261023T005540Z-validation-supplement'
load=lambda p:json.loads(p.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,v):
 with (RUN/name).open('x') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n')
regp=OLD/'evaluation/study-registry.draft.v3.json';reg=load(regp);dev=load(OLD/'protocol/dev-final-v1.freeze.json');val=load(SUPP/'protocol/study.freeze.v1.json');actual={c['case_id']:c for freeze in [dev,val] for c in freeze['cases']};dm=load(OLD/'results/development-primary.metrics.v2.json');vm=load(RUN/'results/validation.metrics.final.v2.json');targetrows=dm['target_rows']+vm['target_rows'];index=[]
for c in reg['cases']:
 a=actual.get(c['case_id'],c);sources={}
 for version,s in a.get('sources',{}).items():
  if not s:continue
  origin=s.get('origin_manifest');sources[version]={'source_root':s.get('source_root'),'repository':s.get('repository'),'revision':s.get('revision'),'snapshot_kind':s.get('snapshot_kind'),'source_provenance':s.get('source_provenance'),'input_id':s.get('input_id'),'prompt_sha256':s.get('prompt_sha256'),'origin_manifest':origin,'origin_manifest_sha256':sha(ROOT/origin) if origin and (ROOT/origin).exists() else None,'full_frozen_source_record':s}
 index.append({'case_id':a['case_id'],'project':a['project'],'family':a['family'],'split':a['split'],'cohort':a['cohort'],'eligibility':a['eligibility'],'source_review_eligibility':a.get('source_review_eligibility'),'scope':a['scope'],'target_rule':a.get('target_rule'),'buggy_witness':a.get('buggy_witness'),'fix_reason':a.get('fix_reason'),'sources':sources,'verification_method':a.get('verification_method'),'review_sources':a.get('review_sources'),'limitations':a.get('limitations'),'results':[x for x in targetrows if x['case_id']==a['case_id']],'exclusion_reason':a.get('selection_reason',a.get('exclusion_reason'))})
save('results/case-provenance-and-results-index.v1.json',{'registry':str(regp.relative_to(ROOT)),'registry_sha256':sha(regp),'summary':reg['summary'],'cases':index,'scope':'58 reviewed shortlist cases, not an exhaustive database census. Only 45 primary targets enter main metrics; current frozen stage binding supersedes draft candidate binding without modifying draft.'})
ob=load(OLD/'evaluation/target-obligations.v1.json');obmap={x['case_id']:x for x in ob['cases']};rows=[]
for tag in ['B1','B2','B3','B4','B5','B6','B7']:
 for arm in ['baseline','obligations']:
  aa=[x for x in vm['target_rows'] if x['arm']==arm and tag in obmap[x['case_id']]['direct_obligations']]
  if aa:rows.append({'preferred_direct_obligation':tag,'arm':arm,'targets':len(aa),'buggy_hits':sum(x['buggy_reported'] is True for x in aa),'buggy_misses':sum(x['buggy_reported'] is False for x in aa),'buggy_unknown':sum(x['buggy_reported'] is None for x in aa),'planned_pairs':sum(x['eligibility']=='verified_pair' for x in aa),'pair_successes':sum(x['combination']=='pair_correct' for x in aa),'fixed_false_alarms':sum(x['fixed_reported'] is True for x in aa),'case_ids':[x['case_id'] for x in aa]})
save('results/validation.predeclared-obligation-groups.v1.json',{'rows':rows,'mapping':str((OLD/'evaluation/target-obligations.v1.json').relative_to(ROOT)),'mapping_summary':ob['summary'],'interpretation':'Pre-validation retrospective preferred direct cuts, not user labels or independent ground-truth obligation classes. Interface alternatives in25/45 primary cases; conditional propagation does not add cases. This descriptive grouping is not a taxonomy completeness, mutual-exclusivity or label-accuracy test.'})
print(json.dumps({'navigation_cases':len(index),'B_groups':rows},ensure_ascii=False))
