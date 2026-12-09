"""Reconstruct paired evidence from normal Scanner outputs; compare effect locations and graph decisions."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from panel import (HERE, ROOT, PREV, canonical, digest, read, write, selected, cli,
                   CREDIT, DEBIT, ADMISSION, AUXILIARY, QUESTIONS, request_bytes)
from scanner.authorization.decider import CreditDecider
from scanner.authorization.rule import classify
from scanner.review import atomic


def key(x):
    return x['host_file'], x['host'], x['file'], x['line'], x['signature']


def alerts(r):
    return Counter((tuple(d['site']), d['effect'], d['kind'], canonical(d['operands']).decode())
                   for d in r['decisions'] if any(d['risk']))


def check_receipts(study):
    registry = read(study/'requests.json')
    answers = read(study/'decisions.json')
    requests = dict(registry['primary'])
    for k,v in registry['conditional'].items():
        if answers[k]=='no':
            requests[v] = dict(requests[k],questions=AUXILIARY)
    assert set(requests)==set(answers)
    assert digest((study/'requests.json').read_bytes())==read(study/'request-lock.json')['sha256']
    assert digest(canonical(QUESTIONS)) == read(study/'manifest.json')['prompts_sha256']
    tokens = Counter()
    for k,b in requests.items():
        assert k==digest(request_bytes('decider',b))
        receipt = read(study/'receipts'/digest(canonical(b))/(k+'.json'))
        choice = CreditDecider(study/'receipts',False,False).binary(b['state'],b['questions'])
        assert choice['status']=='cache' and choice['choice']==answers[k]
        usage = receipt['response']['usage']
        for field in ('input_tokens','output_tokens','cost'):
            tokens[field] += usage[field]
    assert len(list((study/'receipts').glob('*/*.json'))) == len(requests)
    return dict(primary=len(registry['primary']),conditional=len(requests)-len(registry['primary']),**tokens)


def bundle(work, study, old, single):
    rows = []
    lock = read(study/'manifest.json')
    assert digest((PREV/'after-runs.json.gz').read_bytes())==lock['baseline_archive_sha256']
    empty_phase = 'fallback' if single else 'enumeration'
    blank = dict(selected(work,empty_phase,study))
    replay = dict(selected(work,'replay',study))
    one = dict(selected(work,'single',study)) if single else {}
    for p,entries in replay.items():
        old_entries={key(r['entry']):r for r in old[p]['entries']}
        enum_entries={key(r['entry']):r for r in blank[p]}
        one_entries={key(r['entry']):r for r in one.get(p,[])}
        report = read(work/p/'replay/report.json')
        assert read(work/p/empty_phase/'report.json')['implementation_sha256']==report['implementation_sha256']
        assert report['sources']==old[p]['sources'] and report['compiled']==old[p]['compiled']
        assert report['diagnostics']==old[p]['diagnostics'] and report['config_sha256']==old[p]['config']
        assert report['run_config']['authorization_graph']['semantic_decider']=='source-proposals/v1'
        for r in entries:
            k=key(r['entry'])
            baseline=old_entries[k]
            fallback=enum_entries[k]
            assert not r['limitations'] or r['limitations']==baseline['limitations']
            assert alerts(baseline)==alerts(fallback),(p,k,'missing receipt fallback changed alarms')
            assert all(s.get('choice') is not None for s in r['semantic_sites']),(p,k,'legacy receipt missing')
            front = [s for name in ('semantic_front','semantic_front_empty_array') for s in r.get(name,[])]
            assert all(a['choice'] is not None and a['status']=='cache' for s in front
                       for name in ('proposal','alternative') if (a:=s.get(name))),(p,k)
            if single:
                assert all(one_entries[k].get(t)==r.get(t) for t in ('semantic_front','semantic_front_empty_array'))
                assert read(work/p/'single'/'report.json')['implementation_sha256']==report['implementation_sha256']
            rows.append(dict(profile=p,source_config=report['config_sha256'],implementation=report['implementation_sha256'],
                             entry=r['entry'],old=baseline['decisions'],after=r['decisions'],proposals=front,
                             limitations=r['limitations'],single_agrees=bool(single)))
    return rows


def score(rows, study, resolve=False):
    lock = read(study/'manifest.json')
    held = 'evaluation_sites' in lock
    if not held:
        assert digest((PREV/'after-collisions.json').read_bytes())==lock['collision_sha256']
    groups = [] if held else read(PREV/'after-collisions.json')
    targets = ({'fp': [dict(profile=s['id'].split('/')[0],**s) for s in lock['evaluation_sites']]} if held else
               {typ:[r for g in groups for r in g[typ]] for typ in ('fp','gt')})
    measures = Counter()
    details = []
    for r in rows:
        before = alerts(dict(decisions=r['old']))
        after = alerts(dict(decisions=r['after']))
        diffs = {}
        for title,change in [('removed',before-after),('added',after-before)]:
            diffs[title] = [[list(at),id_,kind,json.loads(operands)] for at,id_,kind,operands in change.elements()]
            measures[title] += change.total()
        if resolve:
            for d in r['old']+r['after']:
                assert classify(d['graph']) == {f:d[f] for f in ('risk','feasible')}
        measures['before']+=before.total()
        measures['after']+=after.total()
        details.append(dict(profile=r['profile'],entry=r['entry'],before=before.total(),after=after.total(),**diffs))
    outcomes = []
    for typ, group in targets.items():
        for t in group:
            r, = [r for r in rows if r['profile']==t['profile'] and r['entry']==t['entry']]
            def matches(d):
                return d['kind']==t['kind'] and d['site']==t['site'] and ('effect' not in t or t['effect']==d['effect'])
            old, = [d for d in r['old'] if matches(d) and any(d['risk'])]
            decisions = [d for d in r['after'] if matches(d) and d['operands']==old['operands']]
            same = any(any(d['risk']) for d in decisions)
            at_site = [d['kind'] for d in r['after'] if d['site']==t['site'] and any(d['risk'])]
            outcomes.append(dict(label=typ,roots=t.get('roots',[]),profile=r['profile'],entry=r['entry'],
                                 site=t['site'],kind=t['kind'],retained=same,same_site=at_site,
                                 graph_remains=bool(decisions)))
    controls = []
    for p,h,s,t in lock.get('extra_controls',[]):
        subset=[d for d in details if (d['profile'],d['entry']['host'],d['entry']['signature'])==(p,h,s)]
        assert subset
        if t=='zero-alert': assert all(d['before']==0 for d in subset)
        controls.extend(dict(profile=p,host=h,entry=s,label=t,before=d['before'],after=d['after']) for d in subset)
    statuses=Counter((s['axis'],s.get('outcome') or (s.get('proposal') or {}).get('choice') or 'no source')
                     for r in rows for s in r['proposals'])
    return dict(profiles=len(lock['profiles']),entries=len(rows),**measures,targets=outcomes,controls=controls,
                entries_and_changes=details,proposal_outcomes={f'{a}/{v}':c for (a,v),c in statuses.items()},
                usage=check_receipts(study),implementation=sorted({r['implementation'] for r in rows}))


if __name__=='__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('phase',choices=['freeze','verify'])
    ap.add_argument('work',nargs='?',type=Path)
    ap.add_argument('--holdout',action='store_true')
    args = ap.parse_args()
    study = HERE/'holdout' if args.holdout else HERE
    if args.phase=='freeze':
        rows=bundle(args.work,study,read(PREV/'after-runs.json.gz'),not args.holdout)
        atomic(study/'panel.json.gz',gzip.compress(canonical(rows),mtime=0))
        write(study/'results.json',score(rows,study,True))
    else:
        rows=read(study/'panel.json.gz')
        assert score(rows,study,True) == read(study/'results.json')
    print(len(rows),'paired entries verified')
