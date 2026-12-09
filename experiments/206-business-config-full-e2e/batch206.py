"""Recover byte-identical decisions and run the pinned 197/200 Taint stage."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import json
import sys
import httpx

from frontend import HERE, EXP, OLD, checkpoint, encoded, evaluate, freeze, read, sha
sys.path.insert(0,str(EXP/'200-taint-orphan-recovery'))
import taint
from retry import save

DEC = evaluate.previous.decider
DEST = HERE/'taint'
def loadz(path):
    return json.loads(gzip.decompress(path.read_bytes()))

def checked_choice(key, req, raw, version):
    assert raw['key']==key and raw['request_sha256']==evaluate.digest(req) and raw['status']=='answered'
    return DEC.api.validated_answer(raw['response'],version)['choice']

def pin_inputs():
    cfg = read(HERE/'manifest.json')
    paths = [*cfg['inputs_sha256'],'frontend.py','owners.cjs','batch206.py','inventory.json','inputs.json.gz',
             'projects.json','project-owners.json','project-proofs.json','owner-proofs.json','cohort.json',
             'proofs.json','folds.json','requests.json.gz']
    pins = {p:sha(HERE/p) for p in paths}
    for p,h in cfg['inputs_sha256'].items(): assert pins[p] == h, p
    if 'sha256' in cfg: assert pins == cfg['sha256']
    else: save(HERE/'manifest.json',{**cfg,'sha256':pins})

def reuse():
    pin_inputs()
    cfg = read(HERE/'manifest.json')
    requests = loadz(HERE/'requests.json.gz')
    output = HERE/'receipts'
    output.mkdir(exist_ok=True)
    reused = {}
    for previous in (OLD, EXP/'194-struct-constructor-writes'):
        old = loadz(previous/'requests.json.gz')
        for k in sorted(requests.keys() & old.keys()):
            if k in reused or encoded(requests[k]) != encoded(old[k]): continue
            source = previous/'receipts'/f'{k}.json'
            if not source.exists(): continue
            rec = read(source)
            if rec.get('status')!='answered': continue
            checked_choice(k,requests[k],rec,cfg['response_version'])
            target = output/source.name
            if not target.exists():
                with target.open('xb') as f: f.write(source.read_bytes())
            assert target.read_bytes()==source.read_bytes()
            reused[k] = {'source':str(source.relative_to(EXP)),'sha256':sha(source)}
    freeze(HERE/'reused-decisions.json',reused)
    print('Decider',len(requests),'historical exact matches',len(reused),'fresh',len(requests)-len(reused))

def routes_and_tasks():
    cfg = read(HERE/'manifest.json')
    packets = loadz(HERE/'inputs.json.gz')
    requests = loadz(HERE/'requests.json.gz')
    proofs = read(HERE/'proofs.json')
    folds = read(HERE/'folds.json')
    routes, tasks = {}, {}
    for k, evidence in sorted(proofs.items()):
        if k in requests:
            path = HERE/'receipts'/f'{k}.json'
            receipt = read(path) if path.exists() else {}
            if receipt.get('status') != 'answered':
                routes[k] = 'decider_'+receipt.get('status','pending')
                continue
            choice = checked_choice(k,requests[k],receipt,cfg['response_version'])
            routes[k] = choice
            if choice not in {'concern','insufficient'}: continue
        else:
            assert any(p['status']=='proved' for p in evidence)
            routes[k] = 'direct_proved'
        packet = {**packets[k], 'source_proofs':evidence}
        if k in folds: packet['initialization_context']=folds[k]
        body = taint.build_request(packet)
        tasks[k] = (packet,body,hashlib.sha256(body).hexdigest())
    return routes, tasks

def queue():
    routes, tasks = routes_and_tasks()
    pending = sum(v.startswith('decider_') for v in routes.values())
    print('routes',dict(Counter(routes.values())),'eligible Taint',len(tasks),'pending Decider',pending)
    DEST.mkdir(exist_ok=True)
    if not pending:
        freeze(HERE/'routes.json',routes)
        freeze(DEST/'requests.json',{k:d for k,(_,_,d) in tasks.items()})
    return pending,tasks

def review(live):
    pending,tasks = queue()
    store = DEST/'journals'
    store.mkdir(exist_ok=True)
    def judge(k):
        packet,body,digest = tasks[k]
        path = store/f'{k}.json'
        if live:
            with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
                attempt = taint.submit(body,taint.JOURNAL,client,taint.transport.api_key,
                    legacy=[taint.LEGACY_REVIEW/'receipts'/f'{digest}-taint.json'])
            journal = read(taint.JOURNAL/f'{digest}-taint.json')
            assert attempt['number'] <= len(journal['attempts'])
            save(path,journal)
        else:
            if not path.exists(): return None
            journal = read(path)
            attempt = next((a for a in journal['attempts'] if a['state']=='received'),journal['attempts'][-1])
        assert digest == journal['request_sha256']
        result = taint.classify_attempt(attempt,packet)
        return {**result,'attempt':attempt['number'],'request_sha256':digest,'receipt_sha256':sha(path)}
    results = {}
    with ThreadPoolExecutor(6) as pool:
        work = {pool.submit(judge,k):k for k in tasks}
        for f in as_completed(work):
            result = f.result()
            if result is None: continue
            results[work[f]] = result
            if live:
                print('Taint',len(results),'/',len(tasks),result.get('verdict',result['status']),flush=True)
                if len(results)%6==0:
                    checkpoint('终审进行中',f'已返回 {len(results)}/{len(tasks)} 个当前可送审入口。','核对剩余回执与源代码引用。',len(results),len(tasks))
    print('Taint statuses',dict(Counter(r.get('verdict',r['status']) for r in results.values())),flush=True)
    if len(tasks)==len(results) and not pending:
        # Classified responses and terminal failures are preserved; allow an orphan to resume before closeout.
        if all(r['status'] not in {'dispatching','retryable'} for r in results.values()):
            freeze(DEST/'evaluated.json',dict(sorted(results.items())))

def main(stage):
    if stage=='reuse': return reuse()
    cfg = read(HERE/'manifest.json')
    for p,h in cfg['sha256'].items(): assert sha(HERE/p)==h,p
    if stage=='decide':
        DEC.HERE=HERE
        DEC.main(True)
    elif stage=='queue': queue()
    elif stage in {'taint','verify'}: review(stage=='taint')
    else: raise ValueError('unknown stage')

if __name__ == '__main__':
    main(sys.argv[1])
