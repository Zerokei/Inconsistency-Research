"""Source-only, tool-free review of the invariant union of the two top-K lists."""
import argparse
import gzip
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / '103-init-full-replay'))
import replay as transport

FIELDS = {name: {'type':'string'} for name in ('id','a','b','rule')}
FIELDS['verdict'] = {'type':'string','enum':['applicable','conditional','compatible','unrelated']}
FIELDS['evidence'] = {'type':'array','items':{'type':'string'}}
ROW = {'type':'object','properties':FIELDS,'required':list(FIELDS),'additionalProperties':False}
SCHEMA = {'type':'object','properties':{'pairs':{'type':'array','items':ROW}},'required':['pairs'],'additionalProperties':False}

def work():
    cfg = transport.read(HERE/'manifest.json')
    prompt = (HERE/cfg['prompt']).read_text()
    jobs = {}
    for proj in cfg['projects']:
        key = proj['id']
        data = json.loads(gzip.decompress((HERE/'frozen'/f'{key}.json.gz').read_bytes()))
        packet = data['packet']
        body = transport.encode(transport.payload(packet,prompt,cfg,SCHEMA))
        if b'datasets/test_cases/' in body or b'evaluation-reference' in body:
            raise ValueError('Unexpected evaluation metadata')
        jobs[key] = (packet,body)
    return jobs

def run(job,offline):
    key,(packet,body) = job
    receipt = transport.request(key,'pairs',body,offline)
    status = receipt['status']
    rows = receipt.get('answer',{}).get('pairs',[])
    if status == 'completed':
        pairs = {r['id']:set(r['functions']) for r in packet['pairs']}
        refs = {s['id'] for s in packet['source']}
        if len(rows)!=len(pairs) or {r['id'] for r in rows}!=set(pairs):
            status = 'invalid_pair_ids'
        elif any(not set(r['evidence'])<=refs or not r['rule'].strip()
                 or (r['verdict']=='applicable' and ({r['a'],r['b']}!=pairs[r['id']] or not r['evidence']))
                 for r in rows):
            status = 'invalid_evidence_or_direction'
    print(key,status,flush=True)
    return status

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['freeze','run','verify'])
    action=ap.parse_args().action
    jobs=work()
    transport.HERE=HERE
    files=['rank.cjs','manifest.json','review.py','review-prompt.txt','../116-cross-contract-source-authorization/source-ast.cjs',
           '../116-cross-contract-source-authorization/build.cjs','../73-smt-path-feasibility/ast.cjs']
    pins={'files':{s:transport.digest(HERE/s) for s in files},
          'rank_artifacts':{s:transport.digest(HERE/'frozen'/f'{s}.json.gz') for s in jobs},
          'requests':{k:transport.sha(body) for k,(_,body) in jobs.items()}}
    if action=='freeze':
        transport.write_once(HERE/'lock.json',pins)
    else:
        if transport.read(HERE/'lock.json')!=pins: raise ValueError('Frozen inputs changed')
        offline=action=='verify'
        if not offline: (HERE/'receipts').mkdir(exist_ok=True)
        items=list(jobs.items())
        first=run(items[0],offline)
        if first not in ['dns_failure','http_error','unknown','started']:
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(lambda job:run(job,offline),items[1:]))
        else: raise SystemExit('Transport check stopped run: '+first)
