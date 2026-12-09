"""Recompile the frozen profiles through the offline Scanner entry point."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'338-full-decider-replay'))
from rescan_cohort import receipts, scan_missing, implementation
from pack import profile_table, digest, read, canonical, write, baseline
from scanner.review import atomic


def run(folder, workers):
    lock = read(HERE/'manifest.json')
    assert implementation() == lock['implementation_sha256']
    table = profile_table()
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        cache = Path(tmp)/'cache'
        receipts(cache)
        def use_cache(local, wire, previous):
            if not local.exists():
                local.symlink_to(cache,target_is_directory=True)
            assert (local/digest(canonical(json.loads(wire)))/(digest(wire)+'.json')).is_file()
        scan_missing.import_receipt = use_cache
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending = []
            for (job,i),p in table.items():
                out = folder/f'{job}--{i}'
                if not (out/'report.json').is_file():
                    pending.append(pool.submit(scan_missing.execute,p,out))
            count=len(table)-len(pending)
            for f in as_completed(pending):
                f.result()
                count += 1
                print('profiles',count,flush=True)
                write(HERE/'checkpoint.json',dict(stage='rescanning',completed=count,total=len(table)))
    runs = baseline.snapshot(folder)
    items = {}
    for (job,i),p in table.items():
        name=f'{job}--{i}'
        baseline.validate_profile(runs[name],p,lock)
        report=read(folder/name/'report.json')
        items[name]=[[d['graph_entry'],d['graph_decision']] for v in report['detectors'].values() for d in v['items']]
    assert len(items)==len(runs)==100
    for path,data in [('runs.json.gz',runs),('items.json.gz',items)]:
        atomic(HERE/path,gzip.compress(canonical(data),mtime=0))

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    ap.add_argument('--workers',type=int,default=4)
    args=ap.parse_args()
    run(args.output.resolve(),args.workers)
