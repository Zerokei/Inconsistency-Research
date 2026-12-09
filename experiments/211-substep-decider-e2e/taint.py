"""Reuse exact completed historical calls and dispatch only new routed packets."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import sys
from pathlib import Path

import httpx
from prepare import HERE, EXP, sha, read, freeze, encoded, route

sys.path.insert(0,str(EXP/'200-taint-orphan-recovery'))
from recovery import submit
from review_taint import transport
from e2e import FIELDS

# Property order is part of the experiment 82/86 request digest.
props = {k:FIELDS[k] for k in ('verdict','address_role','effect','authorization','legal_explanation','missing','source_lines')}
schema = dict(type='object',properties=props,required=list(props),additionalProperties=False)


def body(task, prompt, cfg, budget):
    value = dict(model=cfg['model'],reasoning={'effort':cfg['effort']},tools=[],store=False,
                 max_output_tokens=budget,instructions=prompt,input=json.dumps(task,ensure_ascii=False),
                 text={'format':dict(type='json_schema',name='taint_review',strict=True,schema=schema)})
    return json.dumps(value,ensure_ascii=False).encode()


def run(mode):
    cfg = read(HERE/'manifest.json')
    raw = (HERE/'inputs.json.gz').read_bytes()
    prompt = (HERE/'prompt.txt').read_bytes()
    assert sha(raw)==cfg['inputs_sha256'] and sha(prompt)==cfg['prompt_sha256']
    packets = json.loads(gzip.decompress(raw))
    _,passed = route()
    assert set(passed)==set(packets)==set(cfg['tasks'])
    for p,h in cfg['routing_inputs'].items():
        assert sha((EXP/p).read_bytes())==h
    def review(k):
        p = packets[k]
        src = cfg['tasks'][k]
        raw = body(p,prompt.decode(),cfg,src['max_output_tokens'])
        h = sha(raw)
        if src['archive']:
            path = EXP/src['archive']/'receipts'/(k+'.json')
            rec = read(path)
            assert rec['request_sha256']==h and rec['status']=='completed',(k,src,h)
            data = rec['response']
        else:
            journal = HERE/'receipts'
            path = journal/(h+'-taint.json')
            if mode == 'run':
                with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
                    attempt=submit(raw,journal,client,transport.api_key)
            elif path.exists():
                rec=read(path)
                assert rec['request_sha256']==h
                attempt=rec['attempts'][-1]
            else:
                return k,dict(status='pending',request_sha256=h)
            if attempt['state']!='received':
                return k,dict(status=attempt['state'],request_sha256=h)
            data=json.loads(attempt['raw_response'])
        row=dict(status=data['status'],request_sha256=h,receipt=str(path.relative_to(EXP)),receipt_sha256=sha(path.read_bytes()))
        if row['status']=='completed':
            assert data['model']==cfg['model'] and data['reasoning']['effort']==cfg['effort']
            ans=transport.unpack(data)
            assert set(ans)==set(props) and ans['verdict'] in props['verdict']['enum']
            assert all(isinstance(ans[f],str) for f in props if f!='source_lines')
            available={int(l.partition(' ')[0]) for d in p['documents'] for l in d['lines']}
            assert isinstance(ans['source_lines'],list) and all(type(n) is int for n in ans['source_lines'])
            row.update(verdict=ans['verdict'],answer=ans,
                       unbound_citations=sorted(set(ans['source_lines'])-available))
        if mode=='run':
            print(k,row['status'],row.get('verdict',''),flush=True)
        return k,row
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = dict(pool.map(review,sorted(packets)))
    counts=Counter(r.get('verdict',r['status']) for r in results.values())
    print(dict(counts))
    if mode!='status':
        if any(r['status']!='completed' for r in results.values()):
            raise SystemExit('Incomplete Taint receipts')
        if mode=='run':
            freeze(HERE/'outcomes.json',encoded(results))
        assert read(HERE/'outcomes.json')==results
    return results


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=['run','status','verify'])
    run(cli.parse_args().action)
