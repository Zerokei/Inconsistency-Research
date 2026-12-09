"""Read-only verification of the frozen benchmark and its evaluation-only identities."""
from collections import Counter
import json
from prepare import HERE, ROOT, sha, inventory
from review import MODELS, body, verified


def check():
    cfg,packets=verified()
    units,cases=inventory()
    rows=json.loads((HERE/'cohort.json').read_bytes())
    sources=json.loads((HERE/'dev-sources.json').read_bytes())
    census=json.loads((HERE/'census.json').read_bytes())
    assert set(rows)==set(packets)
    assert {s['sha'] for s in sources}=={r['source'] for r in rows.values()} | {
        s['sha'] for s in sources if s['candidates']==0}
    assert len(census)==len(units)
    for unit,measured in zip(units,census,strict=True):
        assert all(unit[k]==measured[k] for k in ('path','sha','production','project','aliases','target_scope'))
        assert 0<=measured['candidates']<=measured['public_entries']
        if measured['state']=='typed':
            assert unit['sha'] in measured['compilation_sources']
    for s in sources:
        assert s['state']=='typed' and sha((ROOT/s['path']).read_bytes())==s['sha']
    for k,p in packets.items():
        r=rows[k]
        assert (r['host'],r['signature'])==(p['host'],p['entry'])
        assert p['entry_document'] in p['documents']
        assert r['line']==p['documents'][p['entry_document']]['line']
        assert p['effects'] and all(e['document'] in set(p['documents'])|set(p['omitted_documents']) for e in p['effects'])
        neutral=json.dumps(p).lower()
        assert not any(t in neutral for t in ('ground_truth','datasets/test_cases/','/buggy/','/fixed/','evaluation_reference'))
        for mode in MODELS:
            assert cfg['requests'][k][mode]==sha(body(mode,p))
    targets=json.loads((HERE/'evaluation.json').read_bytes())
    for entry in [*targets['targets'].values(),*targets['controls']]:
        assert rows[entry['key']]['signature']==entry['signature'] and rows[entry['key']]['host']==entry['host']
    assert {k for k in targets['targets']}=={'27','46','51','65','91','99'}
    assert len({e['key'] for e in targets['controls']})==4
    def packet(i):
        return packets[targets['targets'][str(i)]['key']]
    def impl(i):
        return [packet(i)['documents'][ref]['code'] for c in packet(i)['compatible_implementations']
                for ref in c['documents'] if ref in packet(i)['documents']]
    assert any('safeTransferFrom(msg.sender' in code for code in impl(99))
    assert any('onlyMiner' in code for code in impl(91))
    assert packet(46)['effects'][0]['holder']=='current contract'
    assert all(not any(p['entry']=='transfer(address,uint256)' for p in packets.values() if p['host']==h)
               for h in ('Token','cERC20'))
    boundary=json.loads((HERE/'boundary.json').read_bytes())
    assert not boundary['static_candidate'] and sha((ROOT/boundary['registered_path']).read_bytes())==boundary['registry_sha256']
    from score import summary
    lock=json.loads((HERE/'results-lock.json').read_bytes())
    receipt_names={f'{h}-{m}.json' for v in cfg['requests'].values() for m,h in v.items()}
    assert set(lock['receipts'])==receipt_names
    for directory,group in [(HERE/'receipts','receipts'),(HERE,'outputs')]:
        for name,digest in lock[group].items():
            assert sha((directory/name).read_bytes())==digest,name
    scores=json.loads((HERE/'scores.json').read_bytes())
    assert summary()==scores
    assert scores['valid']=={m:len(rows) for m in MODELS}
    for decision in json.loads((HERE/'adjudications.json').read_bytes()).values():
        assert sha((ROOT/decision['reference']).read_bytes())==decision['reference_sha256']
    print(f'{len(cases)} cases, {len(units)} units, {len(packets)} source-only packets, '
          f'{len(packets)*2} exact request digests, 6 target identities, 4 controls; '
          f'frontend states {dict(Counter(r["state"] for r in census))}')

if __name__=='__main__':
    check()
