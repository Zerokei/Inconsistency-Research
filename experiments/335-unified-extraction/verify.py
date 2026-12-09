"""Score one Scanner selection against the frozen root references. No GT enters extraction."""
import argparse
from collections import Counter
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
BASE = EX/'324-scanner-authorization-graph'
sys.path[:0] = [str(BASE),str(ROOT/'Scanner')]
from score import score, classify
from scanner.source import canonical


def read(p):
    raw = p.read_bytes()
    return json.loads(gzip.decompress(raw) if p.suffix=='.gz' else raw)


def experiment(n, name):
    return next(EX.glob(f'{n}-*'))/name


def collect(folder):
    records = {}
    for f in sorted(folder.glob('*/report.json')):
        r = read(f)
        records[f.parent.name] = dict(sources=r['sources'], compiler=r['compiler'],
            implementation=r['implementation_sha256'], config=r['config_sha256'],
            stages={k:dict(status=s['status'],issues=s['issues']) for k,s in r['detectors'].items()},
            **read(f.with_name('authorization-graphs.json')))
    return records


def conditioned(decision, extra):
    graph = deepcopy(decision['graph'])
    graph['path'].extend(extra)
    return classify(graph)


def varying(d):
    """Two copies share all primitive values except the selected asset input."""
    g = deepcopy(d['graph'])
    changed = {}
    object_id = g['decisions'][0]['object']
    assert g['terms'][object_id] == ['atom']
    changed[object_id] = len(g['terms'])
    g['terms'].append(['atom'])
    for i,(op,*args) in enumerate(d['graph']['terms']):
        offset = 1 if op=='uf' else 0
        if op in ('atom','integer','constant') or not any(j in changed for j in args[offset:]):
            continue
        changed[i] = len(g['terms'])
        g['terms'].append([op,*args[:offset],*(changed.get(j,j) for j in args[offset:])])
    g['path'].extend(changed[j] for j in d['graph']['path'] if j in changed)
    g['path'].append(len(g['terms']))
    g['terms'].append(['ne',object_id,changed[object_id]])
    return classify(g)['feasible']


def audit(runs):
    old = read(experiment(329,'runs.json.gz'))
    assert runs.keys()==old.keys() and len(runs)==68
    implementations = {r['implementation'] for r in runs.values()}
    assert len(implementations)==1
    counts=Counter()
    existing_changes=[]
    extras=Counter()
    new_entries=set()
    duplicate_risks=0
    for job,r in runs.items():
        prev = old[job]
        assert (r['sources'],r['compiler'])==(prev['sources'],prev['compiler']),job
        assert r['semantic_requests']==prev['semantic_requests'],job
        for a,b in zip(prev['entries'],r['entries'],strict=True):
            assert a['entry']==b['entry'] and a['limitations']==b['limitations']
            counts['entries']+=1
            standard=[d for d in b['decisions'] if 'semantic_evidence' not in d]
            for x,y in zip(a['decisions'],standard,strict=True):
                for k in ('family','kind','effect','site','operands'):
                    assert x[k]==y[k],(job,k,x['site'])
                counts['previous_decisions']+=1
                if x!=y:
                    counts['previous_graphs_updated']+=1
                    assert 'required immutable identity' in y['basis_sources']
                    if (x['feasible'],x['risk'])!=(y['feasible'],y['risk']):
                        existing_changes.append(dict(job=job,entry=b['entry'],site=y['site'],old=x['risk'],new=y['risk']))
            for d in b['decisions']:
                if 'semantic_evidence' not in d:
                    continue
                assert classify(d['graph'])==dict(feasible=d['feasible'],risk=d['risk'])
                extras[d['kind'],d['risk'][0]]+=1
                if d['risk'][0]:
                    new_entries.add((job,tuple(sorted(b['entry'].items()))))
                    if 'empty_arrays' in d['semantic_evidence'] and any(
                        z['risk'][0] and all(z[k]==d[k] for k in ('kind','family','site','operands')) for z in standard):
                        duplicate_risks+=1
    core=score({j:runs[j] for j in read(BASE/'runs.json.gz')})
    prior_core=read(BASE/'results.json')
    for k in ('strict_roots','evidence','core','legal_debits','credits','payees','controls','anonymous_compatibility'):
        assert core[k]==prior_core[k],k
    baseline=read(experiment(327,'results.json'))
    for d in baseline['delta']:
        assert any(row['entry']==d['entry'] and any(x['kind']=='redeemable debit' and
            x['risk']==[True] and x['site']==d['site'] and x['redemption_evidence']==d['proof']
            for x in row['decisions']) for row in runs[d['job']]['entries'])
    statuses=baseline['roots'].copy()
    assert len(statuses)==57 and list(statuses.values()).count('source_bytecode')==37
    ref={r['root']:r for r in read(experiment(325,'results.json'))['roots']}

    def project(job):
        return runs.get(job) or runs[job+'--1']

    def find(job,host,fn,kind):
        return [(r['entry'],d) for r in project(job)['entries'] if r['entry']['host']==host and
                r['entry']['signature'].split('(')[0]==fn for d in r['decisions'] if d['kind']==kind]

    hits={}
    def accept(root,entry,d):
        assert any(e['entry']==entry and e['bytecode'] for e in ref[root]['entries'])
        assert d['risk']==[True] and d['feasible'] and statuses[root]=='no_matching_witness'
        hits[root]=dict(entry=entry,site=d['site'],kind=d['kind'])
        statuses[root]='source_bytecode'

    for root,host,fn,line in [('12','LeetSwapV2Pair','_transferFeesSupportingTaxTokens',864),
                              ('52','ProtocolFeeVault','sellTokenForLRC',422)]:
        ds=find(ref[root]['scenarios'][0],host,fn,'custody asset choice')
        assert len(ds)==(1 if root=='12' else 2)
        for entry,d in ds:
            assert d['site'][1]==line and d['operands']['object']=='A0' and d['operands']['scope'][0]=='S'
            assert d['feasible'] and d['risk']==[True] and not d['basis_sources'] and varying(d)
        if root=='52':
            entry,d=next((e,x) for e,x in ds if x['semantic_evidence']['onward'])
            follow,=d['semantic_evidence']['onward']
            assert follow['method']=='sellToken' and follow['site'][1]==893
            assert conditioned(d,[follow['condition']])==dict(feasible=True,risk=[True])
        accept(root,entry,d)

    entry,d=find('formal-c4-maple','MapleLoan','makePayment','scalar claim transfer')[0]
    ev=d['semantic_evidence']
    assert [ev[k]['guard_sites'][0][1] for k in ('origin','recipient')]==[66,162]
    assert [ev[k]['charge'][1] for k in ('origin','recipient')]==[149,237]
    assert [ev[k][1] for k in ('debit','credit')]==[163,165] and ev['funding']
    assert ev['arithmetic']['answers']==['sat','sat','unsat','sat']
    vals=d['values']
    graph=deepcopy(d['graph'])
    for a,b in [(ev['surplus'],'0'),('A0','0')]:
        graph['path'].append(len(graph['terms']))
        graph['terms'].append(['eq',vals[a],vals[b]])
    assert classify(graph)==dict(feasible=True,risk=[True])
    accept('105',entry,d)

    candidates=find(ref['35']['scenarios'][0],'BGeoToken','mint','ledger credit')
    (entry,d),=[(e,x) for e,x in candidates if 'semantic_evidence' in x]
    ev=d['semantic_evidence']
    assert ev['empty_arrays']==[3,4,5] and d['site'][1]==1134 and d['operands']['object']=='A2'
    assert [(t['site'][1],t['value']) for t in ev['trace'] if t['kind']=='guard'][:2]==[(1217,True),(1224,True)]
    loops=[t for t in ev['trace'] if t['kind']=='zero_iterations']
    assert [t['site'][1] for t in loops]==[1220,1229]
    assert loops[0]['skipped_calls'][0]['type'].startswith('t_function_ecrecover')
    assert loops[1]['skipped_calls'][0]['site'][1]==1230
    accept('35',entry,d)

    key='vader-h14/AC-BURNSYNTH-OUTPUT-ASSET-01'
    job=ref[key]['scenarios'][0]
    (entry,d),=find(job,'Pools','burnSynth','reserve payout asset')
    ev=d['semantic_evidence']
    assert (ev['computation'][1],ev['debit'][1],d['site'][1])==(161,162,211)
    assert ev['evaluations'][0]==ev['evaluations'][1] and ev['quantity_source'].startswith('frame:')
    assert d['operands']['object']=='A0' and d['operands']['scope'][-1]=='A1'
    assert len(ev['roles'])==2 and varying(d)
    assert [[c[1] for c in p['credits']+p['alternatives']] for p in ev['partitions']]==[[125,127]]
    assert {r['entry']['signature'].split('(')[0] for r in ev['references']}=={'removeLiquidity','removeLiquidityDirectly'}
    for r in ev['references']:
        assert not r['excludes_other']['feasible'] and all(x['feasible'] for x in r['allows_each'])
    accept(key,entry,d)

    legal={}
    for name,item in read(experiment(330,'results.json'))['legal_entries'].items():
        host,fn=name.split('.')
        ds=find(item['job'],host,fn,'custody asset choice')
        assert len(ds)==item['decisions'] and all(d['feasible'] and d['risk']==[item['false_positive']] for _,d in ds)
        legal[name]=item['false_positive']
    for fn in ('removeLiquidity','removeLiquidityDirectly'):
        (_,d),=find(job,'Pools',fn,'reserve payout asset')
        assert d['feasible'] and d['risk']==[False]
        legal['Pools.'+fn]=False
    # An alarm at an entry of an uncredited root also has to concern the registered operation.
    other = []
    for root, row in ref.items():
        if statuses[root]=='source_bytecode':
            continue
        for observation in row['entries']:
            job=observation['job']
            actual=project(job) if observation['profile']==1 else runs[f"{job}--{observation['profile']}"]
            for entry in actual['entries']:
                if entry['entry']!=observation['entry']:
                    continue
                for d in entry['decisions']:
                    if d['risk']==[True] and 'semantic_evidence' in d:
                        other.append(dict(root=root,entry=entry['entry'],kind=d['kind'],site=d['site']))
    assert [(o['root'],o['kind'],o['site'][1]) for o in other]==[
        ('vader-h14/AC-LP-COLLATERAL-CONSENT-01','custody asset choice',line) for line in (366,369)]
    assert read(HERE/'controls.json')['implementation']==next(iter(implementations))
    return dict(implementation=implementations.pop(), runs=len(runs), counts=counts, other_root_alarms=other,
                previous_answer_changes=existing_changes, previous_strict=37, new_roots=hits,
                source_strict=sum(s=='source_bytecode' for s in statuses.values()),root_status=statuses,
                added_decisions={f'{k}/{v}':n for (k,v),n in sorted(extras.items())},
                added_risk_profile_entries=len(new_entries),duplicate_risk_paths=duplicate_risks,legal=legal)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--freeze',type=Path)
    args=p.parse_args()
    runs=collect(args.freeze) if args.freeze else read(HERE/'runs.json.gz')
    result=audit(runs)
    if args.freeze:
        (HERE/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        (HERE/'runs.json.gz').write_bytes(gzip.compress(canonical(runs),mtime=0))
    else:
        assert result==read(HERE/'results.json')
        for file,expected in read(HERE/'manifest.json')['sha256'].items():
            assert hashlib.sha256((ROOT/file).read_bytes()).hexdigest()==expected,file
    print(result['source_strict'],result['counts'],result['previous_answer_changes'])
