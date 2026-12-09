"""Two different source implementations, locked after development and before their model calls."""
import json
import sys
from pathlib import Path
from panel import HERE, PREV, read, write, cli, canonical, digest, table, compile_all, prepare
import dispatch363

STUDY = HERE/'holdout'
IDS = ['deployment-83ebeba4ff383bc9--1/10/2','formal-c4-benddao--1/123/3']

def freeze():
    parent = read(HERE/'manifest.json')
    archive = HERE.parent/'348-stratified-authorization-review'
    samples = {r['id']: r for r in read(archive/'sample.json')}
    labels = {r['id']: r for r in read(archive/'decisions.json')}
    rows = [samples[r] for r in IDS]
    assert all(labels[r]['status'] == 'fp' for r in IDS)
    profiles = table()
    keys = [(r['id'].split('/')[0],r['host'],r['entry']['signature']) for r in rows]
    assert all(p not in parent['profiles'] for p,_,_ in keys)
    val = dict(parent,entries=keys,profiles={p:digest(canonical(profiles[p])) for p,_,_ in keys},
               evaluation_sites=rows,extra_controls=[],budget=dict(max_unique_requests=128,parallel=4),
               selection='已裁、dev19 仍报的异源目标，分别为 NFT 枚举索引与借款负担。读留出回执前锁定实现。',
               implementation_sha256=cli.implementation())
    if (STUDY/'manifest.json').exists():
        assert read(STUDY/'manifest.json') == json.loads(json.dumps(val))
    else:
        write(STUDY/'manifest.json',val)


if __name__=='__main__':
    phase = sys.argv[1]
    if phase == 'freeze': freeze()
    elif phase == 'send': dispatch363.main(STUDY)
    elif phase=='prepare': prepare(Path(sys.argv[2]), STUDY)
    elif phase in ('enumeration','replay'): compile_all(Path(sys.argv[2]),phase,study=STUDY)
    else: raise ValueError(phase)
