"""Compare every prior decision and score only root-matched evidence from the default CLI."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PRIOR=next(HERE.parent.glob('335-*'))
sys.path[:0]=[str(PRIOR),str(ROOT/'Scanner')]
import importlib.util
spec=importlib.util.spec_from_file_location('prior_measurement',PRIOR/'verify.py')
prior=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
from scanner.authorization.rule import classify
from scanner.source import canonical
from scanner.authorization.decider import CreditDecider

KINDS={'registered policy selection','registered instruction','registered record delivery'}
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


def source_profile(runs, reference):
    job, number = reference['job'], reference['profile']
    if number == 1 and job in runs:
        return job
    key = f'{job}--{number}'
    assert key in runs, key
    return key


def remaining_entries(runs, references, roots):
    remaining = {}
    for root, status in roots.items():
        if status == 'source_bytecode':
            continue
        observations = []
        for ref in references[root]['entries']:
            job = source_profile(runs, ref)
            entry, = (r for r in runs[job]['entries'] if r['entry'] == ref['entry'])
            decisions = entry['decisions']
            observations.append(dict(job=job, entry=entry['entry'], bytecode=ref['bytecode'],
                                     decisions=len(decisions), risky=sum(d['risk'][0] for d in decisions)))
        remaining[root] = dict(project=references[root]['project'], status=status, entries=observations)
    return remaining


def audit(runs):
    old=prior.read(PRIOR/'runs.json.gz')
    frozen=prior.read(PRIOR/'results.json')
    assert prior.audit(old) == frozen
    assert runs.keys()==old.keys() and len(runs)==68
    versions={p['implementation'] for p in runs.values()}
    assert len(versions)==1
    counts=Counter()
    novel=[]
    stage_changes=[]
    roots=frozen['root_status'].copy()
    assert list(roots.values()).count('source_bytecode')==42
    manifest=prior.read(next(HERE.parent.glob('325-*'))/'results.json')
    references={r['root']:r for r in manifest['roots']}
    assert set(references) == set(roots) and len(roots) == 57
    for j,r in runs.items():
        before=old[j]
        assert (r['sources'],r['compiler'])==(before['sources'],before['compiler']),j
        for x,y in zip(before['entries'],r['entries'],strict=True):
            assert (x['entry'],x['limitations'])==(y['entry'],y['limitations']),(j,x['entry'])
            standard=[d for d in y['decisions'] if d['kind'] not in KINDS]
            assert x['decisions']==standard,(j,x['entry'])
            assert x['semantic_sites']==[s for s in y['semantic_sites'] if s.get('kind')!='record beneficiary']
            counts['entries']+=1
            counts['unchanged_decisions']+=len(standard)
            for d in y['decisions']:
                if d['kind'] not in KINDS:
                    continue
                assert classify(d['graph'])==dict(feasible=d['feasible'],risk=d['risk'])
                novel.append((j,y['entry'],d))
        for k,stage in r['stages'].items():
            if stage!=before['stages'][k]:
                stage_changes.append(dict(job=j,family=k,added=sorted(set(stage['issues'])-set(before['stages'][k]['issues'])),
                                          removed=sorted(set(before['stages'][k]['issues'])-set(stage['issues']))))
        assert all(s in r['semantic_requests'] for s in before['semantic_requests']),j
    rows=[]
    for root,kind in [('43','registered policy selection'),('86','registered instruction'),('6','registered record delivery')]:
        ref=references[root]
        ds=[(j,e,d) for j,e,d in novel if d['kind']==kind and d['feasible'] and d['risk']==[True] and
            any(p['entry']==e and p['bytecode'] and j==source_profile(runs,p) for p in ref['entries'])]
        assert ds,root
        for j,e,d in ds:
            ev=d['semantic_evidence']
            if kind=='registered policy selection':
                assert ev['attestation'][1]==790 and ev['grant'][1]==791 and ev['use'][1]==1615
                assert any(c['site'][1]==1026 for c in ev['registration'])
            elif kind=='registered instruction':
                assert ev['default']==0 and ev['compiler'].startswith('0.6.12') and ev['instruction'][1]==376
                assert {c['site'][1] for c in ev['registration']}=={141,148}
                outcomes={x['guard']:x['outcome'] for x in ev['checks']}
                assert outcomes[1] and not outcomes[2] and outcomes[3] and 3 in ev['route']
            elif kind=='registered record delivery':
                assert [ev[k][1] for k in ('registration','consideration','read','close','delivery')]==[257,258,448,452,731]
                assert ev['settlement'][0][1]==456 and ev['collection']=='A2'
                assert ev['role_field']!=ev['amount_field'] and ev['semantic_request']
                assert d['operands']['object']=='U' and 'record participant receiving the consideration' in d['basis_sources']
            else:
                raise AssertionError(f'Unreviewed operation: {kind}')
            rows.append(dict(root=root,job=j,entry=e,site=d['site'],kind=kind,operands=d['operands'],evidence=ev))
        roots[root]='source_bytecode'
    controls=prior.read(HERE/'controls.json')
    assert {r['implementation'] for r in controls.values()}==versions
    assert {name:r['risks'] for name,r in controls.items()}=={
        'policy-renamed':2,'policy-authorized':0,'policy-no-consumer':0,'instruction-reordered':2,
        'instruction-conjunction':0,'instruction-early-exit':0,'record-same-recipient':0,
        'record-unrelated-refund':0,'record-equivalent-decode':1,'record-upstream-fix':0}
    for name in ('policy-authorized','record-same-recipient','record-upstream-fix'):
        assert any(d['feasible'] and not d['risk'] for d in controls[name]['decisions']),name
    for proof in controls['record-upstream-fix']['proof']:
        assert classify(proof['graph']) == {'feasible': True, 'risk': [False]}
        assert any(row['kind']=='registered record delivery' and row['site']==proof['evidence']['delivery']
                   for row in rows)
    assert controls['record-upstream-fix']['proof']
    checker=CreditDecider(HERE/'cache',False,False)
    packets=prior.read(HERE/'requests.json')
    answers=[checker.beneficiary(c)['choice'] for c in packets]
    assert answers==['yes','no','no']
    assert prior.read(HERE/'bytecode.json')==prior.read(PRIOR/'bytecode.json')
    assert digest(ROOT/'Scanner/scanner/authorization/rule.py')==prior.read(PRIOR/'manifest.json')['sha256']['Scanner/scanner/authorization/rule.py']
    assert not stage_changes,stage_changes
    return dict(registry_version=412,cohort_revision=2,scoring_revision=2,profiles=len(runs),implementation=next(iter(versions)),
                source_strict=list(roots.values()).count('source_bytecode'),retained=42,root_status=roots,counts=counts,
                new_decisions=len(novel),new_risky_decisions=sum(d['risk'][0] for _,_,d in novel),
                new_risky_entries=len({(j,tuple(sorted(e.items()))) for j,e,d in novel if d['risk'][0]}),
                witnesses=rows,stage_changes=stage_changes,semantic_choices=answers,
                remaining=remaining_entries(runs,references,roots))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--freeze',type=Path)
    args=parser.parse_args()
    runs=prior.collect(args.freeze) if args.freeze else prior.read(HERE/'runs.json.gz')
    result=audit(runs)
    if args.freeze:
        (HERE/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        (HERE/'runs.json.gz').write_bytes(gzip.compress(canonical(runs),mtime=0))
    else:
        assert result==prior.read(HERE/'results.json')
        for path,expected in prior.read(HERE/'manifest.json')['sha256'].items():
            assert digest(ROOT/path)==expected,path
    print(result['source_strict'],result['counts'],result['new_risky_entries'])
