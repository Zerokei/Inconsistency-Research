"""Project the exact receipts onto the development entries. Unknown outcomes stay pending."""
import argparse
from collections import Counter
import json
from prepare import HERE, encoded, freeze
from review import MODELS, outcome, verified


def summary():
    cfg,packets=verified()
    oracle=json.loads((HERE/'evaluation.json').read_bytes())
    targets={t['key']:int(i) for i,t in oracle['targets'].items()}
    controls={t['key'] for t in oracle['controls']}
    decisions=json.loads((HERE/'adjudications.json').read_bytes()) if (HERE/'adjudications.json').is_file() else {}
    statuses={}
    counts=Counter()
    for k,p in packets.items():
        result={}
        for mode in MODELS:
            digest=cfg['requests'][k][mode]
            path=HERE/'receipts'/f'{digest}-{mode}.json'
            value={'status':'pending'}
            if path.exists():
                record=json.loads(path.read_bytes())
                assert record['request_sha256']==digest
                value=outcome(mode,record['attempts'][-1],p)
            result[mode]=value
        judge=result['taint']
        if judge.get('verdict')=='confirmed':
            verdict=decisions.get(k,{}).get('classification','pending_alarm')
            assert verdict in ('TP','Other_TP','FP','pending_alarm')
            if verdict=='TP':
                assert k in targets
            if verdict!='pending_alarm':
                assert decisions[k]['reference'] and decisions[k]['reason']
        else:
            assert k not in decisions
            verdict=judge.get('verdict','pending_review')
        counts[verdict]+=1
        result.update(case=targets.get(k),control=k in controls,classification=verdict)
        statuses[k]=result
    target_hits=sum(v['classification']=='TP' for v in statuses.values() if v['case'])
    missing=sum(v['case'] is not None and v['classification'] in ('pending_review','pending_alarm') for v in statuses.values())
    valid=lambda model:sum(v[model]['status']=='valid' for v in statuses.values())
    complete=valid('taint')==len(packets)
    precision=counts['TP']/(counts['TP']+counts['FP']) if complete and not counts['pending_alarm'] and counts['TP']+counts['FP'] else None
    losses=[v['case'] for v in statuses.values() if v['case'] and v['decider'].get('choice') in ('compliant','out_of_scope')]
    return dict(valid={m:valid(m) for m in MODELS},entries=len(statuses),counts=dict(counts),
                targets=len(targets),target_TP=target_hits,target_FN=len(targets)-target_hits if not missing else None,
                target_recall=target_hits/len(targets) if not missing else None,precision=precision,
                controls_confirmed=sum(v['control'] and v['taint'].get('verdict')=='confirmed' for v in statuses.values()),
                controls_valid=sum(v['control'] and v['taint']['status']=='valid' for v in statuses.values()),
                shadow_target_deferrals=losses,rows=statuses)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--freeze',action='store_true')
    args=cli.parse_args()
    result=summary()
    print({k:v for k,v in result.items() if k!='rows'})
    if args.freeze:
        assert all(n==result['entries'] for n in result['valid'].values())
        freeze('scores.json',encoded(result))
