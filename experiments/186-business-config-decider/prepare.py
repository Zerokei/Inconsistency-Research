"""Freeze neutral requests from the 185 inventory; never load evaluation labels."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json
import re

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / '185-aggregate-address-writes'
MODEL = 'perplexity/pplx-decider-v1.3:free'
GROUPS = {'owner': 59, 'init_step': 8, 'gated': 28, 'unproven': 47}


def read(path):
    return json.loads(path.read_bytes())


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode()


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def build():
    packets = json.loads(gzip.decompress((BASE / 'inputs.json.gz').read_bytes()))
    inventory = read(BASE / 'inventory.json')
    owners = {e[0] for e in read(HERE / 'owner-proofs.json')}
    question = read(HERE / 'questions.json')
    cohort, helpers = {}, defaultdict(list)
    for row in inventory:
        key = row['key']
        p = packets[key]
        file, start, name = p['observations']['entry']
        lines = next(d['lines'] for d in p['documents'] if d['file'] == file)
        signature = ' '.join(line.partition(' ')[2] for line in lines if int(line.partition(' ')[0]) >= start).split('{', 1)[0]
        assert re.search(r'\bfunction\s+' + re.escape(name) + r'\s*\(', signature)
        statuses = {f['status'] for f in p['observations']['fields']}
        assert len(statuses) == 1
        if key in owners:
            group = 'owner'
        elif re.search(r'\bonlyInitializing\b', signature):
            group = 'init_step'
            outer, = [r for r in inventory if r['source'] == row['source'] and r['instance'] == row['instance'] and r['entry'] == 'initialize']
            helpers[outer['key']].append(key)
        else:
            group = 'gated' if statuses == {'caller_gate_review'} else 'unproven'
        cohort[key] = {k: row[k] for k in ('source', 'instance', 'entry', 'entryLine')}
        cohort[key]['group'] = group
        if group == 'init_step':
            cohort[key]['outer'] = outer['key']
    assert Counter(r['group'] for r in cohort.values()) == GROUPS and len(helpers) == 2
    requests = {}
    for key, row in cohort.items():
        if row['group'] not in ('gated', 'unproven'):
            continue
        p = packets[key]
        def facts(packet):
            return [{k: v for k,v in f.items() if k != 'status'} for f in packet['observations']['fields']]
        state = {'compiler_entry':p['compiler_entry'], 'entry':p['observations']['entry'],
                 'relations':facts(p), 'source_documents':p['documents']}
        if key in helpers:
            state['initialization_context'] = []
            for child in sorted(helpers[key]):
                sub = packets[child]
                assert sub['documents'] == p['documents']
                state['initialization_context'].append({'entry':sub['observations']['entry'], 'relations':facts(sub)})
        requests[key] = {'model':MODEL, 'state':state, 'questions':question}
        row['request_sha256'] = sha256(encoded(requests[key])).hexdigest()
    assert len(requests) == 75
    return cohort, requests


if __name__ == '__main__':
    cohort, requests = build()
    (HERE / 'cohort.json').write_bytes(encoded(cohort))
    (HERE / 'requests.json.gz').write_bytes(gzip.compress(encoded(requests), mtime=0))
    previous = read(BASE / 'manifest.json')
    files = [HERE / f for f in ('owner.cjs','owner-proofs.json','questions.json','prepare.py','cohort.json','requests.json.gz','run.py')]
    files += [BASE / f for f in ('inputs.json.gz','inventory.json','manifest.json')]
    files += [HERE.parent / '118-source-authorization-screening/decider.py', HERE.parent / '129-post-builder-decider/manifest.json', HERE.parent / '177-unguarded-critical-writes/registry-237.json.gz', HERE.parent / '183-business-config-corpus/units.json']
    import os
    m = {'experiment':186,'family':'⑥-B','registry_version':237,'registry_sha256':previous['registry_sha256'],
         'scope':'185 frozen buggy production candidate entries; keep the 185 compiler/source identities, group by concrete source, instance and entry.',
         'question':'How many remaining entries does Decider defer per prespecified stratum, and which of the 22 reference entries are lost?',
         'budget':{'unique_requests':75,'paid_fallback':False,'semantic_retries':0,'final_review':0},
         'model':MODEL,'endpoint':'https://openrouter.ai/api/alpha/decisions','response_version':'perplexity/pplx-decider-v1.3-20261112',
         'groups':GROUPS,'routing':'compliant/out_of_scope defer; concern/insufficient retain. Invalid/missing response stays pending. No confidence threshold. Evaluation at exactly the registered outer entry.',
         'source_context':'185 whole host and inherited bodies plus referenced declarations; all original lines preserved. Folded lifecycle siblings are contextual, not asserted callees.',
         'sha256':{os.path.relpath(p,HERE):sha(p) for p in files}}
    (HERE / 'manifest.json').write_bytes(encoded(m))
