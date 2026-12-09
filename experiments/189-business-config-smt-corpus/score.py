"""Join reviewed model claims with evaluation-only frozen roots after dispatch."""
import argparse
from collections import Counter
from batch import HERE, EXP, read, freeze
from collect import collect
OLD=EXP/'183-business-config-corpus'
def counts(values):
    return dict(Counter(values))

def score():
    registry={r['id']:r for r in read(OLD/'baseline.json')}
    historical={r['id'] for part in ['first','middle','last'] for r in read(OLD/f'gt-{part}.json') if r['target']}
    scope=read(HERE/'scope-review.json')
    current=historical-set(scope['outside_current'])
    cohort=read(HERE/'cohort.json')
    inventory={r['key']:r for r in read(EXP/'185-aggregate-address-writes/inventory.json')}
    front=read(OLD/'units.json')
    refs={k:r['reference']['root'] for k,r in read(EXP/'186-business-config-decider/results.json')['entries'].items() if r.get('reference')}
    previous=read(OLD/'scores.json')['all']
    oldhits=set(previous['family_hits'])
    base={k for k,r in registry.items() if r['hits']}
    groups=read(EXP/'119-source-authorization-workload/inventory.json')['projects']
    case_projects={c:g['project_id'] for g in groups for c in g['case_ids']}
    roots_by_project={}
    for k,r in registry.items():
        projects={case_projects[i['case']] for i in r['items']}
        assert len(projects)==1
        roots_by_project[k]=projects.pop()
    dev={u['project'] for u in front if u['sha'] in {x['sha256'] for x in read(EXP/'180-business-config-address/inputs.json')}}
    projects={g['project_id'] for g in groups}
    results=collect()
    assert results==read(HERE/'taint/evaluated.json')
    staged=read(HERE/'routes.json')
    reviews=read(HERE/'adjudications.json')
    assert set(reviews)=={k for k,r in results.items() if r.get('verdict')=='confirmed'}
    for k,r in reviews.items():
        if r['category'] in ('TP','Other_TP'):
            assert roots_by_project[r['root']]==inventory[k]['project']
            if r['category']=='TP': assert r['root'] in current
    def report(selection):
        roots={k for k,p in roots_by_project.items() if p in selection}
        eligible=roots & current
        keys={k for k,r in inventory.items() if r['project'] in selection}
        alarms={k:v for k,v in reviews.items() if k in keys}
        def kinds(category):return {v['root'] for v in alarms.values() if v['category']==category}
        hit,fp,other=kinds('TP'),kinds('FP'),kinds('Other_TP')
        observed=hit|other
        missing=eligible-hit
        def sorted_ids(ids): return sorted(ids,key=lambda v:(not v.isdigit(),int(v) if v.isdigit() else v))
        return dict(projects=len(selection),scanner_gt=len(roots),historical_gt=len(roots&historical),family_gt=len(eligible),
            static=len(keys),static_groups=counts(cohort[k]['group'] for k in keys),
            routes=counts(v for k,v in staged.items() if k in keys),taint=len(keys&results.keys()),
            decisions=counts(r.get('verdict',r['status']) for k,r in results.items() if k in keys),
            entry_review=counts(r['category'] for r in alarms.values()), TP=len(hit),FP=len(fp),Other_TP=len(other),
            outside_registry=len(kinds('external')), FN=len(missing), unavailable=sorted_ids(missing & set(scope['unavailable_current'])),
            precision=len(hit)/(len(hit)+len(fp)),recall=len(hit)/len(eligible),
            recall_evaluable=len(hit)/len(eligible-set(scope['unavailable_current'])),historical_recall=len(hit)/len(roots&historical),
            family_hits=sorted_ids(hit),family_misses=sorted_ids(missing),other_hits=sorted_ids(other),
            new_over_scanner=sorted_ids(observed-base),scanner_union=len((base&roots)|observed),
            gained_from_182=sorted_ids(hit-oldhits),lost_from_182=sorted_ids((oldhits&roots)-hit),
            entry_confirmed=len(alarms),fp_groups=sorted(fp))
    report_groups={k:report(v) for k,v in [('development',dev),('remaining',projects-dev),('all',projects)]}
    funnel={}
    for g in ['gated','unproven']:
        keys={k for k,r in cohort.items() if r['group']==g}
        gold=keys&refs.keys()
        funnel[g]=dict(entrances=len(keys),route=counts(staged[k] for k in keys),
            taint=len(keys&results.keys()),reference=len(gold),reference_routed=len(gold&results.keys()),
            reference_hit=sum(reviews.get(k,{}).get('root')==refs[k] for k in gold))
    return dict(groups=report_groups,funnel=funnel,known_22={refs[k]:dict(key=k,route=staged[k],
        final=results[k].get('verdict',results[k]['status']) if k in results else 'deferred',
        matched=reviews.get(k,{}).get('root')==refs[k]) for k in refs})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--freeze',action='store_true');opt=p.parse_args()
    s=score();path=HERE/'scores.json'
    if opt.freeze: freeze(path,s)
    assert s==read(path)
    for name,v in s['groups'].items():
        print(name,{k:v[k] for k in ('TP','FP','Other_TP','FN','precision','recall','taint','new_over_scanner')})
