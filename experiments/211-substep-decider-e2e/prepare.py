"""Route only validated Decisions receipts, then freeze neutral Taint packets."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BASE = EXP / '208-public-substep-scan'
GATE = EXP / '209-substep-decider-shadow'
ARCHIVES = [EXP / n for n in ('86-full-detector-e2e','198-vader-bound-substep','201-bound-delegate-context')]
sys.path.insert(0,str(EXP/'118-source-authorization-screening'))
import decider

read = decider.read
sha = decider.digest
encoded = decider.encoded


def freeze(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f'Frozen file differs: {path}')
    else:
        with path.open('xb') as stream:
            stream.write(raw)


def route():
    cfg = read(GATE/'manifest.json')
    inventory = read(BASE/'r247/inventory.json')
    requests = json.loads(gzip.decompress((GATE/'requests.json.gz').read_bytes()))
    cohort = read(GATE/'cohort.json')
    for p in (GATE/'requests.json.gz', GATE/'cohort.json', BASE/'r247/inventory.json'):
        assert sha(p.read_bytes()) == cfg['sha256'][os.path.relpath(p,GATE)]
    assert inventory.keys()==requests.keys()==cohort.keys()
    passed = {}
    for k,req in requests.items():
        rec = read(GATE/'receipts'/f'{k}.json')
        assert rec['key']==k and rec['status']=='answered'
        assert rec['request_sha256']==sha(encoded(req))==cohort[k]['request_sha256']
        if decider.validated_answer(rec['response'],cfg['response_version'])['choice'] in decider.FORWARD:
            passed[k] = req['state']
    assert len(inventory)==136 and len(passed)==40
    return inventory,passed


def compile_spec(value):
    out = subprocess.run(['node',HERE/'contexts.cjs'], input=encoded(value),stdout=subprocess.PIPE,check=True)
    return json.loads(out.stdout)


def build():
    inventory,passed = route()
    scope = read(BASE/'r247/manifest.json')
    assert sha(gzip.decompress((BASE/'registry-247.json.gz').read_bytes()))==scope['registry_sha256']
    prompt = (ARCHIVES[0]/'prompt.txt').read_bytes()
    question = read(EXP/'84-family-taint-replay/questions.json')['substep']
    tasks, provenance = {}, {}
    for folder in ARCHIVES:
        m = read(folder/'manifest.json')
        data = (folder/'inputs.json').read_bytes()
        assert sha(data)==m['tasks_sha256'] and sha(prompt)==m['prompt_sha256']
        for k,p in json.loads(data).items():
            if k not in passed:
                continue
            r = inventory[k]
            assert p['question']==question and p['observations']['entry']==[r['source'][:10],r['line'],r['name']]
            assert set(map(tuple,p['observations']['related_lines']))=={(h[:10],i) for h,i in r['refs']}
            tasks[k]=p
            provenance[k]=dict(archive=folder.name,max_output_tokens=m['max_output_tokens'])
    for k,src in provenance.items():
        prior=read(EXP/src['archive']/'receipts'/(k+'.json'))
        if prior['status']!='completed':
            assert prior['response']['incomplete_details']['reason']=='max_output_tokens'
            provenance[k]=dict(archive=None,max_output_tokens=16000,prior_truncated=src['archive'])
    specs=defaultdict(list)
    units={f['path']:f['sha256'] for c in scope['cases'] for f in c['source_files']}
    for k in passed.keys()-tasks.keys():
        state=passed[k]
        r=inventory[k]
        for o in r['occurrences']:
            h=units[o['path']]
            for ctx in state['contexts']:
                if (ctx['unit'],ctx['line']) != (h,o['line']):
                    continue
                specs[o['case_id']].append(dict(key=k, path=o['path'],unit=h,line=o['line'],contract=r['contract'],
                    name=r['name'],fragments=[state['fragments'][n] for n in ctx['fragment_indices']]))
    docs=defaultdict(lambda:defaultdict(dict))
    with ThreadPoolExecutor(max_workers=2) as pool:
        work=[dict(spec=c,selections=specs[c['case_id']]) for c in scope['cases'] if c['case_id'] in specs]
        for group in pool.map(compile_spec,work):
            for k,blocks in group.items():
                for h,lines in blocks.items():
                    docs[k][h].update(lines)
    for k,blocks in sorted(docs.items()):
        r=inventory[k]
        assert set(blocks)=={units[o['path']] for o in r['occurrences']}
        assert all(n in blocks[h] for h,n in r['refs'])
        tasks[k]=dict(question=question,observations=dict(entry=[r['source'][:10],r['line'],r['name']],
                   related_lines=[[h[:10],n] for h,n in r['refs']]),
                   documents=[dict(file=h[:10],lines=[f'{n} {l}' for n,l in sorted(lines.items())])
                              for h,lines in sorted(blocks.items())])
        provenance[k]=dict(archive=None,max_output_tokens=16000)
    assert set(tasks)==set(passed)
    frozen=gzip.compress(encoded(dict(sorted(tasks.items()))),mtime=0)
    freeze(HERE/'inputs.json.gz',frozen)
    freeze(HERE/'prompt.txt',prompt)
    cfg=dict(experiment=211,registry_version=247,registry_sha256=scope['registry_sha256'],
             question='End-to-end family findings and false alerts after applying the original v1 Decider.',
             selection='136 compiler candidates; only validated concern/insufficient decisions from 209. One task per child identity.',
             model='gpt-6-luna',effort='high',endpoint='https://api.openai.com/v1/responses',tools=[],store=False,
             budget='18 byte-identical completed historical responses; 21 new entries and one output-limit completion. No semantic retry. New output cap 16000.',
             inputs_sha256=sha(frozen),prompt_sha256=sha(prompt),
             scoring='209 fixed nine family GTs. Separate other GTs, source-verified new findings, unique FPs and pending. Development cohort.',
             accepted_review_statuses='Frozen family references from experiment 209; supplemental source-positive reported separately.',
             routing_inputs={str(p.relative_to(EXP)):sha(p.read_bytes()) for p in [BASE/'r247/manifest.json',BASE/'r247/inventory.json',GATE/'manifest.json',GATE/'cohort.json',GATE/'requests.json.gz']},
             tasks=dict(sorted(provenance.items())))
    freeze(HERE/'manifest.json',encoded(cfg))
    print(len(tasks), 'Taint tasks;',len(docs),'new')
if __name__=='__main__':
    build()
