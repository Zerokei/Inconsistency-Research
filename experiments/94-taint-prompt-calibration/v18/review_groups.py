"""Evaluate frozen runs on the v16 non-target audit and disjoint project groups."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from results import aggregate
from trial import OLD, freeze, read

sys.path.insert(0, str(HERE.parent / 'v11'))
from overlap import split

REVIEW = {
    'reported_reason_refuted': '22e2 37d4 a2fc 479c 809d 34f2',
    'missing_evidence': 'e30f 7160 8d88 fa97',
    'retain_for_review': '20fc b1ac 225c cf5c dabd',
}


def audited_ids():
    rows = read(HERE.parent / 'v16/full-scores.json')
    alerts = {k for k, r in rows.items() if r['entry_verdict'] == 'confirmed' and not r['gt']}
    ids = {}
    for group, prefixes in REVIEW.items():
        matches = []
        for prefix in prefixes.split():
            key, = [k for k in alerts if k.startswith(prefix)]
            matches.append(key)
        ids[group] = matches
    assert set.union(*(set(keys) for keys in ids.values())) == alerts
    assert sum(map(len, ids.values())) == len(alerts) == 15
    return ids


def outside_reviewed_projects(directory):
    inventory = read(HERE.parents[1] / '86-full-detector-e2e/inventory.json')
    manifest = read(directory / 'manifest.json')
    features = {}
    for key in manifest['requests']:
        row = inventory[key]
        features[key] = {('project', row['project']), ('source', row['source'])}
        features[key].update(('source', name) for name, _ in row['refs'])
    related = set(manifest['development']).union(*audited_ids().values())
    while True:
        shared = set.union(*(features[key] for key in related))
        neighbors = {key for key, attributes in features.items() if shared & attributes}
        if neighbors == related:
            return sorted(features.keys() - related)
        related = neighbors


def evaluate(directory):
    groups = read(directory / 'overlap-groups.json')
    assert groups == split(directory)
    keys = groups['outside_development_clusters']
    old_strict = read(HERE.parents[1] / '91-full-entry-parameter-taint/strict-matches.json')
    new_strict = read(directory / 'full-review.json')['strict']
    rows = read(directory / 'full-scores.json')
    reviewed_outside = outside_reviewed_projects(directory)
    assert reviewed_outside == read(directory / 'outside-reviewed-ids.json')
    return {
        'outside_project_source_clusters': {
            'baseline': aggregate(read(OLD / 'scores.json'), {k for k,v in old_strict.items() if v['strict']}, keys),
            'candidate': aggregate(rows, {k for k,v in new_strict.items() if v['matched']}, keys),
        },
        'outside_development_and_review_clusters': {
            'baseline': aggregate(read(OLD / 'scores.json'), {k for k,v in old_strict.items() if v['strict']}, reviewed_outside),
            'candidate': aggregate(rows, {k for k,v in new_strict.items() if v['matched']}, reviewed_outside),
        },
        'v16_non_target_review': {
            group: {k: rows[k]['entry_verdict'] for k in ids} for group, ids in audited_ids().items()
        },
    }


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('version')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    directory = HERE.parent / args.version
    results = evaluate(directory)
    path = directory / 'paired-review.json'
    if args.write:
        freeze(path, results)
    else:
        assert results == read(path)
    for group, rows in results['v16_non_target_review'].items():
        print(group, dict(Counter(rows.values())))
    print(results['outside_project_source_clusters'])
