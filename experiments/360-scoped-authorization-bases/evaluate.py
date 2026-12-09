"""Compile the frozen development panel through the default offline CLI."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from panel360 import AUDIT, HERE, PREV, canonical, cli, digest, identity, panel, read, write
from scanner.authorization.rule import classify


def evaluate(work, focus):
    manifest = read(HERE/'manifest.json')
    for p, sha in manifest['inputs'].items():
        assert digest((cli.ROOT/p).read_bytes()) == sha, p
    assert digest((cli.ROOT/'Scanner/scanner/authorization/rule.py').read_bytes()) == manifest['solver_sha256']
    prior = read(PREV/'results.json')['projects']
    baseline = read(PREV/'baseline.json')
    reviewed = read(AUDIT/'rows.json')
    focus_names = {r['id'].split('/')[0] for r in reviewed}
    fingerprint = cli.implementation()
    assert fingerprint == manifest.get('implementation_sha256', fingerprint)
    work = work.resolve()/fingerprint
    work.mkdir(parents=True, exist_ok=True)
    cache = work/'cache'
    panel.receipt_cache(cache)
    table = cli.profile_table()

    def scan(name):
        target = work/name
        target.mkdir(exist_ok=True)
        slug, idx = name.rsplit('--', 1)
        p = table[slug, int(idx)]
        assert digest(canonical(p)) == manifest['profiles'][name]
        if (target/'out/report.json').exists():
            data, missing = cli.pack(target/'out'), read(target/'packets.json')
        else:
            data, missing = cli.compile_profile(name, p, cache, target)
        cli.baseline.validate_profile(data, p, dict(implementation_sha256=fingerprint))
        assert not missing and all(r['status'] == 'cache' for r in data['semantic_requests'])
        assert all(data[k] == baseline[name][k] for k in ('sources','config','compiled'))
        entries = data['entries']
        alerts = [identity(entries[i]['entry'], entries[i]['decisions'][j]) for i, j in data['items']]
        old = Counter(map(canonical,baseline[name]['alerts']))
        old.subtract(map(canonical,prior[name]['removed']))
        old.update(map(canonical,prior[name]['added']))
        old = +old
        new = Counter(map(canonical,alerts))
        import json
        result = dict(before=old.total(), after=new.total(), receipts=len(data['semantic_requests']),
                      removed=[json.loads(k) for k in (old-new).elements()],
                      added=[json.loads(k) for k in (new-old).elements()], rows={}, roots={},
                      stages=data['stages'], diagnostics=data['diagnostics'])
        for row in reviewed:
            if row['id'].split('/')[0] != name:
                continue
            a = {k:row[k] for k in ('entry','family','kind','effect','site','operands')}
            ds = [d for entry in entries if entry['entry'] == a['entry'] for d in entry['decisions']
                  if identity(entry['entry'],d) == a]
            assert old[canonical(a)] == 1 and len(ds) == 1, row['id']
            d, = ds
            solved = classify(d['graph'])
            assert d['feasible'] == solved['feasible'] and d['risk'] == solved['risk']
            assert bool(new[canonical(a)]) == (solved['feasible'] and any(solved['risk']))
            result['rows'][row['id']] = dict(status=row['status'], category=row['category'],
                emitted=bool(new[canonical(a)]), basis=d['basis_sources'], graph=d['graph'],
                policy_guards=d.get('policy_guards'), native_receipt=d.get('native_receipt'),
                asset_redemption=d.get('asset_redemption'))
        for root, records in prior[name]['roots'].items():
            for record in records:
                a = record['identity']
                if a in alerts:
                    d, = [d for entry in entries if entry['entry'] == a['entry'] for d in entry['decisions']
                          if identity(entry['entry'],d) == a]
                    assert classify(d['graph']) == dict(feasible=True,risk=[True])
                    result['roots'].setdefault(root,[]).append(dict(identity=a,graph=d['graph']))
        print(name, result['before'], result['after'], sorted(result['roots']), flush=True)
        return name, result

    with ThreadPoolExecutor(max_workers=3) as executor:
        projects = dict(executor.map(scan, sorted(focus_names if focus else manifest['profiles'])))
    return dict(implementation_sha256=fingerprint, projects=projects)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--work', required=True, type=Path)
    p.add_argument('--focus', action='store_true')
    p.add_argument('--save', action='store_true')
    args = p.parse_args()
    result = evaluate(args.work, args.focus)
    if args.save:
        assert not args.focus
        write(HERE/'results.json', result)
