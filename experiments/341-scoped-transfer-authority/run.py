"""Recompile the frozen pilot profiles and use the normal Scanner with cached receipts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'338-full-decider-replay'))
from rescan_cohort import receipts, scan_missing, implementation
from pack import profile_table, read, digest, canonical, write


def run(folder, full_panel):
    lock = read(HERE/'manifest.json')
    names = lock['panel'] if full_panel else lock['quick_profiles']
    table = {f'{job}--{number}':profile for (job,number),profile in profile_table().items()}
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as td:
        cache = Path(td)/'cache'
        receipts(cache)
        def use_receipt(local, wire, previous):
            if not local.exists():
                local.symlink_to(cache,target_is_directory=True)
            import json
            assert (local/digest(canonical(json.loads(wire)))/(digest(wire)+'.json')).is_file()
        scan_missing.import_receipt = use_receipt
        def scan(name):
            out = folder/name
            if (out/'report.json').exists():
                assert read(out/'report.json')['implementation_sha256']==implementation()
            else:
                scan_missing.execute(table[name],out)
            return name
        with ThreadPoolExecutor(4) as pool:
            for name in pool.map(scan, names):
                print(name,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--panel',action='store_true',help='scan all eight selected profiles')
    args=p.parse_args()
    run(args.folder.resolve(),args.panel)
