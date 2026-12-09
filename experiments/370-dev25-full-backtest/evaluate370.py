"""Post-scan scoring against published decisions, profiles and independent GT."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from backtest import HERE, ROOT, canonical, digest, read, study, write

sys.path.insert(0, str(study(362)))
from measure362 import controls, cli
from panel360 import identity

def references(node):
    if isinstance(node,list):
        for child in node:
            yield from references(child)
    elif isinstance(node,dict):
        if 'request_sha256' in node:
            yield node['request_sha256']
        for child in node.values():
            yield from references(child)

def evaluate(phase='offline', *, seven_only=False):
    lock = read(study(362)/'manifest.json')
    original = read(study(362)/'results.json')
    old_runs = read(study(362)/'after-runs.json.gz')
    old10 = read(study(344)/'results.json')
    known_fp, known = controls()
    cases = read(study(313)/'evaluation/roots.json')
    assert cases.keys() == read(ROOT/'datasets/cohorts/overgrant-r412-v2.json')['included'].keys()
    location = defaultdict(lambda:defaultdict(set))
    ref_names = defaultdict(lambda:defaultdict(set))
    for file in (study(313)/'evaluation').glob('*-reference.json'):
        for ref in read(file):
            for scenario in cases[ref['root']]['scenarios']:
                for target in ref['entries']:
                    ref_names[scenario][target['contract'],target['function'].split('(')[0]].add(ref['root'])
    table = cli.profile_table()
    for file in (study(313)/'evaluation').glob('*-actual.json.gz'):
        for root,data in read(file).items():
            for e in data['entries']:
                name = f"{e['job']}--{e['profile']}"
                key = canonical({k:e[k] for k in ('file','host','host_file','line','signature')})
                location[name][key].add(root)
    old_counts, new_counts, pending, complete, observed = Counter(),Counter(),{},Counter(),set()
    comparable19 = Counter()
    comparable10 = Counter()
    ranking10 = {r['profile']:r for r in old10['ranking']}
    seen19 = set()
    profiles, fps, gt, candidates, changed = {},[],defaultdict(list),[],[]
    previously_absent_fp=[]
    lost_evidence = defaultdict(list)
    seven = read(study(368)/'results.json')['full_profiles']
    for name in sorted(seven if seven_only else lock['profiles']):
        previous = old_runs[name]
        scenario,number = name.rsplit('--',1)
        units = {u['path']:u for u in table[scenario,int(number)]['sources']}
        def ids(entry, d):
            return canonical(identity(entry,d))
        before = Counter()
        old_detail = {}
        for i,j in previous['items']:
            e = previous['entries'][i]
            d = e['decisions'][j]
            key = ids(e['entry'],d)
            before[key] += 1
            old_detail[key] = d
            seen19.update(known[name].get(key,()))
            old_counts[d['family']] += 1
        stored = read(HERE/phase/(name+'.json.gz'))
        missing = stored['missing_types']
        for k,v in missing.items():
            assert pending.setdefault(k,v) == v
        review = original['profiles'][name]['reviewed']
        if 'error' in stored:
            complete['cli_error'] += 1
            profiles[name] = dict(status='cli_error',missing=len(missing),error=stored['error'].strip().splitlines()[-1])
            fps.extend(dict(profile=name,**x,outcome='cli_error') for x in review)
            for key in before:
                for root in known[name].get(key,()):
                    lost_evidence[root].append(dict(profile=name,old=json.loads(key),reason='cli_error'))
            continue
        report, graph = stored['report'],stored['graph']
        comparable10.update(ranking10[name]['families'])
        for k,count in before.items():
            comparable19[json.loads(k)['family']] += count
        assert report['implementation_sha256'] == read(study(369)/'results.json')['implementation_sha256']
        for field in ('compiled','compiler','sources','diagnostics'):
            assert report[field] == previous[field], (name,field)
        assert report['config_sha256'] == previous['config']
        assert report.get('instance_state') == previous['instance_state']
        entries = graph['entries']
        assert [e['entry'] for e in entries] == [e['entry'] for e in previous['entries']]
        by_entry = {canonical(e['entry']):e for e in entries}
        stages = {f:v['status'] for f,v in report['detectors'].items()}
        status = ('incomplete_receipts' if missing else 'other_incomplete' if 'incomplete' in stages.values() else 'complete')
        complete[status] += 1
        observed.update(q['request_sha256'] for q in graph['semantic_requests'] if q['status']=='cache')
        assert set(missing) == {q['request_sha256'] for q in graph['semantic_requests'] if not q['choice']}
        after, at_site, family = Counter(),defaultdict(list),Counter()
        for f,stage in report['detectors'].items():
            assert len(stage['items']) == stage['risk_decisions']
            for item in stage['items']:
                i,j = item['graph_entry'],item['graph_decision']
                e = entries[i]
                d = e['decisions'][j]
                assert d['feasible'] and any(d['risk']) and d['family'] == f
                key = ids(e['entry'],d)
                after[key] += 1
                new_counts[f] += 1
                family[f] += 1
                at_site[canonical([e['entry'],d['site'],d['effect']])].append(key)
                for root in known[name].get(key,()):
                    gt[root].append(dict(profile=name,entry=i,decision=j,identity_sha256=digest(key)))
                if after[key] > before[key] or seven_only:
                    record = dict(profile=name,entry=i,decision=j,identity=json.loads(key))
                    if after[key] > before[key]:
                        changed.append(record)
                    nearby = set(location[name].get(canonical(e['entry']),()))
                    # Include helper spans and the actual influence path as independent nominations.
                    for file,first,last in cli.baseline.proof_sites([d['site'],d.get('influence'),d.get('semantic_evidence'),d.get('redemption_evidence')]):
                        if file not in units:
                            continue
                        unit = units[file]
                        for host,fn,lo,hi in cli.baseline.declarations(unit['sha256'],unit.get('source_path')):
                            if lo <= first <= last <= hi:
                                nearby.update(ref_names[scenario].get((host,fn),()))
                    for root in nearby:
                        candidates.append(dict(root=root,**record))
        def classify(k):
            d = json.loads(k)
            row = by_entry[canonical(d['entry'])]
            related = at_site[canonical([d['entry'],d['site'],d['effect']])]
            exact_effect = [p for p in row.get('semantic_front',[]) if p.get('effect') == d['effect'] and p.get('site') == d['site']]
            if d['kind'] == 'relayed account debit':
                exact_effect = [p for child in entries for p in child.get('semantic_front',[])
                                if p.get('site') == d['site'] and p['axis'] == 'debit']
            elif d['kind'] == 'attesting instance' and k in old_detail:
                sites = old_detail[k].get('influence',{}).get('via',[])[1:]
                exact_effect = [p for p in row.get('semantic_front',[]) if p.get('site') in sites]
            elif d['kind'] == 'exercise condition' and k in old_detail:
                proof = old_detail[k].get('field_evidence',{})
                exact_effect = [p for child in entries if child['entry']['host'] == proof.get('host')
                                and child['entry']['signature'] == proof.get('entry') for p in child.get('semantic_front',[])
                                if p.get('site') == proof.get('consume') and p['axis'] == 'debit']
            ds = [v for v in row['decisions'] if ids(row['entry'],v)==k]
            matching_gaps = sorted(set(references(exact_effect)) & missing.keys())
            entry_gaps = sorted(set(references([row.get('semantic_front'),row.get('semantic_sites'),row['decisions']])) & missing.keys())
            rejected = any(p.get('outcome')=='rejected' for p in exact_effect)
            if k in after:
                outcome = 'same_decision'
            elif related:
                outcome = 'changed_decision'
            elif matching_gaps:
                outcome = 'missing_receipt'
            elif (ds and all(not any(v['risk']) for v in ds)) or rejected:
                outcome = 'cleared'
            elif entry_gaps:
                outcome = 'missing_receipt'
            elif row['limitations']:
                outcome = 'other_incomplete'
            else:
                outcome = 'cleared'
            return dict(outcome=outcome,remaining=[json.loads(x) for x in related],
                        effect_missing=matching_gaps,entry_missing=entry_gaps,
                        proposals=exact_effect,limitations=row['limitations'],covered=bool(ds) and not any(any(v['risk']) for v in ds))
        for x in review:
            fps.append(dict(profile=name,identity=x['identity'],review=x['review'],**classify(canonical(x['identity']))))
        if seven_only:
            registered = {canonical(x['identity']) for x in review}
            for k,origin in sorted(known_fp[name].items()):
                if k not in registered:
                    previously_absent_fp.append(dict(profile=name,identity=json.loads(k),review=sorted(origin),**classify(k)))
        for k in sorted(before.keys()-after.keys()):
            for root in known[name].get(k,()):
                lost_evidence[root].append(dict(profile=name,old=json.loads(k),**classify(k)))
        profiles[name] = dict(status=status,entries=len(entries),missing=len(missing),families=dict(family),
                              alerts=after.total(),added=(after-before).total(),removed=(before-after).total(),
                              stages=stages,cache_hits=sum(q['status']=='cache' for q in graph['semantic_requests']))
    if seven_only:
        assert seen19 == {r for n in seven for r in original['profiles'][n]['after_gt']}
        assert len(fps) == sum(len(original['profiles'][n]['reviewed']) for n in seven)
    else:
        assert seen19 == set(original['after_gt']) and old_counts.total()==2578 and len(fps)==347
    seven_counts = {n:dict(dev22=read(study(367)/'results.json')['full_profiles'][n]['before'],
                           dev23=s['before'],dev24=s['after'],dev25=profiles[n].get('alerts'),
                           entries=s['entries'],missing=profiles[n]['missing']) for n,s in seven.items()}
    panel_keys = {k for n in seven for k in read(HERE/phase/(n+'.json.gz'))['missing_types']}
    extra_file = HERE/'adjudication.json'
    if extra_file.exists():
        for item in read(extra_file).get('matches',[]):
            rec, = [r for r in changed if (r['profile'],r['entry'],r['decision']) == (item['profile'],item['entry'],item['decision'])]
            assert digest(canonical(rec['identity'])) == item['identity_sha256'] and item['root'] in cases
            gt[item['root']].append({k:v for k,v in item.items() if k != 'root'})
    summary = dict(phase=phase,profiles=profiles,completion={k:complete[k] for k in ('complete','incomplete_receipts','other_incomplete','cli_error')},
                   scenario_count=len({n.rsplit('--',1)[0] for n in profiles}), attempted_profiles=len(profiles),
                   report_profiles=len(profiles)-complete['cli_error'], new_live_receipts=0,
                   unique_missing=dict(sorted(Counter(pending.values()).items())),
                   missing_total=len(pending),unique_cache_hits=len(observed),seven=seven_counts,seven_unique_missing=len(panel_keys),
                   families={'dev10':old10['families'],'dev19':dict(old_counts),'dev25_observed':dict(new_counts)},
                   comparable_families={'dev10':dict(comparable10),'dev19':dict(comparable19),'dev25':dict(new_counts)},
                   gt={root:gt[root] for root in cases},dev19_gt=sorted(seen19),lost_evidence=dict(lost_evidence),
                   fp_outcomes=dict(Counter(x['outcome'] for x in fps)),fp=fps,
                   added_count=len(changed),candidate_count=len(candidates))
    if seven_only:
        summary['previously_absent_fp']=previously_absent_fp
    return summary, changed, sorted(candidates,key=lambda x:(x['root'],x['profile'],x['entry'],x['decision']))

if __name__ == '__main__':
    if (HERE/'offline-manifest.json.gz').exists():
        raise SystemExit('七配置结果已合并；使用 verify.py 复核，或在独立副本中重建。')
    results,changes,candidates = evaluate()
    write(HERE/'results.json',results)
    write(HERE/'added.json.gz',changes)
    write(HERE/'candidates.json.gz',candidates)
