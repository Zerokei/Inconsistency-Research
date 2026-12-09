"""Dispatch only the missing neutral requests emitted by the seven registered profiles."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import json
import os
import shutil
import subprocess
import sys
import threading
import time

import httpx
from dotenv import dotenv_values
sys.dont_write_bytecode = True
from backtest import HERE, ROOT, DEC_MODEL, DEC_VERSION, canonical, digest, read, request_bytes, run, seed, study, write
from scanner.review import ENDPOINTS, import_receipt
from scanner.authorization.decider import CreditDecider

PANEL = HERE/'seven-live'
WORK = Path('/tmp/exp370-cache/seven')
NAMES = sorted(read(study(368)/'results.json')['full_profiles'])

def dispatch(registry):
    cache = WORK/'cache'
    url,keyname = ENDPOINTS['decider']
    git = subprocess.check_output(['git','rev-parse','--path-format=absolute','--git-common-dir'],cwd=ROOT,text=True)
    token = os.getenv(keyname) or dotenv_values(ROOT/'.env',interpolate=False).get(keyname) or dotenv_values(
        Path(git.strip()).parent/'.env',interpolate=False).get(keyname)
    if not token:
        raise RuntimeError('Decisions credential unavailable')
    stop = threading.Event()
    lock = threading.Lock()
    def record(event):
        with lock, (PANEL/'attempts.jsonl').open('a') as f:
            f.write(json.dumps(event)+'\n')
    with httpx.Client(timeout=50,follow_redirects=False,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'}) as client:
        def send(k):
            if stop.is_set():
                return
            body = registry[k]
            raw = request_bytes('decider',body)
            assert digest(raw)==k and body['model']==DEC_MODEL and set(body)=={'state','model','questions'}
            def valid():
                return CreditDecider(cache,False,False).binary(body['state'],body['questions'])['choice'] in ('yes','no')
            if valid():
                return
            for attempt in range(4):
                if stop.is_set():
                    return
                try:
                    res = client.post(url,content=raw)
                    record(dict(key=k,http=res.status_code))
                    if res.is_success:
                        response = res.json()
                        if response.get('model') != DEC_VERSION:
                            stop.set()
                            raise RuntimeError('provider response model mismatch')
                        target = import_receipt(cache,raw,dict(request_sha256=k,response=response))
                        if not valid():
                            stop.set()
                            raise RuntimeError('invalid provider binary choice')
                        saved = PANEL/'receipts'/target.parent.name/target.name
                        saved.parent.mkdir(parents=True,exist_ok=True)
                        shutil.copyfile(target,saved)
                        return
                    if res.status_code not in (408,429,500,502,503,504):
                        stop.set()
                        raise RuntimeError(f'Decisions HTTP {res.status_code}')
                    delay = max(3*2**attempt,float(res.headers.get('Retry-After') or 0))
                except httpx.TransportError as exc:
                    record(dict(key=k,transport=type(exc).__name__))
                    delay = 3*2**attempt
                if attempt < 3:
                    time.sleep(delay)
            stop.set()
            raise RuntimeError(f'Decisions unavailable after four attempts for {k}')
        keys = sorted(registry)
        send(keys[0])
        with ThreadPoolExecutor(max_workers=4) as executor:
            for i,_ in enumerate(executor.map(send,keys[1:]),2):
                if i%100==0:
                    print('checked',i,'of',len(keys),flush=True)

def main():
    PANEL.mkdir(exist_ok=True)
    WORK.mkdir(exist_ok=True,parents=True)
    if not (WORK/'seed.json').exists():
        write(WORK/'seed.json',seed(WORK/'cache'))
    if (PANEL/'receipts').is_dir():
        shutil.copytree(PANEL/'receipts',WORK/'cache',dirs_exist_ok=True)
    if (PANEL/'new-receipts.json.gz').exists():
        for wire,packet in read(PANEL/'new-receipts.json.gz').items():
            assert packet['wire_sha256']==wire and packet['response']['model']==DEC_VERSION
            write(WORK/'cache'/digest(canonical(packet['request']))/(wire+'.json'),packet)
    keys = set().union(*(read(HERE/'offline'/(n+'.json.gz'))['missing_types'] for n in NAMES))
    frozen = read(HERE/'missing-requests.json.gz')
    registry = {k:frozen[k] for k in sorted(keys)}
    assert len(registry)==1477
    wave = 0
    while registry:
        wave += 1
        path = PANEL/f'requests-{wave}.json.gz'
        if path.exists():
            assert read(path)==registry
        else:
            write(path,registry)
        print('wave',wave,len(registry),dict(Counter(next(iter(b['questions'])) for b in registry.values())),flush=True)
        dispatch(registry)
        phase = f'seven-live/replay-{wave}'
        run(SimpleNamespace(work=WORK,phase=phase,profiles=NAMES,workers=3))
        registry = {}
        for n in NAMES:
            emitted=read(HERE/phase/(n+'.json.gz'))
            assert 'report' in emitted
            missing=emitted['missing_types']
            if not missing:
                continue
            next_lock=PANEL/f'requests-{wave+1}.json.gz'
            source=WORK/phase/(n+'.json.gz')
            bodies=read(source) if source.exists() else read(next_lock)
            for k in missing:
                b=bodies[k]
                assert registry.setdefault(k,b)==b
        if set(registry) & set(read(path)):
            raise RuntimeError('A dispatched receipt remained unresolved')
    print('receipt-complete replay',wave,flush=True)

if __name__=='__main__':
    main()
