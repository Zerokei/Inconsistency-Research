"""Reconcile all alerts and ablate only the new evidence on the 18 resolved graphs."""
from collections import Counter
from panel360 import AUDIT, HERE, PREV, canonical, cli, digest, read
from scanner.authorization.rule import classify

BASES = {'contract caller policy','native payment for ledger asset','asset-keyed account redemption'}


def verify():
    manifest = read(HERE/'manifest.json')
    result = read(HERE/'results.json')
    assert manifest['implementation_sha256'] == result['implementation_sha256']
    for path, sha in read(HERE/'artifacts.json').items():
        assert digest((HERE/path).read_bytes()) == sha, path
    for path, sha in manifest['inputs'].items():
        assert digest((cli.ROOT/path).read_bytes()) == sha, path
    assert digest((cli.ROOT/'Scanner/scanner/authorization/rule.py').read_bytes()) == manifest['solver_sha256']
    baseline = read(PREV/'baseline.json')
    prior = read(PREV/'results.json')['projects']
    original = {r['id']:r for r in read(AUDIT/'rows.json')}
    projects = result['projects']
    assert set(projects) == set(manifest['profiles']) == set(prior)
    verdicts = {}
    hits = set()
    for name, p in projects.items():
        old = Counter(map(canonical,baseline[name]['alerts']))
        old.subtract(map(canonical,prior[name]['removed']))
        old.update(map(canonical,prior[name]['added']))
        removed = Counter(map(canonical,p['removed']))
        assert p['stages']==prior[name]['stages'] and p['diagnostics']==prior[name]['diagnostics']
        assert not p['added'] and removed <= +old
        assert p['before']==prior[name]['after']==old.total() and p['after']==old.total()-removed.total()
        accounted = Counter()
        for key, row in p['rows'].items():
            before = original[key]
            assert before['id'].split('/')[0] == name
            assert (row['status'], row['category']) == (before['status'], before['category'])
            verdicts[key] = row
            graph = row['graph']
            assert classify(graph) == dict(feasible=True,risk=[row['emitted']])
            if not row['emitted']:
                assert row['status']=='FP'
                identity = {k:before[k] for k in ('entry','family','kind','effect','site','operands')}
                accounted[canonical(identity)] += 1
                keep = [b for b, source in zip(graph['bases'],row['basis'],strict=True) if source not in BASES]
                assert classify(dict(graph,bases=keep)) == dict(feasible=True,risk=[True])
        assert removed == accounted
        assert set(p['roots']) == set(prior[name]['roots'])
        for root, ws in p['roots'].items():
            assert [r['identity'] for r in ws] == [r['identity'] for r in prior[name]['roots'][root]]
            assert all(classify(r['graph']) == dict(feasible=True,risk=[True]) for r in ws)
            hits.add(root)
    assert set(verdicts)==set(original) and len(hits)==10
    assert Counter(r['category'] for r in verdicts.values() if not r['emitted']) == dict(role_gate=14,account_flow=4)
    assert sum(r['emitted'] and r['status'] != 'FP' for r in verdicts.values()) == 7
    print('12 份配置，48 条逐行复核，18 条撤去新增依据后重新报警，10 个 GT 的原决定全部保留。')


if __name__ == '__main__':
    verify()
