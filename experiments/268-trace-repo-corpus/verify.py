"""Read-only checks for the full benchmark, including API response hashes and GT joins."""
import gzip
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from evaluation import ARM,HERE,PLAN,ROOT,read
from score import score
from settings import MODEL

sys.path.insert(0,str(ROOT/'misc/dataset-workbench'))
from source_target_scope import require_scope_coverage


def verify():
    assert hashlib.sha256(gzip.decompress((ROOT/PLAN['snapshot']).read_bytes())).hexdigest()==PLAN['registry_sha256']
    sample_ids={f['id'] for c in PLAN['cases'] for f in c['files']}
    assert sample_ids==set(PLAN['sources']) and len(PLAN['cases'])==117
    candidates={}
    for ident,src in PLAN['sources'].items():
        data=(ROOT/src['path']).read_bytes()
        assert hashlib.sha256(data).hexdigest()==src['sha256']
        require_scope_coverage(data,src['target_scope'])
        r=read(ARM/'files'/(ident+'.json.gz'))
        assert r['id']==ident
        lines=(ROOT/src['path']).read_text().splitlines(keepends=True)
        for c in r['candidates']:
            assert c['snippet'] in ''.join(lines[c['start']-1:c['end']])
            assert not any(c['start']<=s['end_line'] and s['start_line']<=c['end'] for s in (src['target_scope'] or {}).get('dependency_only_sections',[]))
            key=hashlib.sha256(json.dumps([r['name'],c['name'],c['snippet']],ensure_ascii=False).encode()).hexdigest()[:24]
            candidates[key]=c
    files={p.name.split('.')[0] for p in (ARM/'static').glob('*.json.gz')}
    assert files==set(candidates)
    with sqlite3.connect(f'file:{ARM}/usage.sqlite?mode=ro',uri=True) as db:
        dbs={k:(s,i,o,c) for k,s,i,o,c in db.execute('select id,status,input,output,cached from calls')}
    seen=set()
    models=Counter()
    for p in (ARM/'receipts').glob('*/*.json.gz'):
        cell=read(p)
        key=p.name.split('.')[0]
        serialized=json.dumps([cell['stage'],cell['attempt'],cell['request']],sort_keys=True,ensure_ascii=False).encode()
        assert hashlib.sha256(serialized).hexdigest()==key and key in dbs
        assert cell['request']['model']==PLAN['model']
        result=cell['response']
        count=result.get('usage') or {}
        assert dbs[key][1:]==(count.get('input_tokens',0),count.get('output_tokens',0),(count.get('input_tokens_details') or {}).get('cached_tokens',0))
        seen.add(key)
        if cell['http']==200:models[result['model']]+=1
    assert seen==set(dbs)
    for key in files:
        g=read(ARM/'generated'/(key+'.json.gz'))
        t=read(ARM/'static'/(key+'.json.gz'))
        assert t['generation']==g['status'] and t['key']==g['key']==key
        assert set(g.get('completion',[])+g.get('repairs',[]))<=seen
        assert 'Resource temporarily unavailable' not in str(t)
        if t['status']=='decision':
            assert t['result'] and t.get('return_line')
    saved=read((HERE if MODEL=='gpt-4o' else ARM)/'results.json')
    assert saved==score(), 'review or evidence changed after summary'
    assert len(saved['roots'])==171 and sum(len(c['findings']) for c in saved['cases'])==191
    assert saved['estimated_usd']<=PLAN['max_new_usd']
    for line in (HERE/'SHA256SUMS').read_text().splitlines():
        digest,name=line.split('  ',1)
        assert hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest,name
    print(f"OK: {len(sample_ids)} file identities, {len(files)} candidate jobs, {len(seen)} API records, "
          f"{saved['reviewed']} case-alert judgments, 191 findings / 171 roots; models {dict(models)}.")


if __name__=='__main__':verify()
