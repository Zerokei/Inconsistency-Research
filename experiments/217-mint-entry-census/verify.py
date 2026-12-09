"""Read-only integrity and denominator checks for the frozen static projection."""
import json
import gzip
from pathlib import Path
from replay import BASE, HERE, sha

def verify():
    cfg=json.loads((HERE/'manifest.json').read_bytes())
    for p,digest in cfg['files'].items():
        assert sha((HERE/p).read_bytes())==digest,p
    assert sha(gzip.decompress((HERE/cfg['registry']).read_bytes()))==cfg['registry_sha256']
    result=json.loads((HERE/'results.json').read_bytes())
    base=json.loads((BASE/'census.json').read_bytes())
    dev=json.loads((BASE/'evaluation.json').read_bytes())
    assert set(result['gt'])==set(dev['targets'])
    tallies={k:0 for k in ('direct_only','delegated_only','both','neither')}
    for old,new in zip(base,result['units'],strict=True):
        assert (old['sha'],old['project'],old['candidates'])==(new['sha'],new['project'],new['baseline'])
        assert sum(new.get(k,0) for k in tallies)==new['baseline']
        for k in tallies:
            tallies[k]+=new.get(k,0)
    assert all(v==result['counts'].get(k,0) for k,v in tallies.items())
    assert sum(tallies.values())==result['baseline']==510
    for num,row in result['gt'].items():
        assert row['signature']==dev['targets'][num]['signature'] and row['host']==dev['targets'][num]['host']
    print('Checked 510 original candidates, six frozen GT identities, and per-unit rule counts.',tallies)

if __name__=='__main__':
    verify()
