"""Run a quick pair by default. Use the complete candidate panel for a versioned acceptance run."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'338-full-decider-replay'))
from rescan_cohort import implementation, receipts, scan_missing
from pack import baseline, canonical, digest, profile_table, read, write


def run(folder, names, copy_root=None):
    if copy_root:
        scan_missing.ROOT=copy_root
    table={f'{job}--{index}':p for (job,index),p in profile_table().items()}
    folder.mkdir(parents=True,exist_ok=True)
    previous=baseline.snapshot(folder)
    version=read(HERE/'manifest.json')['baseline_implementation'] if copy_root else implementation()
    for name in names:
        if name in previous:
            baseline.validate_profile(previous[name],table[name],{'implementation_sha256':version})
        elif (folder/name).exists():
            raise FileExistsError(f'Incomplete output for {name}. Choose a fresh directory.')
    pending=[name for name in names if name not in previous]
    print(f'{len(names)-len(pending)} verified outputs reused; {len(pending)} to scan',flush=True)
    if not pending:
        return
    with TemporaryDirectory() as td:
        cache=Path(td)/'cache'
        receipts(cache)
        def load(local,wire,previous):
            if not local.exists():
                local.symlink_to(cache,target_is_directory=True)
            assert (local/digest(canonical(json.loads(wire)))/(digest(wire)+'.json')).is_file()
        scan_missing.import_receipt=load
        def scan(name):
            out=folder/name
            if out.exists():
                raise FileExistsError(f'Use an empty output directory for {name}')
            scan_missing.execute(table[name],out)
            return name
        with ThreadPoolExecutor(4) as pool:
            for name in pool.map(scan,pending):
                print(name,flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('--panel',action='store_true')
    ap.add_argument('--baseline-root',type=Path)
    args=ap.parse_args()
    lock=read(HERE/'manifest.json')
    names=lock['panel'] if args.panel else lock['quick_profiles']
    run(args.folder.resolve(),names,args.baseline_root)
