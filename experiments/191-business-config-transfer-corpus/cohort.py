"""Freeze neutral requests from the 190 full-corpus inventory; never load evaluation labels."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json
import re

HERE = Path(__file__).resolve().parent
BASE = HERE
MODEL = 'perplexity/pplx-decider-v1.3:free'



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
    question = read(HERE.parent / '186-business-config-decider/questions.json')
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
    assert set(cohort) == set(packets) and owners.issubset(cohort)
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
    assert len(requests) == sum(r['group'] in {'gated','unproven'} for r in cohort.values())
    return cohort, requests

