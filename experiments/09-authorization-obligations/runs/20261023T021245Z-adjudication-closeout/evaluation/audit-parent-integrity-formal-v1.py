"""Read-only parent byte/configuration audit; write report only in closeout."""
from datetime import datetime, timezone
import hashlib,json
from pathlib import Path
CLOSE=Path(__file__).resolve().parents[1];REPO=CLOSE.parents[3]
SUP=CLOSE.parent/'20261023T005540Z-validation-supplement'
OLD=CLOSE.parent/'20261022T143552Z-paired-pilot'
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def R(p):return json.loads(p.read_text())
def issues(row,data):
 if data is None:return ['missing']
 result=[]
 if len(data)!=row['bytes']:result.append('bytes_changed')
 if hashlib.sha256(data).hexdigest()!=row['sha256']:result.append('sha256_changed')
 return result
fixture_data=b'controlled evidence'
fixture=dict(bytes=len(fixture_data),sha256=hashlib.sha256(fixture_data).hexdigest())
assert not issues(fixture,fixture_data)
assert issues(fixture,None)==['missing']
assert issues(fixture,b'controlled evidencE')==['sha256_changed']
assert set(issues(fixture,fixture_data+b'!'))=={'bytes_changed','sha256_changed'}
checks=[];allpaths=set()
specs=[(SUP/'checkpoint-files.v1.json',SUP,'supplement_user_stop_entire_payload'),
       (OLD/'reference/checkpoint-files.v1.json',REPO,'original_selected_checkpoint_payload'),
       (OLD/'reference/protected-files.start.json',REPO,'original_database_dataset_historical_files')]
for manifest,base,label in specs:
 inventory=R(manifest);missing=[];changed=[];totalbytes=0
 for row in inventory['files']:
  p=base/row['path'];assert p.resolve().is_relative_to(REPO)
  data=p.read_bytes() if p.is_file() else None
  failure=issues(row,data)
  if failure:
   (missing if data is None else changed).append(dict(path=str(p.relative_to(REPO)),issues=failure))
  totalbytes+=len(data) if data is not None else 0;allpaths.add(str(p.relative_to(REPO)))
 checks.append(dict(label=label,manifest=str(manifest.relative_to(REPO)),manifest_sha256=H(manifest),
  planned_file_entries=len(inventory['files']),bytes_checked=totalbytes,changed=changed,missing=missing,
  passed=not changed and not missing))
 assert not changed and not missing,label
expected={str((SUP/row['path']).relative_to(REPO)) for row in R(SUP/'checkpoint-files.v1.json')['files']}
expected.add(str((SUP/'checkpoint-files.v1.json').relative_to(REPO)))
actual={str(p.relative_to(REPO)) for p in SUP.rglob('*') if p.is_file()}
assert actual==expected,dict(unexpected=sorted(actual-expected),missing=sorted(expected-actual))
scope=R(CLOSE/'protocol/resumption-and-scope.v1.json')
control_checks=[]
for p,expected_hash in scope['parent_integrity'].items():
 actual_hash=H(REPO/p);assert actual_hash==expected_hash
 control_checks.append(dict(path=p,sha256=actual_hash,unchanged=True))
inheritance_path=CLOSE/'evaluation/parent-inheritance-audit.formal-models.v1.json'
inheritance=R(inheritance_path)
assert inheritance['passed'] is True
assert inheritance['manifest_audit']['state_counts']=={'ok':94}
assert inheritance['manifest_audit']['supplement_request_count']==84
assert inheritance['manifest_audit']['precisely_reused_successes']==10
assert all(inheritance['baseline']['leakage'][k]==0 for k in ['family_cross_split','input_id_cross_split','input_body_hash_cross_split'])
result=dict(schema_version='parent-integrity.formal-models.v1',checked_at=datetime.now(timezone.utc).isoformat(),
 reviewer='formal_models assistant read-only metadata/bytes audit; no human review',passed=True,
 old_or_supplement_files_modified=False,network_or_model_invoked=False,
 candidate_or_output_text_interpreted=False,
 method='Existing inventory files interpreted; all listed target files opened as bytes for size/SHA256 only. Inheritance audit inspects identity/config/status metadata, never candidate content. No recompilation, adjudication or performance recomputation.',
 manifest_checks=checks,unique_indexed_paths_checked=len(allpaths),
 supplement_directory_file_set=dict(expected_file_count=len(expected),actual_file_count=len(actual),unexpected=[],missing=[],passed=True),
 resumption_control_checks=control_checks,
 inheritance_audit=dict(path=str(inheritance_path.relative_to(REPO)),sha256=H(inheritance_path),
  status_counts={'ok':94},precisely_reused_successes=10,single_attempt_supplement_requests=84,
  frozen_model_prompt_schema_source_and_original_raw_unchanged=True,
  family_cross_split=0,input_id_cross_split=0,input_body_hash_cross_split=0),
 memory_fixtures=dict(positive_unchanged=True,missing_rejected=True,same_size_tamper_rejected=True,size_and_hash_tamper_rejected=True,filesystem_fixture_writes=0),
 limits=['Original checkpoint index is its preserved selected payload, not a claim that every unindexed acquisition/archive file was compared with a historical whole-tree baseline.',
         'Protected original database/dataset/history inventory has2690entries; no source-classification updates performed.',
         'Zero cross-split leakage means exact canonical family/input/body bindings already frozen; this audit does not independently rule out every semantic similarity or unknown project relation.',
         'Integrity pass is not experiment success, accuracy confirmation or six-hour-window completion.'])
out=CLOSE/'evaluation/parent-integrity-audit.formal-models.v1.json'
with out.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(dict(report=str(out.relative_to(REPO)),sha256=H(out),passed=True,
 manifest_file_counts={r['label']:r['planned_file_entries'] for r in checks},
 unique_indexed_paths_checked=len(allpaths),supplement_file_set_count=len(actual),validation_status={'ok':94}),ensure_ascii=False))
