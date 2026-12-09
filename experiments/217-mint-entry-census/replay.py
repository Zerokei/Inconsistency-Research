"""Rebuild the frozen 215 candidate graph for registry 247 only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import gzip
import json
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'215-entitlement-credit'
sys.path.insert(0,str(BASE))
from prepare import analyze, inventory, encoded, sha


def replay(cache):
    units,_=inventory()
    baseline=json.loads((BASE/'census.json').read_bytes())
    cache.mkdir(parents=True,exist_ok=True)
    def one(pair):
        u,expected=pair
        row=analyze((u,False))
        assert row['source']==expected['sha'] and row['state']==expected['state']
        assert len(row['candidates'])==expected['candidates'] and row['entries']==expected['public_entries']
        assert row.get('compilation_sources',[])==expected['compilation_sources']
        (cache/(u['sha']+'.gz')).write_bytes(gzip.compress(encoded(row),mtime=0))
    assert len({u['sha'] for u in units})==len(units)
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(one,zip(units,baseline,strict=True)))
    print('Verified',len(units),'units and',sum(r['candidates'] for r in baseline),'baseline candidates')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    replay(p.parse_args().cache)
