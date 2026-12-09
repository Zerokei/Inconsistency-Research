"""Use the frozen 327 CLI profiles, adding this experiment's local Decider receipts."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(next(HERE.parent.glob('327-*'))), str(HERE.parents[1]/'Scanner')]
import importlib.util
spec=importlib.util.spec_from_file_location('frozen_profiles',next(HERE.parent.glob('327-*'))/'replay.py')
profiles=importlib.util.module_from_spec(spec)
spec.loader.exec_module(profiles)
from scanner.authorization.decider import DELIVERY
from scanner import review
from scanner.routing_review import request_bytes

def run(out):
    original=review.import_receipt
    packets=[json.loads(p.read_bytes()) for p in (HERE/'cache').glob('*/*.json')]
    bodies=[dict(model=review.DEC_MODEL,state=c,questions=DELIVERY) for c in json.loads((HERE/'requests.json').read_bytes())]
    def import_all(cache,wire,previous):
        for packet in packets:
            if not (cache/review.digest(review.canonical(packet['request']))/(packet['wire_sha256']+'.json')).is_file():
                body=next(b for b in bodies if b==packet['request'])
                original(cache,request_bytes('decider',body),dict(
                    response=packet['response'],request_sha256=packet['wire_sha256']))
        return original(cache,wire,previous)
    review.import_receipt=import_all
    import scan_missing
    scan_missing.import_receipt=import_all
    out.mkdir(exist_ok=False)
    profiles.run(out)

if __name__=='__main__':
    run(Path(sys.argv[1]))
