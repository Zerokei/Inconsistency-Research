"""Read-only integrity audit of the frozen development draws and merged reviews.

Reads results/raw only for IDs explicitly listed by the development freeze.
Does not judge findings or run models, subprocesses, repositories, or networks.
The optional --output must name a new audit artifact; all inputs remain intact.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
REPO = RUN.parents[3]


def sha(value):
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def load(path):
    return json.loads(path.read_text())


def validate(value, schema, pointer='$'):
    typ = schema.get('type')
    if typ == 'object':
        assert isinstance(value, dict), pointer + ': object required'
        assert set(schema.get('required', [])) <= value.keys(), pointer + ': missing field'
        props = schema.get('properties', {})
        if schema.get('additionalProperties') is False:
            assert set(value) <= props.keys(), pointer + ': extra field'
        for k, v in value.items():
            if k in props:
                validate(v, props[k], pointer + '.' + k)
    elif typ == 'array':
        assert isinstance(value, list), pointer + ': array required'
        for i, item in enumerate(value):
            validate(item, schema['items'], f'{pointer}[{i}]')
    elif typ == 'string':
        assert isinstance(value, str), pointer + ': string required'
    elif typ == 'integer':
        assert type(value) is int, pointer + ': integer required'
    else:
        raise AssertionError('Unsupported audit schema type: ' + str(typ))
    if 'enum' in schema:
        assert value in schema['enum'], pointer + ': enum mismatch'


def audit(version='v2'):
    freeze_path = RUN / 'protocol/dev-final-v1.freeze.json'
    freeze = load(freeze_path)
    assert freeze['split'] == 'development'
    for path, expected_hash in freeze['frozen_files'].items():
        assert sha((REPO/path).read_bytes()) == expected_hash, 'Frozen control artifact changed: ' + path
    assert sha((REPO/freeze['registry_path']).read_bytes()) == freeze['registry_sha256'], 'Frozen registry changed'
    requests = freeze['final_requests']
    assert len(requests) == len({q['request_id'] for q in requests}) == 40
    assert all(q['split'] == 'development' for q in requests)
    assert len({(q['input_id'], q['arm']) for q in requests}) == 40
    spec = importlib.util.spec_from_file_location('detect_integrity_only', RUN / 'tools/detect.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    schema = runner.schema()
    schema_hash = sha(json.dumps(schema, sort_keys=True))
    records, errors, expected_candidates = [], [], set()
    raw = {}
    for q in requests:
        request_id = q['request_id']
        record = {'request_id': request_id, 'input_id': q['input_id'], 'arm': q['arm']}
        try:
            request_path = REPO / q['request_path']
            request = load(request_path)
            assert sha(request_path.read_bytes()) == q['request_sha256'], 'freeze request hash'
            assert request['request_id'] == request_id and request['arm'] == q['arm'], 'request identity'
            assert request['phase'] == 'development' and request['model'] == 'gpt-6-astra', 'phase/model'
            assert request['reasoning_effort'] == 'medium' and request['tools'] is False, 'request isolation'
            assert request['schema_sha256'] == schema_hash, 'schema hash'
            for field in ['prompt', 'instructions']:
                assert sha(request[field]) == request[field + '_sha256'], field + ' hash'
            assert q['input_id'] == 'input-' + request['prompt_sha256'][:20], 'input identity'
            source_path = REPO / request['input_path']
            assert source_path.read_text() == request['prompt'], 'source/request body equality'
            folder = RUN / 'results/raw' / request_id
            meta = load(folder / 'metadata.json')
            parsed = load(folder / 'parsed.json')
            output = (folder / 'output.txt').read_bytes()
            assert sha(output) == meta['output_sha256'], 'output hash'
            assert runner.parse_output(output.decode()) == parsed, 'output/parsed equality'
            validate(parsed, schema)
            assert len({f['id'] for f in parsed['findings']}) == len(parsed['findings']), 'finding ID uniqueness'
            for key in ['request_id', 'phase', 'arm', 'model', 'reasoning_effort']:
                assert meta[key] == request[key], 'raw/request ' + key
            assert meta['request_sha256'] == q['request_sha256'], 'raw/request hash'
            assert meta['status'] == 'ok' and parsed['status'] == meta['model_status'] == 'completed', 'terminal status'
            assert meta['exit_code'] == 0 and not meta['errors'] and not meta['tool_events'], 'runtime errors/tools'
            assert meta['fresh_session'] is True and meta['attempt'] == 1 and meta['automatic_retries'] == 0, 'draw isolation'
            assert meta['cwd_initial_files'] == ['instructions.txt', 'response.schema.json'], 'isolated initial directory'
            assert set(meta['tools_disabled']) == set(runner.DISABLED), 'disabled tool inventory'
            args = meta['cli_arguments']
            for option in ['--strict-config', '--ignore-user-config', '--ignore-rules', '--ephemeral', '--skip-git-repo-check']:
                assert option in args, 'CLI isolation ' + option
            for option, value in [('--sandbox','read-only'), ('--cd','<isolated-temp-dir>')]:
                assert args[args.index(option)+1] == value, 'CLI option ' + option
            for setting in ['web_search="disabled"','mcp_servers={}','developer_instructions=""','project_doc_max_bytes=0','skills.max_context_tokens=1','approval_policy="never"']:
                assert setting in args, 'CLI setting ' + setting
            for feature in runner.DISABLED:
                assert any(a == '--disable' and b == feature for a, b in zip(args, args[1:])), 'CLI disable ' + feature
            event_counts, item_types, startup_warning_types, usage = Counter(), Counter(), Counter(), None
            for line in (folder / 'events.jsonl').read_text().splitlines():
                event = json.loads(line)
                event_counts[event['type']] += 1
                if event['type'] == 'turn.completed':
                    usage = event['usage']
                assert event['type'] not in {'error','turn.failed'}, 'error event'
                item_type = event.get('item', {}).get('type')
                if item_type is not None:
                    item_types[item_type] += 1
                    if item_type == 'error':
                        message = event['item'].get('message', '')
                        if message.startswith('Under-development features enabled: skip_host_skill_discovery.'):
                            startup_warning_types['unstable_skip_host_skill_discovery'] += 1
                        elif message.startswith('Code Mode is unavailable because code-mode host is disabled. Code mode will fail closed;'):
                            startup_warning_types['disabled_code_mode_fails_closed'] += 1
                        elif message.startswith('Exceeded skills context budget. All skill descriptions were removed and '):
                            startup_warning_types['skills_descriptions_removed_by_budget'] += 1
                        else:
                            raise AssertionError('Unknown error item: ' + sha(message))
                    else:
                        assert item_type in {'agent_message','reasoning'}, 'non-message/tool item'
            assert event_counts['turn.completed'] == 1 and usage == meta['usage'] and usage, 'usage/turn completion'
            assert meta['finding_count'] == len(parsed['findings']), 'finding count'
            record.update(status=meta['status'], parsed_status=parsed['status'], finding_count=len(parsed['findings']),
                          request_sha256=q['request_sha256'], output_sha256=meta['output_sha256'],
                          parsed_sha256=sha((folder/'parsed.json').read_bytes()), event_counts=dict(event_counts),
                          event_item_types=dict(item_types), startup_warning_types=dict(startup_warning_types), checks_passed=True)
            expected_candidates.update((request_id, finding['id']) for finding in parsed['findings'])
            raw[request_id] = {'metadata': meta, 'parsed': parsed}
        except Exception as exc:
            record.update(checks_passed=False, error=type(exc).__name__ + ': ' + str(exc))
            errors.append({'request_id': request_id, 'error': record['error']})
        records.append(record)
    expected_targets = {(q['request_id'], t['case_id']) for q in requests for t in q['targets']}
    cases = freeze['cases']
    primary = [c for c in cases if c['cohort'] == 'primary']
    secondary = [c for c in cases if c['cohort'] == 'secondary']
    sizes = {
        'requests': len(requests), 'unique_inputs': len({q['input_id'] for q in requests}),
        'requests_by_arm': dict(Counter(q['arm'] for q in requests)),
        'all_cases': len(cases), 'all_families': len({c['family'] for c in cases}),
        'primary_cases': len(primary), 'primary_families': len({c['family'] for c in primary}),
        'secondary_cases': len(secondary), 'secondary_families': len({c['family'] for c in secondary}),
        'case_version_records': sum(bool(s) for c in cases for s in c['sources'].values()),
        'primary_case_version_records': sum(bool(s) for c in primary for s in c['sources'].values()),
        'primary_unique_inputs': len({s['input_id'] for c in primary for s in c['sources'].values() if s}),
        'secondary_unique_inputs': len({s['input_id'] for c in secondary for s in c['sources'].values() if s}),
        'unique_source_roots': len({s['source_root'] for c in cases for s in c['sources'].values() if s}),
        'expected_request_case_decisions': len(expected_targets),
        'actual_candidates': len(expected_candidates),
        'candidates_by_arm': dict(Counter(q['arm'] for q in requests for request_id, finding_id in expected_candidates if q['request_id'] == request_id)),
    }
    merge = {}
    paths = {k: RUN / 'evaluation' / v for k,v in {
        'study':f'development-final.study.{version}.json',
        'candidates':f'development-final.candidate-decisions.{version}.json',
        'targets':f'development-final.target-decisions.{version}.json',
    }.items()}
    merge['artifact_presence'] = {k: p.exists() for k,p in paths.items()}
    if all(p.exists() for p in paths.values()):
        try:
            study, candidates, targets = (load(paths[k]) for k in ['study','candidates','targets'])
            assert isinstance(candidates,list) and isinstance(targets,list), 'aggregate reviews must be lists'
            assert {q['request_id'] for q in study['final_requests']} == {q['request_id'] for q in requests}, 'merged request inventory'
            assert {c['case_id'] for c in study['cases']} == {c['case_id'] for c in cases}, 'merged case inventory'
            frozen_requests = {q['request_id']: q for q in requests}
            frozen_cases = {c['case_id']: c for c in cases}
            for q in study['final_requests']:
                old = frozen_requests[q['request_id']]
                for key in ['input_id','arm','split','request_sha256','targets']:
                    assert q[key] == old[key], 'merged request changed ' + key
            for c in study['cases']:
                old = frozen_cases[c['case_id']]
                for key in ['family','split','cohort']:
                    assert c[key] == old[key], 'merged case changed ' + key
                if c['cohort'] == 'primary':
                    assert c['eligibility'] == old['eligibility'], 'primary eligibility changed'
                else:
                    assert c['eligibility'] not in {'verified_pair','verified_buggy_only'}, 'secondary enters main target table'
                for source_version, source in c['sources'].items():
                    old_source = old['sources'][source_version]
                    assert bool(source) == bool(old_source), 'source presence changed'
                    if source:
                        assert (source['input_id'],source['revision']) == (old_source['input_id'],old_source['revision']), 'source binding changed'
            seen_candidates = [(c['request_id'],c['finding_id']) for c in candidates]
            seen_targets = [(t['request_id'],t['case_id']) for t in targets]
            assert len(seen_candidates) == len(set(seen_candidates)) and set(seen_candidates) == expected_candidates, 'candidate coverage/duplicates'
            assert len(seen_targets) == len(set(seen_targets)) and set(seen_targets) == expected_targets, 'request-case coverage/duplicates'
            for t in targets:
                if t['reported'] is False:
                    assert raw[t['request_id']]['metadata']['status'] == 'ok' and raw[t['request_id']]['parsed']['status'] == 'completed', 'unknown/error incorrectly quiet'
                assert {(t['request_id'], f) for f in t.get('supporting_finding_ids', [])} <= expected_candidates, 'target supporting finding'
            aggregate_spec = importlib.util.spec_from_file_location('frozen_aggregate_integrity_only',RUN/'tools/aggregate_v2.py')
            aggregate_module = importlib.util.module_from_spec(aggregate_spec)
            aggregate_spec.loader.exec_module(aggregate_module)
            recalculated = aggregate_module.evaluate(study,candidates,targets,raw)
            metrics_path = RUN/f'results/development-final.metrics.{version}.json'
            if metrics_path.exists():
                saved_metrics = load(metrics_path)
                for key in ['summaries','target_rows','candidate_precision','deduplicated_candidates','paired_differences']:
                    assert saved_metrics[key] == recalculated[key], 'saved metrics mismatch ' + key
                merge['metrics_sha256'] = sha(metrics_path.read_bytes())
                merge['metrics_recomputed_equal'] = True
            else:
                merge['metrics_status'] = 'pending_saved_metrics; in_memory_recalculation_passed'
            merge.update(checks_passed=True, candidate_rows=len(candidates), target_rows=len(targets),
                         candidate_verdicts=dict(Counter(c['verdict'] for c in candidates)),
                         target_reported_values=dict(Counter(str(t['reported']) for t in targets)),
                         artifact_sha256={k: sha(p.read_bytes()) for k,p in paths.items()})
            primary_study_path = RUN/f'evaluation/development-primary.study.{version}.json'
            primary_metrics_path = RUN/f'results/development-primary.metrics.{version}.json'
            merge['primary_artifact_presence'] = {'study':primary_study_path.exists(),'metrics':primary_metrics_path.exists()}
            if primary_study_path.exists() and primary_metrics_path.exists():
                primary_ids = {c['case_id'] for c in primary}
                expected_primary_requests = {q['request_id']: q for q in requests if any(t['case_id'] in primary_ids for t in q['targets'])}
                primary_study = load(primary_study_path)
                primary_metrics = load(primary_metrics_path)
                assert {c['case_id'] for c in primary_study['cases']} == primary_ids, 'primary cohort selection'
                assert {q['request_id'] for q in primary_study['final_requests']} == set(expected_primary_requests), 'primary requests must be cohort-only filtered'
                assert len(primary_study['cases']) == 12 and len(primary_study['final_requests']) == 36, 'primary planned denominator'
                for q in primary_study['final_requests']:
                    old = expected_primary_requests[q['request_id']]
                    for key in ['input_id','arm','split','request_sha256']:
                        assert q[key] == old[key], 'primary request changed ' + key
                    assert q['targets'] == [t for t in old['targets'] if t['case_id'] in primary_ids], 'primary target filtering'
                all_study_cases = {c['case_id']: c for c in study['cases']}
                for c in primary_study['cases']:
                    assert c == all_study_cases[c['case_id']], 'primary case differs from all-study case'
                primary_request_ids = set(expected_primary_requests)
                primary_reviews = [c for c in candidates if c['request_id'] in primary_request_ids]
                primary_targets = [t for t in targets if t['case_id'] in primary_ids and t['request_id'] in primary_request_ids]
                primary_raw = {k:v for k,v in raw.items() if k in primary_request_ids}
                primary_recalculated = aggregate_module.evaluate(primary_study,primary_reviews,primary_targets,primary_raw)
                for key in ['summaries','target_rows','candidate_precision','deduplicated_candidates','paired_differences']:
                    assert primary_metrics[key] == primary_recalculated[key], 'primary saved metrics mismatch ' + key
                assert len(primary_targets) == 36 and len(primary_raw) == 36, 'primary target/raw completeness'
                merge['primary_checks'] = {
                    'passed':True, 'selection':'Frozen cohort only; runtime status, unknowns and verdicts are not selection predicates.',
                    'cases':12,'requests':36,'inputs':len({q['input_id'] for q in expected_primary_requests.values()}),
                    'candidate_rows':len(primary_reviews),'target_rows':len(primary_targets),
                    'candidate_verdicts':dict(Counter(c['verdict'] for c in primary_reviews)),
                    'target_reported_values':dict(Counter(str(t['reported']) for t in primary_targets)),
                    'secondary_requests_excluded':sorted(set(raw)-primary_request_ids),
                    'primary_study_sha256':sha(primary_study_path.read_bytes()),
                    'primary_metrics_sha256':sha(primary_metrics_path.read_bytes()),
                }
            else:
                merge['primary_status'] = 'pending_primary_study_and_metrics'
        except Exception as exc:
            merge.update(checks_passed=False,error=type(exc).__name__ + ': ' + str(exc))
            errors.append({'merge_error': merge['error']})
    else:
        merge.update(status='pending_merged_artifacts; inventory audit complete')
    return {
        'schema_version':'development-final-integrity-audit.v1',
        'merged_artifact_version':version,
        'created_at':datetime.now(timezone.utc).isoformat(),
        'freeze_path':str(freeze_path.relative_to(REPO)), 'freeze_sha256':sha(freeze_path.read_bytes()),
        'audit_script_sha256':sha(Path(__file__).read_bytes()),
        'frozen_control_files_verified':len(freeze['frozen_files'])+1,
        'validation_outputs_accessed':False, 'model_invoked':False,
        'candidate_adjudication_performed':False,
        'read_boundary':'Only raw IDs explicitly listed by the development freeze; no glob of raw directories.',
        'scope_limit':'Schema/runtime/event evidence can verify recorded isolation controls, not prove unobservable service internals.',
        'sizes':sizes, 'expected_81_candidates_matches':len(expected_candidates)==81,
        'raw_request_checks':records, 'merge_checks':merge,
        'errors':errors, 'passed':not errors,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--version',choices=['v1','v2'],default='v2')
    args = parser.parse_args()
    result = audit(args.version)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open('x') as handle:
            handle.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['sizes','expected_81_candidates_matches','merge_checks','errors','passed']},ensure_ascii=False,indent=2))
