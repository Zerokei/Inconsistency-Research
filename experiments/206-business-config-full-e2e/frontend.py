"""Run the frozen corpus through the current static, owner and SMT stages."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
OLD = EXP / '191-business-config-transfer-corpus'
sys.path.insert(0, str(OLD))
import cohort
import evaluate

read, encoded, sha = cohort.read, cohort.encoded, cohort.sha
freeze = evaluate.freeze
def node(script, *args, data=None):
    return json.loads(subprocess.check_output(['node', '--max-old-space-size=4096', str(script), *map(str, args)], input=data))

def checkpoint(stage, summary, following, done, total):
    cmd = [sys.executable, str(EXP.parent/'misc/dataset-workbench/scanner/checkpoint.py'),
           '--key','business-config-address','--name','⑥-B 业务配置地址写入','--stage',stage,
           '--experiment','206','--summary',summary,'--next',following,
           '--source','experiments/206-business-config-full-e2e/manifest.json',
           '--done',str(done),'--total',str(total)]
    subprocess.run(cmd, check=True)

def front():
    cfg = read(HERE/'manifest.json')
    for name, pin in cfg['inputs_sha256'].items():
        assert sha(HERE/name) == pin, name
    for folder in ('204-fixed-slot-call-targets','192-business-config-project-ast','197-taint-authorization-evidence','200-taint-orphan-recovery'):
        manifest = read(EXP/folder/'manifest.json')
        for name, pin in manifest.get('sha256',manifest.get('inputs_sha256',{})).items():
            assert sha(EXP/folder/name) == pin, name
    assert hashlib.sha256(gzip.decompress((HERE/cfg['registry_snapshot']).read_bytes())).hexdigest() == cfg['registry_sha256']
    assert sha(HERE/cfg['scope']) == cfg['scope_sha256']
    units = read(HERE/cfg['scope'])
    records, packets = [], {}
    with ThreadPoolExecutor(3) as pool:
        futures = {pool.submit(node, EXP/'204-fixed-slot-call-targets/front.cjs', i, min(i+4,len(units))):min(4,len(units)-i) for i in range(0,len(units),4)}
        done = 0
        for future in as_completed(futures):
            for pair in future.result():
                row = pair['record']
                assert row['key'] not in packets
                records.append(row)
                packets[row['key']] = pair['packet']
            done += futures[future]
            print('static',done,'/',len(units),flush=True)
            if done % 32 == 0:
                checkpoint('全库静态筛选中',f'已处理 {done}/{len(units)} 份冻结源码。','完成人工修复项目的编译和分流。',done,len(units))
    repaired = node(HERE/'projects.cjs')
    for row in repaired['inventory']:
        assert row['key'] not in packets
        row['project'], = [u['project'] for u in units if u['sha']==row['source']]
        records.append(row)
    packets.update(repaired['packets'])
    assert len(records) == len(packets)
    freeze(HERE/'inventory.json', sorted(records,key=lambda r:r['key']))
    freeze(HERE/'inputs.json.gz',dict(sorted(packets.items())))
    freeze(HERE/'projects.json',repaired['projects'])
    freeze(HERE/'project-proofs.json',repaired['sourceProofs'])
    freeze(HERE/'project-owners.json',repaired['owners'])
    print('static entries',len(records),'projects fixed',len(repaired['projects']),flush=True)

def prepare():
    project_owners = read(HERE/'project-owners.json')
    project_proofs = read(HERE/'project-proofs.json')
    owners = node(HERE/'owners.cjs') + project_owners
    freeze(HERE/'owner-proofs.json', owners)
    cohort.HERE = cohort.BASE = HERE
    groups, requests = cohort.build()
    def prove(key):
        if key in project_proofs:
            return project_proofs[key]
        state = requests[key]['state']
        enriched = node(EXP/'187-caller-independent-write/stage.cjs',data=encoded({'source':groups[key]['source'],'state':state}))
        proofs = enriched.pop('source_proofs')
        assert enriched == state and len(proofs) == len(state['relations'])
        return proofs
    proofs = {}
    with ThreadPoolExecutor(3) as pool:
        work = {pool.submit(prove,k):k for k in requests}
        for f in as_completed(work):
            proofs[work[f]] = f.result()
            if len(proofs)%15 == 0: print('SMT',len(proofs),'/',len(work),flush=True)
    folds = {k:req['state']['initialization_context'] for k,req in requests.items() if 'initialization_context' in req['state']}
    decisions = {}
    for k,req in sorted(requests.items()):
        if not any(proof['status']=='proved' for proof in proofs[k]):
            req['state']['source_proofs'] = proofs[k]
            groups[k]['request_sha256'] = evaluate.digest(req)
            decisions[k] = req
    for filename, data in [('cohort.json',groups),('proofs.json',dict(sorted(proofs.items()))),('folds.json',folds),('requests.json.gz',decisions)]:
        freeze(HERE/filename,data)
    print('groups',Counter(r['group'] for r in groups.values()),'Decider',len(decisions),'direct',len(proofs)-len(decisions),flush=True)

if __name__ == '__main__':
    {'front':front,'prepare':prepare}[sys.argv[1]]()
