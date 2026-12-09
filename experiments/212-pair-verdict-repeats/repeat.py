"""One archived pair, two annotation factors, eight fresh blocks. One POST per locked slot."""
import argparse
import copy
import fcntl
import gzip
import json
import random
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "210-pair-task-builder"
sys.path.insert(0, str(PARENT))
import pair_review as base
from retry import dispatch, save
import httpx

ARMS = ("state", "facts", "question", "both")
read, sha = base.read, base.transport.sha


def materials():
    parent = read(PARENT/"manifest.json")
    raw = gzip.decompress(base.ARCHIVE.read_bytes())
    assert sha(raw) == parent["packet_sha256"]
    item = json.loads(raw)[1]
    assert item["state"]["entry"] == "mint(uint256,address)" and item["state"]["reference"].startswith("redeem(")
    packets = {"state":item["state"], "both":item["both"]}
    for arm in ("facts","question"):
        p = copy.deepcopy(item["both"])
        mapping, = p["roleMapping"]
        question = mapping.pop("question")
        if arm == "question":
            p["roleMapping"] = [{"question":question}]
        packets[arm] = p
    assert all({k:v for k,v in p.items() if k != "roleMapping"} == item["state"] for p in packets.values())
    bodies = {k:base.payload(p) for k,p in packets.items()}
    hashes = {k:sha(v) for k,v in bodies.items()}
    assert len(set(hashes.values())) == 4
    for arm in ("state","both"):
        assert hashes[arm] == next(r["sha256"] for r in parent["requests"] if r["pair"]==2 and r["arm"]==arm)
    rng = random.Random(212)
    order = [rng.sample(ARMS,len(ARMS)) for _ in range(8)]
    config = dict(experiment=212,registry_version=247,registry_sha256=parent["registry_sha256"],
                  case="centrifuge-m4",pair=2,source_manifest=parent["source_manifest"],
                  source_manifest_sha256=parent["source_manifest_sha256"],queue_sha256=parent["queue_sha256"],
                  packet_archive="../210-pair-task-builder/packets.json.gz",packet_sha256=sha(raw),
                  model=parent["model"],effort=parent["effort"],max_output_tokens=8000,prompt_sha256=parent["prompt_sha256"],
                  hashes=hashes,arm_order_by_block=order,runner_sha256=base.transport.digest(Path(__file__)),
                  budget="32 new POSTs maximum, four simultaneous tasks per block. No length or transport retry.",
                  primary="New completed confirmed versus unresolved/refuted. Print all non-completions. Historical runs excluded.",
                  contrasts="Question within each facts level and mapping within each question level; paired by block. Two directional-factor tests use two-sided exact discordance sign tests and Holm correction at 0.05; interaction descriptive.",
                  scope="The mapping treatment includes the proposed predicate. The question-only arm uses the roleMapping wrapper. One development pair.")
    return config, packets, bodies


def slot(block, arm):
    return HERE/"receipts"/f"{block:02}-{arm}.json"


def send(block, arm, body):
    file = slot(block,arm)
    file.parent.mkdir(exist_ok=True)
    with file.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if file.exists():
            assert read(file)["sha256"] == sha(body)
            return
        token = base.transport.api_key()
        if not token:
            raise ValueError("Missing review credential")
        request_id = str(uuid.uuid4())
        record = dict(block=block,arm=arm,sha256=sha(body),client_request_id=request_id,state="dispatching")
        save(file,record)
        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","X-Client-Request-Id":request_id}
        with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
            record.update(dispatch(client,body,headers,1,time.time))
        save(file,record)


def rows(config,packets):
    result, ids = [], set()
    for block,order in enumerate(config["arm_order_by_block"],1):
        for arm in order:
            file=slot(block,arm)
            if not file.exists():
                continue
            record=read(file)
            assert (record["block"],record["arm"],record["sha256"])==(block,arm,config["hashes"][arm])
            answer=base.old["classify_attempt"](record,packets[arm]) if record["state"]=="received" else {"status":record["state"]}
            meta={}
            if record["state"]=="received":
                raw=json.loads(record["raw_response"])
                assert raw["id"] not in ids
                ids.add(raw["id"])
                meta=dict(model=raw["model"],usage=raw.get("usage"),response_id=raw["id"])
            result.append(dict(block=block,arm=arm,**answer,**meta))
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=["freeze","run","verify"])
    action=cli.parse_args().action
    config,packets,bodies=materials()
    path=HERE/"manifest.json"
    if action=="freeze" and not path.exists():
        base.transport.write_once(path,config)
    assert read(path)==config
    if action=="run":
        with ThreadPoolExecutor(max_workers=4) as pool:
            for block,order in enumerate(config["arm_order_by_block"],1):
                futures=[pool.submit(send,block,arm,bodies[arm]) for arm in order]
                for future in as_completed(futures):
                    future.result()
                print(f"Block {block}/8 finished",flush=True)
    result=rows(config,packets)
    out=HERE/"results.json"
    if action=="run" and len(result)==32 and not out.exists():
        base.transport.write_once(out,result)
    if out.exists():
        assert read(out)==result
    print(len(result),"slots;",sum(r["status"]=="completed" for r in result),"valid responses")
