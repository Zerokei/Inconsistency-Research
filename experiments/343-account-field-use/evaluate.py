"""Freeze CLI results on request, or verify the saved experiment read-only."""
import argparse
import gzip
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EX=HERE.parent
sys.path.insert(0,str(EX/'338-full-decider-replay'))
from pack import baseline, canonical, digest, profile_table, read, write
from scanner.authorization.rule import classify


def pack(folder):
    r=read(folder/'report.json')
    return dict(sources=r['sources'],compiler=r['compiler'],implementation=r['implementation_sha256'],
                config=r['config_sha256'],compiled=r['compiled'],diagnostics=r['diagnostics'],
                instance_state=r.get('instance_state'),items=[[v['graph_entry'],v['graph_decision']]
                for det in r['detectors'].values() for v in det['items']],**read(folder/'authorization-graphs.json'))


def emitted(run):
    return {(tuple(sorted(row['entry'].items())),d['family'],d['kind'],d['effect'],tuple(d['site']))
            for i,j in run['items'] for row in [run['entries'][i]] for d in [row['decisions'][j]]}


def target(run, host, signatures, kind):
    return [(i,j,d) for i,row in enumerate(run['entries']) if row['entry']['host']==host
            and row['entry']['signature'] in signatures for j,d in enumerate(row['decisions']) if d['kind']==kind]


def matched(run, prev, i, j):
    row=prev['entries'][i]
    assert run['entries'][i]['entry']==row['entry']
    d=row['decisions'][j]
    def key(z):
        return [z[k] for k in ('family','kind','effect','site','operands')]
    matches=[(k,z) for k,z in enumerate(run['entries'][i]['decisions']) if key(z)==key(d)]
    assert len(matches)==1,(row['entry'],key(d))
    k,z=matches[0]
    assert z['feasible'] and z['risk']==[True] and classify(z['graph'])==dict(feasible=True,risk=[True])
    return k


def score():
    lock=read(HERE/'manifest.json')
    runs=read(HERE/'runs.json.gz')
    last=EX/'342-transfer-credit-authority'
    before=read(HERE/'baseline.json.gz')
    references=read(last/'results.json')['retained_panel_roots']
    prev=read(last/'after-runs.json.gz')
    items=read(last/'after-items.json.gz')
    for name in lock['controls']:
        before[name]=dict(prev[name],items=items[name])
    out={}
    missing=set()
    for name in lock['panel']+lock['controls']:
        a,b=before[name],runs[name]
        job,idx=name.rsplit('--',1)
        for run,version in ((a,lock['baseline_implementation']),(b,lock['implementation_sha256'])):
            baseline.validate_profile(run,profile_table()[job,int(idx)],{'implementation_sha256':version})
        assert a['compiled']==b['compiled'] and a['diagnostics']==b['diagnostics']
        removed,added=emitted(a)-emitted(b),emitted(b)-emitted(a)
        out[name]=dict(before=len(a['items']),after=len(b['items']),added=len(added),removed=len(removed))
        assert out[name]['after']-out[name]['before']==len(added)-len(removed)
        for row in b['entries']:
            for site in row['semantic_sites']:
                if site.get('kind')=='account consumption' and site['choice'] is None:
                    missing.add((name,row['entry']['signature'],site['request_sha256']))
    gt={}
    for root,refs in references.items():
        for ref in refs:
            n,i=ref['profile'],ref['entry']
            if n not in runs:
                continue
            j=matched(runs[n],before[n],i,ref['decision'])
            emitted_j=matched(runs[n],before[n],i,ref['report_decision'])
            assert [i,emitted_j] in runs[n]['items']
            gt.setdefault(root,[]).append([n,i,j,emitted_j])
    pool,manager='LiquidityPool','InvestmentManager'
    src='formal-c4-centrifuge--1'
    signatures={'deposit(uint256,address)','mint(uint256,address)'}
    relayed='relayed account debit'
    assert not target(runs[src],pool,signatures,relayed)
    checks={}
    for name,expected in [('normal-configuration',True),('guarded-configuration',False)]:
        r=runs[name]
        rows=target(r,pool,signatures,relayed)
        assert len(rows)==2 and not r['diagnostics'] and r['instance_state']
        for i,j,d in rows:
            assert r['entries'][i]['entry']['signature'] in signatures
            assert d['semantic_evidence']['field_use']['host']==manager and d['site'][1]==631
            assert d['feasible'] and d['risk']==[expected] and ([i,j] in r['items'])==expected
            assert classify(d['graph'])==dict(feasible=True,risk=[expected])
        checks[name]=[[i,j,d['risk'][0]] for i,j,d in rows]
    n='formal-c4-munchables--1'
    entry={'lockOnBehalf(address,uint256,address)'}
    for name in [n,'guarded-exercise']:
        r=runs[name]
        rows=target(r,'LockManager',entry,'exercise condition')
        assert len(rows)==1 and not r['diagnostics']
        for i,j,d in rows:
            assert d['field_evidence']['entry']=='unlock(address,uint256)' and d['field_evidence']['clock']=='uint32(block.timestamp)'
            assert d['site'][1]==(382 if name==n else 383) and d['field_evidence']['guard'][1]==(410 if name==n else 411)
            assert r['entries'][i]['limitations']==[] and classify(d['graph'])==dict(feasible=d['feasible'],risk=d['risk'])
            assert d['feasible'] and ([i,j] in r['items'])==d['risk'][0]
            checks[name]=[[i,j,d['risk'][0]]]
    assert checks[n][0][-1] and checks['guarded-exercise'][0][-1]
    owners,bytecode=baseline.original('formal-c4-munchables',1)
    row=runs[n]['entries'][checks[n][0][0]]['entry']
    assert (row['host_file'],row['host']) in bytecode and baseline.entry_key(row) in owners
    for name in ('normal-configuration','guarded-configuration','guarded-exercise'):
        assert runs[name]['implementation']==lock['implementation_sha256']
        assert runs[name]['evidence']==lock['auxiliary_controls'][name]
    return dict(panel=out,retained_roots=gt,targets=checks,missing_consumption=sorted(map(list,missing)))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--freeze',nargs=2,metavar=('ORIGINAL_TARGETS','NEW_RUNS'),type=Path)
    args=ap.parse_args()
    lock=read(HERE/'manifest.json')
    if args.freeze:
        before,after=args.freeze
        runs={p.name:pack(p) for p in (after/'source').iterdir()}
        for name in ('normal-configuration','guarded-configuration','guarded-exercise'):
            runs[name]=dict(pack(after/name),evidence=read(after/name/'binding-evidence.json'))
        for name,data in [('runs',runs),('baseline',{n:pack(before/n) for n in lock['panel']})]:
            (HERE/(name+'.json.gz')).write_bytes(gzip.compress(canonical(data),mtime=0))
        write(HERE/'results.json',score())
        files=['manifest.json','results.json','runs.json.gz','baseline.json.gz','evaluate.py','run.py',
               *(str(f.relative_to(HERE)) for f in sorted((HERE/'original').glob('*')))]
        write(HERE/'artifacts.json',{n:digest((HERE/n).read_bytes()) for n in files})
    for n,h in read(HERE/'artifacts.json').items():
        assert digest((HERE/n).read_bytes())==h,n
    for n in ('cohort','source_profiles'):
        assert digest((EX.parent/lock[n]).read_bytes())==lock[n+'_sha256']
    assert digest((EX.parent/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['graph_rule_sha256']
    answer=score()
    assert answer==read(HERE/'results.json')
    print('retained roots',list(answer['retained_roots']),'target decisions',answer['targets'])
