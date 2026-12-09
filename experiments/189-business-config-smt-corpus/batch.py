"""Prepare proof-aware packets and replay the two frozen reviewers on the routing corpus."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
FRONT = EXP / '185-aggregate-address-writes'
DEC = EXP / '186-business-config-decider'
SMT = EXP / '187-caller-independent-write'
OLD = EXP / '182-business-config-compiler-facts'
ONE = EXP / '188-business-config-taint-single'
sys.path.insert(0,str(DEC))
import prepare as builder
spec = importlib.util.spec_from_file_location('decider186', DEC/'run.py')
decider = importlib.util.module_from_spec(spec)
spec.loader.exec_module(decider)
sys.path.insert(0,str(EXP/'181-business-config-e2e'))
from e2e import transport, SCHEMA, classify
read = builder.read
encoded = builder.encoded
def loadz(path):
    return json.loads(gzip.decompress(path.read_bytes()))
def freeze(path, value):
    raw = encoded(value)
    if path.suffix=='.gz':
        raw=gzip.compress(raw, mtime=0)
    if path.exists():
        assert path.read_bytes()==raw, path
    else:
        with path.open('xb') as stream:
            stream.write(raw)

def setup():
    cohort, neutral = builder.build()
    def evaluate(key):
        row=cohort[key]
        req=neutral[key]
        assert hashlib.sha256(encoded(req)).hexdigest()==row['request_sha256']
        raw=encoded({'source':row['source'],'state':req['state']})
        proc=subprocess.run(['node',str(SMT/'stage.cjs')],input=raw,capture_output=True)
        if proc.returncode:
            raise RuntimeError(f"{key} {proc.stderr.decode()[-1400:]}")
        state=json.loads(proc.stdout)
        proofs=state.pop('source_proofs')
        assert state==req['state'] and len(proofs)==len(state['relations'])
        return proofs
    proofs={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        work={pool.submit(evaluate,k):k for k in neutral}
        for f in as_completed(work):
            proofs[work[f]]=f.result()
            if len(proofs)%10==0: print('SMT',len(proofs),flush=True)
    proofs=dict(sorted(proofs.items()))
    direct={k for k,rs in proofs.items() if any(r['status']=='proved' for r in rs)}
    requests={}
    for k in sorted(neutral):
        if k in direct: continue
        req=neutral[k]
        req['state']['source_proofs']=proofs[k]
        requests[k]=req
        cohort[k]['request_sha256']=hashlib.sha256(encoded(req)).hexdigest()
    freeze(HERE/'proofs.json',proofs)
    freeze(HERE/'cohort.json',cohort)
    freeze(HERE/'requests.json.gz',requests)
    print('proved',len(direct),'decider',len(requests),flush=True)
    one=read(SMT/'result.json')
    assert proofs[one['entry_key']]==one['proofs']
    m=read(HERE/'manifest.json')
    old=read(DEC/'manifest.json')
    m.update({k:old[k] for k in ('model','response_version','endpoint')})
    files=['proofs.json','cohort.json','requests.json.gz','batch.py','../183-business-config-corpus/units.json',
        '../185-aggregate-address-writes/manifest.json','../186-business-config-decider/manifest.json',
        '../187-caller-independent-write/manifest.json','../188-business-config-taint-single/manifest.json',
        '../185-aggregate-address-writes/inputs.json.gz','../185-aggregate-address-writes/inventory.json',
        '../182-business-config-compiler-facts/prompt.txt','../186-business-config-decider/requests.json.gz',
        '../186-business-config-decider/run.py','../186-business-config-decider/prepare.py','../187-caller-independent-write/stage.cjs',
        '../187-caller-independent-write/checker.cjs','../187-caller-independent-write/terms.cjs']
    pins={name:builder.sha(HERE/name) for name in files}
    if 'sha256' in m: assert m['sha256']==pins
    m['sha256']=pins
    (HERE/'manifest.json').write_bytes(encoded(m))

def decisions(live):
    decider.HERE=HERE
    decider.main(live)

def taint_inputs():
    packets=loadz(FRONT/'inputs.json.gz')
    proofs=read(HERE/'proofs.json')
    queued=loadz(HERE/'requests.json.gz')
    cfg=read(OLD/'manifest.json')
    prompt=(OLD/'prompt.txt').read_text()
    selected={}
    routes={}
    for k,rs in proofs.items():
        if k in queued:
            rec=read(HERE/'receipts'/f'{k}.json')
            assert rec['key']==k and rec['status']=='answered' and rec['request_sha256']==hashlib.sha256(encoded(queued[k])).hexdigest()
            choice=decider.api.validated_answer(rec['response'],read(HERE/'manifest.json')['response_version'])['choice']
            routes[k]=choice
            if choice not in ('concern','insufficient'): continue
        else:
            assert any(r['status']=='proved' for r in rs)
            routes[k]='direct_proved'
        packet={**packets[k],'source_proofs':rs}
        # Carry all folded same-instance helper relations and their neutral context.
        sub=folds().get(k)
        if sub: packet['initialization_context']=sub
        selected[k]=(packet,transport.encode(transport.payload(packet,prompt,cfg,SCHEMA)))
    return routes,selected

from functools import lru_cache
@lru_cache(maxsize=1)
def folds():
    neutral=loadz(DEC/'requests.json.gz')
    return {k:r['state']['initialization_context'] for k,r in neutral.items() if 'initialization_context' in r['state']}

def taint(mode):
    for p,h in read(HERE/'manifest.json')['sha256'].items(): assert builder.sha(HERE/p)==h,p
    routes,tasks=taint_inputs()
    dest=HERE/'taint'
    dest.mkdir(exist_ok=True)
    pins={k:transport.sha(b) for k,(_,b) in tasks.items()}
    previous=read(ONE/'manifest.json')
    reuse={k for k,h in pins.items() if k==previous['entry_key'] and h==previous['request_sha256']}
    if mode=='queue':
        freeze(dest/'requests.json',pins); freeze(HERE/'routes.json',routes)
        print(dict(Counter(routes.values())),'taint',len(tasks),'fresh',len(tasks)-len(reuse))
        return
    assert pins==read(dest/'requests.json') and routes==read(HERE/'routes.json')
    offline=mode=='verify'
    if not offline: (dest/'receipts').mkdir(exist_ok=True)
    transport.HERE=dest
    def review(key):
        packet,body=tasks[key]
        if key in reuse:
            rec=read(ONE/'receipts'/f'{key}-taint.json')
            assert rec['request_sha256']==pins[key] and rec['answer']==transport.unpack(rec['response'])
        else:
            rec=transport.request(key,'taint',body,offline)
        return classify(rec,packet)
    results={}
    with (dest/'requests.json').open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with ThreadPoolExecutor(max_workers=6) as pool:
            pending={pool.submit(review,key):key for key in tasks}
            for f in as_completed(pending):
                k=pending[f]; results[k]=f.result()
                print('taint',len(results),len(tasks),results[k]['status'],flush=True)
        assert all(r['status']=='completed' for r in results.values()),Counter(r['status'] for r in results.values())
        ordered=dict(sorted(results.items()))
        if offline: assert ordered==read(dest/'results.json')
        else: freeze(dest/'results.json',ordered)

if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='prepare': setup()
    elif mode in ('decide','check-decisions'): decisions(mode=='decide')
    elif mode in ('queue','taint','verify'): taint(mode)
    else: raise SystemExit('unknown mode')
