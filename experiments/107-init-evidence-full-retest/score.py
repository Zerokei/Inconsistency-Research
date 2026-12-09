"""Score only after each retained source conclusion has a reviewed root."""
import argparse
from collections import Counter
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "103-init-full-replay"
sys.path.insert(0, str(BASE))
import replay as v3
CORE = HERE.parents[1] / "misc/planning/initialization-core-scope.json"
PACKETS = HERE.parent / "106-init-task-evidence/inputs.json"

read = v3.read
old = read(v3.OLD / 'matrix.json')
baseline = read(BASE / 'results.json')
sites = {i['taskKey']:i for entry in read(v3.OLD / 'syntax-fix/entries.json') for i in entry['instances']}
core = {(m['case_id'], m['finding_id']):m['mechanism'] for m in read(CORE)['members']}
old_roots = {r['task']:r for r in read(BASE/'alarm-matrix.json') if r['arm']=='final'}


def measure(matrix, relaxed=False):
    hits, fps = set(), set()
    for r in matrix:
        if relaxed and r.get('first_auth_131'):
            hits.add(('unlock-m8','M-08'))
        else:
            hits.update(map(tuple,r['findings']))
            fps.update(map(tuple,r['unmatched']))
    assert hits <= core.keys()
    tp, fp = len(hits), len(fps)
    return dict(tp=tp,fp=fp,fn=len(core)-tp,precision=tp/(tp+fp),recall=tp/len(core),
                mechanisms=len({core[k] for k in hits}),missing=sorted(core.keys()-hits),
                unmatched=sorted(fps))


def evaluate():
    rows = read(HERE/'results.json')
    assert len(rows)==len(old)==119
    reviews=read(HERE/'root-review.json')
    assert set(reviews)=={r['task'] for r in rows if r['final']=='retain'}
    packets=read(PACKETS)
    matrix=[]
    changed=Counter()
    current={r['task']:r for r in rows}
    previous={r['task']:r for r in baseline}
    assert current.keys()==previous.keys()==sites.keys()
    for i,o in enumerate(old):
        k=o['task']
        r,b=current[k],previous[k]
        evidence=packets[k]['source_evidence']
        extra=bool(evidence['dependencies'] or evidence['state_uses'])
        if (r['final']=='retain')!=(b['final']=='retain'):
            changed[(extra,b['final']=='retain',r['final']=='retain')]+=1
        record=dict(task=k,index=i,entry=sites[k]['contract']+'.'+sites[k]['fn'],
                    new_source=extra,old_final=b['final'],final=r['final'],
                    first=r['first'],routed=r['routed'],historical=r['historical'],
                    findings=[],unmatched=[])
        if k in reviews:
            review=reviews[k]
            assert review['answer_sha256']==v3.sha(r['reason'].encode())
            record.update(review)
            assert review['note'] and review['root']
            if review['tag']=='match':
                record['findings']=o['candidate_refs']
                assert record['findings'] and all(core[tuple(f)]==int(review['root']) for f in record['findings'])
            elif review['tag']=='duplicate':
                pass
            else:
                assert review['tag'] in ('fp','partial','uncorroborated')
                record['unmatched']=[[cid,review['root']] for cid in sorted({Path(p).parts[2] for p in sites[k]['paths']})]
        matrix.append(record)
    old_matrix=[dict(r,first_auth_131=r['tag']=='partial' and r['root']=='template-registration') for r in old_roots.values()]
    scores={arm:{'strict':measure(m),'first_auth':measure(m,True)}
            for arm,m in [('103',old_matrix),('107',matrix)]}
    stages=Counter(r['final'] for r in rows)
    assert 'incomplete' not in stages
    scores['decisions']=dict(stages)
    scores['historical']=dict(Counter(r['historical'] for r in rows))
    scores['transitions']=[dict(extra_evidence=e,old_retain=b,new_retain=n,count=num) for (e,b,n),num in sorted(changed.items())]
    receipts=list((HERE/'receipts').glob('*-first.json'))+list((HERE/'receipts').glob('*-review.json'))
    assert len(receipts)==119+sum(r['routed'] for r in rows)
    calls=[read(p) for p in receipts]
    assert all(r['status']=='completed' for r in calls)
    scores['calls']=len(calls)
    scores['usage']={k:sum(r['response']['usage'][k] for r in calls) for k in ('input_tokens','output_tokens','total_tokens')}
    return matrix,scores


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--save',action='store_true')
    args=ap.parse_args()
    for name,data in zip(('matrix.json','scores.json'),evaluate()):
        p=HERE/name
        if args.save and not p.exists():
            v3.write_once(p,data)
        # JSON round-trip also normalizes tuple identity pairs.
        import json
        assert read(p)==json.loads(json.dumps(data))
