"""Recompute the two project cohorts, the frozen root metrics and Scanner union."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
def read(name):
    return json.loads((HERE/name).read_bytes())

def score():
    registry=read('baseline.json')
    baseline={r['id']:r for r in registry}
    family=[r for part in ('first','middle','last') for r in read(f'gt-{part}.json')]
    assert [r['id'] for r in family]==list(baseline) and len(family)==167
    projects=read('../119-source-authorization-workload/inventory.json')['projects']
    case_project={case:p['project_id'] for p in projects for case in p['case_ids']}
    def project(row):
        ids={case_project[i['case']] for i in row['items']}
        assert len(ids)==1
        return ids.pop()
    dev={s['project'] for s in read('units.json') if s['sha'] in
         {i['sha256'] for i in read('../180-business-config-address/inputs.json')}}
    all_projects=set(case_project.values())
    assert len(dev)==4 and len(all_projects)==99
    inv={r['key']:r for r in read('inventory.json')}
    results=read('results.json')
    reviews=read('adjudications.json')
    assert inv.keys()==results.keys()
    assert {k for k,r in results.items() if r.get('verdict')=='confirmed'}==reviews.keys()
    roots={r['id'] for r in family if r['target']}
    for k,r in reviews.items():
        if r['verdict'] in ('TP','Other_TP'):
            assert project(baseline[r['root']])==inv[k]['project']
            assert (r['root'] in roots)==(r['verdict']=='TP')
    base_covered={r['id'] for r in registry if r['hits']}
    assert len(base_covered)==106
    blocked_files={p for u,s in zip(read('units.json'),read('front.json'),strict=True)
                   if s['state']=='no_typed_ast' for p in u['aliases']}
    def group(selected):
        ids={r['id'] for r in registry if project(r) in selected}
        eligible=roots & ids
        keys={k for k,r in inv.items() if r['project'] in selected}
        alarms=[r for k,r in reviews.items() if k in keys]
        def by_kind(kind):
            return {r['root'] for r in alarms if r['verdict']==kind}
        hits=by_kind('TP'); fps=by_kind('FP'); other=by_kind('Other_TP')
        missed=eligible-hits
        blocked={r['id'] for r in family if r['id'] in missed and r['evidence'] and
                 all(pos.rsplit(':',1)[0] in blocked_files for pos in r['evidence'])}
        observed=hits|other
        return dict(projects=len(selected), gt=len(ids), family_gt=len(eligible),
            projects_with_tasks=len({inv[k]['project'] for k in keys}),tasks=len(keys),
            decisions=dict(Counter(results[k].get('verdict',results[k]['status']) for k in keys)),
            alarm_entries=len(alarms), entry_review=dict(Counter(r['verdict'] for r in alarms)),
            TP=len(hits), FP=len(fps), Other_TP=len(other), outside_registry=len(by_kind('external')),
            FN_analyzable=len(missed-blocked), unavailable=len(blocked),
            precision=len(hits)/(len(hits)+len(fps)), recall_all=len(hits)/len(eligible),
            recall_evaluable=len(hits)/(len(eligible)-len(blocked)),
            entry_precision=sum(r['verdict']=='TP' for r in alarms)/sum(r['verdict'] in ('TP','FP') for r in alarms),
            recall_all_scanner=len(observed)/len(ids), before=len(ids & base_covered),
            after=len((ids & base_covered)|observed),new=sorted(observed-base_covered),
            family_hits=sorted(hits), other_hits=sorted(other), missed_evaluable=sorted(missed-blocked),
            unavailable_gt=sorted(blocked), extra=sorted(by_kind('external')))
    groups={name:group(ps) for name,ps in [('development',dev),('remaining',all_projects-dev),('all',all_projects)]}
    assert groups['all']['TP']+groups['all']['FN_analyzable']+groups['all']['unavailable']==len(roots)
    return groups

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    args=ap.parse_args()
    result=score()
    refs={f'datasets/test_cases/{i["case"]}/description/assets/evaluation-reference.json'
          for r in read('baseline.json') for i in r['items']}
    files=['manifest.json','requests.json','results.json','adjudications.json','inventory.json',
           'baseline.json','front.json','score.py',*(f'gt-{p}.json' for p in ('first','middle','last'))]
    paths=[HERE/f for f in files]+sorted((HERE/'receipts').glob('*.json'))+[ROOT/f for f in sorted(refs)]
    pins={str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in paths}
    if args.freeze:
        for name,value in [('scores.json',result),('evidence-lock.json',pins)]:
            p=HERE/name
            if not p.exists():
                with p.open('x') as f:
                    json.dump(value,f,ensure_ascii=False,indent=2); f.write('\n')
    assert result==read('scores.json') and pins==read('evidence-lock.json')
    for k,g in result.items():
        print(k,{field:val for field,val in g.items() if not isinstance(val,list) or field=='new'})
