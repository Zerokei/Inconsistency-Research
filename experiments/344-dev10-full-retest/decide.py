"""Dispatch exactly the missing source-semantics questions recorded by the pinned Scanner."""
import argparse
import fcntl
import json
import os
from pathlib import Path
from time import sleep
import httpx
from dotenv import dotenv_values
from run_cohort import HERE, LOCK, ROOT, canonical, digest, read, request_bytes, write
from scanner import review
from scanner.authorization.decider import CONSUMPTION, DELIVERY, QUESTION, CreditDecider


def freeze(pending):
    packet=read(pending)
    assert packet and len(packet)==read(HERE/'checkpoint.json')['pending']
    for key,b in packet.items():
        assert set(b)=={'state','model','questions'} and b['model']==LOCK['model']
        assert b['questions'] in (CONSUMPTION, DELIVERY, QUESTION)
        assert digest(request_bytes('decider',b))==key
        if b['questions']==CONSUMPTION:
            assert set(b['state'])=={'write','use','delivery'} and all(isinstance(s,str) and len(s)<=400 for s in b['state'].values())
    if (HERE/'requests.json').exists():
        assert read(HERE/'requests.json')==packet
    else:
        write(HERE/'requests.json',packet)
    lock=dict(unique=len(packet),sha256=digest((HERE/'requests.json').read_bytes()),
              endpoint=review.ENDPOINTS['decider'][0],model=LOCK['model'],response_model=LOCK['response_model'])
    write(HERE/'request-manifest.json',lock)
    print('frozen',len(packet),'unique requests')


def send():
    index=read(HERE/'request-manifest.json')
    assert digest((HERE/'requests.json').read_bytes())==index['sha256']
    bodies=read(HERE/'requests.json')
    assert len(bodies)==index['unique']
    endpoint,env=review.ENDPOINTS['decider']
    assert endpoint==index['endpoint']=='https://openrouter.ai/api/alpha/decisions'
    assert index['model']==review.DEC_MODEL and index['response_model']==review.DEC_VERSION
    key=os.getenv(env) or dotenv_values(ROOT/'.env',interpolate=False).get(env)
    if not key:
        raise RuntimeError('Decisions credential unavailable')
    cache=HERE/'receipts'
    def verified(b):
        return CreditDecider(cache,False,False).binary(b['state'],b['questions'])['choice']
    def log(row):
        with (HERE/'attempts.jsonl').open('a') as f:
            print(json.dumps(row),file=f,flush=True)
    with httpx.Client(timeout=70,follow_redirects=False,headers={'Content-Type':'application/json',
                      'Authorization':'Bearer '+key}) as client:
        for n,(h,b) in enumerate(bodies.items(),1):
            raw=request_bytes('decider',b)
            assert h==digest(raw) and b['model']==review.DEC_MODEL and b['questions'] in (CONSUMPTION,DELIVERY,QUESTION)
            if verified(b):
                continue
            for attempt in range(3):
                try:
                    r=client.post(endpoint,content=raw)
                except httpx.TransportError as exc:
                    log(dict(key=h,status='transport_error',error=type(exc).__name__))
                    raise RuntimeError('Decisions transport error: '+str(exc)) from None
                if r.status_code==200:
                    review.import_receipt(cache,raw,dict(request_sha256=h,response=r.json()))
                    answer=verified(b)
                    log(dict(key=h,status='received',choice=answer))
                    assert answer in ('yes','no')
                    print(n,'/',len(bodies),h[:10],answer,flush=True)
                    break
                log(dict(key=h,status='http_error',code=r.status_code))
                if r.status_code not in (408,429,500,502,503,504) or attempt==2:
                    raise RuntimeError('Decisions HTTP '+str(r.status_code))
                delay=r.headers.get('Retry-After','')
                sleep(min(60,int(delay)) if delay.isdecimal() else 2**(attempt+1))
    assert all(verified(b) for b in bodies.values())


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--freeze',type=Path)
    args=parser.parse_args()
    if args.freeze:
        freeze(args.freeze)
    else:
        with (HERE/'requests.json').open() as gate:
            fcntl.flock(gate,fcntl.LOCK_EX|fcntl.LOCK_NB)
            send()
