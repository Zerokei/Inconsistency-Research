"""Aggregate explicitly supplied evaluation data, with independent root components.

This module never opens source code, discovers requests, reads a raw directory,
calls a model, or decides whether a finding is true. The caller supplies study,
raw, candidate_rows and target_rows. Targets and formulas follow aggregate_v2.py.

Candidate schema: each original (request_id, finding_id) has verdict/rationale.
Optional root_components is a NONEMPTY list of records with root_cause_group,
verdict, rationale and optional component_id/labels. A component never inherits
the original finding's truth. Without components, the legacy finding/root is the
single unit. Labels never generate units. Root deduplication is per request.

Conflicts are recorded and conservatively unresolved by default; the audit is
then incomplete. on_conflict='raise' rejects them. Original finding and legacy
root-group tables remain available beside the component-based primary table.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

ARMS = ('baseline', 'obligations')
VERDICTS = frozenset(('confirmed_true', 'confirmed_false', 'unresolved'))
VERSIONS = ('buggy', 'fixed')
REFERENCE = '20261023T005540Z-validation-supplement/tools/aggregate_v2.py'


class AggregationConflict(ValueError):
    def __init__(self, conflicts):
        self.conflicts = deepcopy(conflicts)
        super().__init__(f'{len(conflicts)} conflicting root groups; explicit reconciliation required')


def ratio(numerator, denominator):
    return {'numerator': numerator, 'denominator': denominator,
            'value': numerator / denominator if denominator else None}


def load_explicit_json(serialized):
    """Parse one supplied JSON payload, rejecting duplicate keys/NaN/Infinity."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'Duplicate JSON object key: {key}')
            result[key] = value
        return result

    def invalid_constant(token):
        raise ValueError(f'Nonfinite JSON numeric constant: {token}')

    return json.loads(serialized, object_pairs_hook=unique_object, parse_constant=invalid_constant)


def _identifier(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{label} requires a nonempty string identifier')
    # Do not silently repair identifiers by stripping them.
    if value != value.strip():
        raise ValueError(f'{label} identifier has surrounding whitespace')
    return value


def _judgment(row, label):
    if not isinstance(row.get('verdict'), str) or row['verdict'] not in VERDICTS:
        raise ValueError(f'{label} has missing or unknown verdict')
    if not isinstance(row.get('rationale'), str) or not row['rationale'].strip():
        raise ValueError(f'{label} requires rationale')


def _labels(row):
    labels = row.get('labels', [])
    if not isinstance(labels, list) or any(not isinstance(x, str) for x in labels):
        raise ValueError('labels must be a list of strings; they are annotations, not units')
    return list(labels)


def _check_optional_identity(row, request, label):
    for field in ('input_id', 'arm', 'split'):
        if field in row and row[field] != request[field]:
            raise ValueError(f'{label} {field} differs from final request')


def _precision(rows, requests):
    result = []
    for split in sorted({r['split'] for r in requests.values()}):
        for arm in ARMS:
            counts = Counter(r['verdict'] for r in rows if r['split'] == split and r['arm'] == arm)
            t, f, u = (counts[v] for v in ('confirmed_true', 'confirmed_false', 'unresolved'))
            result.append({'split': split, 'arm': arm, 'T': t, 'F': f, 'U': u,
                'adjudicated_precision': ratio(t, t + f),
                'adjudication_coverage': ratio(t + f, t + f + u),
                'precision_lower_bound': ratio(t, t + f + u),
                'precision_upper_bound': ratio(t + u, t + f + u)})
    return result


def _group_rows(assertions, requests, stream):
    groups = defaultdict(list)
    for row in assertions:
        groups[(row['request_id'], row['root_cause_group'])].append(row)
    result, conflicts = [], []
    for (request_id, root), members in sorted(groups.items()):
        values = sorted({m['verdict'] for m in members})
        conflict = len(values) > 1
        request = requests[request_id]
        row = {'request_id': request_id, 'input_id': request['input_id'],
               'arm': request['arm'], 'split': request['split'],
               'root_cause_group': root, 'verdict': 'unresolved' if conflict else values[0],
               'conflict': conflict, 'observed_verdicts': values, 'members': deepcopy(members)}
        result.append(row)
        if conflict:
            conflicts.append({'stream': stream, 'request_id': request_id,
                'root_cause_group': root, 'observed_verdicts': values,
                'effective_verdict': 'unresolved',
                'members': [{'finding_id': m['finding_id'],
                             'component_id': m.get('component_id'), 'verdict': m['verdict']}
                            for m in members]})
    return result, conflicts


def evaluate(study, raw, candidate_rows, target_rows, *, on_conflict='record'):
    """Pure data evaluation. Inputs are not mutated; conflicts are never selected.

    raw is an explicit mapping request_id -> {metadata, parsed}; it may include
    non-final attempts for the legacy cost ledger. Candidate/target rows must
    reference final requests. No inference is made from text or classifications.
    """
    if on_conflict not in ('record', 'raise'):
        raise ValueError('on_conflict must be record or raise')
    if not isinstance(study, dict) or not isinstance(raw, dict):
        raise ValueError('study and raw must be mappings')
    if not isinstance(candidate_rows, list) or not isinstance(target_rows, list):
        raise ValueError('candidate_rows and target_rows must be lists')
    cases, final_requests = study.get('cases'), study.get('final_requests')
    if not isinstance(cases, list) or not isinstance(final_requests, list):
        raise ValueError('study cases and final_requests must be explicit lists')
    case_index, requests, request_index = {}, {}, {}
    family_splits, input_splits = defaultdict(set), defaultdict(set)
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError('Each study case must be a mapping')
        case_id = _identifier(case.get('case_id'), 'case_id')
        if case_id in case_index:
            raise ValueError('Duplicate case identifiers')
        for field in ('family', 'split', 'project', 'eligibility'):
            _identifier(case.get(field), f'case {field}')
        case_index[case_id] = case
        family_splits[case['family']].add(case['split'])
        sources = case.get('sources', {})
        if not isinstance(sources, dict):
            raise ValueError('Case sources must be a mapping')
        if case['eligibility'] == 'verified_pair' and not all(sources.get(v) for v in VERSIONS):
            raise ValueError('Verified pair requires both source versions')
        for source in sources.values():
            if source:
                if not isinstance(source, dict):
                    raise ValueError('Each nonempty source must be a mapping')
                source_id = _identifier(source.get('input_id'), 'source input_id')
                input_splits[source_id].add(case['split'])
    if any(len(v) > 1 for v in family_splits.values()):
        raise ValueError('A project family crosses development/validation boundaries')
    for request in final_requests:
        if not isinstance(request, dict):
            raise ValueError('Each final request must be a mapping')
        request_id = _identifier(request.get('request_id'), 'request_id')
        _identifier(request.get('input_id'), 'request input_id')
        _identifier(request.get('split'), 'request split')
        if request_id in requests:
            raise ValueError(f'Duplicate final request identifier: {request_id}')
        if not isinstance(request.get('arm'), str) or request['arm'] not in ARMS:
            raise ValueError('Unknown final-request arm')
        key = (request['input_id'], request['arm'])
        if key in request_index:
            raise ValueError(f'Multiple final draws for input and arm: {key}')
        requests[request_id] = request
        request_index[key] = request_id
        input_splits[request['input_id']].add(request['split'])
    if any(len(v) > 1 for v in input_splits.values()):
        raise ValueError('A source input crosses case/request development/validation boundaries')

    finding_index = {}
    for request_id, artifact in raw.items():
        _identifier(request_id, 'raw request_id')
        if not isinstance(artifact, dict):
            raise ValueError('Each raw artifact must be a mapping')
        metadata, parsed = artifact.get('metadata', {}), artifact.get('parsed', {})
        if not isinstance(metadata, dict) or not isinstance(parsed, dict):
            raise ValueError('Raw metadata and parsed objects must be mappings')
        if 'request_id' in metadata and metadata['request_id'] != request_id:
            raise ValueError('Raw key differs from metadata request_id')
        if request_id in requests:
            _check_optional_identity(metadata, requests[request_id], 'raw metadata')
        findings = parsed.get('findings', [])
        if not isinstance(findings, list):
            raise ValueError('Parsed findings must be a list')
        for finding in findings:
            if not isinstance(finding, dict):
                raise ValueError('Each raw finding must be a mapping')
            finding_id = _identifier(finding.get('id'), 'raw finding_id')
            key = (request_id, finding_id)
            if key in finding_index:
                raise ValueError(f'Duplicate raw finding identity: {key}')
            finding_index[key] = finding

    judgments, components_by_finding = {}, {}
    for row in candidate_rows:
        if not isinstance(row, dict):
            raise ValueError('Each candidate row must be a mapping')
        request_id = _identifier(row.get('request_id'), 'candidate request_id')
        finding_id = _identifier(row.get('finding_id'), 'candidate finding_id')
        if request_id not in requests:
            raise ValueError('Candidate references non-final request')
        _check_optional_identity(row, requests[request_id], 'candidate')
        key = (request_id, finding_id)
        if key in judgments:
            raise ValueError(f'Multiple final candidate verdicts: {key}')
        if key not in finding_index:
            raise ValueError(f'Verdict refers to missing raw candidate: {key}')
        _judgment(row, 'Candidate')
        _labels(row)
        group = row.get('root_cause_group')
        if group is not None and not isinstance(group, str):
            raise ValueError('Root-cause group must be a string or absent')
        group = group.strip() if isinstance(group, str) else ''
        judgments[key] = {**deepcopy(row), 'root_cause_group': group or finding_id}
        if 'root_components' in row:
            comps = row['root_components']
            if not isinstance(comps, list) or not comps:
                raise ValueError('Explicit root_components must be a nonempty list')
            component_ids, normalized = set(), []
            for position, component in enumerate(comps):
                if not isinstance(component, dict):
                    raise ValueError('Each root component must be a mapping')
                root = _identifier(component.get('root_cause_group'), 'component root_cause_group')
                _judgment(component, 'Component')  # Never inherit finding truth.
                _labels(component)
                component_id = component.get('component_id')
                if component_id is not None:
                    _identifier(component_id, 'component_id')
                    if component_id in component_ids:
                        raise ValueError('Duplicate component identifier inside one finding')
                    component_ids.add(component_id)
                normalized.append({**deepcopy(component), 'root_cause_group': root,
                    'component_id': component_id, 'source_component_position': position,
                    'component_origin': 'explicit_root_component'})
            components_by_finding[key] = normalized
        else:
            components_by_finding[key] = [{
                'root_cause_group': group or finding_id, 'verdict': row['verdict'],
                'rationale': row['rationale'], 'labels': _labels(row), 'component_id': None,
                'component_origin': 'legacy_finding_fallback'}]

    decisions = {}
    for row in target_rows:
        if not isinstance(row, dict):
            raise ValueError('Each target row must be a mapping')
        request_id = _identifier(row.get('request_id'), 'target request_id')
        case_id = _identifier(row.get('case_id'), 'target case_id')
        if request_id not in requests or case_id not in case_index:
            raise ValueError('Target references unknown case or non-final request')
        request, case = requests[request_id], case_index[case_id]
        _check_optional_identity(row, request, 'target')
        if request['split'] != case['split']:
            raise ValueError('Target request/case cross split')
        versions = [v for v in VERSIONS if (case.get('sources', {}).get(v) or {}).get('input_id') == request['input_id']]
        if not versions or ('version' in row and row['version'] not in versions):
            raise ValueError('Target request input differs from case source/version')
        if len(versions) > 1 and row.get('version') not in versions:
            raise ValueError('Ambiguous target source version requires explicit version')
        key = (request_id, case_id)
        if key in decisions:
            raise ValueError(f'Multiple target decisions: {key}')
        reported = row.get('reported')
        if 'reported' not in row or (reported is not None and not isinstance(reported, bool)):
            raise ValueError('Target decision must be true/false/unknown')
        if not isinstance(row.get('rationale'), str) or not row['rationale'].strip():
            raise ValueError('Target decision requires rationale')
        support = row.get('supporting_finding_ids', [])
        if not isinstance(support, list):
            raise ValueError('Target supporting identities must be a distinct list')
        for finding_id in support:
            _identifier(finding_id, 'supporting finding_id')
        if len(set(support)) != len(support):
            raise ValueError('Target supporting identities must be a distinct list')
        if any((request_id, finding_id) not in finding_index for finding_id in support):
            raise ValueError('Target support refers to missing raw candidate')
        if reported is True and not support:
            raise ValueError('Positive target decision requires actual candidate evidence')
        if reported is False and support:
            raise ValueError('Negative target decision cannot cite matching candidates')
        component_support = row.get('supporting_root_components', [])
        if not isinstance(component_support, list):
            raise ValueError('Target component support must be a list')
        seen_support = set()
        for ref in component_support:
            if not isinstance(ref, dict):
                raise ValueError('Each target component support must be a mapping')
            finding_id = _identifier(ref.get('finding_id'), 'component support finding_id')
            root = _identifier(ref.get('root_cause_group'), 'component support root_cause_group')
            if (finding_id, root) in seen_support:
                raise ValueError('Duplicate target component support identity')
            seen_support.add((finding_id, root))
            if finding_id not in support or not any(c['root_cause_group'] == root
                    for c in components_by_finding.get((request_id, finding_id), [])):
                raise ValueError('Target component support refers to missing reviewed component')
        decisions[key] = deepcopy(row)

    def target_state(case, version, arm):
        source = case.get('sources', {}).get(version)
        if not source:
            return None, None, 'source_not_available'
        request_id = request_index.get((source['input_id'], arm))
        artifact = raw.get(request_id, {})
        metadata = artifact.get('metadata', {})
        if metadata.get('status') != 'ok':
            return None, request_id, metadata.get('status') or 'not_run'
        parsed_status = artifact.get('parsed', {}).get('status')
        if parsed_status != 'completed':
            return None, request_id, parsed_status or 'parsed_status_missing'
        decision = decisions.get((request_id, case['case_id']))
        if decision is None:
            return None, request_id, 'not_adjudicated'
        return decision['reported'], request_id, 'adjudicated' if decision['reported'] is not None else 'unresolved'

    table = []
    for case in cases:
        if case['eligibility'] not in ('verified_pair', 'verified_buggy_only'):
            continue
        for arm in ARMS:
            buggy, buggy_request, buggy_status = target_state(case, 'buggy', arm)
            fixed, fixed_request, fixed_status = target_state(case, 'fixed', arm)
            pair = case['eligibility'] == 'verified_pair'
            if pair and buggy is not None and fixed is not None:
                combination = {(True, False): 'pair_correct', (True, True): 'bug_found_fix_false_alarm',
                    (False, False): 'bug_missed_fix_quiet', (False, True): 'both_wrong'}[(buggy, fixed)]
            else:
                combination = 'pair_unknown_or_incomplete' if pair else 'buggy_only'
            table.append({'case_id': case['case_id'], 'project': case['project'], 'family': case['family'],
                'split': case['split'], 'eligibility': case['eligibility'], 'arm': arm,
                'buggy_reported': buggy, 'fixed_reported': fixed, 'buggy_request': buggy_request,
                'fixed_request': fixed_request, 'buggy_status': buggy_status, 'fixed_status': fixed_status,
                'combination': combination})
    summaries = []
    for split in sorted({r['split'] for r in table}):
        for arm in ARMS:
            rows = [r for r in table if r['split'] == split and r['arm'] == arm]
            pairs = [r for r in rows if r['eligibility'] == 'verified_pair']
            fixed = [r for r in pairs if r['fixed_reported'] is not None]
            decided = [r for r in pairs if r['buggy_reported'] is not None and r['fixed_reported'] is not None]
            summaries.append({'split': split, 'arm': arm, 'projects': len({r['project'] for r in rows}),
                'families': len({r['family'] for r in rows}), 'planned_targets': len(rows), 'planned_pairs': len(pairs),
                'combinations': dict(Counter(r['combination'] for r in rows)),
                'buggy_known_target_recall_planned': ratio(sum(r['buggy_reported'] is True for r in rows), len(rows)),
                'buggy_target_adjudication_coverage': ratio(sum(r['buggy_reported'] is not None for r in rows), len(rows)),
                'fix_target_false_alarm_rate_adjudicated': ratio(sum(r['fixed_reported'] is True for r in fixed), len(fixed)),
                'fix_target_adjudication_coverage': ratio(len(fixed), len(pairs)),
                'pair_success_rate_planned': ratio(sum(r['combination'] == 'pair_correct' for r in pairs), len(pairs)),
                'pair_adjudication_coverage': ratio(len(decided), len(pairs))})

    originals, component_assertions, legacy_assertions = [], [], []
    for request_id, request in requests.items():
        for finding in raw.get(request_id, {}).get('parsed', {}).get('findings', []):
            key = (request_id, finding['id'])
            review = judgments.get(key)
            verdict = review['verdict'] if review else 'unresolved'
            original = {'request_id': request_id, 'input_id': request['input_id'], 'finding_id': finding['id'],
                'arm': request['arm'], 'split': request['split'], 'verdict': verdict,
                'rationale': review['rationale'] if review else 'No explicit candidate judgment supplied',
                'review_present': review is not None, 'labels': _labels(review or {}),
                'root_cause_group': review['root_cause_group'] if review else finding['id']}
            originals.append(original)
            legacy_assertions.append({**original, 'component_origin': 'original_finding_view'})
            components = components_by_finding.get(key, [{
                'root_cause_group': finding['id'], 'verdict': 'unresolved',
                'rationale': 'No explicit candidate judgment supplied', 'component_id': None,
                'component_origin': 'unreviewed_finding_fallback'}])
            for component in components:
                component_assertions.append({**deepcopy(component), 'request_id': request_id,
                    'finding_id': finding['id'], 'review_present': review is not None})
    components, component_conflicts = _group_rows(component_assertions, requests, 'root_components')
    legacy, legacy_conflicts = _group_rows(legacy_assertions, requests, 'legacy_original_root_groups')
    conflicts = component_conflicts + legacy_conflicts
    if conflicts and on_conflict == 'raise':
        raise AggregationConflict(conflicts)

    by_case, differences = defaultdict(dict), []
    for row in table:
        by_case[row['case_id']][row['arm']] = row
    for case_id, arms in by_case.items():
        baseline, obligations = arms['baseline'], arms['obligations']
        differences.append({'case_id': case_id, 'project': baseline['project'], 'family': baseline['family'],
            'split': baseline['split'], 'baseline_buggy': baseline['buggy_reported'],
            'obligations_buggy': obligations['buggy_reported'], 'baseline_fixed': baseline['fixed_reported'],
            'obligations_fixed': obligations['fixed_reported'],
            'buggy_delta_when_decided': int(obligations['buggy_reported']) - int(baseline['buggy_reported'])
                if obligations['buggy_reported'] is not None and baseline['buggy_reported'] is not None else None,
            'fix_false_alarm_delta_when_decided': int(obligations['fixed_reported']) - int(baseline['fixed_reported'])
                if obligations['fixed_reported'] is not None and baseline['fixed_reported'] is not None else None})
    costs = defaultdict(lambda: {'calls': 0, 'statuses': Counter(), 'latency_seconds_sum': 0, 'usage': Counter()})
    for artifact in raw.values():
        metadata = artifact.get('metadata', {})
        phase, arm, status = (metadata.get(k, 'unknown') for k in ('phase', 'arm', 'status'))
        if not all(isinstance(v, str) and v for v in (phase, arm, status)):
            raise ValueError('Cost phase, arm and status must be nonempty strings when supplied')
        cost = costs[phase + '/' + arm]
        cost['calls'] += 1
        cost['statuses'][status] += 1
        latency = metadata.get('latency_seconds', 0)
        if not isinstance(latency, (int, float)) or isinstance(latency, bool) or not math.isfinite(latency) or latency < 0:
            raise ValueError('Latency must be finite and nonnegative')
        cost['latency_seconds_sum'] += latency
        supplied_usage = metadata.get('usage', {})
        if not isinstance(supplied_usage, dict):
            raise ValueError('Cost usage must be a mapping when supplied')
        usage = {k: v for k, v in supplied_usage.items()
                 if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)}
        cost['usage'].update(usage)
    return {'schema_version': 'root-component-aggregate.v1', 'formula_reference': REFERENCE,
        'summaries': summaries, 'target_rows': table,
        'candidate_precision': _precision(components, requests),
        'deduplicated_candidates': components, 'root_component_assertions': component_assertions,
        'original_findings': originals, 'original_finding_precision': _precision(originals, requests),
        'legacy_deduplicated_candidates': legacy, 'legacy_candidate_precision': _precision(legacy, requests),
        'paired_differences': differences, 'usage_including_probe_and_development': dict(costs),
        'conflicts': conflicts,
        'audit': {'complete_without_conflicts': not conflicts, 'conflict_count': len(conflicts),
            'original_finding_count': len(originals), 'component_assertion_count': len(component_assertions),
            'deduplicated_component_count': len(components), 'labels_do_not_add_units': True,
            'candidate_truths_and_target_truths_are_only_supplied_not_inferred': True},
        'limitations': ['Retrospective project-family split; not an unseen benchmark.',
            'Fix false-alarm rates concern verified repaired target claims, not global project safety.',
            'Unknowns remain unknown; absent GT never implies false positive.',
            'Conflicting groups are U and audit-incomplete until explicitly reconciled.',
            'Original finding and legacy-root side tables preserve alternative unit counts.',
            'Latency sum is aggregate call time, not elapsed wall time; subscription dollar cost is unknown.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('study', 'raw', 'candidates', 'targets', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--on-conflict', choices=('record', 'raise'), default='record')
    args = parser.parse_args()
    paths = {name: getattr(args, name) for name in ('study', 'raw', 'candidates', 'targets')}
    # Hash the exact bytes parsed, rather than reopening potentially changed files.
    input_bytes = {name: path.read_bytes() for name, path in paths.items()}
    loaded = {name: load_explicit_json(value) for name, value in input_bytes.items()}
    result = evaluate(loaded['study'], loaded['raw'], loaded['candidates'], loaded['targets'], on_conflict=args.on_conflict)
    result['source_hashes'] = {name: {'path': str(path), 'sha256': hashlib.sha256(input_bytes[name]).hexdigest()}
                               for name, path in paths.items()}
    result['generated_at'] = datetime.now(timezone.utc).isoformat()
    with args.output.open('x') as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write('\n')
    print(json.dumps({'output': str(args.output), 'targets': len(result['target_rows']),
        'component_groups': len(result['deduplicated_candidates']), 'audit': result['audit']}))


if __name__ == '__main__':
    main()
