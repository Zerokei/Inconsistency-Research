"""Run the frozen 182 reviewer on every packet in the archived 237 corpus."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import gzip
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'182-business-config-compiler-facts'
sys.path.insert(0,str(HERE.parent/'181-business-config-e2e'))
from e2e import SCHEMA, classify, transport

def main(action):
    cfg=transport.read(OLD/'manifest.json')
    protocol=transport.read(HERE/'manifest.json')
    for file, expected in protocol['files'].items():
        assert transport.digest(HERE/file)==expected, file
    for file, expected in cfg['files'].items():
        assert transport.digest(OLD/file)==expected, file
    packets=json.loads(gzip.decompress((HERE/'inputs.json.gz').read_bytes()))
    prompt=(OLD/'prompt.txt').read_text()
    bodies={k:transport.encode(transport.payload(p,prompt,cfg,SCHEMA)) for k,p in packets.items()}
    pins={k:transport.sha(b) for k,b in bodies.items()}
    original=transport.read(OLD/'requests.json')
    assert all(pins[k]==h for k,h in original.items())
    path=HERE/'requests.json'
    if action=='freeze' and not path.exists():
        transport.write_once(path,pins)
    assert pins==transport.read(path)
    if action=='freeze':
        return
    transport.HERE=HERE
    offline=action=='verify'
    dest=HERE/'receipts'
    if not offline:
        dest.mkdir(exist_ok=True)

    def review(k):
        rec=transport.request(k,'taint',bodies[k],offline)
        return classify(rec,packets[k])

    def collect():
        result={}
        with ThreadPoolExecutor(max_workers=8) as pool:
            pending={pool.submit(review,k):k for k in packets}
            for done in as_completed(pending):
                k=pending[done]; result[k]=done.result()
                print(len(result),len(packets),k[:10],result[k].get('verdict',result[k]['status']),flush=True)
        return {k:result[k] for k in packets}

    if offline:
        results=collect()
    else:
        with (dest/'.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            results=collect()
    states=Counter(r['status'] for r in results.values())
    print(dict(states))
    if any(s in states for s in ('dns_failure','started','unknown','http_error')):
        raise SystemExit('Transport failed; inspect stored receipts')
    path=HERE/'results.json'
    if not offline and not path.exists():
        transport.write_once(path,results)
    assert transport.read(path)==results

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['freeze','run','verify'])
    main(parser.parse_args().action)
