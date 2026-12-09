"""Apply the conservative review rule to one valid first-pass receiver answer."""
import argparse
from copy import deepcopy
import fcntl
import json
from pathlib import Path

from review_claims import api,propositions,review


def apply(packet,primary,*,directory,live=False):
    if primary.get("task_id") != packet["id"]:
        raise ValueError("Primary answer does not match this packet")
    claims=propositions(primary)
    check=review(packet,claims,live,directory)
    result=deepcopy(primary)
    result["review_status"]=check["status"]
    result["review_request_sha256"]=check.get("request_sha256")
    for i,effect in enumerate(result["effects"]):
        assessment=check.get("answer",{}).get(f"p{i}")
        if assessment is not None:
            effect["second_review"]=assessment
            if assessment["judgment"]=="refuted":
                effect["first_pass_verdict"]=effect["verdict"]
                effect["first_pass_authority_basis"]=effect["authority_basis"]
                effect["verdict"]="excluded"
                effect["authority_basis"]="no_source_gap"
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet",type=Path)
    parser.add_argument("primary_answer",type=Path)
    parser.add_argument("--run-dir",type=Path,required=True)
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    packet=api.read(args.packet)
    primary=api.read(args.primary_answer)
    if args.live:
        receipts=args.run_dir/"receipts"
        receipts.mkdir(parents=True,exist_ok=True)
        with (receipts/".lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            answer=apply(packet,primary,directory=args.run_dir,live=True)
    else:
        answer=apply(packet,primary,directory=args.run_dir)
    print(json.dumps(answer,ensure_ascii=False))
