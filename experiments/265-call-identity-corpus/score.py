"""Reconcile every emitted alert and count the frozen family and project holdout."""
from collections import Counter
import argparse
import json
from taint import result_for
from corpus import HERE, ROOT, M, cases, dev, legacy, packet_for


def score():
    rows=dev['read'](HERE/'outcomes.json')
    keys=dev['read'](HERE/'requests.json')
    assert set(rows)==set(keys)
    cohorts={}
    dev_projects={cases[k]['project'] for k in legacy['samples']}
    for name,case in cases.items():
        raw,_=packet_for(name)
        stored=dev['read'](HERE/'static'/f'{name}.json')
        assert stored['root_packet_sha256']==dev['digest'](json.dumps(raw).encode())
        result=result_for(name)
        assert len(result['units'])==len(raw['units'])
        case_keys=[f'{name}/{i}' for i in range(len(result['records']))]
        for k,r in zip(case_keys,result['records'],strict=True):
            assert rows[k]['target']==r['target'] and rows[k]['operation']==r.get('operation',r['target'])
        cohorts[name]=dict(project=case['project'],dev_input=name in legacy['samples'],
                           dev_project=case['project'] in dev_projects,
                           typed_units=sum(u['mode']=='typed' for u in result['units']),
                           units=len(raw['units']),rows=case_keys)
    assert len(rows)==sum(len(c['rows']) for c in cohorts.values())
    confirmed={k for k,r in rows.items() if r['final_verdict']=='confirmed'}
    judgments=dev['read'](HERE/'adjudications.json')
    accounted=set()
    for j in judgments:
        assert j['category'] in {'TP','Other_TP','FP'} and not accounted.intersection(j['records'])
        accounted.update(j['records'])
        if j['category']=='TP':
            ref=dev['registered'](j|{'path':j['reference']})
            case,gt=j['root'].split('/')
            assert case in M['targets'] and gt in {item['id'] for item in ref['findings']}
            assert any(a['path']==j['reference'] and a['sha256']==j['sha256'] for a in cases[case]['assets'])
        else:
            assert dev['digest']((ROOT/j['reference']).read_bytes())==j['sha256']
            original=j['original_finding']
            assert dev['digest']((ROOT/original['path']).read_bytes())==original['sha256']
    assert accounted==confirmed and len({j['root'] for j in judgments})==len(judgments)
    groups=Counter(j['category'] for j in judgments)
    ids={key for key,c in cohorts.items() if not c['dev_project']}
    holdout_rows=[r for k,r in rows.items() if k.split('/')[0] in ids]
    receipt_hashes={}
    for k,r in rows.items():
        assert r['request']==keys[k]
        path=HERE.parent/r['receipt_origin']/'receipts'/f"{r['request']}-taint.json"
        receipt_hashes[k]=dev['digest'](path.read_bytes())
    return dict(registry_version=M['registry_version'],cases=len(cases),
                projects=len({c['project'] for c in cohorts.values()}),
                fully_typed=sum(v['typed_units']==v['units'] for v in cohorts.values()),
                typed_root_units=sum(c['typed_units'] for c in cohorts.values()),
                cases_with_candidates=sum(bool(c['rows']) for c in cohorts.values()),
                candidates=len(rows), states=dict(Counter(r['state'] for r in rows.values())),
                verdicts=dict(Counter(r['final_verdict'] for r in rows.values() if r['final_verdict'])),
                TP=groups['TP'],Other_TP=groups['Other_TP'],FP=groups['FP'],FN=len(M['targets'])-groups['TP'],
                precision=groups['TP']/(groups['TP']+groups['FP']),target_recall=groups['TP']/len(M['targets']),
                held_out_projects=len({cohorts[k]['project'] for k in ids}),held_out_cases=len(ids),
                held_out_candidates=len(holdout_rows),
                held_out_confirmed=sum(r['final_verdict']=='confirmed' for r in holdout_rows),
                held_out_states=dict(Counter(r['state'] for r in holdout_rows)),
                receipt_sha256=receipt_hashes,cohort=cohorts)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--freeze',action='store_true')
    args=cli.parse_args()
    result=score()
    path=HERE/'scores.json'
    if args.freeze:
        dev['freeze'](path,(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode())
    assert result==dev['read'](path)
    print({k:v for k,v in result.items() if k not in ('cohort','receipt_sha256')})
