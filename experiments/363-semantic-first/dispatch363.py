"""Dispatch only pre-registered source questions; replay validates the pinned response."""
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Lock
import httpx
from dotenv import dotenv_values
from panel import (HERE, ROOT, DEC_MODEL, DEC_VERSION, CREDIT, DEBIT, ADMISSION, AUXILIARY,
                   canonical, digest, read, write, request_bytes)
from scanner.authorization.decider import CreditDecider
from scanner.review import ENDPOINTS, import_receipt


def main(study=HERE):
    registry = read(study/'requests.json')
    lock = read(study/'manifest.json')
    assert digest((study/'requests.json').read_bytes()) == read(study/'request-lock.json')['sha256']
    assert lock['model'] == DEC_MODEL and lock['response_model'] == DEC_VERSION
    assert len(registry['primary']) + len(set(registry['conditional'].values())) <= lock['budget']['max_unique_requests']
    url, env = ENDPOINTS['decider']
    assert url == 'https://openrouter.ai/api/alpha/decisions'
    key = os.getenv(env) or dotenv_values(ROOT/'.env',interpolate=False).get(env)
    if not key:
        raise ValueError('missing model credential')
    cache = study/'receipts'
    guard = Lock()
    def send(item):
        key, body = item
        assert set(body)=={'model','state','questions'} and body['model']==DEC_MODEL
        assert body['questions'] in (CREDIT, DEBIT, ADMISSION, AUXILIARY)
        raw = request_bytes('decider',body)
        assert digest(raw)==key
        def choice():
            return CreditDecider(cache,False,False).binary(body['state'], body['questions'])['choice']
        answer = choice()
        if answer:
            return key,answer
        r = client.post(url,content=raw)
        with guard, (study/'attempts.jsonl').open('a') as log:
            print(canonical(dict(key=key,http=r.status_code)).decode(),file=log,flush=True)
        r.raise_for_status()
        import_receipt(cache,raw,dict(request_sha256=key,response=r.json()))
        answer = choice()
        if answer is None:
            raise ValueError(f'invalid receipt for {key}')
        return key,answer
    with httpx.Client(timeout=45,follow_redirects=False,headers={'Content-Type':'application/json',
                      'Authorization':'Bearer '+key}) as client, ThreadPoolExecutor(max_workers=lock['budget']['parallel']) as pool:
        # Probe connectivity before any bulk dispatch.
        primary=registry['primary']
        first=next(iter(primary))
        answers=dict([send((first,primary[first]))])
        answers.update(pool.map(send,((k,b) for k,b in primary.items() if k != first)))
        followups={v:dict(primary[k],questions=AUXILIARY) for k,v in registry['conditional'].items() if answers[k]=='no'}
        answers.update(pool.map(send,followups.items()))
    write(study/'decisions.json',answers)
    print('verified',len(answers),'distinct receipts')


if __name__=='__main__':
    main()
