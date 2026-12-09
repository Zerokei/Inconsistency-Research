"""Reconcile actual alerts, check human-labelled Maia rows and solve surviving GT graphs."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import gzip

from run import BASE, EX, HERE, atomic, baseline, canonical, digest, read, write
import evaluate_full as old


def compare(before, after):
    # Decision numbering can shift when the semantic extractor omits a credit.
    pairs = {}
    available = defaultdict(list)
    for i, j in after['items']:
        available[i, old.key(after['entries'][i]['decisions'][j])].append(j)
    for i, j in before['items']:
        d = before['entries'][i]['decisions'][j]
        indices = available[i, old.key(d)]
        if indices:
            k = next((k for k in indices if after['entries'][i]['decisions'][k] == d), indices[0])
            pairs[i, j] = k
            indices.remove(k)
    removed = sorted({tuple(x) for x in before['items']} - pairs.keys())
    added = sorted((i,j) for (i,_), indices in available.items() for j in indices)
    return pairs, removed, added


def evaluate(runs):
    lock = read(HERE/'manifest.json')
    assert set(runs) == set(lock['profiles'])
    for f, sha in [('rule.py','graph_rule_sha256'), ('decider.py','prompt_source_sha256')]:
        assert digest((EX.parent/'Scanner/scanner/authorization'/f).read_bytes()) == lock[sha]
    assert digest((BASE/'artifacts.json').read_bytes()) == lock['baseline_artifacts_sha256']
    data = old.verified(BASE, 'runs.json.gz')
    roots = old.verified(BASE, 'results.json')['roots']
    review = EX/'345-maia-dev10-fp-review/decisions.json'
    assert digest(review.read_bytes()) == lock['maia_review_sha256']
    labels = read(review)
    maia = read(review.parent/'manifest.json')['profile']
    target = {tuple(map(int,d['alert_id'].split('/')[-2:])):d for d in labels if d['category']=='按本人既有额度领取'}
    assert len(target)==52 and all(d['status']=='fp' for d in target.values())
    profiles, witnesses, certificates = {}, defaultdict(list), []
    table = {f'{job}--{i}':p for (job,i),p in old.profile_table().items()}
    n_requests, previous_requests = set(), set()
    for name, run in sorted(runs.items()):
        before = data[name]
        assert before['implementation'] == lock['baseline_implementation']
        baseline.validate_profile(run, table[name], lock)
        for field in ('compiled','diagnostics','instance_state','run_config','config','sources','compiler'):
            assert before[field] == run[field], (name,field)
        assert [r['entry'] for r in run['entries']] == [r['entry'] for r in before['entries']]
        assert all(q['status']=='cache' and q['choice'] in ('yes','no') for q in run['semantic_requests'])
        n_requests.update(q['request_sha256'] for q in run['semantic_requests'])
        previous_requests.update(q['request_sha256'] for q in before['semantic_requests'])
        matched, removed, added = compare(before, run)
        inv = old.inventory(run)
        profiles[name] = dict(before=len(before['items']), after=inv['alerts'], removed=removed, added=added)
        for i,row in enumerate(run['entries']):
            for j,d in enumerate(row['decisions']):
                if 'quota_evidence' in d:
                    assert d['kind']=='destination' and d['quota_evidence']['payout']==d['site']
                    assert baseline.solve_graph(canonical(d['graph'])) == dict(feasible=d['feasible'],risk=d['risk'])
                    certificates.append(dict(profile=name, entry=i, decision=j, **d['quota_evidence']))
        if name==maia:
            assert set(removed)==set(target) and not added
            for (i,j),v in target.items():
                d = before['entries'][i]['decisions'][j]
                assert digest(canonical(d))==v['decision_sha256']
                row = run['entries'][i]
                if v['family']=='E2':
                    current = old.witness_index(row,d)
                    pay = row['decisions'][current]
                    assert pay['feasible'] and pay['risk']==[False] and 'quota_evidence' in pay
                else:
                    assert v['family']=='E3' and old.witness_index(row,d) is None
                    assert any(p.get('quota_evidence',{}).get('consume')==d['site'] for p in row['decisions'])
            assert len(matched)==156
            gt99 = matched[349,1]
            maia99 = old.verify_witness(run,349,gt99,gt99)
            maia_result = dict(before=len(before['items']),after=len(run['items']),removed=len(removed),
                               by_host=dict(Counter(v['host'] for v in target.values())),
                               by_family=dict(Counter(v['family'] for v in target.values())),
                               remaining_labels=dict(Counter(v['status'] for v in labels
                                   if tuple(map(int,v['alert_id'].split('/')[-2:])) in matched)),
                               gt99=maia99, before_families=old.inventory(before)['families'],
                               after_families=inv['families'])
        for root,item in roots.items():
            for ref in item['witnesses']:
                if ref['profile']!=name:
                    continue
                i,j = ref['entry'],ref['decision']
                source = before['entries'][i]['decisions'][j]
                assert digest(canonical(source)) == ref['decision_sha256']
                actual = old.witness_index(run['entries'][i],source)
                report = matched.get((i,ref['report_decision']))
                if actual is not None and report is not None and run['entries'][i]['decisions'][actual]['risk']==[True]:
                    witnesses[root].append(dict(profile=name, **old.verify_witness(run,i,actual,report)))
    expected = {k for k,item in roots.items() if item['matched']}
    assert set(witnesses)==expected and len(expected)==47
    old_count = sum(w['profile'] in runs for item in roots.values() for w in item['witnesses'])
    diffs = [v for v in profiles.values() if v['removed'] or v['added']]
    return dict(profiles=profiles, changed_profiles=len(diffs), before=sum(x['before'] for x in profiles.values()),
                after=sum(x['after'] for x in profiles.values()), removed=sum(len(x['removed']) for x in diffs),
                added=sum(len(x['added']) for x in diffs), maia=maia_result, retained_roots=len(witnesses),
                baseline_witnesses=old_count, retained_witnesses=sum(map(len,witnesses.values())),
                witnesses=witnesses, certificates=certificates, distinct_requests_before=len(previous_requests),
                distinct_requests_after=len(n_requests), new_requests=sorted(n_requests-previous_requests))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--freeze',type=Path)
    args = parser.parse_args()
    if args.freeze:
        runs = {p.name[:-8]:read(p) for p in (args.freeze/'profiles').glob('*.json.gz')}
        results = evaluate(runs)
        atomic(HERE/'runs.json.gz',gzip.compress(canonical(runs),mtime=0))
        write(HERE/'results.json', results)
        files = ['manifest.json','results.json','runs.json.gz','run.py','score.py','original/extract.py','original/pipeline.py']
        write(HERE/'artifacts.json',{f:digest((HERE/f).read_bytes()) for f in files})
        write(HERE/'checkpoint.json',dict(stage='verified',profiles=len(runs),retained=results['retained_roots']))
    else:
        for name,sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/name).read_bytes())==sha,name
        results = evaluate(read(HERE/'runs.json.gz'))
        assert canonical(results)==canonical(read(HERE/'results.json'))
    print({k:results[k] for k in ('before','after','removed','added','changed_profiles','retained_roots')}, results['maia'])
