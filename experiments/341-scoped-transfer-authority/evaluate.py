"""Verify the pilot against actual report rows and frozen same-root witnesses."""
import argparse
from collections import Counter
from copy import deepcopy
import gzip

from run import HERE, canonical, digest, profile_table, read, write
from pack import baseline
from scanner.review import atomic

BASE = HERE.parent/'340-claim-funded-payout'


def mentions_approval(d):
    return any('getApproved(' in v or 'isApprovedForAll(' in v for v in d['values'])


def freeze_runs(folder):
    runs = baseline.snapshot(folder)
    assert set(runs)==set(read(HERE/'manifest.json')['panel'])
    items = {}
    for name in runs:
        report = read(folder/name/'report.json')
        items[name] = [[row['graph_entry'],row['graph_decision']]
                       for stage in report['detectors'].values() for row in stage['items']]
    for name, data in [('runs.json.gz',runs),('items.json.gz',items)]:
        atomic(HERE/name,gzip.compress(canonical(data),mtime=0))


def score():
    lock = read(HERE/'manifest.json')
    assert digest((BASE/'artifacts.json').read_bytes())==lock['baseline_artifacts']
    for key in ('cohort','source_profiles'):
        assert digest((HERE.parents[1]/lock[key]).read_bytes())==lock[key+'_sha256']
    assert digest((HERE.parents[1]/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['graph_rule_sha256']
    for file in ('runs.json.gz','items.json.gz','results.json'):
        assert digest((BASE/file).read_bytes())==read(BASE/'artifacts.json')[file]
    old, new = [read(folder/'runs.json.gz') for folder in (BASE,HERE)]
    original, actual = [read(folder/'items.json.gz') for folder in (BASE,HERE)]
    inventory, candidates, audit, removed, requests = Counter(),{}, {},[],set()
    credit_without_basis = Counter()
    table=profile_table()
    for name,q in old.items():
        rows=original[name]
        selected=[]
        for i,j in rows:
            d=q['entries'][i]['decisions'][j]
            inventory[d['kind']]+=1
            if d['kind']=='ledger credit' and not d['basis_sources']:
                credit_without_basis[name.rsplit('--',1)[0]]+=1
            if mentions_approval(d):
                selected.append([i,j])
        if selected:
            candidates[name]=selected
    assert set(candidates)==set(new)==set(actual)==set(lock['panel'])
    for name in new:
        job,number=name.rsplit('--',1)
        a,b=old[name],new[name]
        baseline.validate_profile(b,table[job,int(number)],lock)
        for k in ('sources','config','compiler','compiled','diagnostics','semantic_requests','run_config'):
            assert a[k]==b[k], (name,k)
        requests.update(x['request_sha256'] for x in b['semantic_requests'])
        prev,curr=set(map(tuple,original[name])),set(map(tuple,actual[name]))
        assert len(curr)==len(actual[name]) and curr<=prev
        count=0
        for i,(x,y) in enumerate(zip(a['entries'],b['entries'],strict=True)):
            assert {k:v for k,v in x.items() if k!='decisions'}=={k:v for k,v in y.items() if k!='decisions'}
            for j,(d,z) in enumerate(zip(x['decisions'],y['decisions'],strict=True)):
                if d==z:
                    assert ((i,j) in prev)==((i,j) in curr)
                    continue
                for k in ('kind','family','effect','site','operands','feasible'):
                    assert d[k]==z[k]
                proof=z['collection_evidence']
                assert proof['guard'] and proof['ownership'] and z['site'] in (proof['debit'],proof['credit'])
                pos,=[k for k,label in enumerate(z['basis_sources']) if label=='authorized item transfer']
                g=deepcopy(z['graph'])
                assert baseline.solve_graph(canonical(g))==dict(feasible=z['feasible'],risk=z['risk'])
                assert g['bases'].pop(pos)['axis']=='chooser'
                assert baseline.solve_graph(canonical(g))==dict(feasible=d['feasible'],risk=d['risk'])
                if (i,j) in prev-curr:
                    assert d['risk']==[True] and z['feasible'] and z['risk']==[False]
                    removed.append(dict(profile=name,entry=x['entry'],decision=j,kind=d['kind'],site=d['site'],proof=proof))
                    count+=1
        assert count==len(prev-curr)
        audit[name]=dict(before=len(prev),after=len(curr),removed=count,selection_hits=len(candidates[name]))
    witnesses={}
    for root,refs in read(BASE/'results.json')['witnesses'].items():
        kept=[]
        for ref in refs:
            name,i,j=ref['profile'],ref['entry'],ref['current']
            if name not in new:
                continue
            d=new[name]['entries'][i]['decisions'][j]
            assert digest(canonical(d))==ref['decision_sha256']
            assert [i,ref['report_decision']] in actual[name]
            assert baseline.solve_graph(canonical(d['graph']))==dict(feasible=True,risk=[True])
            kept.append(ref)
        if kept:
            witnesses[root]=kept
    blind = {}
    for root, refs in read(BASE/'results.json')['witnesses'].items():
        if all([r['entry'],r['report_decision']] in candidates.get(r['profile'],[]) for r in refs):
            blind[root]=len(refs)
    return dict(baseline_inventory=inventory,credit_without_basis=credit_without_basis,
                panel=audit,removed=removed,retained_panel_roots=witnesses,
                broad_filter_lost_roots=blind,receipts=len(requests),new_model_calls=0)

if __name__=='__main__':
    from pathlib import Path
    ap=argparse.ArgumentParser()
    ap.add_argument('--freeze-from',type=Path)
    args=ap.parse_args()
    if args.freeze_from:
        freeze_runs(args.freeze_from)
    result=score()
    if args.freeze_from:
        write(HERE/'results.json',result)
        files=['manifest.json','runs.json.gz','items.json.gz','results.json']
        write(HERE/'artifacts.json',{name:digest((HERE/name).read_bytes()) for name in files})
    else:
        assert read(HERE/'results.json')==result
        for name,sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/name).read_bytes())==sha
    print({k:sum(p[k] for p in result['panel'].values()) for k in ('before','after','removed','selection_hits')},
          'local roots',len(result['retained_panel_roots']),'blindly lost',list(result['broad_filter_lost_roots']))
