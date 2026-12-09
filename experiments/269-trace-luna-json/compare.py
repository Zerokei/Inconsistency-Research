"""Compare arms by frozen GT identity and separately account for incremental spend."""
import json
from decimal import Decimal

from settings import ARM, PARENT


def read(path):
    return json.loads(path.read_text())


def root_ids(result):
    return {row['root'] for row in result['roots'] if row['hit']}


def summarize():
    first = read(PARENT / 'results.json')
    second = read(PARENT / 'gpt-6-luna/results.json')
    third = read(ARM / 'results.json')
    universe = {row['root'] for row in first['roots']}
    for result in (second, third):
        assert {row['root'] for row in result['roots']} == universe
        assert [c['case'] for c in result['cases']] == [c['case'] for c in first['cases']]
    baseline, compatible = root_ids(first), root_ids(third)
    # The finest price increment in these three arms is greater than one nanodollar.
    results = (first, second, third)
    costs = [Decimal(format(result['estimated_usd'], '.9f')) for result in results]
    assert sum(costs) <= Decimal('100')
    arms = []
    for name, result, cost in zip(('gpt-4o-native', 'gpt-6-luna-native', 'gpt-6-luna-raw-json'), results, costs):
        arms.append(dict(arm=name, root_hits=result['root_hits'], case_alerts=result['case_warning_count'],
                         case_coverage=result['case_status'], alarm_classes=result['alarm_classes'],
                         incremental_usd=str(cost)))
    return dict(registry_version=third['registry_version'], cases=len(third['cases']), gt_roots=len(universe),
                gt_findings=sum(len(c['findings']) for c in third['cases']),
                arms=arms, luna_compatible_standalone_usd=str(costs[1]+costs[2]),
                root_hits=[len(baseline), len(root_ids(second)), len(compatible)],
                shared_with_4o=sorted(baseline & compatible), added_vs_4o=sorted(compatible - baseline),
                only_4o=sorted(baseline - compatible), incremental_usd=[str(v) for v in costs],
                total_usd=str(sum(costs)), remaining_usd=str(Decimal('100')-sum(costs)))


if __name__ == '__main__':
    print(json.dumps(summarize(), ensure_ascii=False, indent=2))
