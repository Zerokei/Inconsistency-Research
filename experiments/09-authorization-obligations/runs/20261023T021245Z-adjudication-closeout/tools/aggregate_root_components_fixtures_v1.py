"""Synthetic, in-memory data-pipeline fixtures; no study results or source read.

The immutable aggregate_v2 module is imported only for formula parity. Its CLI
is never called. All study/raw/review inputs below are fabricated generic data.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path

import aggregate_root_components_v1 as subject

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parents[1] / '20261023T005540Z-validation-supplement/tools/aggregate_v2.py'
T, F, U = 'confirmed_true', 'confirmed_false', 'unresolved'
FIXTURES = []


def base():
    study = {'cases': [{'case_id': 'case-1', 'project': 'project-1', 'family': 'family-1',
        'split': 'validation', 'eligibility': 'verified_pair',
        'sources': {'buggy': {'input_id': 'input-B'}, 'fixed': {'input_id': 'input-F'}}}],
        'final_requests': [
            {'request_id': req, 'input_id': inp, 'arm': arm, 'split': 'validation'}
            for req, inp, arm in [('bb', 'input-B', 'baseline'), ('fb', 'input-F', 'baseline'),
                                 ('bo', 'input-B', 'obligations'), ('fo', 'input-F', 'obligations')]]}
    raw = {r['request_id']: {'metadata': {**r, 'phase': 'validation', 'status': 'ok',
        'latency_seconds': 1.5, 'usage': {'input_tokens': 10, 'output_tokens': 2}},
        'parsed': {'status': 'completed', 'findings': []}} for r in study['final_requests']}
    raw['bb']['parsed']['findings'] = [{'id': 'finding-1'}, {'id': 'finding-2'}]
    raw['bo']['parsed']['findings'] = [{'id': 'finding-1'}]
    candidates = [
        {'request_id': 'bb', 'finding_id': 'finding-1', 'verdict': T,
         'root_cause_group': 'root-alpha', 'rationale': 'Supplied synthetic judgment one.',
         'labels': ['label-1', 'label-2']},
        {'request_id': 'bb', 'finding_id': 'finding-2', 'verdict': T,
         'root_cause_group': 'root-alpha', 'rationale': 'Supplied duplicate root judgment.'},
        {'request_id': 'bo', 'finding_id': 'finding-1', 'verdict': F,
         'root_cause_group': 'root-beta', 'rationale': 'Supplied synthetic judgment two.'}]
    targets = [{'request_id': req, 'case_id': 'case-1', 'reported': req == 'bb',
                'supporting_finding_ids': ['finding-1'] if req == 'bb' else [],
                'rationale': 'Supplied synthetic target decision.'}
               for req in ('bb', 'fb', 'bo', 'fo')]
    return {'study': study, 'raw': raw, 'candidate_rows': candidates, 'target_rows': targets}


def precision(result, arm='baseline', table='candidate_precision'):
    return next(r for r in result[table] if r['split'] == 'validation' and r['arm'] == arm)


def summary(result, arm='baseline'):
    return next(r for r in result['summaries'] if r['split'] == 'validation' and r['arm'] == arm)


def target(result, arm='baseline'):
    return next(r for r in result['target_rows'] if r['case_id'] == 'case-1' and r['arm'] == arm)


def expect_equal(actual, expected):
    assert actual == expected, f'Expected {expected!r}, got {actual!r}'


def row_component(root, verdict, **extras):
    return {'root_cause_group': root, 'verdict': verdict,
            'rationale': f'Supplied synthetic component {root}.', **extras}


def execute(name, expectation, *, mutate=None, verify=None, error=None, on_conflict='record'):
    data = base()
    if mutate:
        mutate(data)
    before = deepcopy(data)
    record = {'name': name, 'synthetic_only': True, 'expectation': expectation,
              'input': deepcopy(data), 'on_conflict': on_conflict}
    try:
        result = subject.evaluate(**data, on_conflict=on_conflict)
        if error:
            raise AssertionError(f'Expected {error.__name__}, evaluation accepted input')
        if verify:
            verify(result)
        expect_equal(data, before)
        record.update({'passed': True, 'observed': {
            'audit': result['audit'], 'candidate_precision': result['candidate_precision'],
            'original_finding_precision': result['original_finding_precision'],
            'legacy_candidate_precision': result['legacy_candidate_precision'],
            'summaries': result['summaries'], 'target_rows': result['target_rows'],
            'conflicts': result['conflicts']}})
    except Exception as exc:
        expect_equal(data, before)
        if error and isinstance(exc, error):
            record.update({'passed': True, 'observed': {
                'error_type': type(exc).__name__, 'message': str(exc),
                'conflicts': getattr(exc, 'conflicts', None)}})
        else:
            record.update({'passed': False, 'observed': {'error_type': type(exc).__name__, 'message': str(exc)}})
    FIXTURES.append(record)


def install_components(data):
    data['candidate_rows'][0]['root_components'] = [
        row_component('root-one', T), row_component('root-two', F), row_component('root-three', U)]
    data['candidate_rows'][1]['root_components'] = [row_component('root-one', T)]


def unknown_fixed(data, mode):
    data['target_rows'] = [r for r in data['target_rows'] if r['request_id'] != 'fb']
    if mode == 'explicit_unknown':
        data['target_rows'].append({'request_id': 'fb', 'case_id': 'case-1', 'reported': None,
                                   'rationale': 'Explicitly unresolved supplied decision.'})
    elif mode == 'failed_call':
        data['raw']['fb']['metadata']['status'] = 'service_error'
        # Even a supplied negative cannot override a failed detector status.
        data['target_rows'].append({'request_id': 'fb', 'case_id': 'case-1', 'reported': False,
                                   'rationale': 'Synthetic negative must not override failed status.'})
    elif mode in ('refused', 'incomplete', 'status_missing'):
        data['raw']['fb']['parsed']['status'] = mode
        if mode == 'status_missing':
            del data['raw']['fb']['parsed']['status']
        data['target_rows'].append({'request_id': 'fb', 'case_id': 'case-1', 'reported': False,
                                   'rationale': 'Synthetic negative cannot override noncompleted output.'})
    elif mode == 'raw_missing':
        del data['raw']['fb']


def verify_unknown(result):
    expect_equal(target(result)['fixed_reported'], None)
    expect_equal(target(result)['combination'], 'pair_unknown_or_incomplete')
    expect_equal(summary(result)['fix_target_false_alarm_rate_adjudicated'], subject.ratio(0, 0))
    expect_equal(summary(result)['fix_target_adjudication_coverage'], subject.ratio(0, 1))
    expect_equal(result['paired_differences'][0]['fix_false_alarm_delta_when_decided'], None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--check-only', action='store_true', help='Run fixtures without writing any file.')
    args = parser.parse_args()
    if not args.check_only and args.output is None:
        parser.error('--output is required unless --check-only is supplied')
    spec = importlib.util.spec_from_file_location('immutable_aggregate_v2_reference', REFERENCE)
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)

    def parity(result):
        data = base()
        old = reference.evaluate(data['study'], data['candidate_rows'], data['target_rows'], data['raw'])
        for key in ('summaries', 'target_rows', 'candidate_precision', 'paired_differences',
                    'usage_including_probe_and_development'):
            expect_equal(result[key], old[key])
        expect_equal(precision(result)['T'], 1)
        expect_equal(precision(result, table='original_finding_precision')['T'], 2)
        expect_equal(summary(result)['pair_success_rate_planned'], subject.ratio(1, 1))
        expect_equal(summary(result, 'obligations')['pair_success_rate_planned'], subject.ratio(0, 1))
        expect_equal(result['audit']['complete_without_conflicts'], True)
    execute('legacy_formula_parity', 'All unchanged formulas equal aggregate_v2 on valid no-component input.', verify=parity)

    # Each invalid identity is independently tested; no set/dict overwrite may conceal it.
    invalid = [
        ('duplicate_case', lambda d: d['study']['cases'].append(deepcopy(d['study']['cases'][0]))),
        ('duplicate_final_request', lambda d: d['study']['final_requests'].append(deepcopy(d['study']['final_requests'][0]))),
        ('duplicate_input_arm', lambda d: d['study']['final_requests'].append(
            {**d['study']['final_requests'][0], 'request_id': 'duplicate-draw'})),
        ('duplicate_raw_finding', lambda d: d['raw']['bb']['parsed']['findings'].append({'id': 'finding-1'})),
        ('duplicate_candidate', lambda d: d['candidate_rows'].append(deepcopy(d['candidate_rows'][0]))),
        ('duplicate_target', lambda d: d['target_rows'].append(deepcopy(d['target_rows'][0]))),
        ('missing_case_id', lambda d: d['study']['cases'][0].pop('case_id')),
        ('missing_request_id', lambda d: d['study']['final_requests'][0].pop('request_id')),
        ('missing_raw_finding_id', lambda d: d['raw']['bb']['parsed']['findings'][0].pop('id')),
        ('missing_candidate_finding_id', lambda d: d['candidate_rows'][0].pop('finding_id')),
        ('whitespace_request_id', lambda d: d['study']['final_requests'][0].update(request_id=' bb')),
        ('missing_source_input_id', lambda d: d['study']['cases'][0]['sources']['buggy'].pop('input_id')),
        ('missing_pair_fixed', lambda d: d['study']['cases'][0]['sources'].update(fixed=None)),
        ('candidate_unknown_request', lambda d: d['candidate_rows'][0].update(request_id='not-final')),
        ('candidate_missing_raw', lambda d: d['candidate_rows'][0].update(finding_id='not-present')),
        ('raw_identity_mismatch', lambda d: d['raw']['bb']['metadata'].update(request_id='other')),
        ('raw_not_mapping', lambda d: d['raw'].update(bb=[])),
        ('malformed_raw_finding', lambda d: d['raw']['bb']['parsed']['findings'].append([])),
        ('malformed_candidate', lambda d: d['candidate_rows'].append([])),
        ('malformed_target', lambda d: d['target_rows'].append([])),
        ('unknown_verdict', lambda d: d['candidate_rows'][0].update(verdict='true')),
        ('nonstr_verdict', lambda d: d['candidate_rows'][0].update(verdict=[])),
        ('blank_rationale', lambda d: d['candidate_rows'][0].update(rationale=' ')),
        ('labels_wrong_type', lambda d: d['candidate_rows'][0].update(labels='label-1')),
    ]
    for name, change in invalid:
        execute(name, 'Invalid identity/schema is explicitly rejected before aggregation.', mutate=change, error=ValueError)

    def cross_family(d):
        other = deepcopy(d['study']['cases'][0])
        other.update(case_id='case-2', project='project-2', split='development')
        other['sources'] = {'buggy': {'input_id': 'other-B'}, 'fixed': {'input_id': 'other-F'}}
        d['study']['cases'].append(other)
    execute('family_cross_split', 'A shared family cannot span development and validation.', mutate=cross_family, error=ValueError)
    execute('source_request_cross_split', 'A source input cannot span case/request splits.',
            mutate=lambda d: d['study']['final_requests'][0].update(split='development'), error=ValueError)
    execute('candidate_cross_split', 'Candidate metadata must match its final request.',
            mutate=lambda d: d['candidate_rows'][0].update(split='development'), error=ValueError)
    execute('target_cross_split', 'Target metadata must match its final request.',
            mutate=lambda d: d['target_rows'][0].update(split='development'), error=ValueError)
    execute('target_source_mismatch', 'Known case/source binding is checked rather than matched by text.',
            mutate=lambda d: d['target_rows'][0].update(version='fixed'), error=ValueError)

    def verify_mixed(result):
        p = precision(result)
        expect_equal([p[k] for k in ('T', 'F', 'U')], [1, 1, 1])
        expect_equal(p['adjudicated_precision'], subject.ratio(1, 2))
        expect_equal(p['precision_lower_bound'], subject.ratio(1, 3))
        expect_equal(p['precision_upper_bound'], subject.ratio(2, 3))
        expect_equal(p['adjudication_coverage'], subject.ratio(2, 3))
        expect_equal(precision(result, table='original_finding_precision')['T'], 2)
        expect_equal(precision(result, table='legacy_candidate_precision')['T'], 1)
        roots = [r for r in result['deduplicated_candidates'] if r['request_id'] == 'bb']
        expect_equal(len(roots), 3)
        expect_equal(len(next(r for r in roots if r['root_cause_group'] == 'root-one')['members']), 2)
    execute('component_split_mixed_truth_and_dedup',
            'One original T may have independent T/F/U components; repeated root counts once; side views retained.',
            mutate=install_components, verify=verify_mixed)

    def root_labels(d):
        d['candidate_rows'][0]['root_components'] = [row_component('one-root', U, labels=['x', 'y', 'z']),
                                                    row_component('one-root', U, labels=['w'])]
        d['candidate_rows'][1]['root_components'] = [row_component('one-root', U)]
    execute('multiple_labels_and_repeated_root_do_not_multiply',
            'Three component assertions and four labels still produce one request/root U unit, without inheriting T.',
            mutate=root_labels, verify=lambda r: expect_equal([precision(r)[k] for k in ('T', 'F', 'U')], [0, 0, 1]))
    execute('same_root_across_requests_stays_separate', 'The same root string in separate requests remains two units.',
            mutate=lambda d: d['candidate_rows'][2].update(root_cause_group='root-alpha'),
            verify=lambda r: expect_equal(r['audit']['deduplicated_component_count'], 2))

    component_invalid = [
        ('empty_components', []), ('null_components', None), ('component_not_mapping', [None]),
        ('component_missing_verdict', [{'root_cause_group': 'root', 'rationale': 'No inherited truth allowed.'}]),
        ('component_missing_rationale', [{'root_cause_group': 'root', 'verdict': T}]),
        ('component_missing_root', [{'verdict': T, 'rationale': 'Missing identity.'}]),
        ('duplicate_component_id', [row_component('root-a', T, component_id='component-1'),
                                    row_component('root-b', T, component_id='component-1')]),
    ]
    for name, components in component_invalid:
        execute(name, 'Explicit component identity and independent judgment are mandatory.',
                mutate=lambda d, comps=components: d['candidate_rows'][0].update(root_components=deepcopy(comps)), error=ValueError)

    def conflict(d):
        install_components(d)
        d['candidate_rows'][1]['root_components'][0]['verdict'] = F
    def verify_conflict(result):
        expect_equal(result['audit']['complete_without_conflicts'], False)
        expect_equal(result['audit']['conflict_count'], 1)
        group = next(r for r in result['deduplicated_candidates'] if r['root_cause_group'] == 'root-one')
        expect_equal(group['verdict'], U)
        expect_equal(group['observed_verdicts'], [F, T])
        expect_equal(group['conflict'], True)
    execute('component_verdict_conflict_recorded', 'Same request/root T versus F becomes explicit conflict + U, never arbitrary T/F.',
            mutate=conflict, verify=verify_conflict)
    execute('component_verdict_conflict_strict', 'Strict mode refuses conflicted roots with structured conflict details.',
            mutate=conflict, error=subject.AggregationConflict, on_conflict='raise')
    execute('legacy_root_conflict_recorded', 'Legacy-root conflict remains auditable even without explicit components.',
            mutate=lambda d: d['candidate_rows'][1].update(verdict=F),
            verify=lambda r: expect_equal([c['stream'] for c in r['conflicts']],
                                         ['root_components', 'legacy_original_root_groups']))
    execute('unreviewed_finding_stays_unknown', 'A missing candidate judgment is U with review_present=false.',
            mutate=lambda d: d['candidate_rows'].pop(1),
            verify=lambda r: expect_equal([precision(r)[k] for k in ('T', 'F', 'U')], [1, 0, 1]))
    for mode in ('missing_decision', 'explicit_unknown', 'failed_call', 'refused', 'incomplete', 'status_missing', 'raw_missing'):
        execute('fixed_unknown_' + mode, 'Unknown/unavailable/noncompleted outcomes do not become fixed negatives or TN.',
                mutate=lambda d, selected=mode: unknown_fixed(d, selected), verify=verify_unknown)

    support_invalid = [
        ('positive_target_no_support', lambda d: d['target_rows'][0].update(supporting_finding_ids=[])),
        ('negative_target_with_support', lambda d: d['target_rows'][0].update(reported=False)),
        ('target_missing_reported', lambda d: d['target_rows'][0].pop('reported')),
        ('target_nonbool_reported', lambda d: d['target_rows'][0].update(reported=0)),
        ('target_duplicate_support', lambda d: d['target_rows'][0].update(supporting_finding_ids=['finding-1', 'finding-1'])),
        ('target_missing_raw_support', lambda d: d['target_rows'][0].update(supporting_finding_ids=['not-present'])),
        ('target_malformed_support_identity', lambda d: d['target_rows'][0].update(supporting_finding_ids=[{}])),
        ('target_unknown_component', lambda d: d['target_rows'][0].update(
            supporting_root_components=[{'finding_id': 'finding-1', 'root_cause_group': 'not-present'}])),
    ]
    for name, change in support_invalid:
        execute(name, 'Target support is identity-checked and is never manufactured.', mutate=change, error=ValueError)

    def supported_component(d):
        install_components(d)
        d['target_rows'][0]['supporting_root_components'] = [{'finding_id': 'finding-1', 'root_cause_group': 'root-one'}]
    execute('target_component_binding', 'An explicit target may bind an actually supplied component without inferring any target truth.',
            mutate=supported_component, verify=lambda r: expect_equal(target(r)['buggy_reported'], True))

    def buggy_only(d):
        d['study']['cases'][0]['eligibility'] = 'verified_buggy_only'
        d['study']['cases'][0]['sources']['fixed'] = None
        d['target_rows'] = [r for r in d['target_rows'] if r['request_id'] in ('bb', 'bo')]
    def verify_buggy_only(result):
        expect_equal(summary(result)['planned_pairs'], 0)
        expect_equal(summary(result)['pair_success_rate_planned'], subject.ratio(0, 0))
        expect_equal(summary(result)['fix_target_false_alarm_rate_adjudicated'], subject.ratio(0, 0))
        expect_equal(target(result)['fixed_status'], 'source_not_available')
    execute('buggy_only_fixed_none', 'Explicit None source is valid for buggy-only; no synthetic fixed denominator.',
            mutate=buggy_only, verify=verify_buggy_only)

    def empty(d):
        d['study'] = {'cases': [], 'final_requests': []}
        d['raw'], d['candidate_rows'], d['target_rows'] = {}, [], []
    execute('zero_denominators_empty_study', 'Empty explicit input gives empty summaries; ratio(0,0) is null, never zero or NaN.',
            mutate=empty, verify=lambda r: (expect_equal(r['summaries'], []), expect_equal(r['candidate_precision'], []),
                                           expect_equal(subject.ratio(0, 0)['value'], None)))
    execute('zero_candidate_denominator_arm', 'An arm without findings has undefined precision and zero coverage denominator.',
            mutate=lambda d: (d['raw']['bo']['parsed'].update(findings=[]), d['candidate_rows'].pop(2)),
            verify=lambda r: expect_equal(precision(r, 'obligations')['adjudicated_precision'], subject.ratio(0, 0)))

    def nonfinal(d):
        d['raw']['attempt-extra'] = {'metadata': {'request_id': 'attempt-extra', 'phase': 'probe', 'arm': 'baseline',
            'status': 'service_error', 'latency_seconds': 2, 'usage': {'input_tokens': 3}},
            'parsed': {'status': 'incomplete', 'findings': [{'id': 'extra-finding'}]}}
    def verify_nonfinal(result):
        expect_equal(result['usage_including_probe_and_development']['probe/baseline']['calls'], 1)
        expect_equal(result['audit']['original_finding_count'], 3)
        expect_equal(len(result['target_rows']), 2)
    execute('nonfinal_attempt_cost_only', 'Explicit non-final attempts count in cost ledger, not final truth/candidate units.',
            mutate=nonfinal, verify=verify_nonfinal)
    execute('nonfinite_latency_rejected', 'NaN costs are rejected rather than emitted into a JSON metric.',
            mutate=lambda d: d['raw']['bb']['metadata'].update(latency_seconds=float('nan')), error=ValueError)

    serialized = [
        ('duplicate_serialized_raw_key', '{"bb": {}, "bb": {}}', False),
        ('duplicate_serialized_verdict', '{"candidate": {"verdict": "confirmed_true", "verdict": "unresolved"}}', False),
        ('serialized_nan_rejected', '{"usage": NaN}', False),
        ('serialized_infinity_rejected', '{"usage": Infinity}', False),
        ('valid_json_null_and_literal', '{"reported": null, "label": "NaN"}', True),
    ]
    for name, payload, accepted in serialized:
        record = {'name': name, 'synthetic_only': True, 'input': {'serialized_json': payload},
                  'expectation': 'Strict supplied-file parsing rejects duplicate keys and nonfinite constants; valid null/string preserved.'}
        try:
            parsed = subject.load_explicit_json(payload)
            expect_equal(accepted, True)
            expect_equal(parsed, {'reported': None, 'label': 'NaN'})
            record.update(passed=True, observed={'parsed': parsed})
        except ValueError as exc:
            record.update(passed=not accepted, observed={'error_type': type(exc).__name__, 'message': str(exc)})
        except Exception as exc:
            record.update(passed=False, observed={'error_type': type(exc).__name__, 'message': str(exc)})
        FIXTURES.append(record)

    # NaN occurs only in one deliberately invalid in-memory fixture; encode its
    # symbolic marker in evidence JSON so the fixture artifact stays strict JSON.
    def strict_json(value):
        if isinstance(value, float) and value != value:
            return {'invalid_float_fixture': 'NaN'}
        if isinstance(value, dict):
            return {k: strict_json(v) for k, v in value.items()}
        if isinstance(value, list):
            return [strict_json(v) for v in value]
        return value
    passed = sum(r['passed'] for r in FIXTURES)
    output = {'schema_version': 'root-component-fixtures.v1',
        'generated_at': datetime.now(timezone.utc).isoformat(), 'synthetic_only': True,
        'no_source_or_real_candidate_read': True,
        'module_sha256': hashlib.sha256((HERE / 'aggregate_root_components_v1.py').read_bytes()).hexdigest(),
        'reference': {'path': str(REFERENCE.relative_to(HERE.parents[4])),
                      'sha256': hashlib.sha256(REFERENCE.read_bytes()).hexdigest()},
        'fixtures': strict_json(FIXTURES), 'total': len(FIXTURES), 'passed': passed,
        'failed': len(FIXTURES) - passed, 'inputs_unchanged_in_every_fixture': True}
    if not args.check_only:
        with args.output.open('x') as handle:
            json.dump(output, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write('\n')
    print(json.dumps({'output': None if args.check_only else str(args.output), 'passed': passed, 'total': len(FIXTURES),
                      'failed_names': [r['name'] for r in FIXTURES if not r['passed']]}))
    if passed != len(FIXTURES):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
