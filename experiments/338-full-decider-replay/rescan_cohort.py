"""Rerun the full source-only paper audit with the sealed model receipts."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import gzip
import json

from pack import HERE, ROOT, BASE, PREVIOUS, EX, profile_table, baseline, read, digest, canonical, body_for, request_bytes, write
from scanner import review
from scanner.authorization.decider import CreditDecider, DELIVERY
import scan_missing
from scan import implementation


def receipts(cache):
    # Rehydrate in a scratch cache so verification never mutates frozen receipts.
    panel=EX/"317-credit-decider-panel"
    for key,body in read(panel/"requests.json").items():
        review.import_receipt(cache,request_bytes("decider",body),read(panel/"receipts"/(key+".json")))
    for state in read(PREVIOUS/"requests.json"):
        body=dict(model=review.DEC_MODEL,state=state,questions=DELIVERY)
        raw=request_bytes("decider",body)
        key=digest(raw)
        packet=read(PREVIOUS/"cache"/digest(canonical(body))/(key+".json"))
        assert packet["request"] == body and packet["wire_sha256"] == key
        review.import_receipt(cache,raw,dict(request_sha256=key,response=packet["response"]))
    packets=read(HERE/"requests.json")
    lock=read(HERE/"manifest.json")
    assert digest((HERE/"requests.json").read_bytes()) == lock["request_file_sha256"]
    assert len(packets) == lock["budget_unique_missing"]
    decider=CreditDecider(cache,False,False)
    choices={}
    for key,target in packets.items():
        body=body_for(target)
        raw=request_bytes("decider",body)
        assert digest(raw)==key
        packet=read(HERE/"cache"/digest(canonical(body))/(key+".json"))
        assert packet["request"]==body and packet["wire_sha256"]==key
        review.import_receipt(cache,raw,dict(request_sha256=key,response=packet["response"]))
        answer=decider.choose(target)
        assert answer["status"]=="cache" and answer["choice"] in ("yes","no")
        choices[key]=answer["choice"]
    return choices


def run(folder,workers):
    assert implementation()==read(HERE/"manifest.json")["implementation_sha256"]
    table=profile_table()
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        cache=Path(tmp)/"cache"
        choices=receipts(cache)
        def use_cache(local, wire, previous):
            if not local.exists():
                local.symlink_to(cache,target_is_directory=True)
            assert (local/digest(canonical(json.loads(wire)))/(digest(wire)+".json")).is_file()
        scan_missing.import_receipt=use_cache
        completed=0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending={}
            for (job,i),p in table.items():
                destination=folder/f"{job}--{i}"
                if (destination/"report.json").is_file() and (destination/"authorization-graphs.json").is_file():
                    completed+=1
                    continue
                pending[pool.submit(scan_missing.execute,p,destination)]=destination
            for f in as_completed(pending):
                f.result()
                completed+=1
                print("profile",completed,"/",len(table),flush=True)
                write(HERE/"checkpoint.json",dict(stage="rescanning",receipts_valid=len(choices),
                    profiles_done=completed,profiles_total=len(table)))
    actual=baseline.snapshot(folder)
    assert len(actual)==len(table)==100
    for (job,i),p in table.items():
        baseline.validate_profile(actual[f"{job}--{i}"],p,read(BASE/"manifest.json"))
    review.atomic(HERE/"runs.json.gz",gzip.compress(canonical(actual),mtime=0))
    write(HERE/"checkpoint.json",dict(stage="scoring",receipts_valid=len(choices),profiles_done=100))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("output",type=Path)
    ap.add_argument("--workers",type=int,default=4)
    args=ap.parse_args()
    run(args.output.resolve(),args.workers)
