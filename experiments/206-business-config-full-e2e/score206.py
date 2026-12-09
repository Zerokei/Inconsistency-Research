"""Evaluation only. Join verified detector outputs to the frozen GT after routing."""
from collections import Counter
import gzip
import sys

from batch206 import HERE, OLD, EXP, checked_choice, freeze, loadz, read, routes_and_tasks, sha
SCOPE = EXP/'195-business-callee-gt-scope'

def reference():
    inventory = read(HERE/'inventory.json')
    targets = {}
    for row in read(SCOPE/'scope.json'):
        if row['scope']!='in': continue
        names = row['entry'].split(' / ')
        identities = {s['sha256'] for s in row['sources']}
        targets[row['root']] = [r['key'] for r in inventory if r['source'] in identities
            and r['instance']+'.'+r['entry'] in names]
    return targets

def preflight():
    groups = read(HERE/'cohort.json')
    baseline = read(OLD/'cohort.json')
    cfg = read(HERE/'manifest.json')
    reuse = read(HERE/'reused-decisions.json')
    queued = loadz(HERE/'requests.json.gz')
    routes = {}
    for k in read(HERE/'proofs.json'):
        if k in reuse:
            observed = read(EXP/reuse[k]['source'])
            assert sha(EXP/reuse[k]['source'])==reuse[k]['sha256']
            routes[k] = checked_choice(k,queued[k],observed,cfg['response_version'])
        else: routes[k] = 'await_decider' if k in queued else 'direct_proved'
    eligible = {'direct_proved','concern','insufficient'}
    refs = reference()
    flow = {root:{k:routes.get(k,groups[k]['group']) for k in keys} for root,keys in refs.items()}
    frozen = read(EXP/'183-business-config-corpus/front.json')
    return dict(registry_version=cfg['registry_version'],cases=117,projects=len({u['project'] for u in read(HERE/cfg['scope'])}),
        sources=len(frozen), single_file=Counter(u['state'] for u in frozen),
        repaired_project_asts={p['contract']:len(p['files']) for p in read(HERE/'projects.json')},
        static_entries=len(groups), previous_entries=len(baseline), common=len(groups.keys() & baseline.keys()),
        added=sorted(groups.keys()-baseline.keys()), removed=sorted(baseline.keys()-groups.keys()),
        groups=Counter(r['group'] for r in groups.values()), reused_deciders=len(reuse), routes_before_online=Counter(routes.values()),
        taint_ready_before_online=sum(v in eligible for v in routes.values()),
        narrow_static_covered=sum(bool(x) for x in refs.values()), narrow_total=len(refs),
        narrow_ready_before_online=sum(any(v in eligible for v in x.values()) for x in flow.values()), reference_flow=flow)

def score():
    final = read(HERE/'taint/evaluated.json')
    routes,tasks = routes_and_tasks()
    assert all(not r.startswith('decider_') for r in routes.values()) and set(final)==set(tasks)
    labels = read(HERE/'adjudications.json')
    assert set(labels)=={k for k,r in final.items() if r.get('verdict')=='confirmed'}
    scopes = read(SCOPE/'scope.json')
    refs = reference()
    results = {}
    for kind in ('narrow','wide'):
        target = {s['root'] for s in scopes if kind=='wide' or s['scope']=='in'}
        sets = {cat:set() for cat in ('TP','FP','Other_TP','external','pending')}
        counts = Counter()
        for k,row in labels.items():
            assert row['receipt_sha256']==final[k]['receipt_sha256'] and row['reason']
            cat = row[kind]
            if cat=='TP': assert row['root'] in target
            counts[cat]+=1
            sets[cat].add(row['root'])
        hits = sets['TP']
        assert not (hits & sets['Other_TP'])
        tp,fp=len(hits),len(sets['FP'])
        results[kind]=dict(TP=tp,FN=len(target-hits),FP=fp,Other_TP=len(sets['Other_TP']),external=len(sets['external']),
            pending=len(sets['pending']),recall=tp/len(target),precision=tp/(tp+fp) if tp+fp else None,
            entry_labels=counts,misses=sorted(target-hits),hits=sorted(hits),fp_roots=sorted(sets['FP']))
    return dict(registry_version=237,routes=Counter(routes.values()),taint_statuses=Counter(r.get('verdict',r['status']) for r in final.values()),
        results=results,focus={root:[dict(key=k,route=routes.get(k),taint=final.get(k,{}).get('verdict',final.get(k,{}).get('status')),
            family_hit=labels.get(k,{}).get('narrow')=='TP' and labels[k]['root']==root) for k in refs[root]] for root in ('15','50','88','113')})

if __name__=='__main__':
    if sys.argv[1]=='preflight':
        output=preflight()
        freeze(HERE/'preflight.json',output)
        print('narrow static',output['narrow_static_covered'],'/',output['narrow_total'],'already routed',output['narrow_ready_before_online'])
    elif sys.argv[1]=='score':
        output=score()
        freeze(HERE/'scores.json',output)
        print(output['results'])
