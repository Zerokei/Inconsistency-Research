"""Verify archived project sources, emitted decisions and the conditional-basis diagnostic."""
import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'352-transfer-rule-scope'))
from review import cli
from scanner.authorization.rule import classify


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_basis(graph, axis, conditions):
    # Negate the source-bound guard independently before asking whether the
    # annotated basis would cover this exact decision on the original path.
    excluded = deepcopy(graph)
    terms = excluded['terms']
    terms.append(['and',*conditions])
    terms.append(['not',len(terms)-1])
    excluded['path'].append(len(terms)-1)
    assert classify(excluded)==dict(feasible=False,risk=[False])
    annotated=deepcopy(graph)
    decision,=graph['decisions']
    annotated['bases'].append(dict(slot=decision['slot'],scope=decision['scope'],axis=axis,
                                   bound=decision[axis],when=conditions))
    assert classify(annotated)==dict(feasible=True,risk=[False])


def verify():
    lock = read(HERE/'manifest.json')
    assert sha(HERE/'evidence.json')==lock['evidence_sha256']
    for file,expected in lock['input_locks'].items():
        assert sha(ROOT/file)==expected
    archives=cli.profile_table()
    rows=read(HERE/'evidence.json')
    assert [row['prior'] for row in rows]==lock['ids']
    for row in rows:
        d=row['decision']
        profile,index=row['profile'].rsplit('--',1)
        p=archives[profile,int(index)]
        assert cli.digest(cli.canonical(p))==lock['profiles'][row['profile']]
        site,= [s for s in p['sources'] if s['path']==d['site'][0]]
        assert site['sha256']==row['source_sha256']
        src=cli.source(site['sha256'],site.get('source_path')).decode().splitlines()
        for i,line in row['source_lines'].items():
            assert src[int(i)-1].strip()==line
        item=row['emitted']
        assert (item['status'],item['graph_entry'],item['graph_decision'])==(
            'graph_risk',row['graph_entry'],row['graph_decision'])
        assert (d['effect'],d['kind'],d['site'])==(item['effect'],item['decision'],item['site'])
        assert d['feasible'] and d['risk']==[True]
        assert classify(d['graph'])==dict(feasible=True,risk=[True])
        if test:=row['diagnostic']:
            check_basis(d['graph'],test['axis'],test['when'])
        print(row['entry']['host'],d['family'],d['kind'],row['classification'])


if __name__=='__main__':
    verify()
