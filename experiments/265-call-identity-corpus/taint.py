"""Use 263's exact evidence schema, prompt, output budget and receipt checks."""
import argparse
import json
from unittest.mock import patch
from corpus import DEV, HERE, M, cases, dev, legacy, packet_for, save


def result_for(case):
    row = dev['read'](HERE/'static'/f'{case}.json')
    if row.get('from')=='unassisted':
        return dev['read'](HERE/'unassisted'/f'{case}.json')
    return row


def tasks():
    out = {}
    for case in cases:
        static = result_for(case)
        if 'error' in static:
            raise ValueError(f'static analysis incomplete for {case}')
        packet, scopes = packet_for(case)
        if not static['records']:
            continue
        if 'documents' in static:
            assert dev['digest'](json.dumps(packet).encode())==static['root_packet_sha256']
            texts = dict(enumerate(packet['units']))
            texts.update({int(i):s for i,s in dev['read'](HERE/'extra-docs'/f'{case}.json').items()})
            assert {str(i):dev['digest'](s.encode()) for i,s in texts.items()}==static['documents']
            docs = {str(i):'\n'.join(f'{n} {line}' for n,line in enumerate(s.splitlines(),1) if line.strip())
                    for i,s in sorted(texts.items())}
        else:
            docs = dev['documents'](case,packet,static,legacy)
        for i,r in enumerate(static['records']):
            facts = dev['static_evidence'](r)
            payload = dict(instances=packet['instances'],bindings=packet['edges'],candidate=facts,docs=docs)
            if 'compilation' in static:
                payload['resolved_library_calls']=static['compilation']['library_calls']
            if any(scopes):
                payload['dependency_only_sections']={str(n):s['dependency_only_sections']
                                                    for n,s in enumerate(scopes) if s}
            wire = dict(model=M['model'],reasoning={'effort':M['reasoning']},tools=[],store=False,
                        instructions=(DEV/'prompt.txt').read_text(),
                        input=json.dumps(payload,ensure_ascii=False,separators=(',',':')),
                        text={'format':{'type':'json_schema','name':'identity_reachability',
                                        'strict':True,'schema':dev['schema']()}})
            body = dev['taint_budget'].prepare_request(json.dumps(wire,ensure_ascii=False).encode())
            out[f'{case}/{i}']=(body,facts,docs)
    return out


def run(action,workers):
    jobs=tasks()
    original=dev['read'](DEV/'requests.json')
    saved_hash={r['request_sha256']:r['receipt_sha256'] for r in dev['read'](DEV/'scores.json')['tasks']}
    keys={n:dev['digest'](body) for n,(body,_,_) in jobs.items()}
    assert all(keys[n]==h for n,h in original.items())
    path=HERE/'requests.json'
    if action=='freeze':
        dev['freeze'](path,(json.dumps(keys,indent=2)+'\n').encode())
    assert dev['read'](path)==keys
    new={}
    for name,(body,facts,docs) in jobs.items():
        h=keys[name]
        dev['taint_budget'].check_request(body,h)
        if h in saved_hash:
            assert dev['digest']((DEV/'receipts'/f'{h}-taint.json').read_bytes())==saved_hash[h]
        else:
            new.setdefault(h,(body,facts,docs))
    budget={'candidates':len(keys),'unique':len(set(keys.values())),'new_max':len(new),
            'reused':len(set(keys.values())-new.keys())}
    if action=='freeze':
        dev['freeze'](HERE/'budget.json',(json.dumps(budget,indent=2)+'\n').encode())
    assert dev['read'](HERE/'budget.json')==budget
    if action=='submit':
        with patch.dict(dev['dispatch'].__globals__,{'HERE':HERE}):
            dev['dispatch'](new,workers)
    rows={}
    for name,(_,facts,docs) in jobs.items():
        origin=DEV if keys[name] in saved_hash else HERE
        with patch.dict(dev['outcome'].__globals__,{'HERE':origin}):
            out=dev['outcome'](keys[name],facts,docs)
        rows[name]=dict(operation=facts['operation'],target=facts['target'],holder=facts['authority_host'],
                        request=keys[name],receipt_origin=origin.name,**out)
    if action=='submit':
        save(HERE/'outcomes.json',rows)
    if action=='verify' and rows!=dev['read'](HERE/'outcomes.json'):
        raise ValueError('receipt replay mismatch')
    print(budget,flush=True)
    for n,v in rows.items():
        print(n, v['target'],v['state'],v['final_verdict'], v.get('detail',''))
    return rows


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=('freeze','submit','verify'))
    cli.add_argument('--workers',type=int,choices=range(1,5),default=3)
    args=cli.parse_args()
    run(args.action,args.workers)
