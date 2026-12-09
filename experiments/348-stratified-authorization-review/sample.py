"""Select one frozen alert per nonempty project and decision stratum."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / '347-cross-project-quota-review'
sys.path.insert(0, str(PREV))
from inventory import BASE, DEV, ROOT, canonical, digest, profile_table, read, source, write

SEED = '348-project-decision-v1'
MAY = 'formal-c4-maia-2023-05--1'
SEPTEMBER = 'formal-c4-maia-2023-09--1'


def inputs():
    manifest = read(PREV / 'manifest.json')
    for folder, key in ((BASE, 'baseline_artifacts_sha256'), (DEV, 'panel_artifacts_sha256')):
        assert digest((folder / 'artifacts.json').read_bytes()) == manifest[key]
    for folder, names in ((BASE, ['results.json', 'alerts.jsonl.gz']), (DEV, ['runs.json.gz']),
                          (PREV, ['additional-runs.json.gz', 'decisions.json'])):
        hashes = read(folder / 'artifacts.json')
        for name in names:
            assert digest((folder / name).read_bytes()) == hashes[name]
    previous = read(DEV / 'runs.json.gz')
    additional = read(PREV / 'additional-runs.json.gz')
    assert previous.keys().isdisjoint(additional)
    return manifest, previous | additional


def sample(runs):
    projects = {r['profile']: r['project'] for r in read(BASE / 'results.json')['ranking']}
    reviewed = {r['id'] for r in read(PREV / 'decisions.json')}
    with gzip.open(BASE / 'alerts.jsonl.gz') as stream:
        alerts = {r['alert_id']: r for r in map(json.loads, stream)}
    assert runs.keys() == projects.keys()
    strata = defaultdict(list)
    for profile, run in runs.items():
        if profile == MAY:
            continue
        for i, j in run['items']:
            alert_id = f'{profile}/{i}/{j}'
            if alert_id in reviewed:
                continue
            decision = run['entries'][i]['decisions'][j]
            assert digest(canonical(decision)) == alerts[alert_id]['decision_sha256']
            assert decision['feasible'] and decision['risk'] == [True]
            strata[projects[profile], decision['kind']].append(alert_id)
    selected = []
    for (project, kind), ids in sorted(strata.items()):
        alert_id = min(ids, key=lambda key: digest(f'{SEED}|{key}'.encode()))
        row = alerts[alert_id]
        selected.append(dict(id=alert_id, project=project, kind=kind, stratum_size=len(ids),
                             family=row['family'], host=row['entry']['host'], entry=row['entry'],
                             site=row['site'], operands=row['operands'], sha256=row['decision_sha256'],
                             gt=row['verified_gt']))
    return selected


def handoff(selected, runs, work):
    profiles = {f'{key}--{i}': value for (key, i), value in profile_table().items()}
    by_project = defaultdict(list)
    for row in selected:
        by_project[row['project']].append(row)
    batches = [[] for _ in range(4)]
    for _, rows in sorted(by_project.items(), key=lambda pair: (-len(pair[1]), pair[0])):
        min(batches, key=len).extend(rows)
    for name in {r['id'].rsplit('/', 2)[0] for r in selected}:
        base = work / 'source' / name
        for unit in profiles[name]['sources']:
            path = base / unit['path']
            assert path.resolve().is_relative_to(base.resolve())
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source(unit['sha256'], unit.get('source_path')))
    for batch, rows in enumerate(batches):
        write(work / f'batch{batch}.json', rows)
        summaries = []
        for index, row in enumerate(rows):
            name, i, j = row['id'].rsplit('/', 2)
            entry, site = row['entry'], row['site']
            decision = runs[name]['entries'][int(i)]['decisions'][int(j)]
            raw = (work / 'source' / name / site[0]).read_bytes()
            summaries.append(
                f"{index}: {row['id']} {row['project']} {row['family']} {row['kind']} "
                f"{entry['host']}.{entry['signature']} {entry['file']}:{entry['line']} -> "
                f"{site[0]}:{site[1]} {raw[site[3]:site[4]].decode()[:170]} {row['operands']} "
                f"basis={decision['basis_sources']} GT={row['gt']}"
            )
        (work / f'batch{batch}.txt').write_text('\n'.join(summaries))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    _, runs = inputs()
    assert SEPTEMBER not in runs
    runs[SEPTEMBER] = read(HERE / 'september.json.gz')
    rows = sample(runs)
    write(HERE / 'sample.json', rows)
    handoff(rows, runs, args.work)
    print(len(rows), sum(r['stratum_size'] for r in rows))
