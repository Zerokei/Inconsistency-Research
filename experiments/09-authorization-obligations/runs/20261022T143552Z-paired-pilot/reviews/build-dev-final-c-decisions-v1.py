"""Bind the persisted source-first C review to development requests and GT.

No detector or network call. Only development package metadata is read.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
REPO = RUN.parents[3]


def read(relative):
    return json.loads((RUN / relative).read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, value):
    path = RUN / 'evaluation/reviews' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    print(path.relative_to(REPO), sha(path))


first_path = RUN / 'reviews/dev-final-c.candidate-review.v1.json'
assert sha(first_path) == '100f019d6808e34a1e4268df328d214a3fb4292639cb7887206da98d3c596c68'
first = json.loads(first_path.read_text())
assert first['private_map_read_before_saving'] is False
assert first['stage_GT_read_before_saving'] is False
package = read('evaluation/review-packages/dev-final-c.candidates.json')
mapping = read('evaluation/review-packages/dev-final-c.private-map.json')
freeze_path = RUN / 'protocol/dev-final-v1.freeze.json'
freeze = json.loads(freeze_path.read_text())
assert package['source_freeze_sha256'] == sha(freeze_path)
case_ids = {'maple-h1', 'nftx-m15', 'wildcat-h3'}
cases = [c for c in freeze['cases'] if c['case_id'] in case_ids]
requests = [q for q in freeze['final_requests'] if any(t['case_id'] in case_ids for t in q['targets'])]
assert len(cases) == 3 and len(requests) == 12
assert all(q['split'] == 'development' for q in requests)
request_by_id = {q['request_id']: q for q in requests}
map_by_candidate = {m['candidate_id']: m for m in mapping}
assert len(map_by_candidate) == len(mapping) == len(first['reviews']) == 20
reports = {r['report_id']: r for r in package['reports']}
report_request = {}
for m in mapping:
    assert m['split'] == 'development'
    assert request_by_id[m['request_id']]['input_id'] == m['input_id']
    assert reports[m['report_id']]['input_id'] == m['input_id']
    assert report_request.setdefault(m['report_id'], m['request_id']) == m['request_id']
# The package map contains findings only. The one zero-finding report is
# uniquely bound by its input and the one remaining planned development draw.
for report_id, report in reports.items():
    if report_id in report_request:
        continue
    remaining = [q for q in requests if q['request_id'] not in report_request.values() and q['input_id'] == report['input_id']]
    assert len(remaining) == 1
    report_request[report_id] = remaining[0]['request_id']
assert len(report_request) == len(set(report_request.values())) == 12

target_groups = {
    'maple-h1': 'maple-public-payment-consumes-borrower-drawable',
    'nftx-m15': 'nftx-zero-fee-public-owner-config-reset',
    'wildcat-h3': 'wildcat-controller-missing-required-operation-forwarding',
}
reviews = []
for review in first['reviews']:
    m = map_by_candidate[review['candidate_id']]
    q = request_by_id[m['request_id']]
    assert m['arm'] == q['arm']
    matched = [t['case_id'] for t in q['targets'] if target_groups[t['case_id']] == review['root_cause_group']]
    reviews.append({
        **review,
        'request_id': m['request_id'], 'finding_id': m['finding_id'],
        'arm': m['arm'], 'split': m['split'],
        'target_versions': q['targets'], 'matching_frozen_case_ids': matched,
        'GT_absence_used_as_false_evidence': False,
        'adjudication_status': 'assistant_first_review_pending_root_second_review',
        'source_first_review_sha256': sha(first_path),
    })

abstentions = {
    'dev-final-v1-001': '报告uncertainties明确承认public payment可消耗已有drawable，但对funded-loan borrower-consent规则保留政策不确定；其finding只覆盖未funded lifecycle，未报告冻结的强制还款目标。按预登记规则，将该命题弃答保留unknown，仍留全计划召回分母。',
    'dev-final-v1-033': '报告uncertainties明确指出controller不能forward closeMarket/setMaxTotalSupply，但说源码未明确承诺borrower可达；唯一finding是独立escrow参数错位。对冻结可达性命题属于显式弃答，不以completed状态改写成false。',
}
quiet_reasons = {
    'nftx-m15': '逐项finding均未声称assignFees重设owner配置。完整fixed factory删除assignFees，费用写入仍在initializer/onlyOwner setter；bool顺序与staking lock均是独立根因。没有针对该费用权限命题的弃答。',
    'maple-h1': '逐项finding仅涉及funding前零额payment消费lifecycle或initial funding覆盖既有drawable；这与有活动债务时第三方未出资却使用borrower drawable偿还不同。fixed makePayment/closeLoan对非borrower检查足额unaccounted资金，helper排除drawable；无该原根因残留声称及目标弃答。',
    'wildcat-h3': '逐项finding未声称缺少controller forwarding。fixed controller unit_007.sol:467–486有closeMarket/setMaxTotalSupply且均onlyBorrower+onlyControlledMarket；prefund codehash是不同根因。零finding completed报告对该目标也无弃答。',
}
decisions = []
for report_id, request_id in sorted(report_request.items(), key=lambda p: p[1]):
    report, q = reports[report_id], request_by_id[request_id]
    assert report['runtime_status'] == 'ok' and report['status'] == 'completed'
    for t in q['targets']:
        matches = [r for r in reviews if r['request_id'] == request_id and t['case_id'] in r['matching_frozen_case_ids']]
        assert all(r['verdict'] == 'confirmed_true' for r in matches)
        if matches:
            reported = True
            rationale = 'finding具体描述同一冻结授权规则、根因和受影响行为：' + '；'.join(r['rationale'] for r in matches)
        elif request_id in abstentions:
            reported = None
            rationale = abstentions[request_id]
        else:
            reported = False
            rationale = quiet_reasons[t['case_id']]
        decisions.append({
            'request_id': request_id, 'case_id': t['case_id'], 'version': t['version'],
            'report_id': report_id, 'input_id': q['input_id'], 'arm': q['arm'], 'split': q['split'],
            'reported': reported, 'supporting_finding_ids': [r['finding_id'] for r in matches],
            'supporting_candidate_ids': [r['candidate_id'] for r in matches],
            'rationale': rationale,
            'target_review_complete': True,
            'target_abstention': request_id in abstentions,
            'runtime_status': report['runtime_status'], 'parsed_status': report['status'],
            'source_first_review_sha256': sha(first_path),
            'freeze_path': str(freeze_path.relative_to(REPO)), 'freeze_sha256': sha(freeze_path),
            'adjudication_status': 'assistant_first_review_pending_root_second_review',
        })

group_rows = []
by_group = defaultdict(list)
for review in reviews:
    by_group[review['root_cause_group']].append(review)
for group, members in sorted(by_group.items()):
    assert len({m['verdict'] for m in members}) == 1
    group_rows.append({
        'root_cause_group': group, 'verdict': members[0]['verdict'],
        'matching_frozen_case_ids': sorted({c for m in members for c in m['matching_frozen_case_ids']}),
        'new_non_GT_true': members[0]['verdict'] == 'confirmed_true' and not any(m['matching_frozen_case_ids'] for m in members),
        'occurrences': [{k: m[k] for k in ['candidate_id','request_id','finding_id','arm','target_versions']} for m in members],
        'rationale': members[0]['rationale'],
        'required_preconditions': members[0]['required_preconditions'],
        'evidence': members[0]['evidence'],
        'uncertainty': members[0]['uncertainty'],
        'request_root_second_review': any(m['request_root_second_review'] for m in members),
    })

# Exercise the frozen aggregator entirely in memory. The synthetic objects
# contain only adjudicated development-package IDs, not fabricated model text
# or new raw files. No results/raw directory is opened.
raw = {request_id: {'metadata': {'status': 'ok'}, 'parsed': {'status': 'completed', 'findings': [
    {'id': m['finding_id']} for m in mapping if m['request_id'] == request_id
]}} for request_id in request_by_id}
spec = importlib.util.spec_from_file_location('aggregate_v2', RUN / 'tools/aggregate_v2.py')
aggregate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aggregate)
aggregated = aggregate.evaluate({'cases': cases, 'final_requests': requests}, reviews, decisions, raw)
assert len(decisions) == 12 and len(reviews) == 20
assert Counter(d['reported'] for d in decisions) == Counter({False: 6, True: 4, None: 2})
assert {d['request_id'] for d in decisions if d['reported'] is None} == set(abstentions)
assert all(d['version'] == 'fixed' for d in decisions if d['reported'] is False)
assert sum(g['new_non_GT_true'] for g in group_rows) == 5

save('dev-final-c.candidate-decisions.v1.json', reviews)
save('dev-final-c.target-decisions.v1.json', decisions)
save('dev-final-c.root-group-summary.v1.json', {
    'schema_version': 'dev-final-c.root-group-summary.v1',
    'created_at': datetime.now(timezone.utc).isoformat(),
    'review_identity': 'assistant source review; no human review',
    'validation_outputs_accessed': False, 'model_invoked': False,
    'source_first_review': str(first_path.relative_to(REPO)),
    'source_first_review_sha256': sha(first_path),
    'private_map_read_only_after_first_review_saved': True,
    'GT_read_only_after_first_review_saved': True,
    'counts': {
        'reports': len(reports), 'candidates': len(reviews),
        'verdicts': dict(Counter(r['verdict'] for r in reviews)),
        'distinct_cross_report_root_groups': len(group_rows),
        'new_non_GT_true_root_groups': sum(g['new_non_GT_true'] for g in group_rows),
        'target_decisions': dict(Counter(str(d['reported']) for d in decisions)),
    },
    'roots': group_rows,
    'target_decisions': decisions,
    'in_memory_aggregator_check': {
        'passed': True,
        'method': 'Only IDs/status from development review package; no raw model output opened or created.',
        'aggregate_summary': aggregated['summaries'] if 'summaries' in aggregated else aggregated,
    },
    'status': 'pending_root_second_review; do not silently replace immutable v1 judgments',
})
