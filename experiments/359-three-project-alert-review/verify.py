"""Check frozen report membership, source spans and counterfactual solves without rescanning."""
from collections import Counter
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent/'358-decision-influence'
sys.path.insert(0,str(PREVIOUS))
from freeze import cli, read, digest, canonical
from scanner.authorization.rule import classify

RISK = dict(feasible=True,risk=[True])
COVERED = dict(feasible=True,risk=[False])
IMPOSSIBLE = dict(feasible=False,risk=[False])


def constrained(graph, predicate):
    copy = deepcopy(graph)
    copy['path'].append(len(copy['terms']))
    copy['terms'].append(predicate)
    return copy


def admin_test(record):
    graph,values=record['graph'],record['values']
    def term(op,left,right):
        return next(i for i,t in enumerate(graph['terms']) if t[0]==op and set(t[1:])=={left,right})
    owner=term('eq',values['owner()'],values['_msgSender()'])
    full=term('or',owner,values['hasRole(R42,_msgSender())'])
    assert classify({**graph,'path':[*graph['path'],owner]})==RISK
    assert classify(constrained(graph,['not',full]))==IMPOSSIBLE
    binding,=graph['decisions']
    annotated=deepcopy(graph)
    annotated['bases'].append(dict(slot=binding['slot'],scope=binding['scope'],axis='chooser',bound=binding['chooser'],when=[full]))
    assert classify(annotated)==COVERED


def main():
    lock=read(HERE/'manifest.json')
    for f,sha in read(HERE/'artifacts.json').items():
        assert digest((HERE/f).read_bytes())==sha,f
    for f,sha in lock['input_sha256'].items():
        assert digest((cli.ROOT/f).read_bytes())==sha,f
    assert digest((cli.ROOT/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['solver_sha256']
    before=read(PREVIOUS/'baseline.json')
    result=read(PREVIOUS/'results.json')
    assert result['implementation_sha256']==lock['implementation_sha256']
    assert read(cli.ROOT/'datasets/cohorts/current.json')['cohort_sha256']==lock['cohort_sha256']
    archives=cli.profile_table()
    rows=read(HERE/'rows.json')
    graphs=json.loads(gzip.decompress((HERE/'graphs.json.gz').read_bytes()))
    assert len(rows)==len(graphs)==len({r['id'] for r in rows})==48
    units={}
    for p,sha in lock['profile_sha256'].items():
        slug,n=p.rsplit('--',1)
        profile=archives[slug,int(n)]
        assert digest(canonical(profile))==sha
        units[p]={s['path']:s for s in profile['sources']}
        def counted(items):
            return Counter(canonical(a) for a in items)
        prior=counted(before[p]['alerts'])
        delta=result['projects'][p]
        removes=counted(delta['removed'])
        assert removes<=prior
        remains=(prior-removes)+counted(delta['added'])
        match=[{k:r[k] for k in ('entry','family','kind','site','effect','operands')}
               for r in rows if r['id'].rsplit('/',2)[0]==p]
        assert counted(match)==remains and len(match)==delta['after']
    probes=Counter()
    for r in rows:
        key=r['id']
        p=key.rsplit('/',2)[0]
        file,_,_,start,end=r['site']
        def source(path):
            s=units[p][path]
            return cli.source(s['sha256'],s.get('source_path'))
        assert units[p][file]['sha256']==r['site_sha256']
        assert source(file)[start:end].decode()==r['statement']
        for f,numbers in r['evidence'].items():
            lines=source(f).decode().splitlines()
            assert all(n>=1 and lines[n-1].strip() for n in numbers)
        rec=graphs[key]
        graph=rec['graph']
        assert classify(graph)==RISK,key
        if r['category']=='role_gate':
            admin_test(rec)
            probes['role_gate']+=1
        if r['project']=='Munchables' and r['site'][1]==380:
            ids=rec['values']
            native=constrained(graph,['eq',ids['A0'],ids['0']])
            assert classify(native)==RISK
            assert classify(constrained(native,['ne',ids['valueIn'],ids['A1']]))==IMPOSSIBLE
            assert classify(constrained(graph,['ne',ids['A0'],ids['0']]))==COVERED
            probes['native_funding']+=1
    assert probes=={'role_gate':14,'native_funding':2}
    assert Counter(r['status'] for r in rows)=={'FP':41,'GT':2,'PARTIAL_GT':1,'UNREGISTERED':1,'OPEN':3}
    print('48 original graphs + 48 diagnostic solves verified')

if __name__=='__main__':
    main()
