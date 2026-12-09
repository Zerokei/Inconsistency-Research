"""Paired source/config comparison using registered decisions and independently reviewed controls."""
import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from cohort import HERE, EX, cli, canonical, digest, read, write
from panel360 import identity

BASE = '63b6414a60c996cfa83db13e5dea35d98b46d785eb84eecf9f3ea5d28cee3e01'

def controls():
    archive = read(EX/'344-dev10-full-retest'/'runs.json.gz')
    def original(key):
        profile, i, j = key.split('/')
        entry = archive[profile]['entries'][int(i)]
        return identity(entry['entry'], entry['decisions'][int(j)])
    labels = defaultdict(lambda: defaultdict(set))
    for folder, group, statuses, field in [('345-maia-dev10-fp-review','345',{'fp'},'alert_id'),
            ('347-cross-project-quota-review','347',{'strict','extended'},'id'),
            ('348-stratified-authorization-review','348',{'fp'},'id')]:
        for r in read(EX/folder/'decisions.json'):
            if r['status'] in statuses:
                key = r[field]
                labels[key.split('/')[0]][canonical(original(key))].add(group)
    for r in read(EX/'359-three-project-alert-review'/'rows.json'):
        if r['status']=='FP':
            labels[r['id'].split('/')[0]][canonical(identity(r['entry'],r))].add('359')
    for n, p in read(EX/'361-other-project-fp-review'/'results.json')['projects'].items():
        for r in p['permit']:
            labels[n][canonical(identity(r['entry'],r))].add('361-signed')
    roots = defaultdict(lambda: defaultdict(set))
    for root, r in read(EX/'344-dev10-full-retest'/'results.json')['roots'].items():
        for w in r['witnesses']:
            n = w['profile']
            key = f"{n}/{w['entry']}/{w['decision']}"
            original_decision = archive[n]['entries'][w['entry']]['decisions'][w['decision']]
            assert digest(canonical(original_decision)) == w['decision_sha256']
            roots[n][canonical(original(key))].add(root)
    for n, p in read(EX/'360-scoped-authorization-bases'/'results.json')['projects'].items():
        for root, rows in p['roots'].items():
            for r in rows:
                roots[n][canonical(r['identity'])].add(root)
    return labels, roots

def extract(data):
    out = Counter()
    for i,j in data['items']:
        entry = data['entries'][i]
        d = entry['decisions'][j]
        assert d['feasible'] and any(d['risk'])
        out[canonical(identity(entry['entry'],d))]+=1
    return out

def score(work, new, save):
    return compare(lambda version,n: cli.pack(work/version/n/'out'), new, save, work)


def compare(load, new, save=False, work=None):
    lock = read(HERE/'manifest.json')
    labels, roots = controls()
    scores = {}
    before_roots, after_roots = set(),set()
    packed = {BASE:{}, new:{}}
    profiles = cli.profile_table()
    histogram = Counter()
    for n in sorted(lock['profiles']):
        b,t = [load(f,n) for f in (BASE,new)]
        slug,index = n.rsplit('--',1)
        for run, f in ((b,BASE),(t,new)):
            cli.baseline.validate_profile(run,profiles[slug,int(index)],dict(implementation_sha256=f))
            if work:
                assert not read(work/f/n/'packets.json')
            if save:
                packed[f][n]=run
        assert all(b[k]==t[k] for k in ('compiled','sources','config','compiler','run_config','instance_state','diagnostics'))
        assert all(r['status']=='cache' for v in (b,t) for r in v['semantic_requests'])
        before, after = extract(b), extract(t)
        decisions = {canonical(identity(e['entry'],d)):d for e in t['entries'] for d in e['decisions']}
        def effect_id(d):
            return canonical({k:d[k] for k in ('entry','site','effect')})
        same_site = defaultdict(list)
        for key in after:
            d = json.loads(key)
            same_site[effect_id(d)].append(dict(kind=d['kind'],operands=d['operands']))
        revived = [json.loads(k) for k in labels[n] if k not in before and k in after]
        old_gt = sorted({r for k in before for r in roots[n].get(k,())})
        new_gt = sorted({r for k in after for r in roots[n].get(k,())})
        before_roots.update(old_gt);after_roots.update(new_gt)
        reviewed = []
        for key, origin in sorted(labels[n].items()):
            if key not in before: continue
            d = json.loads(key)
            reviewed.append(dict(identity=d,review=sorted(origin),still_reported=key in after,
                remaining_at_effect=same_site.get(effect_id(d),[]),
                new_bases=decisions.get(key,{}).get('basis_sources',[])))
        for k,count in before.items():
            i=json.loads(k)
            histogram[(i['kind'],tuple(next(d['basis_sources'] for e in b['entries'] if e['entry']==i['entry']
                      for d in e['decisions'] if identity(e['entry'],d)==i)))]+=count
        remove, add = before-after,after-before
        scores[n] = dict(before=before.total(),after=after.total(),before_gt=old_gt,after_gt=new_gt,
            revived_fp=revived, reported_gt_rows=[sum(k in roots[n] for k in items) for items in (before,after)],
            entries=[len(v['entries']) for v in (b,t)],receipts=[len(v['semantic_requests']) for v in (b,t)],
            stages=[v['stages'] for v in (b,t)], reviewed=reviewed,
            removed=[json.loads(x) for x in remove.elements()],added=[json.loads(x) for x in add.elements()])
    summary = dict(baseline=BASE,implementation=new,before=sum(s['before'] for s in scores.values()),
        after=sum(s['after'] for s in scores.values()),before_gt=sorted(before_roots),
        after_gt=sorted(after_roots),known_unmatched=sorted(set([k for k,v in read(EX/'344-dev10-full-retest'/'results.json')['roots'].items() if v['matched']])-after_roots),
        largest_basis_groups=[dict(kind=k[0],basis=k[1],count=v) for k,v in histogram.most_common(15)])
    if save:
        write(HERE/'results.json',dict(**summary,profiles=scores))
        for name,version in [('before',BASE),('after',new)]:
            content=json.dumps(packed[version],ensure_ascii=False,separators=(',',':')).encode()
            (HERE/f'{name}-runs.json.gz').write_bytes(gzip.compress(content,compresslevel=6,mtime=0))
    print({k:v for k,v in summary.items() if k not in ('largest_basis_groups','after_gt','before_gt')},
        'matched',len(before_roots),len(after_roots),'reviewed',sum(len(s['reviewed']) for s in scores.values()),
        'removed',sum(len(s['removed']) for s in scores.values()),'added',sum(len(s['added']) for s in scores.values()),
        'FP removed',sum(not r['still_reported'] for s in scores.values() for r in s['reviewed']),flush=True)
    return scores

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True)
    p.add_argument('--implementation',default=cli.implementation());p.add_argument('--save',action='store_true')
    a=p.parse_args();score(a.work,a.implementation,a.save)
