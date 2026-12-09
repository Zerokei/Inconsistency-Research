"""Freeze a study stage and exact isolated requests without running inference."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from detect import prepare, save, sha, schema, parse_output

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]
SOURCE_ROLES_SHA256 = '35d7d0d7e1067bf0da300df60f2062bacf25b7b8f928df862abee4d14ef0f030'


def run_path(relative):
    path = (ROOT / relative).resolve()
    if not path.is_relative_to(RUN.resolve()):
        raise ValueError('Artifact must remain inside the isolated run')
    return path


def validate_registry(registry, family_split):
    """Validate both splits before selecting a stage; retain all planned cases."""
    cases = registry['cases']
    if len({c['case_id'] for c in cases}) != len(cases):
        raise ValueError('Duplicate registry case ID')
    canonical = {c['case_id']: c for c in family_split['cases']}
    if len(canonical) != len(family_split['cases']):
        raise ValueError('Duplicate canonical family-split case ID')
    family_splits, input_splits, prompt_splits = defaultdict(set), defaultdict(set), defaultdict(set)
    for case in cases:
        if case['split'] not in {'development', 'validation'} or not case.get('family'):
            raise ValueError('Invalid registry family/split')
        expected = canonical.get(case['case_id'])
        if expected is None or (case['family'], case['split']) != (expected['family'], expected['split']):
            raise ValueError('Registry case differs from selected canonical family split')
        family_splits[case['family']].add(case['split'])
        cohort = case.get('cohort', 'primary')
        if cohort not in {'primary', 'secondary', 'excluded'}:
            raise ValueError('Unknown registry cohort')
        if cohort == 'primary':
            if case['eligibility'] not in {'verified_pair', 'verified_buggy_only'} or case.get('detection_selected') is False:
                raise ValueError('Primary case is not an eligible planned target')
            if not case.get('sources', {}).get('buggy'):
                raise ValueError('Primary case requires buggy source')
            if case['eligibility'] == 'verified_pair' and not case['sources'].get('fixed'):
                raise ValueError('Verified pair requires both versions')
        for source in case.get('sources', {}).values():
            if source and source.get('input_id'):
                input_splits[source['input_id']].add(case['split'])
                if source.get('prompt_sha256'):
                    prompt_splits[source['prompt_sha256']].add(case['split'])
    if any(len(values) > 1 for values in family_splits.values()):
        raise ValueError('A family crosses development/validation')
    if any(len(values) > 1 for values in input_splits.values()):
        raise ValueError('An input crosses development/validation')
    if any(len(values) > 1 for values in prompt_splits.values()):
        raise ValueError('An input hash crosses development/validation under different IDs')


def validate_origin_chain(origin_path, builder_version, builder_sha256, seen=None):
    """Check the base source builder through any contextual origin wrappers."""
    seen = set() if seen is None else seen
    origin_path = origin_path.resolve()
    if not origin_path.is_relative_to(RUN.resolve()) or origin_path in seen:
        raise ValueError('Invalid or cyclic explicit origin chain')
    seen.add(origin_path)
    origin = json.loads(origin_path.read_bytes())
    role_files = set()
    role_identity = origin.get('source_role_qualification_manifest')
    if builder_version == 'v7' and role_identity is not None:
        role_path = run_path(role_identity['path'])
        if role_path != (RUN / 'protocol/source-roles.v1.json').resolve():
            raise ValueError('Origin names a different source-role qualification manifest')
        if sha(role_path.read_bytes()) != role_identity.get('sha256') or role_identity.get('sha256') != SOURCE_ROLES_SHA256:
            raise ValueError('Frozen source-role sidecar hash changed')
        role_files.add(role_path)
    if origin.get('base_builder_version') is not None and origin['base_builder_version'] != builder_version:
        raise ValueError('Context declares a different base builder version')
    if origin.get('base_builder_sha256') is not None and origin['base_builder_sha256'] != builder_sha256:
        raise ValueError('Context declares a different base builder hash')
    parent_relative = origin.get('parent_origin_manifest')
    if parent_relative:
        parent_path = run_path(parent_relative)
        if sha(parent_path.read_bytes()) != origin.get('parent_origin_sha256'):
            raise ValueError('Context parent origin hash changed')
        parent, builders = validate_origin_chain(parent_path, builder_version, builder_sha256, seen)
        builders.update(role_files)
        if origin.get('parent_input_id') != parent.get('input_id') or origin.get('source_root') != parent.get('source_root'):
            raise ValueError('Context does not preserve the selected source origin')
        context_path = run_path(origin['context_path'])
        if sha(context_path.read_bytes()) != origin.get('context_sha256'):
            raise ValueError('Execution context hash changed')
        context_version = origin.get('context_builder_version')
        if not isinstance(context_version, str) or not re.fullmatch(r'v[0-9]+', context_version):
            raise ValueError('Unknown context builder version')
        context_builder = RUN / f'tools/with_context_{context_version}.py'
        if sha(context_builder.read_bytes()) != origin.get('context_builder_sha256'):
            raise ValueError('Context builder hash changed')
        builders.add(context_builder)
        parent_source = RUN / 'inputs' / parent['input_id'] / 'source.txt'
        parent_raw = parent_source.read_bytes()
        if sha(parent_raw) != parent['prompt_sha256']:
            raise ValueError('Context parent neutral source changed')
        reconstructed = (b'BEGIN EVALUATION ENVIRONMENT\n' + context_path.read_bytes() +
                         b'END EVALUATION ENVIRONMENT\n\n' + parent_raw)
        if sha(reconstructed) != origin['prompt_sha256']:
            raise ValueError('Contextual source does not match its parent/context chain')
    else:
        if origin.get('context_path') or origin.get('context_builder_version'):
            raise ValueError('Context origin lacks its explicit parent chain')
        if (origin.get('base_builder_version', origin.get('builder_version')) != builder_version or
                origin.get('base_builder_sha256', origin.get('builder_sha256')) != builder_sha256):
            raise ValueError('Explicit origin was made by a different source builder')
        if builder_version == 'v7' and not role_files:
            raise ValueError('v7 source origin lacks frozen source-role qualification')
        builders = {RUN / f'tools/build_input_{builder_version}.py'} | role_files
    return origin, builders


def validate_source(source, builder_version, builder_sha256):
    input_id = source['input_id']
    if not re.fullmatch(r'input-[0-9a-f]{20}', input_id):
        raise ValueError('Invalid content-addressed input identity')
    source_path = RUN / 'inputs' / input_id / 'source.txt'
    raw = source_path.read_bytes()
    prompt_sha256 = sha(raw)
    if source.get('prompt_sha256') != prompt_sha256 or input_id != 'input-' + prompt_sha256[:20]:
        raise ValueError('Registry does not bind the actual neutral input identity/hash')
    origin_path = run_path(source['origin_manifest'])
    if source.get('origin_sha256') != sha(origin_path.read_bytes()):
        raise ValueError('Registry explicit origin manifest changed')
    origin, builders = validate_origin_chain(origin_path, builder_version, builder_sha256)
    if origin.get('input_id') != input_id or origin.get('prompt_sha256') != prompt_sha256:
        raise ValueError('Explicit origin belongs to another input')
    if origin.get('source_root') != source.get('qualified_source_root', source.get('source_root')):
        raise ValueError('Registry source root differs from explicit input origin')
    chars = len(raw.decode('utf-8'))
    if origin.get('prompt_chars') != chars or source.get('prompt_chars') != chars:
        raise ValueError('Input character count changed')
    if origin.get('within_size_limit') is not True or chars > origin['maximum_prompt_chars']:
        raise ValueError('Oversized input must be excluded, never silently truncated or run')
    if source.get('input_diagnostics', {}).get('within_size_limit') is not True:
        raise ValueError('Registry must explicitly qualify the input size')
    return source_path, builders


def validate_reuse(item, input_id, arm, source_path, expected_instructions):
    """Blind integrity check; never prints or judges the saved model response."""
    if item.get('split') != 'development' or item.get('input_id') != input_id or item.get('arm') != arm:
        raise ValueError('Reuse entry changes split/input/arm')
    request_id = item['request_id']
    if not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', request_id):
        raise ValueError('Invalid reused request identity')
    request_path = run_path(item['request_path'])
    old = json.loads(request_path.read_bytes())
    if old.get('request_id') != request_id or old.get('arm') != arm or old.get('phase') != 'development':
        raise ValueError('Reuse entry differs from actual request identity/arm/phase')
    if old.get('input_path') != str(source_path.relative_to(ROOT)):
        raise ValueError('Reused request points to another input path')
    for field in ('prompt', 'instructions'):
        if not isinstance(old.get(field), str) or sha(old[field]) != old.get(field + '_sha256'):
            raise ValueError('Saved request body differs from its declared hash')
    if old['prompt_sha256'] != sha(source_path.read_bytes()) or old['instructions_sha256'] != sha(expected_instructions):
        raise ValueError('Proposed reuse changes actual source/instructions')
    if old.get('model') != 'gpt-6-astra' or old.get('reasoning_effort') != 'medium' or old.get('tools') is not False:
        raise ValueError('Proposed reuse changes model/runtime')
    if old.get('schema_sha256') != sha(json.dumps(schema(), sort_keys=True)):
        raise ValueError('Proposed reuse changes the actual output schema hash')
    destination = RUN / 'results/raw' / request_id
    metadata_path = destination / 'metadata.json'
    metadata_raw = metadata_path.read_bytes()
    metadata = json.loads(metadata_raw)
    if metadata.get('request_id') != request_id or metadata.get('request_sha256') != sha(request_path.read_bytes()):
        raise ValueError('Saved attempt does not belong to the unchanged reused request')
    for field, value in [('phase', 'development'), ('arm', arm), ('model', old['model']), ('reasoning_effort', old['reasoning_effort'])]:
        if metadata.get(field) != value:
            raise ValueError('Saved attempt identity/runtime differs from reused request')
    terminal = {'ok', 'failed', 'insufficient_input', 'refused', 'interrupted', 'terminated', 'timeout', 'runner_error'}
    if metadata.get('status') not in terminal:
        raise ValueError('Reuse requires a preserved terminal attempt, not a running/unknown state')
    output_path, parsed_path = destination / 'output.txt', destination / 'parsed.json'
    if metadata.get('output_sha256'):
        output_raw = output_path.read_bytes()
        if sha(output_raw) != metadata['output_sha256']:
            raise ValueError('Preserved reused output hash changed')
    elif output_path.exists() or parsed_path.exists() or metadata['status'] in {'ok', 'insufficient_input', 'refused'}:
        raise ValueError('Saved response lacks a verifiable complete output hash')
    parsed = None
    if parsed_path.exists():
        parsed = parse_output(output_raw.decode('utf-8'))
        if json.loads(parsed_path.read_bytes()) != parsed:
            raise ValueError('Saved parsed response differs from the hashed complete response')
    if metadata['status'] in {'ok', 'insufficient_input', 'refused'}:
        if parsed is None:
            raise ValueError('Completed saved attempt lacks its parsed response')
        expected_status = 'completed' if metadata['status'] == 'ok' else metadata['status']
        if parsed['status'] != expected_status or metadata.get('model_status') != expected_status:
            raise ValueError('Saved model completion state is inconsistent')
        if metadata.get('tool_events') or metadata.get('errors') or not metadata.get('usage'):
            raise ValueError('Saved completed attempt lacks runtime/isolation integrity')
    # Failed/refused/abstained terminal draws remain in the stage denominator;
    # this verifier never substitutes another draw or initiates a retry.
    return request_path, {'metadata_path': str(metadata_path.relative_to(ROOT)),
                          'metadata_sha256': sha(metadata_raw), 'status': metadata['status'],
                          'output_sha256': metadata.get('output_sha256'),
                          'parsed_sha256': sha(parsed_path.read_bytes()) if parsed_path.exists() else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('registry', type=Path)
    parser.add_argument('--split', choices=['development','validation'], required=True)
    parser.add_argument('--prefix', required=True)
    parser.add_argument('--obligations-version', default='v1')
    parser.add_argument('--builder-version', choices=['v4','v5','v6','v7'], default='v7')
    parser.add_argument('--family-split-version', choices=['v1','v2'], default='v2')
    parser.add_argument('--reuse-dc', action='store_true')
    parser.add_argument('--include-secondary', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', args.prefix):
        raise ValueError('Stage prefix must be a plain artifact identifier')
    registry = json.loads(args.registry.read_text())
    family_split_path = RUN/f'protocol/family-split.{args.family_split_version}.json'
    validate_registry(registry, json.loads(family_split_path.read_text()))
    cases = [c for c in registry['cases'] if c['split'] == args.split and
             (c.get('cohort','primary') == 'primary' or (args.include_secondary and c.get('cohort') == 'secondary'))]
    units = {}
    source_paths = {}
    verified_builder_files = set()
    builder_path = RUN/f'tools/build_input_{args.builder_version}.py'
    builder_sha256 = sha(builder_path.read_bytes())
    for case in cases:
        for version, source in case['sources'].items():
            if source is None:
                continue
            if not source.get('input_id'):
                raise ValueError(f"Missing finalized input binding: {case['case_id']} {version}")
            source_path, builders = validate_source(source, args.builder_version, builder_sha256)
            source_paths[source['input_id']] = source_path
            verified_builder_files.update(builders)
            units.setdefault(source['input_id'], []).append({'case_id':case['case_id'], 'version':version})
    reused = {}
    if args.reuse_dc:
        if args.split != 'development' or args.obligations_version != 'v1':
            raise ValueError('Only identical development v1 DC requests may be reused')
        prior = json.loads((RUN/'protocol/development-dc.freeze.json').read_text())
        for item in prior['requests']:
            if (item['input_id'],item['arm']) in reused:
                raise ValueError('Duplicate reuse input/arm identity')
            reused[(item['input_id'],item['arm'])] = item
    # Order uses only input/config identities, never detector outcomes or labels.
    schedule = sorted([(i,a) for i in units for a in ('baseline','obligations')],
                      key=lambda x:sha('ac09-stage-order-v1:'+x[0]+':'+x[1]))
    requests = []
    new_requests = []
    for count, (input_id, arm) in enumerate(schedule, 1):
        source_path = source_paths[input_id]
        if (input_id,arm) in reused:
            item = reused[(input_id,arm)].copy()
            expected = (RUN/'prompts/common-v1.txt').read_text()
            if arm == 'obligations':
                expected += '\n\n' + (RUN/f'prompts/obligations-{args.obligations_version}.txt').read_text()
            request_path, attempt_check = validate_reuse(item,input_id,arm,source_path,expected)
            item['reused_identical_request'] = True
            item['blind_attempt_integrity'] = attempt_check
        else:
            request_id = f'{args.prefix}-{count:03}'
            request_path = prepare(request_id,source_path,arm,args.split,args.obligations_version)
            item = {'request_id':request_id,'input_id':input_id,'arm':arm,'split':args.split,
                    'request_path':str(request_path.relative_to(ROOT)), 'reused_identical_request':False}
            new_requests.append(str(request_path.relative_to(ROOT)))
        item['request_sha256'] = sha(request_path.read_bytes())
        item['targets'] = units[input_id]
        requests.append(item)
    if len({item['request_id'] for item in requests}) != len(requests):
        raise ValueError('Duplicate final request IDs in prepared stage')
    freeze = {'frozen_at':datetime.now(timezone.utc).isoformat(),'split':args.split,
              'registry_path':str(args.registry.resolve().relative_to(ROOT)),
              'registry_sha256':sha(args.registry.read_bytes()),
              'cases':cases,'final_requests':requests,
              'frozen_files':{str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in
                              sorted(verified_builder_files | {builder_path,Path(__file__).resolve(),RUN/'tools/detect.py',RUN/'tools/aggregate_v2.py',
                               RUN/'prompts/common-v1.txt',RUN/f'prompts/obligations-{args.obligations_version}.txt',
                               RUN/'protocol/scoring-v1.md',family_split_path})},
              'concurrency':8,'timeout_seconds':900,'automatic_retries':0,
              'scheduling':'Deterministic input/config hash order; isolated fresh contexts.',
              'concurrency_reason':'All 12 database pilot calls completed with no runtime or tool-isolation errors; predeclared maximum 8 used to complete project coverage.'}
    freeze_path = RUN/f'protocol/{args.prefix}.freeze.json'
    save(freeze_path,freeze,immutable=True)
    batch_path = RUN/f'requests/{args.prefix}.batch.json'
    save(batch_path,{'requests':new_requests},immutable=True)
    print(json.dumps({'freeze':str(freeze_path.relative_to(ROOT)), 'batch':str(batch_path.relative_to(ROOT)),
                      'cases':len(cases),'unique_inputs':len(units),'final_requests':len(requests),
                      'new_requests':len(new_requests)}))

if __name__ == '__main__':
    main()
