"""Submit the registered role/operation questions to the experiment's pinned Decider."""
from concurrent.futures import ThreadPoolExecutor
import os

import httpx
from dotenv import dotenv_values
from regression import HERE, ROOT, CREDIT, DEBIT, OPERATION_AUTHORITY, DEC_MODEL, DEC_VERSION, digest, read
from scanner.authorization.decider import CreditDecider
from scanner.review import ENDPOINTS, import_receipt
from scanner.routing_review import request_bytes


def main():
    registry = read(HERE/'requests.json')
    lock = read(HERE/'manifest.json')
    assert digest((HERE/'requests.json').read_bytes())==read(HERE/'request-lock.json')['sha256']
    fee_requests = read(HERE/'fee-requests.json')
    assert digest((HERE/'fee-requests.json').read_bytes())==read(HERE/'fee-lock.json')['sha256']
    registry.update(fee_requests)
    assert len(registry)<=lock['budget']['max_unique_requests']
    assert (DEC_MODEL, DEC_VERSION)==(lock['model'], lock['response_model'])
    url, key = ENDPOINTS['decider']
    token = os.getenv(key) or dotenv_values(ROOT/'.env',interpolate=False).get(key)
    if not token:
        raise RuntimeError('missing Decider credential')
    receipts = HERE/'receipts'
    with httpx.Client(timeout=45, follow_redirects=False, headers={
        'Authorization':'Bearer '+token,'Content-Type':'application/json'}) as client:
        def send(key):
            body = registry[key]
            assert set(body)=={'model','state','questions'}
            assert body['model']==DEC_MODEL
            assert body['questions'] in ((CREDIT, DEBIT) if key in fee_requests else (OPERATION_AUTHORITY,))
            raw = request_bytes('decider',body)
            assert digest(raw)==key
            def choice():
                return CreditDecider(receipts,False,False).binary(body['state'],body['questions'])['choice']
            if not choice():
                response = client.post(url, content=raw)
                response.raise_for_status()
                import_receipt(receipts,raw,dict(request_sha256=key,response=response.json()))
            if not choice():
                raise ValueError(f'invalid receipt for {key}')
            return key
        keys = list(registry)
        send(keys[0])
        with ThreadPoolExecutor(max_workers=lock['budget']['parallel']) as pool:
            list(pool.map(send,keys[1:]))
    print('verified receipts',len(keys))


if __name__=='__main__':
    main()
