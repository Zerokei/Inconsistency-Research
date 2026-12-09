"""Dispatch disjoint partitions of the 360 immutable archived tasks through the pilot transport."""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
if __name__=="__main__":
    if len(sys.argv)==1:
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(lambda shard: subprocess.call([sys.executable,__file__,str(shard)]), range(3)))
        sys.exit(int(any(results)))
    shard=int(sys.argv[1])
    assert shard in range(3)
    sys.path.insert(0,str(HERE.parent/"82-external-identity-taint"))
    import run
    original=run.read
    def partition(path):
        data=original(path)
        if path==HERE/"inputs.json":
            assert len(data)==360
            return dict(list(data.items())[shard::3])
        return data
    # An output cap affects this request only. Keep unrelated frozen entries queued.
    class ArchivePool(ThreadPoolExecutor):
        def submit(self, fn, key):
            def record_one():
                try:
                    return fn(key)
                except SystemExit:
                    receipt=original(HERE/"receipts"/(key+".json"))
                    if receipt["status"]!="incomplete":
                        raise
            return super().submit(record_one)
    run.ThreadPoolExecutor=ArchivePool
    run.HERE=HERE
    run.read=partition
    sys.argv=[__file__,"--workers","6"]
    run.main()
