"""Recompute and cross-check entry counts at each stage using frozen receipts."""
from collections import Counter
import sys

from batch206 import DEST, EXP, HERE, OLD, checked_choice, freeze, loadz, read, sha
from score206 import SCOPE, reference


def funnel(run):
    previous = run == OLD
    inventory = read(run/'inventory.json')
    groups = read(run/'cohort.json')
    proofs = read(run/'proofs.json')
    routes = read(run/'routes.json')
    requests = loadz(run/'requests.json.gz')
    pins = read(run/'taint/requests.json')
    final = read(run/'taint/evaluated.json')
    decisions = read(run/'manifest.json')['response_version']
    entries = {row['key'] for row in inventory}
    assert len(entries) == len(inventory) and entries == groups.keys()
    refs = reference()
    def stage(keys):
        return dict(entries=len(keys), registered_reference_roots=sum(bool(set(v)&keys) for v in refs.values()))
    owner = {k for k in groups if groups[k]['group']=='owner'}
    folded = {k for k in groups if groups[k]['group']=='init_step'}
    assert not owner&folded and entries-owner-folded == proofs.keys() == routes.keys()
    direct = {k for k,ps in proofs.items() if any(p['status']=='proved' for p in ps)}
    assert direct == {k for k,r in routes.items() if r=='direct_proved'}
    assert proofs.keys()-direct == requests.keys()
    for k,req in requests.items():
        assert checked_choice(k,req,read(run/'receipts'/(k+'.json')),decisions) == routes[k]
    kept = {k for k,r in routes.items() if r in ('concern','insufficient')}
    rejected = {k for k,r in routes.items() if r in ('compliant','out_of_scope')}
    assert kept|rejected == requests.keys()
    assert kept|direct == final.keys() == pins.keys()
    confirmed = {k for k,r in final.items() if r.get('verdict')=='confirmed'}
    labels = read(SCOPE/'alert-review.json') if previous else read(HERE/'adjudications.json')
    assert labels.keys()==confirmed
    roots = {}
    for k,row in labels.items():
        roots.setdefault(row['narrow'],set()).add(row['root'])
    matches = {r for r in roots.get('TP',set())}
    assert matches <= refs.keys()
    return dict(
        raw_field_observations=sum(len(r['evidence']) for r in inventory),
        static_detector=stage(entries), owner_proof_excluded=stage(owner), after_owner=stage(entries-owner),
        folded_init_helpers=stage(folded), after_folding_smt_input=stage(proofs.keys()),
        smt_direct_to_taint=stage(direct), decider_input=stage(requests.keys()),
        decider_retained=stage(kept), decider_excluded=stage(rejected),
        decider_choices=Counter(routes[k] for k in requests),
        taint_input=stage(final.keys()), taint_outcomes=Counter(r.get('verdict',r['status']) for r in final.values()),
        confirmed_alerts=stage(confirmed),
        confirmed_entry_adjudications=Counter(r['narrow'] for r in labels.values()),
        adjudicated_unique_roots={category:len(ids) for category,ids in roots.items()},
        deduplicated_family_tp=len(matches), deduplicated_family_fn=len(refs)-len(matches))


if __name__=='__main__':
    both={'191':funnel(OLD),'206':funnel(HERE)}
    output=HERE/'funnel.json'
    if '--freeze' in sys.argv:
        freeze(output,both)
    assert read(output)==both
    for version,f in both.items():
        print(version,{k:f[k]['entries'] for k in ('static_detector','after_owner','after_folding_smt_input',
              'decider_input','decider_retained','smt_direct_to_taint','taint_input','confirmed_alerts')})
