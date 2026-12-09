"""Read the frozen CLI output, validate the inputs, independently recompute the score."""
from collections import Counter
import argparse
import gzip
import json
import tarfile
from pathlib import PurePosixPath
from cohort import canonical
from pathlib import Path
from measure362 import BASE, HERE, cli, compare, digest, read
from scanner.authorization.rule import classify


def verify(resolve=False):
    lock = read(HERE/'manifest.json')
    files = read(HERE/'artifacts.json')
    for name, expected in files.items():
        assert digest((HERE/name).read_bytes())==expected, name
    for name, expected in lock['inputs'].items():
        assert digest((cli.ROOT/name).read_bytes())==expected, name
    score=read(HERE/'results.json')
    for tag,key in [('before','baseline'),('after','implementation')]:
        with tarfile.open(HERE/f'scanner-{tag}.tar.gz') as tar:
            files={str(PurePosixPath(item.name).relative_to('scanner')):digest(tar.extractfile(item).read())
                   for item in tar.getmembers() if item.isfile()}
        assert digest(canonical(files))==score[key]
        assert files['authorization/rule.py']==lock['solver']
    runs={}
    for tag,version in [('before',BASE),('after',score['implementation'])]:
        runs[version]=json.loads(gzip.decompress((HERE/f'{tag}-runs.json.gz').read_bytes()))
        assert set(runs[version])==set(lock['profiles'])
        if resolve:
            for run in runs[version].values():
                for i,j in run['items']:
                    d=run['entries'][i]['decisions'][j]
                    assert classify(d['graph'])=={'feasible':True,'risk':[True]}
    from collisions import inventory
    load=lambda v,n:runs[v][n]
    for tag,v in [('before',BASE),('after',score['implementation'])]:
        assert inventory(load,v)==read(HERE/f'{tag}-collisions.json')
    from pack import source
    for ex in read(HERE/'source-excerpts.json'):
        run=runs[BASE][ex['profile']]
        assert any(s['path']==ex['file'] and s['sha256']==ex['sha256'] for s in run['sources'])
        raw=source(ex['sha256'],None)
        assert raw.decode().splitlines()[ex['first']-1:ex['last']]==ex['lines']
    recomputed=compare(lambda v,n:runs[v][n],score['implementation'])
    assert recomputed==score['profiles']
    assert score['before']==sum(v['before'] for v in recomputed.values())
    assert score['after']==sum(v['after'] for v in recomputed.values())
    for key in ('before_gt','after_gt'):
        assert sorted({k for p in recomputed.values() for k in p[key]})==score[key]
    outcomes=read(HERE/'diagnosis.json')
    assert all(sum(outcomes[n]['counts'].values())==row['before'] for n,row in recomputed.items())
    if resolve:
        from diagnose import coverage
        for n,r in runs[BASE].items():
            assert Counter(coverage(r['entries'][i]['decisions'][j]['graph']) for i,j in r['items'])==outcomes[n]['counts']
    print('已核对两版完整配置、固定见证、已裁 FP 和文件指纹。')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--resolve',action='store_true');verify(p.parse_args().resolve)
