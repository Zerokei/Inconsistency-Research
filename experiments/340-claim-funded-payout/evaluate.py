"""Compare the actual CLI rows, anonymous decisions and pre-registered GT witnesses."""
import argparse
from collections import Counter
from copy import deepcopy

from run import HERE, read, write, digest, canonical, baseline, profile_table

BASE = HERE.parent/'339-ledger-authority'


def index_key(d):
    return [d[k] for k in ('family','kind','site','effect','operands')]


def panel(d):
    return d['kind']=='destination' and d['operands']['scope'][-1]=='S' and d['operands']['object']=='U'


def evaluate():
    lock=read(HERE/'manifest.json')
    assert digest((BASE/'artifacts.json').read_bytes())==lock['baseline_artifacts_sha256']
    for file in ('runs.json.gz','items.json.gz','results.json'):
        assert digest((BASE/file).read_bytes())==read(BASE/'artifacts.json')[file]
    root=HERE.parent.parent
    for k in ('cohort','source_profiles'):
        assert digest((root/lock[k]).read_bytes())==lock[k+'_sha256']
    assert digest((root/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['graph_rule_sha256']
    old,new=(read(p/'runs.json.gz') for p in (BASE,HERE))
    from quick import HOSTS, EXPECTED, cli_decisions
    assert read(EXPECTED)=={name:cli_decisions(new[name]['entries'],host) for name,host in HOSTS.items()}
    old_ix,new_ix=(read(p/'items.json.gz') for p in (BASE,HERE))
    table=profile_table()
    assert old.keys()==new.keys()==old_ix.keys()==new_ix.keys()=={f'{job}--{n}' for job,n in table}
    before,after,denominators,remaining=Counter(),Counter(),Counter(),Counter()
    changed,removed=[],[]
    requests=set()
    unsupported=Counter()
    for (job,number), profile in table.items():
        name=f'{job}--{number}'
        a,b=old[name],new[name]
        baseline.validate_profile(b,profile,lock)
        assert all(a[k]==b[k] for k in ('sources','compiler','compiled','config','run_config','diagnostics','stages','semantic_requests'))
        assert a['implementation']==lock['baseline_implementation']
        requests.update(s['request_sha256'] for s in b['semantic_requests'])
        def unmodeled(row):
            return bool(set(row.get('unresolved_ir',()))-{'external_target_implementation_unbound'})
        def host(row):
            return (row['entry']['host_file'],row['entry']['host'])
        opaque_hosts={host(row) for row in a['entries'] if unmodeled(row)}
        prev=set(map(tuple,old_ix[name]))
        curr=set(map(tuple,new_ix[name]))
        assert len(prev)==len(old_ix[name]) and len(curr)==len(new_ix[name]) and curr<=prev
        for i,(x,y) in enumerate(zip(a['entries'],b['entries'],strict=True)):
            assert {k:v for k,v in x.items() if k!='decisions'}=={k:v for k,v in y.items() if k!='decisions'}
            for j,(d,z) in enumerate(zip(x['decisions'],y['decisions'],strict=True)):
                assert index_key(d)==index_key(z)
                if (i,j) in prev:
                    assert d['feasible'] and d['risk']==[True]
                    before[d['family']]+=1
                    denominators['before']+=int(panel(d))
                    if panel(d):
                        unsupported['entry_with_unmodeled_ir']+=int(unmodeled(x))
                        unsupported['host_with_unmodeled_ir']+=int(host(x) in opaque_hosts)
                if (i,j) in curr:
                    assert z['feasible'] and z['risk']==[True]
                    after[z['family']]+=1
                    denominators['after']+=int(panel(z))
                    if panel(z):
                        remaining[x['entry']['signature'].split('(')[0]]+=1
                if d==z:
                    assert ((i,j) in prev)==((i,j) in curr)
                    continue
                assert z['kind']=='destination' and 'claim_evidence' in z
                ev=z['claim_evidence']
                assert ev['payout']==z['site'] and ev['origin']
                g=deepcopy(z['graph'])
                which,=[k for k,label in enumerate(z['basis_sources']) if label=='funded claim consumed']
                assert g['bases'][which]['axis']=='chooser'
                assert baseline.solve_graph(canonical(g))==dict(feasible=z['feasible'],risk=z['risk'])
                g['bases'].pop(which)
                assert baseline.solve_graph(canonical(g))==dict(feasible=d['feasible'],risk=d['risk'])
                assert d['feasible']==z['feasible'] and (not any(z['risk']) or any(d['risk']))
                row=dict(profile=name,entry=x['entry'],index=j,site=z['site'],in_253=panel(z),
                         old_risk=d['risk'][0],risk=z['risk'][0],evidence=ev)
                changed.append(row)
                if (i,j) in prev-curr:
                    assert z['feasible'] and not any(z['risk'])
                    removed.append(row)
    assert sum(before.values())==2848 and denominators['before']==253
    assert sum(before.values())-sum(after.values())==len(removed)
    witnesses={}
    for root,refs in read(BASE/'results.json')['old_roots'].items():
        kept=[]
        for ref in refs:
            name,i,j=ref['profile'],ref['entry'],ref['current']
            d=new[name]['entries'][i]['decisions'][j]
            if digest(canonical(d))==ref['decision_sha256'] and [i,ref['report_decision']] in new_ix[name]:
                assert baseline.solve_graph(canonical(d['graph']))==dict(feasible=True,risk=[True])
                kept.append(ref)
        witnesses[root]=kept
    return dict(profiles=len(new),scenarios=len({job for job,_ in table}),before=before,after=after,
                panel=denominators,unsupported_ir_in_panel=unsupported,remaining_entry_names=remaining,changed=changed,removed=removed,
                witnesses=witnesses,retained=sum(bool(v) for v in witnesses.values()),total_roots=123,
                new_reports=0,receipts=len(requests))

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--freeze',action='store_true')
    args=ap.parse_args()
    result=evaluate()
    if args.freeze:
        write(HERE/'results.json',result)
        files=('results.json','runs.json.gz','items.json.gz','manifest.json','controls.json','quick-ir.json.gz','panel-expected.json')
        write(HERE/'artifacts.json',{f:digest((HERE/f).read_bytes()) for f in files})
    else:
        assert result==read(HERE/'results.json')
        for f,sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/f).read_bytes())==sha
    print('remaining alerts',sum(result['after'].values()),'panel',dict(result['panel']),
          'existing GT',result['retained'],'removed',len(result['removed']))
