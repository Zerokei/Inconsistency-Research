"""Compare saved metadata only; no inference, new adjudication or parent writes."""
from pathlib import Path
from collections import Counter
import argparse, hashlib, json, re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
RUNS = ROOT / 'experiments/09-authorization-obligations/runs'
OLD = RUNS / '20261022T143552Z-paired-pilot'
CLOSE = RUNS / '20261023T021245Z-adjudication-closeout'
inputs = {}

def read(path):
    inputs[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return json.loads(path.read_text())

def norm(value):
    match = re.fullmatch(r'([A-Za-z]+)[- ]?0*(\d+)', value)
    return match[1].lower() + str(int(match[2])) if match else value.lower()

registry = read(OLD / 'evaluation/study-registry.draft.v3.json')
validation = read(CLOSE / 'results/validation.metrics.final.v2.json')
development = read(OLD / 'results/development-primary.metrics.v2.json')
current = {(r['case_id'], r['arm']): r for r in validation['target_rows'] + development['target_rows']}
historical = {}
for model in ['claude-opus-4.7', 'gpt-codex-5.3', 'glm-5.1']:
    for rubric in ['lenient', 'strict']:
        value = read(ROOT / f'experiments/01-baseline/results/eval/{model}_{rubric}.json')
        historical[model + '/' + rubric] = {e['audit_id'].lower(): e for e in value['entries']}

case_rows = []
for case in registry['cases']:
    if case['cohort'] != 'primary':
        continue
    target = 'v1' if case['corpus'] == 'DeFiHackLabsCVEs' else norm(case['case_id'].rsplit('-', 1)[1])
    decisions = {}
    for cell, entries in historical.items():
        entry = entries.get(case['audit'].lower())
        hits = {norm(t['vuln_id']) for t in entry['tp']} if entry else set()
        misses = {norm(t['vuln_id']) for t in entry['fn']} if entry else set()
        assert not hits & misses
        decisions[cell] = 'hit' if target in hits else 'miss' if target in misses else 'target_not_mapped' if entry else 'missing_audit'
    case_rows.append(dict(case_id=case['case_id'], audit=case['audit'], split=case['split'],
                          joined_target_id=target, historical_saved_judge=decisions,
                          current_baseline=current[case['case_id'], 'baseline']['buggy_reported'],
                          current_framework=current[case['case_id'], 'obligations']['buggy_reported']))

tables = {}
for split in ['validation', 'development']:
    all_rows = [r for r in case_rows if r['split'] == split]
    joined = [r for r in all_rows if all(v in ['hit', 'miss'] for v in r['historical_saved_judge'].values())]
    tables[split] = dict(planned_targets=len(all_rows), nominal_join_targets=len(joined),
        unjoined_case_ids=[r['case_id'] for r in all_rows if r not in joined],
        historical={cell: dict(Counter(r['historical_saved_judge'][cell] for r in joined)) for cell in historical},
        current={arm: dict(Counter('hit' if r[arm] is True else 'miss' if r[arm] is False else 'unknown' for r in joined))
                 for arm in ['current_baseline', 'current_framework']})

assert tables['validation']['nominal_join_targets'] == 31
assert set(tables['validation']['unjoined_case_ids']) == {'olas-h2', 'yaxis-m13'}
assert all(r['current_baseline'] is r['current_framework'] for r in case_rows if r['split'] == 'validation')
assert len(case_rows) == 45
pilot = read(ROOT / 'experiments/02-astra-medium-pilot/results/eval/pilot_summary.json')
legacy_astra_navigation = []
for cid, filename, line, strict in [
    ('nftx-m15', 'Code4rena__2021-12-nftx.json', 110, True),
    ('stader-h1', 'Code4rena__2023-06-stader.json', 25, True),
    ('stader-m1', 'Code4rena__2023-06-stader.json', 38, False),
    ('liquidx-v1', 'DeFiHackLabsCVEs__eth@0x364f17a23ae4350319b7491224d10df5796190bc.json', 60, True),
]:
    source = ROOT / 'experiments/02-astra-medium-pilot/responses/eval' / filename
    read(source)
    legacy_astra_navigation.append(dict(case_id=cid, source=str(source.relative_to(ROOT)), line=line,
        legacy_lenient=True, legacy_strict=strict, current_framework=current[cid, 'obligations']['buggy_reported'],
        qualification='Existing anonymous report mapping and per-GT judgment inspected by assistant/formal_models; not rescored against09 exact target/source conditions.'))
result = dict(schema_version='historical-baseline-comparison.v1', source_sha256=inputs,
    method='Deterministic nominal join by case audit identity and normalized GT label. Existing judge decisions are preserved; no source-version equivalence or exact semantic identity is newly established.',
    case_rows=case_rows, nominal_join_tables=tables,
    development_target_differences=[r for r in case_rows if r['split'] == 'development' and r['current_baseline'] is not r['current_framework']],
    current_controlled_validation=validation['summaries'],
    old_astra_pilot_rows=[r for r in pilot['rows'] if r['model'] == 'gpt-6-astra-medium'],
    legacy_astra_case_navigation=legacy_astra_navigation,
    limitations=['Cross-experiment nominal joins are descriptive, not model/framework causal comparisons.',
                 'Historical FP means unmatched to finite GT, not source-refuted false report; current T/F/U precision cannot be subtracted from it.',
                 'Olas old GT is L1, not the current H2; yAxis old M3/M3-2 split differs from current M13 rule. Neither is silently relabelled or treated as a miss.',
                 'All31 nominal matches have not been re-adjudicated under the current exact target/source/environment standard; labels alone cannot prove equality.',
                 'No new detector, probe, judge or network call; old failures and current unknowns retained.'],
    conclusion='Current same-model/source comparison shows no known-target or repaired-target gain. Historical results do not establish an improvement attributable to the framework.')
parser = argparse.ArgumentParser()
parser.add_argument('--check', action='store_true', help='Read-only exact recomputation of saved comparison.')
args = parser.parse_args()
output = HERE / 'comparison.json'
if args.check:
    assert json.loads(output.read_text()) == result
else:
    with output.open('x') as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
print(json.dumps(dict(passed=True, mode='check' if args.check else 'create', primary_targets=len(case_rows), nominal_join_tables=tables), ensure_ascii=False))
