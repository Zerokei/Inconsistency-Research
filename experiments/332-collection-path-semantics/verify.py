"""Score after compilation. Replay each anonymous graph and recompile the controls."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from controls import fixtures,target_controls
from study import HERE,EX,ROOT,JOBS,classify,digest,pack

def read(path):
    return json.loads(path.read_bytes())

def unzip(path):
    return json.loads(gzip.decompress(path.read_bytes()))

def answers(rows):
    for row in rows:
        for key in ('ir','slice'):
            if key not in row:
                continue
            values=row[key]
            records=[values['completion'],*values['decisions']]
            records.extend(d['immutable'] for d in values['decisions'] if 'immutable' in d)
            for r in records:
                assert classify(r['graph'])==dict(feasible=r['feasible'],risk=r['risk'])

def score_target(row,accepted):
    trace=row['trace']
    assert row['array_args']==[3,4,5] and row['entry']['bytecode']
    guards=[t for t in trace if t['kind']=='guard']
    assert [(t['site'][1],t['value']) for t in guards[:2]]==[(1217,accepted),(1224,True)]
    seen={t['source'][1] for t in trace if t['kind']=='size' and t['source'][0]=='argument'}
    assert seen=={3,4,5}
    alloc,=[t for t in trace if t['kind']=='allocation']
    assert alloc['size_source']==['argument',3] and alloc['length']=='0'
    assert any(t['kind']=='size' and t['source']==alloc['source'] and t['value']=='0' for t in trace)
    loops=[t for t in trace if t['kind']=='zero_iterations']
    assert [t['site'][1] for t in loops]==[1220,1229]
    recover,=loops[0]['skipped_calls']
    member,=loops[1]['skipped_calls']
    assert recover['type'].startswith('t_function_ecrecover') and member['declaration']>0
    assert [t['site'][1] for t in (recover,member)]==[1221,1230]
    s=row['slice']
    assert len(s['decisions'])==1 and s['completion']['feasible']==accepted
    d=s['decisions'][0]
    assert d['site'][1]==1134 and d['kind']=='ledger credit' and d['scope']['object']=='A2'
    assert d['feasible']==accepted and d['risk']==[accepted] and 'immutable' not in d
    assert not s['unknown'] and not s['semantic_sites']
    return d

def score(runs,controls):
    current=read(ROOT/'datasets/cohorts/current.json')
    cohort=read(ROOT/current['cohort'])
    assert digest((ROOT/current['cohort']).read_bytes())==current['cohort_sha256']
    assert (cohort['registry_version'],cohort['cohort_revision'])==(412,2)
    assert '35' in cohort['included']
    counters=Counter()
    real=[]
    for job in JOBS:
        data=runs[job]
        prior=unzip(EX/'313-role-graph-project-solve/runs'/job/'01-compile.json.gz')
        assert (data['compiler_sha256'],data['config'])==(prior['compiler_sha256'],prior['config_sha256'])
        for rows,g in zip(data['groups'],prior['groups'],strict=True):
            answers(rows)
            hashes={(o['file'],o['name']):o['object_sha256'] for o in g['objects'] if o['object_length']}
            for r in rows:
                e=r['entry']
                assert hashes.get((e['host_file'],e['host']))==e['bytecode']
                counters['entries']+=1
                counters['bytecode_entries']+=bool(e['bytecode'])
                counters['array_entries']+=bool(r['array_args'])
                if not r['array_args']:
                    continue
                if not e['bytecode']:
                    counters['array_without_bytecode']+=1
                elif 'slice' not in r:
                    counters['array_unsupported']+=1
                    assert r['limit']
                else:
                    counters['completed']+=1
                    if job==JOBS[0]:
                        score_target(r,True)
                        old,=r['ir']['decisions']
                        assert old['site']==r['slice']['decisions'][0]['site'] and old['risk']==[True]
                        assert any(x['formula'][0]=='pred' for x in r['ir']['guards'] if x['site'][1]==1224)
                    else:
                        assert r['slice']['completion']['feasible'] and not r['slice']['decisions']
                        real.append([job,e['host'],e['signature']])
    assert counters==dict(entries=252,bytecode_entries=194,array_entries=17,array_without_bytecode=3,
                          array_unsupported=3,completed=11)
    assert len(real)==10
    for label,group in controls['target'].items():
        answers(group['rows'])
        r,=[r for r in group['rows'] if r['array_args']]
        score_target(r,label=='renamed')
    expected={
        'requireMember':(False,1),'optionalMembers':(True,1),'equivalentGuard':(True,1),
        'unrelatedGate':(True,1),'counted':(False,1),'copies':(False,1),'sameSize':(True,0),
        'skippedEffect':(True,0),'afterCheck':(False,1),'inspectFirst':'array index read',
        'postTest':'post-test loop','storageBound':'loop not proven empty',
    }
    base=controls['legal']['source']['rows']
    assert set(expected)=={r['entry']['signature'].split('(')[0] for r in base}
    ablation={}
    for label,group in controls['legal'].items():
        rows=group['rows']
        answers(rows)
        counts=Counter()
        for old,r in zip(base,rows,strict=True):
            name=old['entry']['signature'].split('(')[0]
            result=expected[name]
            assert r['entry']['line']==old['entry']['line'] or label=='while'
            if isinstance(result,str):
                assert r['limit']==result
                counts['unsupported']+=1
                continue
            d=r['slice']['decisions']
            assert (r['slice']['completion']['feasible'],len(d))==result
            counts['completed']+=1
            for item in d:
                assert item.get('immutable',item)['risk']==[False]
                if name in {'optionalMembers','equivalentGuard','unrelatedGate'}:
                    assert len(item['immutable']['guards'])==1
                    assert item['risk']==[label=='renamed']
                counts['without_immutable_risks']+=sum(item['risk'])
        ablation[label]=counts
    statuses=read(EX/'331-scalar-claim-transfer/results.json')['experiment_root_status']
    assert len(statuses)==57 and statuses['35']=='no_matching_witness'
    statuses['35']='experiment_source_bytecode'
    strata=Counter(statuses.values())
    assert strata['source_bytecode']==37 and strata['experiment_source_bytecode']==4
    return dict(project_totals=counters,real_comparison_entries=real, legal_controls=ablation,
                target_nonempty_control='infeasible',default_source_strict=37,
                source_strict_with_experiments=41,experiment_root_status=statuses,experiment_strata=strata)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--freeze',type=Path)
    args=cli.parse_args()
    if not args.freeze:
        for name,h in read(HERE/'manifest.json')['sha256'].items():
            assert digest((ROOT/name).read_bytes())==h,name
    path=args.freeze or HERE/'runs.json.gz'
    controls={'legal':fixtures(),'target':target_controls()}
    # Canonical JSON representation for tuples in the evidence map.
    controls=json.loads(json.dumps(controls))
    result=score(unzip(path),controls)
    if args.freeze:
        (HERE/'runs.json.gz').write_bytes(path.read_bytes())
        (HERE/'controls.json.gz').write_bytes(pack(controls))
        (HERE/'results.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    else:
        assert controls==unzip(HERE/'controls.json.gz') and result==read(HERE/'results.json')
    print(dict(result['project_totals']),dict(result['experiment_strata']),result['legal_controls'])
