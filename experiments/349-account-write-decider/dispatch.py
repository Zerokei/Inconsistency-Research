"""Submit only prepared, neutral packets to the specified Decisions model."""
from datetime import datetime, timezone
import json
import os
import httpx
from dotenv import dotenv_values
from panel import HERE, ROOT, canonical, digest, read, write
from run import identity, receipt
from scanner import review
from scanner.routing_review import request_bytes


def dispatch():
    packets=read(HERE/'requests.json')
    lock=read(HERE/'manifest.json')
    assert len(packets)<=lock['budget']['distinct_decider_requests']
    endpoint, var=review.ENDPOINTS['decider']
    token=os.environ.get(var) or dotenv_values(ROOT/'.env',interpolate=False).get(var)
    if not token:
        raise RuntimeError('Missing Decisions credential')
    with httpx.Client(timeout=60,follow_redirects=False,trust_env=False) as client:
        for key,body in packets.items():
            assert key==identity(body) and body['model']==lock['model']
            assert set(body['state'])=={'function','arithmetic','compiler_checked_default'}
            if receipt(body):
                continue
            try:
                result=client.post(endpoint,headers={'Authorization':f'Bearer {token}','Content-Type':'application/json'},
                                   content=request_bytes('decider',body))
            except httpx.TransportError as exc:
                print('Transport:',type(exc).__name__,str(exc)[:160],flush=True)
                raise SystemExit(2)
            if result.status_code!=200:
                try:
                    error = result.json().get('error',{})
                except ValueError:
                    error = {}
                headers = {k:result.headers[k] for k in ('retry-after','x-ratelimit-limit','x-ratelimit-remaining','x-ratelimit-reset') if k in result.headers}
                event = dict(request=key, at=datetime.now(timezone.utc).isoformat(), status=result.status_code,
                             message=str(error.get('message',''))[:260], headers=headers)
                with (HERE/'attempts.jsonl').open('a') as log:
                    log.write(json.dumps(event,ensure_ascii=False)+'\n')
                print(event,flush=True)
                raise SystemExit(3)
            path=HERE/'receipts'/digest(canonical(body))/(key+'.json')
            write(path,dict(request=body,response=result.json(),wire_sha256=key))
            print(key[:10],receipt(body)['usage']['input_tokens'],flush=True)


if __name__=='__main__':
    dispatch()
