"""Verify the saved review and optionally show the evidence for one alert."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def verify(selected):
    manifest = json.loads((HERE / 'manifest.json').read_bytes())
    for name, expected in manifest['inputs'].items():
        assert sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    data = (HERE / 'decisions.json').read_bytes()
    assert sha256(data).hexdigest() == manifest['decisions_sha256']
    decisions = json.loads(data)
    baseline = HERE.parent / '344-dev10-full-retest'
    with gzip.open(baseline / 'alerts.jsonl.gz') as stream:
        rows = [json.loads(line) for line in stream]
    profile = manifest['profile']
    alerts = {row['alert_id']: row for row in rows if row['profile'] == profile}
    ids = [row['alert_id'] for row in decisions]
    assert len(ids) == len(set(ids)) == manifest['alerts'] and set(ids) == set(alerts)
    with gzip.open(baseline / 'runs.json.gz') as stream:
        run = json.load(stream)[profile]
    source_archive = next(name for name in manifest['inputs'] if name.endswith('/sources.json.gz'))
    with gzip.open(ROOT / source_archive) as stream:
        sources = json.load(stream)
    for unit in run['sources']:
        assert sha256(sources[unit['path']].encode()).hexdigest() == unit['sha256']
    assert run['implementation'] == manifest['implementation_sha256']
    assert run['config'] == manifest['config_sha256']

    statuses = Counter()
    categories = Counter()
    for row in decisions:
        alert = alerts[row['alert_id']]
        assert row['host'] == alert['entry']['host']
        assert row['signature'] == (alert['entry']['signature'] or '(fallback)')
        assert row['decision'] == alert['kind'] and row['family'] == alert['family']
        assert row['operation'] == alert['site'] and row['decision_sha256'] == alert['decision_sha256']
        assert row['baseline_gt'] == alert['verified_gt']
        assert row['evidence'] and row['reason'] and row['status'] in manifest['status']
        statuses[row['status']] += 1
        if row['status'] == 'fp':
            categories[row['category']] += 1
        evidence = []
        for ref in row['evidence']:
            name, line = ref.rsplit(':', 1)
            lines = sources[name].splitlines()
            assert 1 <= int(line) <= len(lines), (row['alert_id'], ref)
            evidence.append(f'{ref}   {lines[int(line)-1].strip()}')
        if row['alert_id'] == selected:
            print(f"{row['alert_id']}   {row['host']}.{row['signature']}   {row['family']} {row['decision']}")
            print(row['status'], row['reason'], *evidence, sep='\n')
    assert statuses == manifest['status'] and categories == manifest['fp_categories']
    if selected and selected not in alerts:
        raise ValueError(f'Unknown alert {selected}')
    print(f'{len(alerts)} alerts, {dict(statuses)}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--alert', help='entry/decision, for example 76/0')
    args = parser.parse_args()
    profile = json.loads((HERE / 'manifest.json').read_bytes())['profile']
    verify(f'{profile}/{args.alert}' if args.alert else None)
