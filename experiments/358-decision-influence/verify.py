"""Read-only check of the archived deltas, inputs, selected FPs and solved TP witnesses."""
from collections import Counter
from freeze import HERE, cli, read, canonical, digest
from scanner.authorization.rule import classify

def verify():
    for path,sha in read(HERE/'artifacts.json').items():
        assert digest((HERE/path).read_bytes())==sha,path
    lock=read(HERE/'manifest.json')
    for path,sha in lock['inputs'].items():
        assert digest((cli.ROOT/path).read_bytes())==sha,path
    selection=read(HERE/'selection.json')
    review=read(HERE/'review.json')
    before=read(HERE/'baseline.json')
    data=read(HERE/'results.json')
    assert data['implementation_sha256']==lock['implementation_sha256']
    assert read(cli.ROOT/'datasets/cohorts/current.json')['cohort_sha256']==lock['cohort_sha256']
    assert digest((cli.ROOT/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['solver_sha256']
    hits=set()
    for name,p in data['projects'].items():
        old=Counter(canonical(a) for a in before[name]['alerts'])
        removed=Counter(canonical(a) for a in p['removed'])
        added=Counter(canonical(a) for a in p['added'])
        assert removed<=old and old.total()==p['before']
        after=old-removed+added
        assert after.total()==p['after']
        if name in selection['targets']:
            a=canonical(selection['targets'][name])
            assert old[a]==1 and after[a]==0 and p['target_count']==p['target_built']==0
            for change,counts in [('removed',removed),('added',added)]:
                assert Counter(canonical(x['decision']) for x in review[name] if x['change']==change)==counts
        for root,rows in p['roots'].items():
            for witness in rows:
                a=witness['identity']
                assert after[canonical(a)] and classify(witness['graph'])==dict(feasible=True,risk=[True])
                assert witness['influence']['value']==a['operands']['object']
                hits.add(root)
    assert hits==set(selection['roots'])
    assert set(data['projects'])==set(lock['profiles'])
    assert sum(x['review'].startswith('wrong ') for rows in review.values() for x in rows)==10
    print(f"{len(data['projects'])} 份配置，{len(selection['targets'])} 条目标 FP 消除，{len(hits)} 个同根因 GT。")

if __name__=='__main__':
    verify()
