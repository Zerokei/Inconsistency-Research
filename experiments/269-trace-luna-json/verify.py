"""Read-only verification of replay identity, downstream accounting, and all adjudications."""
import gzip
import hashlib
import json
import sqlite3
from math import isclose

from settings import ARM, HERE, ROOT, PARENT, PLAN, microcost
from evaluation import read
from score import score
from compare import summarize
from source_target_scope import require_scope_coverage


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    assert sha((PARENT / 'SHA256SUMS').read_bytes()) == PLAN['prior_checksums_sha256']
    old_plan = read(PARENT / 'manifest.json')
    assert PLAN['registry_sha256'] == sha(gzip.decompress((ROOT / PLAN['snapshot']).read_bytes()))
    assert PLAN['sources'] == old_plan['sources'] and PLAN['cases'] == old_plan['cases']
    prior = PARENT / 'gpt-6-luna'
    identifiers = set()
    candidates = set()
    snippets = 0
    for ident, source in PLAN['sources'].items():
        content = (ROOT / source['path']).read_bytes()
        assert sha(content) == source['sha256']
        require_scope_coverage(content, source['target_scope'])
        original = read(prior / 'files' / (ident + '.json.gz'))
        evidence = read(ARM / 'files' / (ident + '.json.gz'))
        if 'request' not in original:
            assert original == evidence
            continue
        key = evidence['request']
        assert key == original['request']
        record = read(prior / 'receipts' / key[:2] / (key + '.json.gz'))
        assert record['stage'] == 'SensFuncIdentify' and record['response']['status'] == 'completed'
        identity = [record['stage'], record['attempt'], record['request']]
        assert sha(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()) == key
        assert record['request']['input'][0]['content'].endswith((ROOT / source['path']).read_text())
        answer = ''.join(part['text'] for message in record['response']['output'] if message['type'] == 'message'
                         for part in message['content'] if part['type'] == 'output_text')
        assert evidence['selected'] == [entry['name'] for entry in json.loads(answer)['functions']]
        assert evidence['status'] == 'complete'
        identifiers.add(key)
        lines = (ROOT / source['path']).read_text().splitlines(keepends=True)
        for c in evidence['candidates']:
            assert c['snippet'] in ''.join(lines[c['start']-1:c['end']])
            assert not any(c['start'] <= s['end_line'] and s['start_line'] <= c['end']
                           for s in (source['target_scope'] or {}).get('dependency_only_sections', []))
            identity = [evidence['name'], c['name'], c['snippet']]
            candidates.add(sha(json.dumps(identity, ensure_ascii=False).encode())[:24])
            snippets += 1
    assert len(identifiers) == 159 and snippets == 3767 and len(candidates) == 3699
    with sqlite3.connect(f'file:{ARM}/usage.sqlite?mode=ro', uri=True) as db:
        calls = {r[0]:r[1:] for r in db.execute('select id,stage,status,micro,input,output,cached from calls')}
    paid = set()
    for p in (ARM / 'receipts').glob('*/*.json.gz'):
        r = read(p)
        k = p.name.partition('.')[0]
        req = r['request']
        assert r['stage'] in ('CodeCompletion','SelfReflection')
        assert sha(json.dumps([r['stage'],r['attempt'],req],sort_keys=True,ensure_ascii=False).encode()) == k
        assert req['model'] == PLAN['model'] and req['reasoning']['effort'] == PLAN['reasoning']
        assert len(req['input']) == 1 and req['input'][0]['role'] == 'user'
        assert req['max_output_tokens'] == PLAN['output_tokens']
        stage,status,reserved,i,o,c = calls[k]
        assert stage == r['stage']
        result = r['response']
        u = result.get('usage') or {}
        details = u.get('input_tokens_details') or {}
        assert (i,o,c) == (u.get('input_tokens',0),u.get('output_tokens',0),details.get('cached_tokens',0))
        assert reserved + 1e-8 >= microcost(i,o,c,details.get('cache_write_tokens',0) or 0)
        assert not (details.get('cache_write_tokens_details') or {}).get('ttl_12h_tokens',0)
        if r['http'] == 200: assert status == result['status'] and result['model'] == PLAN['model']
        paid.add(k)
    assert set(calls) == paid
    for folder in ('generated','static'):
        assert {p.name.partition('.')[0] for p in (ARM / folder).glob('*.json.gz')} == candidates
    for key in candidates:
        gen = read(ARM/'generated'/(key+'.json.gz'))
        decision = read(ARM/'static'/(key+'.json.gz'))
        assert gen['key'] == decision['key'] == key and gen['status'] == decision['generation']
        assert set(gen.get('completion',[])+gen.get('repairs',[])) <= paid
        if decision['status']=='decision': assert decision['result'] and decision['return_line']
        assert 'Resource temporarily unavailable' not in str(decision)
    scores = read(ARM / 'results.json')
    recomputed = score()
    assert isclose(recomputed['estimated_usd'], scores['estimated_usd'], rel_tol=0, abs_tol=1e-10)
    assert all(scores[key] == value for key, value in recomputed.items() if key != 'estimated_usd')
    assert summarize() == read(ARM/'comparison.json')
    assert sum(PLAN['prior_arm_usd']) + sum(r[2] for r in calls.values()) / 1e6 <= 100
    for directory in (PARENT,HERE):
        for line in (directory/'SHA256SUMS').read_text().splitlines():
            digest, name = line.split('  ',1)
            assert sha((directory/name).read_bytes()) == digest, name
    print(f"OK: {len(identifiers)} old receipts, {len(paid)} new records, {len(candidates)} candidate jobs, "
          f"{scores['reviewed']} case warnings, 191 findings / 171 roots, three arms under USD 100.")


if __name__ == '__main__':
    verify()
