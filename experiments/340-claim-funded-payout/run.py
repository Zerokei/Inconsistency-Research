"""Offline project CLI. The fast panel and the full cohort use separate outputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'338-full-decider-replay'))
from rescan_cohort import receipts, scan_missing, implementation
from pack import profile_table, digest, read, canonical, write, baseline
from scanner.review import atomic

PANEL = ('formal-c4-lybra--1','deployment-d13bd8f265f0de00--1')


def run(folder,workers,full):
    version=implementation()
    lock=read(HERE/'manifest.json')
    if full:
        assert version==lock['implementation_sha256']
    table={f'{job}--{i}':p for (job,i),p in profile_table().items()}
    if not full:
        table={k:table[k] for k in PANEL}
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        cache=Path(tmp)/'cache'
        receipts(cache)
        def use_cache(local,wire,previous):
            if not local.exists():
                local.symlink_to(cache,target_is_directory=True)
            assert (local/digest(canonical(json.loads(wire)))/(digest(wire)+'.json')).is_file()
        scan_missing.import_receipt=use_cache
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending=[]
            for name,profile in table.items():
                out=folder/name
                if (out/'report.json').is_file() and (out/'authorization-graphs.json').is_file():
                    if read(out/'report.json')['implementation_sha256']!=version:
                        raise ValueError(f'{out} contains a different implementation')
                else:
                    pending.append(pool.submit(scan_missing.execute,profile,out))
            count=len(table)-len(pending)
            for task in as_completed(pending):
                task.result()
                count+=1
                if full:
                    write(HERE/'checkpoint.json',dict(stage='rescanning',completed=count,total=len(table)))
                print('profiles',count,'/',len(table),flush=True)
    runs=baseline.snapshot(folder)
    assert runs.keys()==table.keys()
    items={}
    for name,profile in table.items():
        baseline.validate_profile(runs[name],profile,{'implementation_sha256':version})
        report=read(folder/name/'report.json')
        items[name]=[[d['graph_entry'],d['graph_decision']] for v in report['detectors'].values() for d in v['items']]
    if full:
        for filename,data in [('runs.json.gz',runs),('items.json.gz',items)]:
            atomic(HERE/filename,gzip.compress(canonical(data),mtime=0))
    else:
        for name,run in runs.items():
            proofs=[(entry['entry']['signature'],d['site'][:2],d['risk'])
                    for entry in run['entries'] for d in entry['decisions'] if d.get('claim_evidence')]
            print(name,'report rows',len(items[name]),'claim decisions',proofs)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    ap.add_argument('--workers',type=int,default=4)
    ap.add_argument('--full',action='store_true',help='rebuild and archive the full frozen cohort')
    args=ap.parse_args()
    run(args.output.resolve(),args.workers,args.full)
