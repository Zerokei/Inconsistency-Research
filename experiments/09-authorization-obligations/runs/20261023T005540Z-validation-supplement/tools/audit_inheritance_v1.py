"""Offline, read-only inheritance audit; never reads candidate JSON/text bodies.

Original detector artifacts are opened only as bytes for hashes. Metadata and
request/configuration JSON are inspected. Only an explicitly new --output file
is written; neither run's requests, outputs nor frozen files are modified.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
REPO = RUN.parents[3]
PARENT = REPO/'experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot'
PARENT_MODEL = PARENT/'protocol/final-model.freeze.v1.json'
PARENT_STAGE = PARENT/'protocol/val-final-v1.freeze.json'
EXPECTED_MODEL_SHA = '824203e966a7a27588bf6da6dae06d737de74582ecbd6dfa9fe7ad497dffbeb5'
EXPECTED_STAGE_SHA = 'cab37b72d6955e9636ab2584f941b3c532eaa85ce96ea53bd9ec4d8a6927d7be'
RAW_NAMES = ['metadata.json','events.jsonl','output.txt','parsed.json','stderr.log']
TERMINAL = {'ok','failed','refused','insufficient_input','interrupted','timeout','cancelled'}


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value,str) else value).hexdigest()


def load(path):
    return json.loads(path.read_text())


def relative(path):
    return str(path.resolve().relative_to(REPO))


def describe(path):
    if not path.exists():
        return {'path':relative(path),'exists':False}
    blob = path.read_bytes()
    return {'path':relative(path),'exists':True,'sha256':digest(blob),'bytes':len(blob)}


def error_messages(value):
    """Only error metadata, never agent_message or finding content."""
    if isinstance(value,str):
        yield value
    elif isinstance(value,list):
        for item in value:
            yield from error_messages(item)
    elif isinstance(value,dict):
        if isinstance(value.get('message'),str):
            yield value['message']
        for key in ['error','errors']:
            if key in value:
                yield from error_messages(value[key])


def check_isolation(meta):
    assert meta['fresh_session'] is True and meta['attempt']==1 and meta['automatic_retries']==0, 'Single isolated attempt required'
    assert not meta.get('tool_events'), 'Tool events are forbidden'
    assert meta['cwd_initial_files']==['instructions.txt','response.schema.json'], 'Initial directory differs'
    args=meta['cli_arguments']
    for flag in ['--strict-config','--ignore-user-config','--ignore-rules','--ephemeral','--skip-git-repo-check']:
        assert flag in args, 'Isolation flag missing: '+flag
    assert args[args.index('--sandbox')+1]=='read-only', 'Sandbox differs'
    for setting in ['web_search="disabled"','mcp_servers={}','developer_instructions=""','project_doc_max_bytes=0','skills.max_context_tokens=1','approval_policy="never"']:
        assert setting in args, 'Isolation setting differs: '+setting
    for feature in meta['tools_disabled']:
        assert any(a=='--disable' and b==feature for a,b in zip(args,args[1:])), 'Disabled feature not reflected in CLI'


def compare_requests(old,new,new_id):
    assert new['request_id']==new_id, 'New request identity'
    assert new.keys()==old.keys(), 'Request schema differs'
    for key in old:
        if key not in {'request_id','input_path'}:
            assert new[key]==old[key], 'Model/input/config changed: '+key


def memory_fixtures():
    old={'request_id':'old','input_path':'old/source.txt','model':'same-model','prompt':'same source',
         'instructions':'same rule','schema_sha256':'same-schema','tools':False}
    allowed={**old,'request_id':'new','input_path':'copied/source.txt'}
    compare_requests(old,allowed,'new')
    rejected=[]
    for name,changed in [
        ('model',{**allowed,'model':'different-model'}),
        ('source',{**allowed,'prompt':'changed source'}),
        ('schema',{**allowed,'schema_sha256':'different-schema'}),
        ('identity',{**allowed,'request_id':'unexpected'}),
    ]:
        try:
            compare_requests(old,changed,'new')
        except AssertionError:
            rejected.append(name)
        else:
            raise AssertionError('Fixture failed to reject '+name)
    return {'positive_identity_path_change_passed':True,'negative_changes_rejected':rejected,
            'candidate_content_used':False,'filesystem_fixture_writes':0,'passed':len(rejected)==4}


def verify_controls():
    assert digest(PARENT_MODEL.read_bytes()) == EXPECTED_MODEL_SHA, 'Original final-model freeze changed'
    assert digest(PARENT_STAGE.read_bytes()) == EXPECTED_STAGE_SHA, 'Original validation stage freeze changed'
    model, stage = load(PARENT_MODEL), load(PARENT_STAGE)
    assert stage['split'] == 'validation'
    for path, expected in model['files'].items():
        assert digest((REPO/path).read_bytes()) == expected, 'Final model control changed: '+path
    for path, expected in stage['frozen_files'].items():
        assert digest((REPO/path).read_bytes()) == expected, 'Stage control changed: '+path
    assert digest((REPO/stage['registry_path']).read_bytes()) == stage['registry_sha256'], 'Registry changed'
    assert len(stage['final_requests']) == len({q['request_id'] for q in stage['final_requests']}) == 94
    assert len({(q['input_id'],q['arm']) for q in stage['final_requests']}) == 94
    assert len({q['input_id'] for q in stage['final_requests']}) == 47
    assert all(q['split']=='validation' for q in stage['final_requests'])
    return model,stage


def parent_inventory():
    model,stage = verify_controls()
    rows=[]
    common = (PARENT/'prompts/common-v1.txt').read_text()
    obligations = (PARENT/'prompts/obligations-v1.txt').read_text()
    for q in stage['final_requests']:
        request_path = REPO/q['request_path']
        request = load(request_path)
        assert digest(request_path.read_bytes()) == q['request_sha256'], 'Parent request hash'
        assert request['request_id']==q['request_id'] and request['arm']==q['arm'], 'Parent request identity'
        assert request['phase']=='validation', 'Parent phase'
        assert request['model']==model['model'] and request['reasoning_effort']==model['reasoning_effort'], 'Parent model'
        assert request['tools'] is False and request['obligations_version']==('v1' if q['arm']=='obligations' else None)
        assert request['instructions'] == common+('\n\n'+obligations if q['arm']=='obligations' else ''), 'Frozen instructions'
        for field in ['prompt','instructions']:
            assert digest(request[field])==request[field+'_sha256'], 'Parent request '+field+' hash'
        assert q['input_id']=='input-'+request['prompt_sha256'][:20], 'Parent input ID'
        assert digest((REPO/request['input_path']).read_bytes())==request['prompt_sha256'], 'Parent source body'
        raw_root = PARENT/'results/raw'/q['request_id']
        meta = load(raw_root/'metadata.json')
        assert meta['request_id']==q['request_id'] and meta['request_sha256']==q['request_sha256'], 'Parent raw identity'
        assert meta['model']==request['model'] and meta['reasoning_effort']==request['reasoning_effort'], 'Parent raw configuration'
        assert meta['attempt']==1 and meta['automatic_retries']==0, 'Parent draw policy'
        check_isolation(meta)
        quota = any('usage limit' in message.lower() for message in error_messages(meta.get('errors',[])))
        if meta['status']=='ok':
            assert meta['model_status']=='completed' and not meta['errors'] and meta['exit_code']==0, 'Parent successful state'
            assert digest((raw_root/'output.txt').read_bytes())==meta['output_sha256'], 'Parent output hash'
            assert (raw_root/'parsed.json').exists(), 'Parent successful parsed artifact'
            action='reuse_success'
        else:
            assert meta['status']=='failed' and quota, 'Only original quota-failed slots may supplement'
            action='supplement_quota_failure'
        rows.append({
            'original_request_id':q['request_id'],'input_id':q['input_id'],'arm':q['arm'],'targets':q['targets'],
            'required_action':action,'original_status':meta['status'],'quota_failure_evidenced':quota,
            'original_request':describe(request_path),'original_raw_root':relative(raw_root),
            'original_artifacts':{name:describe(raw_root/name) for name in RAW_NAMES},
            'identity_configuration':{k:request[k] for k in ['phase','arm','model','reasoning_effort','tools','instructions_sha256','prompt_sha256','schema_sha256','obligations_version']},
        })
    assert Counter(r['required_action'] for r in rows)==Counter({'reuse_success':10,'supplement_quota_failure':84})
    # Exact input/body and canonical family isolation are inherited, not
    # reinterpreted through shared standard dependencies or new outcomes.
    dev=load(PARENT/'protocol/dev-final-v1.freeze.json')
    canonical=load(PARENT/'protocol/family-split.v2.json')
    family_map={c['case_id']:(c['family'],c['split']) for c in canonical['cases']}
    for c in stage['cases']+dev['cases']:
        assert (c['family'],c['split'])==family_map[c['case_id']], 'Frozen canonical family binding'
    dev_families={c['family'] for c in dev['cases']}
    val_families={c['family'] for c in stage['cases']}
    assert not dev_families & val_families, 'Family crosses split'
    dev_inputs={s['input_id'] for c in dev['cases'] for s in c['sources'].values() if s}
    val_inputs={s['input_id'] for c in stage['cases'] for s in c['sources'].values() if s}
    dev_bodies={s['prompt_sha256'] for c in dev['cases'] for s in c['sources'].values() if s}
    val_bodies={s['prompt_sha256'] for c in stage['cases'] for s in c['sources'].values() if s}
    assert not dev_inputs & val_inputs and not dev_bodies & val_bodies, 'Source input/body crosses split'
    return {
        'parent_model_freeze':describe(PARENT_MODEL),'parent_stage_freeze':describe(PARENT_STAGE),
        'frozen_files_verified':len(model['files'])+len(stage['frozen_files'])+1,
        'slots':rows,
        'counts':dict(Counter(r['required_action'] for r in rows)),
        'leakage':{'family_cross_split':0,'input_id_cross_split':0,'input_body_hash_cross_split':0,
                   'scope':'Exact bindings and prior canonical family decisions; no new source similarity or policy adjudication.'},
    }


def audit_manifest(manifest_path, baseline):
    manifest=load(manifest_path)
    assert manifest['parent_run']==relative(PARENT), 'Parent run reference'
    for path, expected in manifest['parent_artifacts'].items():
        assert digest((REPO/path).read_bytes())==expected, 'Inherited parent artifact hash'
    for path, expected in manifest['copied_control_hashes'].items():
        assert digest((REPO/path).read_bytes())==expected, 'Copied runtime/prompt/scoring changed'
    assert manifest['unchanged_configuration']=={'model':'gpt-6-astra','reasoning_effort':'medium','tools':False,'timeout_seconds':900,'concurrency':8,'automatic_retries':0}
    study_path=RUN/'protocol/study.freeze.v1.json'
    study=load(study_path)
    parent_stage=load(PARENT_STAGE)
    assert study['supplement_plan']==relative(manifest_path) and study['supplement_plan_sha256']==digest(manifest_path.read_bytes()), 'Study/plan binding'
    assert study['cases']==parent_stage['cases'], 'Case/source/qualification data changed'
    assert study['split']=='validation' and study['no_post_validation_tuning'] is True
    for path, expected in study['frozen_files'].items():
        assert digest((REPO/path).read_bytes())==expected, 'Study frozen file changed'
    final_requests={q['supplement_parent_request_id']:q for q in study['final_requests']}
    assert len(final_requests)==len(study['final_requests'])==94, 'Study must bind all 94 slots once'
    slots=manifest['slots']
    assert len(slots)==94 and len({s['original_request_id'] for s in slots})==94, 'Must inherit every original slot exactly once'
    originals={s['original_request_id']:s for s in baseline['slots']}
    assert {s['original_request_id'] for s in slots}==set(originals), 'Slot inventory differs'
    new_ids=[]; outcomes=[]
    for slot in slots:
        original=originals[slot['original_request_id']]
        assert slot['original_request_path']==original['original_request']['path']
        assert slot['original_request_sha256']==original['original_request']['sha256']
        assert slot['original_metadata_path']==original['original_artifacts']['metadata.json']['path']
        assert slot['original_metadata_sha256']==original['original_artifacts']['metadata.json']['sha256']
        assert slot['action']==original['required_action'], 'Cannot rerun a successful or non-quota slot'
        q=final_requests[slot['original_request_id']]
        for key in ['input_id','arm','targets']:
            assert slot[key]==original[key], 'Slot binding differs: '+key
            assert q[key]==original[key], 'Study slot binding differs: '+key
        assert q['split']=='validation'
        if slot['action']=='reuse_success':
            assert slot.get('new_request_id') in {None,''}, 'Successful reuse must not create a new draw'
            assert q['request_id']==slot['original_request_id'] and q['reused_identical_request'] is True
            assert q['request_path']==slot['original_request_path'] and q['request_sha256']==slot['original_request_sha256']
            retained=REPO/slot['retained_raw_path']
            assert retained.resolve()==RUN/'results/raw'/slot['original_request_id'], 'Reuse raw location'
            expected_names={name for name, item in original['original_artifacts'].items() if item['exists']}
            assert {p.name for p in retained.iterdir() if p.is_file()}==expected_names, 'Reuse file inventory'
            assert set(slot['retained_raw_file_sha256'])==expected_names, 'Reuse hash inventory'
            for name in expected_names:
                expected=original['original_artifacts'][name]['sha256']
                assert slot['retained_raw_file_sha256'][name]==expected and digest((retained/name).read_bytes())==expected, 'Successful artifact not exactly reused'
            outcomes.append({'original_request_id':slot['original_request_id'],'action':'reuse_success','status':'ok'})
            continue
        new_id=slot['new_request_id'];new_ids.append(new_id)
        assert new_id not in originals and isinstance(new_id,str) and new_id.strip(), 'Supplement must have a new nonempty ID'
        request_path=REPO/slot['new_request_path']
        assert q['request_id']==new_id and q['reused_identical_request'] is False
        assert q['request_path']==slot['new_request_path'] and q['request_sha256']==slot['new_request_sha256'], 'Study new request binding'
        assert request_path.resolve().is_relative_to(RUN), 'New request must be in new run'
        new=load(request_path)
        old=load(REPO/original['original_request']['path'])
        compare_requests(old,new,new_id)
        assert digest((REPO/new['input_path']).read_bytes())==old['prompt_sha256'], 'Supplement source bytes differ'
        assert digest(request_path.read_bytes())==slot['new_request_sha256'], 'New manifest request hash'
        raw_root=RUN/'results/raw'/new_id
        if not (raw_root/'metadata.json').exists():
            status='not_started'
        else:
            meta=load(raw_root/'metadata.json')
            original_meta=load(REPO/original['original_artifacts']['metadata.json']['path'])
            assert meta['request_id']==new_id and meta['request_sha256']==digest(request_path.read_bytes()), 'Supplement raw identity'
            assert meta['attempt']==1 and meta['automatic_retries']==0, 'Supplement must remain one new attempt'
            for key in ['phase','arm','model','reasoning_effort']:
                assert meta[key]==new[key], 'Supplement metadata configuration'
            check_isolation(meta)
            assert meta['tools_disabled']==original_meta['tools_disabled'], 'Tool disable inventory changed'
            status=meta['status']
            if status=='ok':
                assert meta['model_status']=='completed' and meta['exit_code']==0 and not meta['errors'], 'Supplement success state'
                assert digest((raw_root/'output.txt').read_bytes())==meta['output_sha256'], 'Supplement output hash'
                assert (raw_root/'parsed.json').exists(), 'Supplement parsed artifact'
            elif status in TERMINAL:
                assert meta.get('errors') or meta.get('model_status') in {'refused','insufficient_input'}, 'Terminal failure/refusal needs an explicit reason'
            else:
                assert status in {'starting','running'}, 'Unknown state is not silently terminal'
        outcomes.append({'original_request_id':slot['original_request_id'],'new_request_id':new_id,'action':slot['action'],'status':status})
    assert len(new_ids)==len(set(new_ids))==84, 'At most exactly one planned supplement per quota slot'
    existing_request_ids=set()
    for path in (RUN/'requests').glob('*.json'):
        if path.name=='supplement.batch.v1.json':
            batch=load(path)
            assert set(batch['requests'])=={s['new_request_path'] for s in slots if s['action']=='supplement_quota_failure'}, 'Batch selection changed'
            assert len(batch['requests'])==84, 'Batch has duplicate slots'
            continue
        req=load(path)
        if req['request_id']=='runtime-probe-001':
            assert req['phase']=='runtime_probe' and req['model']=='gpt-6-astra' and req['reasoning_effort']=='medium' and req['tools'] is False, 'Probe identity/config'
            continue
        existing_request_ids.add(req['request_id'])
    assert existing_request_ids==set(new_ids), 'New request files must equal the 84 planned supplements'
    raw_parent=RUN/'results/raw'
    existing_raw_ids={p.name for p in raw_parent.iterdir() if p.is_dir()} if raw_parent.exists() else set()
    reuse_ids={s['original_request_id'] for s in slots if s['action']=='reuse_success'}
    assert existing_raw_ids <= set(new_ids)|reuse_ids|{'runtime-probe-001'}, 'Unplanned raw folder exists'
    gate_path=RUN/'results/raw/runtime-probe-001/metadata.json'
    gate=load(gate_path) if gate_path.exists() else {}
    gate_passed=gate.get('status')=='ok' and gate.get('model_status')=='completed'
    data_started=existing_raw_ids & set(new_ids)
    assert not data_started or gate_passed, 'Dataset supplement started without successful availability gate'
    if data_started:
        for new_id in data_started:
            assert load(RUN/'results/raw'/new_id/'metadata.json')['started_at']>=gate['completed_at'], 'Dataset started before gate completion'
    return {'manifest':describe(manifest_path),'study_freeze':describe(study_path),'slots':outcomes,'state_counts':dict(Counter(o['status'] for o in outcomes)),
            'supplement_request_count':len(new_ids),'precisely_reused_successes':10,
            'availability_gate_status':gate.get('status','not_started'),'availability_gate_passed':gate_passed,
            'dataset_supplement_attempts_started':len(data_started),
            'all_terminal':all(o['status'] in TERMINAL for o in outcomes)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--fixtures-only',action='store_true')
    args=parser.parse_args()
    if args.fixtures_only:
        result=memory_fixtures()
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True)
            with args.output.open('x') as handle:
                handle.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return
    baseline=parent_inventory()
    persisted_baseline=RUN/'evaluation/inheritance-baseline.v1.json'
    if args.manifest and persisted_baseline.exists():
        assert load(persisted_baseline)['baseline']==baseline, 'Original parent artifacts changed since supplement baseline'
    result={'schema_version':'supplement-inheritance-audit.v1','created_at':datetime.now(timezone.utc).isoformat(),
            'audit_script_sha256':digest(Path(__file__).read_bytes()),'candidate_contents_read':False,
            'network_or_model_called':False,'original_run_modified':False,'baseline':baseline}
    if args.manifest:
        result['manifest_audit']=audit_manifest(args.manifest.resolve(),baseline)
    else:
        result['manifest_audit']={'status':'pending_manifest; original eligibility and controls verified'}
    verify_controls()
    result['passed']=True
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open('x') as handle:
            handle.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'passed':result['passed'],'baseline_counts':baseline['counts'],'leakage':baseline['leakage'],
                      'manifest_audit':result['manifest_audit'] if not args.manifest else {k:v for k,v in result['manifest_audit'].items() if k!='slots'}},ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
