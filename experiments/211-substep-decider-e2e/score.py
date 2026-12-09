"""Reproduce finding-level metrics from final Taint receipts and separate adjudications."""
import argparse
from collections import Counter
from prepare import HERE, EXP, GATE, encoded, freeze, read, sha
from taint import run


def evaluate(mode):
    rows = run('verify' if mode=='verify' else 'status')
    reference=read(GATE/'results.json')['rows']
    protocol=read(HERE/'evaluation-protocol.json')
    for path,digest in protocol['sources'].items():
        assert sha((EXP/path).read_bytes())==digest
    assert protocol['targets']=={k:v['target'] for k,v in reference.items() if v['target']}
    targets=set(protocol['targets'].values())
    assert len(targets)==9
    reviews=read(HERE/'adjudications.json')
    alerts={k for k,v in rows.items() if v.get('verdict')=='confirmed'}
    assert set(reviews)<=alerts
    complete=sum(v['status']=='completed' for v in rows.values())
    if mode!='status':
        assert complete==40 and set(reviews)==alerts
    groups={}
    for k,r in reviews.items():
        label=r['status']
        assert label in {'TP','Other_TP','FP','pending','new_supported'} and r['basis']
        fid=r['finding']
        assert (fid in targets)==(label=='TP')
        if fid in groups:
            assert groups[fid]==label
        groups[fid]=label
    hits={fid for fid,label in groups.items() if label=='TP'}
    counts=Counter(groups.values())
    result=dict(static_candidates=136,skipped=96,taint_tasks=len(rows),completed=complete,
                reused=sum(bool(v['archive']) for v in read(HERE/'manifest.json')['tasks'].values()),
                alerts=len(alerts),verdicts=dict(Counter(r.get('verdict',r['status']) for r in rows.values())),
                unique_findings=dict(counts),confirmed_gt=sorted(hits),
                remaining_targets=sorted(targets-hits),unreviewed_alerts=sorted(alerts-set(reviews)),
                recall=[len(hits),len(targets)],precision=[len(hits),len(hits)+counts['FP']],
                final=complete==len(rows) and set(reviews)==alerts and not counts['pending'])
    if mode=='freeze':
        freeze(HERE/'scores.json',encoded(result))
    if mode=='verify':
        assert read(HERE/'scores.json')==result
    print(result)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['status','freeze','verify'])
    evaluate(p.parse_args().action)
