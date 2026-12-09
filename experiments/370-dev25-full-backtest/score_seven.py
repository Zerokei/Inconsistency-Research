"""Score the receipt-complete panel separately from the frozen offline cohort."""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import sys
sys.dont_write_bytecode = True
from backtest import HERE, ROOT, canonical, digest, read, request_bytes, study, write
from evaluate370 import evaluate, identity
from seven_live import NAMES, PANEL, WORK, DEC_MODEL, DEC_VERSION

def difference(before, after):
    a,b = (Counter(map(canonical,rows)) for rows in (before,after))
    return {key:[json.loads(k) for k in sorted(rows.elements())] for key,rows in (('added',b-a),('removed',a-b))}

def alarm_rows(store):
    exact, compact = [], []
    for family,stage in store['report']['detectors'].items():
        for item in stage['items']:
            row = store['graph']['entries'][item['graph_entry']]
            exact.append(identity(row['entry'],row['decisions'][item['graph_decision']]))
            compact.append(dict(family=family,**{k:item[k] for k in ('path','line','contract','entry','site','effect','decision')}))
    return exact,compact

def valid(receipt, wire):
    b,r = receipt['request'],receipt['response']
    assert receipt['wire_sha256']==wire and b['model']==DEC_MODEL and r['model']==DEC_VERSION
    q, = b['questions']
    a = r['answers'][q]
    p = a['probabilities']
    assert a['type']=='choice' and set(p)=={'no','yes'} and a['choice'] in p
    assert all(0<=x<=1 for x in p.values()) and math.isclose(sum(p.values()),1,abs_tol=.001) and max(p.values())==p[a['choice']]
    return a['choice']

def score(rounds):
    phase=f'seven-live/replay-{rounds}'
    r,_,candidates = evaluate(phase,seven_only=True)
    base = read(HERE/'offline-results.json.gz')
    cases = read(study(313)/'evaluation/roots.json')
    roots = {root:rows for root,rows in r['gt'].items() if set(cases[root]['scenarios']) & {n.rsplit('--',1)[0] for n in NAMES}}
    old_alarms=read(study(368)/'alarms.json.gz')
    frozen_sites=read(study(368)/'results.json')['gt_locations']
    surviving_sites=[]
    c1_changes=read(study(368)/'changes.json')
    reviewed_c1=[]
    used = read(PANEL/'used-receipts.json.gz')
    new = read(PANEL/'new-receipts.json.gz')
    attempts = [json.loads(s) for s in (PANEL/'attempts.jsonl').read_text().splitlines()]
    registered, wave_counts, used_keys, profile_rows = {},[],set(),{}
    prior = HERE/'offline'
    for i in range(1,rounds+1):
        packets=read(PANEL/f'requests-{i}.json.gz')
        expected=set().union(*(read(prior/(n+'.json.gz'))['missing_types'] for n in NAMES))
        assert set(packets)==expected and set(packets).isdisjoint(registered)
        for k,b in packets.items():
            assert digest(request_bytes('decider',b))==k and b==new[k]['request']
            valid(new[k],k)
        registered.update(packets)
        wave_counts.append(dict(wave=i,unique=len(packets),questions=dict(Counter(next(iter(b['questions'])) for b in packets.values()))))
        prior=PANEL/f'replay-{i}'
    assert set(registered)==set(new) and {a['key'] for a in attempts}==set(new)
    prior_fp={(x['profile'],canonical(x['identity'])):x['outcome'] for x in base['fp'] if x['profile'] in NAMES}
    transitions=Counter()
    for x in r['fp']:
        old=prior_fp[x['profile'],canonical(x['identity'])]
        x['offline_outcome']=old
        transitions[old,x['outcome']]+=1
    assert len(prior_fp)==len(r['fp'])
    for n in NAMES:
        pre, post = (read(folder/(n+'.json.gz')) for folder in (HERE/'offline',HERE/phase))
        for key in ('implementation_sha256','config_sha256','compiled','compiler','sources','diagnostics','run_config_sha256'):
            assert pre['report'][key]==post['report'][key]
        assert not post['missing_types']
        for q in post['graph']['semantic_requests']:
            wire=q['request_sha256']
            assert q['status']=='cache' and valid(used[wire],wire)==q['choice']
            used_keys.add(wire)
        b,_=alarm_rows(pre)
        exact,short=alarm_rows(post)
        for site in frozen_sites:
            if site['profile']==n and any(all(d[k]==site[k] for k in ('entry','kind','site')) for d in exact):
                surviving_sites.append(site)
        vs24=difference(old_alarms[n],short)
        vs_offline=difference(b,exact)
        for old in c1_changes[n]['added']:
            if old['family']!='C1' or (old['contract'],old['effect']) not in {
                ('StaxLPStaking',5),('StaxLPStaking',8),('BkdLocker',10),('FeeBurner',17),('FeeBurner',20)}:
                continue
            reviewed_c1.append(dict(profile=n,old=old,still_reported=old in short,
                                    evidence='protocol_scenario' if old['contract']=='FeeBurner' else 'contract'))
        limits=Counter(issue for e in post['graph']['entries'] for issue in e['limitations'])
        profile_rows[n]=dict(**r['profiles'][n],history=base['seven'][n],vs_dev24=vs24,vs_offline=vs_offline,
                             limits=dict(limits),fp_outcomes=dict(Counter(x['outcome'] for x in r['fp'] if x['profile']==n)))
    assert set(used)==used_keys and sum(v['entries'] for v in profile_rows.values())==1213 and len(reviewed_c1)==5
    review=read(PANEL/'adjudication.json')
    not_matched=Counter(x['root'] for x in candidates if not roots[x['root']])
    assert set(not_matched)==set(review['unmatched_candidates']) and not review['additional_matches']
    return dict(final_replay=phase,registered_roots=len(roots),gt=roots,profiles=profile_rows,
                offline_gt=sorted({k for k,ws in base['gt'].items() if any(w['profile'] in NAMES for w in ws)}),
                dev19_gt=r['dev19_gt'],completion=r['completion'],alerts=sum(v['alerts'] for v in profile_rows.values()),
                families=r['families']['dev25_observed'],fp=r['fp'],fp_outcomes=r['fp_outcomes'],
                fp_transitions=[dict(before=b,after=a,count=n) for (b,a),n in sorted(transitions.items())],
                waves=wave_counts,online_receipts=len(new),attempts=dict(Counter(str(a.get('http',a.get('transport'))) for a in attempts)),
                final_used_receipts=len(used),final_used_new=len(set(used)&set(new)),
                candidates=candidates,unmatched_candidate_counts=dict(not_matched),gt_controls_368=surviving_sites,
                previously_absent_fp=r['previously_absent_fp'],reviewed_c1_368=reviewed_c1)

def freeze(rounds):
    for filename in ('results','manifest'):
        dest=HERE/f'offline-{filename}.json.gz'
        if not dest.exists():
            dest.write_bytes(gzip.compress((HERE/f'{filename}.json').read_bytes(),mtime=0))
    new={p.stem:read(p) for p in (PANEL/'receipts').glob('*/*.json')}
    if new:
        write(PANEL/'new-receipts.json.gz',new)
    cached={p.stem:p for p in (WORK/'cache').glob('*/*.json')}
    used={}
    for n in NAMES:
        for q in read(PANEL/f'replay-{rounds}'/(n+'.json.gz'))['graph']['semantic_requests']:
            k=q['request_sha256']
            if k not in used:
                used[k]=read(cached[k])
    write(PANEL/'used-receipts.json.gz',used)
    panel=score(rounds)
    results=read(HERE/'offline-results.json.gz')
    results['seven_live']=panel
    write(HERE/'results.json',results)
    m=read(HERE/'offline-manifest.json.gz')
    m['status']='seven_receipts_complete'
    m['phase']='offline_and_seven_live'
    m['budget']['live_sent']=sum(panel['attempts'].values())
    m['seven_live']=dict(profiles=NAMES,entries=1213,include_followups=True,parallel=4,rounds=rounds,
                        model=DEC_MODEL,response_model=DEC_VERSION,unique_live_receipts=panel['online_receipts'])
    for filename in ('changes.json','POSTHOC-C1.md'):
        file=study(368)/filename
        m['inputs'][str(file.relative_to(ROOT))]=digest(file.read_bytes())
    files=[HERE/'results.json',HERE/'offline-results.json.gz',HERE/'offline-manifest.json.gz',
           *(p for p in PANEL.rglob('*') if p.is_file() and 'receipts' not in p.relative_to(PANEL).parts)]
    for file in files:
        m['artifacts'][str(file.relative_to(HERE))]=digest(file.read_bytes())
    write(HERE/'manifest.json',m)
    write(HERE/'checkpoint.json',dict(stage=m['status'],offline_profiles=100,offline_reports=99,seven_profiles=7,
          seven_entries=1213,seven_receipts=m['seven_live']['unique_live_receipts'],seven_missing=0,seven_alerts=panel['alerts']))

if __name__=='__main__':
    freeze(int(sys.argv[1]))
