"""Fixed-registry regression of the 190 frontend with the frozen 189 reviewers."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from cohort import build, encoded, read, sha

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP / '189-business-config-smt-corpus'))
import batch as previous

freeze = previous.freeze
digest = lambda value: hashlib.sha256(encoded(value)).hexdigest()


def prepare():
    manifest = read(HERE / 'manifest.json')
    for name, pinned in manifest['inputs_sha256'].items():
        assert sha(HERE / name) == pinned, name
    cohort, neutral = build()
    old_owners = {r[0] for r in read(previous.DEC / 'owner-proofs.json')}
    assert old_owners <= {k for k,r in cohort.items() if r['group'] == 'owner'}

    def prove(key):
        req = neutral[key]
        assert digest(req) == cohort[key]['request_sha256']
        raw = encoded(dict(source=cohort[key]['source'], state=req['state']))
        data = subprocess.check_output(['node', previous.SMT / 'stage.cjs'], input=raw)
        state = json.loads(data)
        result = state.pop('source_proofs')
        assert req['state'] == state and len(state['relations']) == len(result)
        return result

    proofs = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(prove, k):k for k in neutral}
        for future in as_completed(futures):
            proofs[futures[future]] = future.result()
            if len(proofs) % 10 == 0:
                print('SMT', len(proofs), '/', len(neutral), flush=True)
    proofs = dict(sorted(proofs.items()))
    folds = {k:r['state']['initialization_context'] for k,r in neutral.items()
             if 'initialization_context' in r['state']}
    decider_inputs = {}
    for k in sorted(neutral):
        if any(p['status'] == 'proved' for p in proofs[k]):
            continue
        req = neutral[k]
        req['state']['source_proofs'] = proofs[k]
        decider_inputs[k] = req
        cohort[k]['request_sha256'] = digest(req)
    for name, data in [('proofs.json',proofs), ('cohort.json',cohort), ('folds.json',folds),
                       ('requests.json.gz',decider_inputs)]:
        freeze(HERE / name, data)
    pins = {f:sha(HERE / f) for f in [
        'front.py','front.cjs','owner.cjs','cohort.py','evaluate.py','owner-proofs.json',
        'proofs.json','cohort.json','folds.json','requests.json.gz','inventory.json','inputs.json.gz',
        '../189-business-config-smt-corpus/batch.py','../186-business-config-decider/run.py',
        '../181-business-config-e2e/e2e.py','../103-init-full-replay/replay.py']}
    pins.update(manifest['inputs_sha256'])
    if 'sha256' in manifest:
        assert manifest['sha256'] == pins
    else:
        manifest['sha256'] = pins
        (HERE / 'manifest.json').write_bytes(encoded(manifest))
    print('preselection', Counter(r['group'] for r in cohort.values()),
          'SMT', len(proofs), 'Decider', len(decider_inputs), flush=True)


def taint(mode):
    previous.HERE = previous.FRONT = HERE
    previous.folds = lambda: read(HERE / 'folds.json')
    routes, tasks = previous.taint_inputs()
    dest = HERE / 'taint'
    dest.mkdir(exist_ok=True)
    requests = {k:previous.transport.sha(body) for k,(_,body) in tasks.items()}
    if mode == 'queue':
        freeze(HERE / 'routes.json',routes)
        freeze(dest / 'requests.json',requests)
        print('routes', Counter(routes.values()), 'Taint', len(tasks))
        return
    assert read(HERE / 'routes.json') == routes and read(dest / 'requests.json') == requests
    offline = mode == 'verify'
    if not offline:
        (dest / 'receipts').mkdir(exist_ok=True)
    previous.transport.HERE = dest

    def judge(k):
        packet,body = tasks[k]
        receipt = previous.transport.request(k, 'taint', body, offline)
        assert receipt['request_sha256'] == requests[k]
        verdict = previous.classify(receipt,packet)
        return {**verdict,'receipt_sha256':sha(dest / 'receipts' / f'{k}-taint.json')}

    with (dest / 'requests.json').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        results = {}
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {pool.submit(judge,k):k for k in tasks}
            for future in as_completed(futures):
                result = future.result()
                results[futures[future]] = result
                print('Taint',len(results),'/',len(tasks),result['status'],flush=True)
        ordered = dict(sorted(results.items()))
        if not offline:
            if any(r['status']=='dns_failure' for r in ordered.values()):
                raise SystemExit('DNS before provider receipt; safe same-request retry remains')
            freeze(dest / 'evaluated.json',ordered)
        assert ordered == read(dest / 'evaluated.json')
        print(Counter(r.get('verdict',r['status']) for r in ordered.values()))


def main(mode):
    if mode == 'prepare':
        prepare()
        return
    for name,h in read(HERE / 'manifest.json')['sha256'].items():
        assert sha(HERE / name) == h, name
    if mode in ('decide','check-decisions'):
        previous.decider.HERE = HERE
        previous.decider.main(mode=='decide')
    else:
        taint(mode)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode',choices=['prepare','decide','check-decisions','queue','taint','verify'])
    main(parser.parse_args().mode)
