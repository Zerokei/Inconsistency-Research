"""Apply the pre-registered primary temporal rule to the production 152 answer."""
import argparse
from copy import deepcopy
import fcntl
import json
from pathlib import Path

from trial157 import api,check


def apply(packet,prior,*,directory,live=False):
    if packet["id"]!=prior.get("task_id"):
        raise ValueError("Answer belongs to a different receiver packet")
    result=deepcopy(prior)
    effects=result["effects"]
    claims={f"p{i}":e["effect"] for i,e in enumerate(effects)
            if e["verdict"]=="confirmed" and e.get("second_review",{}).get("judgment")=="open"}
    if not claims:
        result["temporal_status"]="not_applicable"
        return result
    receipt=check(packet,claims,live,directory)
    result["temporal_status"]=receipt["status"]
    result["temporal_request_sha256"]=receipt["sha256"]
    for key,row in receipt.get("answer",{}).items():
        e=effects[int(key[1:])]
        e["temporal_review"]=row
        if row["judgment"]!="supported":
            e["prior_verdict"]=e["verdict"]
            e["prior_authority_basis"]=e["authority_basis"]
            e["verdict"]="unresolved" if row["judgment"]=="open" else "excluded"
            e["authority_basis"]="undetermined" if row["judgment"]=="open" else "no_source_gap"
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet",type=Path)
    parser.add_argument("answer152",type=Path)
    parser.add_argument("--run-dir",type=Path,required=True)
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    packet,prior=api.read(args.packet),api.read(args.answer152)
    if args.live:
        receipts=args.run_dir/"receipts";receipts.mkdir(exist_ok=True,parents=True)
        with (receipts/".lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            result=apply(packet,prior,directory=args.run_dir,live=True)
    else:
        result=apply(packet,prior,directory=args.run_dir)
    print(json.dumps(result,ensure_ascii=False))
