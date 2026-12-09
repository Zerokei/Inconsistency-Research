"""Replay anonymous graphs. Scoring and specimen identities live only in this module."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

from controls import fixtures,target_control
from study import HERE,EX,ROOT,pack
from scanner.authorization.rule import classify

ROOT_ID='vader-h14/AC-BURNSYNTH-OUTPUT-ASSET-01'
ORIGINAL='formal-c4-vader-2021-04-production-v2'

def read(path):
    return json.loads(path.read_bytes())

def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))

def replay(tree):
    if isinstance(tree,list):
        for item in tree:
            replay(item)
    if not isinstance(tree,dict):
        return
    if 'graph' in tree:
        assert set(tree['graph'])=={'terms','decisions','bases','path'}
        assert classify(tree['graph'])=={'feasible':tree['feasible'],'risk':tree['risk']}
        return
    for item in tree.values():
        replay(item)

def vader(group,hardened):
    partition,=group['partitions']
    assert partition['entry']['signature']=='sync(address,address)' and partition['asset']=='A0' and partition['key']=='A1'
    assert len(partition['domains'])==2 and len(set(partition['domains']))==2
    assert [r[1] for r in partition['credits']+partition['alternatives']]==[125,127]
    assert partition['observation'][1]==193 and partition['other']!=partition['slot']
    assert not partition['positive']['feasible'] and not partition['complement']['feasible']
    assert all(r['feasible'] for r in partition['reached'])
    link,=group['paired']
    refs=link['references']
    assert len(refs)==2+int(hardened) and all(not r['excludes_other']['feasible'] and
          all(x['feasible'] for x in r['allows_each']) for r in refs)
    names=[r['entry']['signature'].split('(')[0] for r in group['decisions']]
    assert set(names)=={'burnSynth','removeLiquidity','removeLiquidityDirectly'} and len(names)==3
    for d in group['decisions']:
        target=d['entry']['signature'].startswith('burnSynth(')
        failed=target and not hardened
        assert d['main']['feasible'] and d['main']['risk']==[failed]
        assert d['outside_positive']['feasible']==d['joint_choice']['feasible']==d['to_caller']['feasible']==failed
        assert d['outside_positive']['risk']==d['to_caller']['risk']==[failed]
        assert d['evaluations'][0]==d['evaluations'][1] and d['quantity_source'].startswith('frame:')
        assert d['slot']==partition['slot'] and d['domains']==partition['domains']
        assert d['asset']=='A0' and d['key']=='A1' and d['payment'][1]==211
        assert all(r['feasible'] and r['risk']==[False] for r in d['allowed'])
        if target:
            assert d['calc'][1]==161 and d['charge'][1]==162 and d['recipient']=='A2'
            assert any(a['slot']==d['slot'] and a['arg']==2 for a in d['reading'])
            assert len({tuple(r['debit']) for r in refs if r['entry']['signature']!=d['entry']['signature']})==1

def control_scores(rows):
    total=0
    for name,g in rows.items():
        n=len(g['entries'])
        total+=n
        assert not g['errors'] and n==(12 if name=='conflicting_domains' else 11)
        if name in ('source','renamed','equivalent'):
            d=g['decisions']
            assert len(d)==6 and len(g['partitions'])==len(g['paired'])==1
            assert [p['main']['feasible'] for p in d]==[True]*5+[False]
            assert [p['main']['risk'] for p in d]==[[False]]*4+[[True],[False]]
            assert [p['without_local_asset']['risk'] for p in d]==[[False]]*3+[[True],[True],[False]]
            assert d[2]['outside_positive']['feasible'] and d[2]['outside_positive']['risk']==[False]
            assert not d[3]['joint_choice']['feasible'] and d[4]['joint_choice']['feasible']
            assert d[3]['bases'][-1]=='payout requires this configured asset'
            assert d[2]['bases'][-1]=='caller identity required by payout path'
            if name!='renamed':
                assert [p['entry']['signature'].split('(')[0] for p in d]==[
                    'normal','single','manual','atPar','registeredSettlement','disjoint']
        else:
            assert not g['decisions']
            if name in ('no_guarded_redemption','restricted_reference'):
                assert len(g['partitions'])==len(g['paired'])==1 and not g['paired'][0]['references']
            elif name=='conflicting_domains':
                assert len(g['partitions'])==2 and all(x['ambiguous'] for x in g['partitions']) and not g['paired']
            else:
                assert not g['partitions']
    assert total==122
    return total

def audit(runs,comparisons):
    replay(runs)
    replay(comparisons)
    index=read(ROOT/'datasets/cohorts/current.json')
    cohort=ROOT/index['cohort']
    assert hashlib.sha256(cohort.read_bytes()).hexdigest()==index['cohort_sha256']
    active=read(cohort)
    assert (active['registry_version'],active['cohort_revision'])==(412,2) and ROOT_ID in active['included']
    counts=Counter()
    assert set(runs)==set(read(HERE/'manifest.json')['profiles'])
    for job,data in runs.items():
        receipt=unpack(EX/'313-role-graph-project-solve/runs'/job/'01-compile.json.gz')
        assert (data['config'],data['compiler_sha256'])==(receipt['config_sha256'],receipt['compiler_sha256'])
        assert data['uncompiled']==receipt['uncompiled']
        for g,prior in zip(data['groups'],receipt['groups'],strict=True):
            objects={(o['file'],o['name']):o['object_sha256'] for o in prior['objects'] if o['object_length']}
            assert all(e['bytecode']==objects.get((e['host_file'],e['host'])) for e in g['entries'])
            counts['entries']+=len(g['entries'])
            counts['completed']+=len(g['entries'])-len(g['errors'])
            counts['partitions']+=len(g['partitions'])
            counts['decisions']+=len(g['decisions'])
            if g['decisions']:
                assert job==ORIGINAL
                vader(g,False)
            if job=='formal-c4-benddao':
                target,=[e for e in g['entries'] if e['host']=='IsolateLiquidation' and e['signature'].startswith('isolateLiquidate(')]
                assert target['bytecode'] and all(r['entry']!=target for r in g['errors'])
    assert counts==dict(entries=557,completed=550,partitions=1,decisions=3)
    vader(comparisons['hardened'],True)
    controls=control_scores(comparisons['fixtures'])
    table=read(EX/'332-collection-path-semantics/results.json')['experiment_root_status']
    assert len(table)==57 and table[ROOT_ID]=='no_matching_witness' and table['6']=='no_matching_witness'
    table[ROOT_ID]='experiment_source_bytecode'
    strata=Counter(table.values())
    assert strata['source_bytecode']==37 and strata['experiment_source_bytecode']==5 and strata['no_matching_witness']==12
    return dict(projects=counts,real_guarded_entries=2,real_guarded_debit_sites=1,
                authored_workload=controls,authored_legal_fp_policies=1,source_strict_with_experiments=42,
                default_source_strict=37,experiment_root_status=table,experiment_strata=strata)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--freeze',type=Path)
    args=parser.parse_args()
    if not args.freeze:
        for name,h in read(HERE/'manifest.json')['sha256'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h,name
    path=args.freeze or HERE/'runs.json.gz'
    comparisons={'fixtures':fixtures(),'hardened':target_control(ORIGINAL)}
    canonical=json.loads(json.dumps(comparisons))
    result=audit(unpack(path),canonical)
    if args.freeze:
        (HERE/'runs.json.gz').write_bytes(path.read_bytes())
        (HERE/'comparisons.json.gz').write_bytes(pack(canonical))
        (HERE/'results.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    else:
        assert canonical==unpack(HERE/'comparisons.json.gz') and result==read(HERE/'results.json')
    print(dict(result['projects']),dict(result['experiment_strata']))
