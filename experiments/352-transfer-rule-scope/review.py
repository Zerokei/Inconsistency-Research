"""Recompile the audited transferFrom FP stratum with the default dev13 graph pipeline."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
BASE = EX/'351-ledger-transfer-instruction'
AUDIT = EX/'348-stratified-authorization-review'
sys.path.insert(0,str(BASE))
from run import cli, read, write, canonical, digest, panel


def samples():
    for file in ('sample.json','decisions.json'):
        assert digest((AUDIT/file).read_bytes())==read(AUDIT/'artifacts.json')[file]
    labeled = {s['id']:s for s in read(AUDIT/'sample.json')}
    return [labeled[d['id']] for d in read(AUDIT/'decisions.json')
            if d.get('authority_form')=='account_allowance' and d['status']=='fp' and
            labeled[d['id']]['entry']['signature']=='transferFrom(address,address,uint256)']


def score(run, sample):
    row, = [r for r in run['entries'] if r['entry']==sample['entry']]
    matches = [d for d in row['decisions'] if d['site']==sample['site'] and
               d['kind']==sample['kind'] and d['operands']==sample['operands']]
    idx = run['entries'].index(row)
    emitted = [row['decisions'][j] for i,j in run['items'] if i==idx and row['decisions'][j]['site']==sample['site']]
    return dict(id=sample['id'],project=sample['project'],entry=sample['entry'],site=sample['site'],
        kind=sample['kind'],match=len(matches),still_reported=any(d in emitted for d in matches),
        site_kinds=[d['kind'] for d in emitted],bases=[d['basis_sources'] for d in matches],
        feasible=[d['feasible'] for d in matches],risks=[d['risk'] for d in matches],
        instruction=any('instruction_evidence' in d for d in matches))


def run(rebuild):
    lock=read(HERE/'manifest.json')
    assert cli.implementation()==lock['implementation_sha256']
    s=samples()
    assert [row['id'] for row in s]==lock['sample']
    grouped=defaultdict(list)
    for row in s:
        grouped[row['id'].rsplit('/',2)[0]].append(row)
    table=cli.profile_table()
    prior=read(BASE/'runs.json.gz')
    assert digest((BASE/'runs.json.gz').read_bytes())==read(BASE/'artifacts.json')['runs.json.gz']
    with TemporaryDirectory() as tmp:
        work=Path(tmp)
        cache=work/'cache'
        panel.receipt_cache(cache)
        def one(name):
            profile=table[name.rsplit('--',1)[0],1]
            assert digest(canonical(profile))==lock['profiles'][name]
            if name in prior:
                r=prior[name]
                missing={}
            else:
                folder=work/name
                folder.mkdir()
                r,missing=cli.compile_profile(name,profile,cache,folder)
            cli.baseline.validate_profile(r,profile,lock)
            return name,dict(implementation=r['implementation'],configuration=r['config'],
                alerts=len(r['items']),missing_receipts=list(missing),compiler_diagnostics=r['diagnostics'],
                rows=[score(r,row) for row in grouped[name]])
        results={}
        with ThreadPoolExecutor(max_workers=3) as pool:
            for future in as_completed([pool.submit(one,n) for n in grouped]):
                name,value=future.result()
                results[name]=value
                print(name,[(r['kind'],r['still_reported']) for r in value['rows']],flush=True)
    rows=[r for value in results.values() for r in value['rows']]
    out=dict(profiles={k:results[k] for k in sorted(results)},total=len(rows),
             still_reported=sum(r['still_reported'] for r in rows))
    if rebuild:
        write(HERE/'results.json',out)
    else:
        assert read(HERE/'results.json')==out
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--rebuild',action='store_true')
    run(parser.parse_args().rebuild)
