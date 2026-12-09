"""Score frozen post-review labels on registry 237; no model transport."""
import argparse
from collections import Counter
from pathlib import Path

from cohort import read
from evaluate import freeze

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BASE = EXP / '183-business-config-corpus'
PRIOR = EXP / '189-business-config-smt-corpus'


def ids(values):
    return sorted(values, key=lambda v:(not v.isdigit(), int(v) if v.isdigit() else v))


def score():
    registry = {r['id']:r for r in read(BASE/'baseline.json')}
    excluded = read(PRIOR/'scope-review.json')
    family = {r['id'] for part in ('first','middle','last') for r in read(BASE/f'gt-{part}.json') if r['target']}
    current = family - set(excluded['outside_current'])
    historical = read(PRIOR/'scores.json')['groups']['all']
    dev_shas = {r['sha256'] for r in read(EXP/'180-business-config-address/inputs.json')}
    units = read(BASE/'units.json')
    dev = {u['project'] for u in units if u['sha'] in dev_shas}
    grouping = read(EXP/'119-source-authorization-workload/inventory.json')['projects']
    case_project = {c:p['project_id'] for p in grouping for c in p['case_ids']}
    by_root = {}
    for k,r in registry.items():
        project, = {case_project[item['case']] for item in r['items']}
        by_root[k] = project
    inventory = {r['key']:r for r in read(HERE/'inventory.json')}
    cohort = read(HERE/'cohort.json')
    routes = read(HERE/'routes.json')
    final = read(HERE/'taint/evaluated.json')
    reviews = read(HERE/'adjudications.json')
    assert set(reviews) == {k for k,r in final.items() if r.get('verdict') == 'confirmed'}
    for k,r in reviews.items():
        assert r['category'] in {'TP','Other_TP','FP','external','pending'}
        if r['category'] in {'TP','Other_TP'}:
            assert by_root[r['root']] == inventory[k]['project']
        if r['category'] == 'TP':
            assert r['root'] in current
    reference = {v['key']:root for root,v in read(PRIOR/'scores.json')['known_22'].items()}
    five = read(EXP/'190-business-config-transfers/reference.json')
    reference.update({r['key']:str(r['gt']) for r in five})
    funnel = []
    for k,root in sorted(reference.items()):
        verdict = final.get(k,{})
        funnel.append(dict(gt=root, key=k, static=k in cohort, group=cohort.get(k,{}).get('group'),
                           route=routes.get(k), final=verdict.get('verdict',verdict.get('status')),
                           hit=reviews.get(k,{}).get('category')=='TP' and reviews[k]['root']==root))
    pre_scanner = {k for k,r in registry.items() if r['hits']}
    old182 = set(read(BASE/'scores.json')['all']['family_hits'])
    def group(projects):
        selection = {k for k,p in by_root.items() if p in projects}
        keys = {k for k,r in inventory.items() if r['project'] in projects}
        labels = [r for k,r in reviews.items() if k in keys]
        def roots(category):
            return {r['root'] for r in labels if r['category']==category}
        hit, other, fp = roots('TP'), roots('Other_TP'), roots('FP')
        relevant = current & selection
        prior = set(historical['family_hits']) & selection
        missing = relevant - hit
        assert not (hit & other)
        return dict(projects=len(projects), static=len(keys), group=Counter(cohort[k]['group'] for k in keys),
                    routes=Counter(routes[k] for k in keys if k in routes), taint=len(keys & final.keys()),
                    verdicts=Counter(r.get('verdict',r['status']) for k,r in final.items() if k in keys),
                    confirmed_entries=len(labels), entry_labels=Counter(r['category'] for r in labels),
                    family_gt=len(relevant), TP=len(hit), Other_TP=len(other), FP=len(fp), FN=len(missing),
                    external=len(roots('external')), pending=len(roots('pending')),
                    precision=len(hit)/(len(hit)+len(fp)) if hit or fp else None,
                    recall=len(hit)/len(relevant), evaluable_recall=len(hit)/len(relevant-set(excluded['unavailable_current'])),
                    family_hits=ids(hit), other_hits=ids(other), fp_groups=sorted(fp), misses=ids(missing),
                    gained_from_189=ids(hit-prior), lost_from_189=ids(prior-hit),
                    gained_from_182=ids(hit-old182), lost_from_182=ids((old182 & selection)-hit),
                    new_over_scanner=ids((hit|other)-pre_scanner), scanner_union=len((pre_scanner&selection)|hit|other))
    projects = set(case_project.values())
    output = {k:group(p) for k,p in [('development',dev),('remaining',projects-dev),('all',projects)]}
    return dict(registry_version=237, groups=output, reference_entries=funnel)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--freeze',action='store_true')
    opt=parser.parse_args()
    result=score()
    if opt.freeze:
        freeze(HERE/'scores.json',result)
    assert result==read(HERE/'scores.json')
    for group, row in result['groups'].items():
        print(group, {k:row[k] for k in ('TP','FP','Other_TP','FN','pending','precision','recall','taint')})
