"""Reconcile both CLI reports by operation, re-solve changed rows and verify retained witnesses."""
import argparse
from collections import Counter
from copy import deepcopy
import gzip
from pathlib import Path

from run import HERE, baseline, canonical, digest, profile_table, read, write
from scanner.review import atomic

BASE = HERE.parent/'340-claim-funded-payout'
LAST = HERE.parent/'341-scoped-transfer-authority'
TRANSFERS = {'transfer(address,uint256)','transferFrom(address,address,uint256)'}


def indexes(row):
    """A change to a neighboring decision can change its ordinal in the report."""
    seen = Counter()
    indexes = {}
    for j,d in enumerate(row['decisions']):
        key = (d['family'],d['kind'],d['effect'],tuple(d['site']),canonical(d['operands']))
        indexes[key+(seen[key],)] = j
        seen[key] += 1
    return indexes


def targeted(row, d):
    return row['entry']['signature'] in TRANSFERS and d['kind']=='ledger credit' and not d['basis_sources']


def freeze(folder, prefix):
    runs=baseline.snapshot(folder)
    assert set(runs)==set(read(HERE/'manifest.json')['panel'])
    items={}
    for name in runs:
        report=read(folder/name/'report.json')
        items[name]=[[v['graph_entry'],v['graph_decision']] for detector in report['detectors'].values()
                     for v in detector['items']]
    for suffix,data in [('runs',runs),('items',items)]:
        atomic(HERE/f'{prefix}-{suffix}.json.gz',gzip.compress(canonical(data),mtime=0))


def historical_selection():
    runs,items=read(BASE/'runs.json.gz'),read(BASE/'items.json.gz')
    runs.update(read(LAST/'runs.json.gz'))
    items.update(read(LAST/'items.json.gz'))
    selected={}
    for name,rows in items.items():
        for i,j in rows:
            row=runs[name]['entries'][i]
            if targeted(row,row['decisions'][j]):
                selected.setdefault(name,set()).add((i,digest(canonical(row['decisions'][j]))))
    return selected


def solved(d):
    assert baseline.solve_graph(canonical(d['graph']))==dict(feasible=d['feasible'],risk=d['risk'])


def score():
    lock=read(HERE/'manifest.json')
    for folder in (BASE,LAST):
        assert digest((folder/'artifacts.json').read_bytes())==lock['baseline_artifacts'][folder.name]
        hashes=read(folder/'artifacts.json')
        for name in ('results.json','items.json.gz','runs.json.gz'):
            assert digest((folder/name).read_bytes())==hashes[name]
    for name in ('source_profiles','cohort'):
        assert digest((HERE.parents[1]/lock[name]).read_bytes())==lock[name+'_sha256']
    assert digest((HERE.parents[1]/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['graph_rule_sha256']
    targets=historical_selection()
    assert {n:len(v) for n,v in targets.items()}==lock['target_profiles']
    before,after=[read(HERE/f'{p}-runs.json.gz') for p in ('before','after')]
    prev_rows,curr_rows=[read(HERE/f'{p}-items.json.gz') for p in ('before','after')]
    assert before.keys()==after.keys()==prev_rows.keys()==curr_rows.keys()==set(lock['panel'])
    table=profile_table()
    summary,removed,added,receipts,gt={},[],[],set(),{}
    remaining_sites=set()
    remaining_with_basis=[]
    for name,a in before.items():
        b=after[name]
        job,idx=name.rsplit('--',1)
        for data,sha in [(a,lock['baseline_implementation']),(b,lock['implementation_sha256'])]:
            baseline.validate_profile(data,table[job,int(idx)],{'implementation_sha256':sha})
        for field in ('compiler','sources','config','run_config','diagnostics','stages','compiled'):
            assert a[field]==b[field],(name,field)
        requests=lambda q:{canonical(s) for s in q['semantic_requests']}
        assert requests(b)<=requests(a)
        receipts.update(s['request_sha256'] for s in b['semantic_requests'])
        old=set(map(tuple,prev_rows[name]))
        new=set(map(tuple,curr_rows[name]))
        sources={s['path']:s['sha256'] for s in a['sources']}
        assert len(old)==len(prev_rows[name]) and len(new)==len(curr_rows[name])
        matched=set()
        gone=fresh=direct=0
        for i,(x,y) in enumerate(zip(a['entries'],b['entries'],strict=True)):
            for field in set(x)|set(y):
                if field not in ('semantic_sites','decisions'):
                    assert x.get(field)==y.get(field),(name,i,field)
            mx,my=indexes(x),indexes(y)
            for k,j in mx.items():
                if (i,j) not in old:
                    continue
                d=x['decisions'][j]
                target=targeted(x,d)
                if target:
                    matched.add((i,digest(canonical(d))))
                if k in my and (i,my[k]) in new:
                    if target:
                        z=y['decisions'][my[k]]
                        f,_,_,start,end=d['site']
                        remaining_sites.add((job,sources[f],start,end))
                        if z['basis_sources']:
                            remaining_with_basis.append(dict(profile=name,entry=i,decision=my[k],site=z['site']))
                    continue
                successors=[(l,z) for l,z in enumerate(y['decisions'])
                            if d['site']==z['site'] and d['effect']==z['effect']]
                proofs=[]
                for l,z in successors:
                    solved(z)
                    evidence={t:z[t] for t in ('allowance_evidence','decrease_evidence','transfer_evidence') if t in z}
                    if not evidence:
                        continue
                    if k in my and l==my[k] and 'transfer_evidence' in evidence:
                        g=deepcopy(z['graph'])
                        g['bases']=[base for base,reason in zip(g['bases'],z['basis_sources'],strict=True)
                                    if reason!='funded balance transfer']
                        assert baseline.solve_graph(canonical(g))==dict(feasible=d['feasible'],risk=d['risk'])
                    proofs.append(dict(current=l,kind=z['kind'],risk=z['risk'],**evidence))
                assert proofs and d['feasible'] and d['risk']==[True],(name,i,j)
                solved(d)
                same_effect_alert=any((i,l) in new for l,_ in successors)
                removed.append(dict(profile=name,entry=i,signature=x['entry']['signature'],host=x['entry']['host'],
                    previous=j,kind=d['kind'],site=d['site'],target=target,same_effect_alert=same_effect_alert,
                    proofs=proofs))
                gone+=1
                direct+=int(target and not same_effect_alert)
            for k,l in my.items():
                if (i,l) in new and (k not in mx or (i,mx[k]) not in old):
                    z=y['decisions'][l]
                    solved(z)
                    added.append(dict(profile=name,entry=i,current=l,kind=z['kind'],site=z['site']))
                    fresh+=1
        assert matched==targets.get(name,set()),name
        assert len(old)-gone+fresh==len(new)
        summary[name]=dict(before=len(old),after=len(new),removed=gone,added=fresh,
                           target=len(matched),target_silenced=direct)
    for root,refs in read(BASE/'results.json')['witnesses'].items():
        for ref in refs:
            name,i,j=ref['profile'],ref['entry'],ref['current']
            if name not in after:
                continue
            x,y=before[name]['entries'][i],after[name]['entries'][i]
            assert digest(canonical(x['decisions'][j]))==ref['decision_sha256']
            old_idx={v:k for k,v in indexes(x).items()}
            new_idx=indexes(y)
            l=new_idx[old_idx[j]]
            emitted=new_idx[old_idx[ref['report_decision']]]
            assert [i,emitted] in curr_rows[name]
            z=y['decisions'][l]
            assert z['risk']==[True] and z['feasible']
            solved(z)
            gt.setdefault(root,[]).append(dict(profile=name,entry=i,decision=l,report_decision=emitted,
                same_decision=digest(canonical(z))==ref['decision_sha256']))
    assert {'13','31','34'}<=gt.keys()
    prior_removals=0
    for r in read(LAST/'results.json')['removed']:
        n=r['profile']
        if n not in after:
            continue
        i,=[i for i,e in enumerate(after[n]['entries']) if e['entry']==r['entry']]
        for j in (j for ei,j in curr_rows[n] if ei==i):
            d=after[n]['entries'][i]['decisions'][j]
            assert (d['kind'],d['site'])!=(r['kind'],r['site'])
        prior_removals+=1
    return dict(panel=summary,removed=removed,added=added,retained_panel_roots=gt,
                retained_target_sites=len(remaining_sites),retained_targets_with_basis=remaining_with_basis,
                prior_removals_checked=prior_removals,receipts=len(receipts),new_model_calls=0)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--freeze',nargs=2,type=Path,metavar=('BEFORE','AFTER'))
    args=ap.parse_args()
    if args.freeze:
        for prefix,folder in zip(('before','after'),args.freeze,strict=True):
            freeze(folder,prefix)
    result=score()
    if args.freeze:
        write(HERE/'results.json',result)
        files=['manifest.json','results.json',*(p.name for p in sorted(HERE.glob('*-*.json.gz'))),
               *(str(p.relative_to(HERE)) for p in sorted((HERE/'original').glob('*')))]
        write(HERE/'artifacts.json',{f:digest((HERE/f).read_bytes()) for f in files})
    else:
        assert result==read(HERE/'results.json')
        for f,sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/f).read_bytes())==sha
    print({k:sum(v[k] for v in result['panel'].values()) for k in next(iter(result['panel'].values()))},
          'same-root GT',len(result['retained_panel_roots']))
