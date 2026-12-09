"""One submission per frozen request; keep original attempts for independent local replay."""
import argparse
import fcntl
import json
import sys
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"213-pair-separate-criteria"))
import review_pair as split
from retry import dispatch,save
import httpx

parent=split.parent
read=parent.read
digest=parent.transport.digest
sha=parent.transport.sha


def send(job):
    number,_,body=job
    folder=HERE/"receipts"
    folder.mkdir(exist_ok=True)
    path=folder/f"{number:02}.json"
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if path.exists():
            assert read(path)["request_sha256"]==sha(body)
            return
        key=parent.transport.api_key()
        if not key:
            raise ValueError("Missing model credential")
        request_id=str(uuid.uuid4())
        attempt={"state":"dispatching","client_request_id":request_id}
        receipt={"pair":number,"request_sha256":sha(body),"attempts":[attempt]}
        save(path,receipt)
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","X-Client-Request-Id":request_id}
        with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
            attempt.update(dispatch(client,body,headers,1,time.time))
        save(path,receipt)


def result(job):
    i,packet,body=job
    path=HERE/"receipts"/f"{i:02}.json"
    row=dict(pair=i,status="pending")
    if not path.is_file():
        return row
    receipt=read(path)
    assert receipt["pair"]==i and receipt["request_sha256"]==sha(body) and len(receipt["attempts"])==1
    attempt=receipt["attempts"][0]
    if attempt["state"]!="received":
        return dict(row,status=attempt["state"])
    raw=json.loads(attempt["raw_response"])
    row.update(response_id=raw["id"],model=raw["model"],usage=raw.get("usage"),status=raw["status"])
    if raw["status"]=="completed":
        try:
            row.update(split.classify(packet,parent.transport.unpack(raw)))
        except (KeyError,TypeError,ValueError) as error:
            row.update(status="invalid_answer",error=str(error))
    return row


def summarize(rows):
    alarms=[r for r in rows if r.get("verdict")=="confirmed"]
    hits={r["gt"] for r in alarms if r["gt"]}
    reachable={r["gt"] for r in rows if r["gt"]}
    tp=sum(bool(r["gt"]) for r in alarms)
    return dict(pairs=len(rows),valid=sum(r["status"]=="completed" for r in rows),
                implementation=Counter(r["implementation"] for r in rows if "implementation" in r),
                applicability=Counter(r["applicability"] for r in rows if "applicability" in r),
                verdicts=Counter(r.get("verdict",r["status"]) for r in rows),tp=tp,fp=len(alarms)-tp,
                other_tp=0,alarms=[r["pair"] for r in alarms],gt=sorted(hits,key=int),fn=sorted(reachable-hits,key=int),
                precision=tp/len(alarms) if alarms else None,recall=len(hits)/len(reachable) if reachable else None)


def main(action):
    config=read(split.HERE/"manifest.json")
    jobs=list(split.jobs())
    assert [sha(body) for _,_,body in jobs]==config["requests"] and len(jobs)==17
    old_scores=split.PARENT/"scores.json"
    labels=parent.PRIOR/"judgments.json"
    baseline=read(old_scores)
    manifest=dict(experiment=214,registry_version=config["registry_version"],registry_sha256=config["registry_sha256"],
                  source_manifest=config["source_manifest"],source_manifest_sha256=config["source_manifest_sha256"],
                  source_requests="../213-pair-separate-criteria/manifest.json",source_requests_sha256=digest(split.HERE/"manifest.json"),
                  classifier_sha256=digest(split.HERE/"review_pair.py"),prior_scores_sha256=digest(old_scores),
                  judgments_sha256=digest(labels),requests=config["requests"],model=config["model"],effort=config["effort"],
                  max_output_tokens=config["max_output_tokens"],selection=config["selection"],budget="17 POSTs maximum; no retries",
                  scoring=config["scoring"]+"; GT deduplicated across valid confirmed pairs; invalid receipts do not alarm.")
    path=HERE/"manifest.json"
    if action=="freeze" and not path.exists():
        parent.transport.write_once(path,manifest)
    assert read(path)==manifest
    if action=="run":
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(send,jobs))
    rows=[result(job) for job in jobs]
    ids=[r["response_id"] for r in rows if "response_id" in r]
    assert len(ids)==len(set(ids))
    print(dict(Counter(r["status"] for r in rows)),flush=True)
    if any(r["status"] in ("pending","dispatching") for r in rows):
        return
    for r,gt,b in zip(rows,read(labels),[v for v in baseline["rows"] if v["arm"]=="state"],strict=True):
        assert r["pair"]==gt["pair"]==b["pair"] and gt["gt"]==b["gt"]
        r.update(gt=gt["gt"],development=b["development"],previous=b["verdict"])
    scores=dict(all=summarize(rows),development=summarize([r for r in rows if r["development"]]),
                outside=summarize([r for r in rows if not r["development"]]))
    for name,value in [("results.json",rows),("scores.json",scores)]:
        out=HERE/name
        if action=="run" and not out.exists():
            parent.transport.write_once(out,value)
        assert read(out)==value
    print(scores["all"])

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=["freeze","run","verify"])
    main(cli.parse_args().action)
