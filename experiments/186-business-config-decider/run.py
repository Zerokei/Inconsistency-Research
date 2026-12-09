"""Submit each pinned request at most once after a successful or ambiguous response."""
import argparse
import fcntl
import gzip
import importlib.util
import json
import os
from pathlib import Path
import time

import httpx
from dotenv import dotenv_values
from prepare import HERE, encoded, read, sha
from hashlib import sha256

spec = importlib.util.spec_from_file_location('decisions118', HERE.parent / '118-source-authorization-screening/decider.py')
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


def main(live=False):
    cfg = read(HERE / 'manifest.json')
    for path, pinned in cfg['sha256'].items():
        if sha(HERE / path) != pinned:
            raise ValueError('frozen input mismatch: ' + path)
    assert cfg['endpoint'] == api.ENDPOINT and cfg['model'] == api.MODEL
    requests = json.loads(gzip.decompress((HERE / 'requests.json.gz').read_bytes()))
    cohort = read(HERE / 'cohort.json')
    receipts = HERE / 'receipts'
    if live:
        receipts.mkdir(exist_ok=True)
        credential = os.getenv(api.KEY_NAME) or dotenv_values(HERE.parents[1] / '.env', interpolate=False).get(api.KEY_NAME)
        if not credential:
            raise SystemExit('Missing Decisions credential')
    answered = 0
    with (HERE / 'manifest.json').open('rb') as lock, httpx.Client(timeout=90) as client:
        if live:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for key, req in sorted(requests.items()):
            raw = encoded(req)
            rid = sha256(raw).hexdigest()
            assert rid == cohort[key]['request_sha256']
            path = receipts / (key + '.json')
            row = read(path) if path.exists() else {}
            if row:
                assert row['request_sha256'] == rid and row['key'] == key
            if row.get('status') == 'answered':
                api.validated_answer(row['response'], cfg['response_version'])
                answered += 1
                continue
            if not live or (row and row['status'] not in ('connect_failure','rate_limited')):
                continue
            info = {'key':key, 'request_sha256':rid}
            for attempt in range(3):
                api.record(path, dict(info, status='dispatch_started'))
                try:
                    response = client.post(api.ENDPOINT, content=raw, headers={'Authorization':'Bearer '+credential,'Content-Type':'application/json'})
                except httpx.TransportError as exc:
                    status = 'connect_failure' if isinstance(exc,(httpx.ConnectError,httpx.ConnectTimeout)) else 'uncertain_transport'
                    api.record(path, dict(info, status=status,error=type(exc).__name__))
                    raise SystemExit(status)
                if response.status_code != 200:
                    status = 'rate_limited' if response.status_code == 429 else 'http_failure'
                    api.record(path, dict(info, status=status,http_status=response.status_code,
                                          error=response.text[:1500], retry_after=response.headers.get('retry-after')))
                    if status == 'rate_limited' and attempt < 2:
                        try:
                            delay = float(response.headers.get('retry-after', 30))
                        except ValueError:
                            delay = 30
                        if 0 <= delay <= 60:
                            time.sleep(max(2,delay))
                            continue
                    raise SystemExit(f'{status} HTTP {response.status_code}')
                try:
                    body = response.json()
                    answer = api.validated_answer(body,cfg['response_version'])
                except (ValueError,KeyError,TypeError,AttributeError):
                    api.record(path,dict(info,status='invalid_answer',raw_response=response.text))
                    raise SystemExit('Unexpected response version/schema')
                api.record(path,dict(info,status='answered',response=body))
                answered += 1
                print(answered, cohort[key]['group'], answer['choice'], flush=True)
                break
    print('validated',answered,'of',len(requests))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--live',action='store_true')
    main(p.parse_args().live)
