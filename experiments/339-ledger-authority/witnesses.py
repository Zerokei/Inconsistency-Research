"""Locate the pre-registered bytecode/root witnesses in the 338 baseline."""
from collections import defaultdict
from run import HERE, read


def load(n,name):
    return read(next(HERE.parent.glob(f'{n}-*/{name}')))


def witnesses(runs):
    strict = {k for k,v in load(338,'results.json')['roots'].items() if v['matched']}
    slots = {r['root']:r for r in load(325,'results.json')['roots']}
    answer = defaultdict(list)
    def add(root, job, match):
        for p in slots[root]['entries']:
            if not p['bytecode'] or p['job'] != job:
                continue
            name = f"{job}--{p['profile']}"
            for i,r in enumerate(runs[name]['entries']):
                if r['entry'] != p['entry']:
                    continue
                for j,d in enumerate(r['decisions']):
                    if d['feasible'] and d['risk']==[True] and match(r['entry'],d):
                        answer[root].append((name,i,j))

    panel=load(315,'positive-reference.json')
    for root, group in panel['roots'].items():
        if root not in strict or not group['strict']:
            continue
        for key in group['evidence_ids']:
            evidence=panel['evidence'][key]
            op=evidence['operands']
            obj=next(op[k] for k in ('holder','beneficiary','destination','payload','instance','spender') if k in op)
            scope={'C1':[op.get('target')],'E2':[op.get('asset'),op.get('payer')],
                   'C2':[op['token']] if 'token' in op else [],
                   'E3':[op['issuer']] if 'issuer' in op else []}.get(evidence['family'],[])
            add(root,evidence['key'][0],lambda e,d:e['host']==evidence['host'] and e['signature']==evidence['signature']
                and d['family']==evidence['family'] and d['site']==evidence['at'] and d['operands']['object']==obj
                and (not scope or d['operands']['scope'][-len(scope):]==scope))
    for root,s in zip(('13','13','31'),load(317,'sites.json')[:3],strict=True):
        add(root,s['job'],lambda e,d:e['host']==s['host'] and e['signature'].split('(')[0]==s['entry'] and
            d['family']=='E3' and d['site'][:2]==[s['file'],s['line']])
    for s in load(324,'results.json')['core']:
        if s['expected'] and s['job'] in slots['76']['scenarios']:
            add('76',s['job'],lambda e,d:e['host']==s['host'] and e['signature'].split('(')[0]==s['entry']
                and d['kind']==s['kind'] and d['site']==s['site'])
    for s in load(327,'results.json')['delta']:
        add('34',s['job'],lambda e,d:e==s['entry'] and d.get('redemption_evidence')==s['proof'] and d['site']==s['site'])
    for root,s in load(335,'results.json')['new_roots'].items():
        for job in slots[root]['scenarios']:
            add(root,job,lambda e,d:e==s['entry'] and d['site']==s['site'] and d['kind']==s['kind'] and
                (root!='35' or 'empty_arrays' in d.get('semantic_evidence',{})) and
                (root!='52' or d.get('semantic_evidence',{}).get('onward')))
    for s in load(336,'results.json')['witnesses']:
        add(s['root'],s['job'].split('--')[0],lambda e,d:e==s['entry'] and d['site']==s['site'] and
            d['kind']==s['kind'] and d['operands']==s['operands'] and d.get('semantic_evidence')==s['evidence'])
    assert answer.keys()==strict,strict-answer.keys()
    return answer
