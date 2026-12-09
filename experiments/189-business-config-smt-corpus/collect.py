"""Offline strict scoring projection. Invalid citations are retained as non-alerts."""
from collections import Counter
from batch import HERE, ONE, classify, read, taint_inputs, freeze, transport
import sys

def collect():
    routes,tasks=taint_inputs()
    assert routes == read(HERE/'routes.json')
    dest=HERE/'taint'
    pins=read(dest/'requests.json')
    assert set(tasks)==set(pins)
    old=read(ONE/'manifest.json')
    results={}
    for k,(packet,body) in tasks.items():
        h=transport.sha(body)
        assert h==pins[k]
        cached=k==old['entry_key'] and h==old['request_sha256']
        path=(ONE if cached else dest)/'receipts'/f'{k}-taint.json'
        rec=read(path)
        assert rec['status']=='completed' and h==rec['request_sha256'] and rec['answer']==transport.unpack(rec['response'])
        checked=classify(rec,packet)
        item={**checked, 'receipt_sha256':transport.digest(path), 'reused':cached}
        if checked['status']=='invalid_answer':
            delivered={int(s.split(' ',1)[0]) for d in packet['documents'] for s in d['lines']}
            item.update(raw_verdict=rec['answer'].get('verdict'),
                        absent_lines=sorted(set(rec['answer']['source_lines'])-delivered))
        results[k]=item
    return results

if __name__=='__main__':
    results=collect()
    path=HERE/'taint/evaluated.json'
    if '--freeze' in sys.argv: freeze(path,results)
    assert results==read(path)
    print(Counter(r.get('verdict',r['status']) for r in results.values()))
