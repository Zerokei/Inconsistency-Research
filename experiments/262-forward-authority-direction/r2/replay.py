"""Force three separate authority questions on the same eight anonymous packets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run as first
from review import SCHEMA, EFFECT, TEXT, array, obj, attribute

SLOTS = ("received_authority", "managed_authority", "outgoing_authority")
slot = obj(assessment=TEXT, effects=array(EFFECT))
schema = obj(**{k:v for k,v in SCHEMA["properties"].items() if k != "effects"}, **dict.fromkeys(SLOTS, slot))


def setup():
    prior, packets, _ = first.prepared()
    bodies = {}
    for k, packet in packets.items():
        req = json.loads(first.build_request(packet))
        req["instructions"] = (HERE / "prompt.txt").read_text()
        req["text"]["format"].update(schema=schema, name="three_authority_questions")
        bodies[k] = first.prepare_request(json.dumps(req, ensure_ascii=False).encode())
    meta = dict(experiment=262, revision="r2", base_manifest_sha256=first.digest((HERE.parent/"manifest.json").read_bytes()),
                registry_version=prior["registry_version"], registry_sha256=prior["registry_sha256"],
                packets_sha256=prior["packets_sha256"], selection="原 8 个冻结开发入口，相同输入和静态筛选。",
                change="显式分别核对进入入口前已受托的权限、B 管理的资产或角色以及本笔新授的权限。",
                model=prior["model"], effort=prior["effort"], max_output_tokens=prior["max_output_tokens"],
                additional_unique_requests=len(bodies), semantic_retries=0,
                files={n:first.digest((HERE/n).read_bytes()) for n in ("prompt.txt","replay.py")},
                requests={k:first.digest(b) for k,b in bodies.items()})
    return meta, packets, bodies


def dispatch(meta, bodies):
    import httpx
    from dotenv import load_dotenv
    sys.path.insert(0, str(first.HERE.parent / "200-taint-orphan-recovery"))
    from recovery import submit
    load_dotenv(first.ROOT / ".env")
    with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
        def one(key):
            first.check_request(bodies[key], meta["requests"][key])
            a = submit(bodies[key], HERE / "receipts", client, lambda:os.getenv("OPENAI_API_KEY"))
            state = a["state"]
            if state == "received":
                state = json.loads(a["raw_response"])["status"]
            print(key, state, flush=True)
            return state
        with ThreadPoolExecutor(max_workers=4) as pool:
            return all(s=="completed" for s in list(pool.map(one, bodies)))


def reports():
    meta, packets, _ = setup()
    first.pinned(HERE / "manifest.json", first.digest(first.encoded(meta)))
    rows = {}
    for k,h in meta["requests"].items():
        path = HERE/"receipts"/f"{h}-taint.json"
        row = rows[k] = {"status":"missing","verdict":None}
        if not path.exists():
            continue
        raw = path.read_bytes()
        journal = json.loads(raw)
        assert journal["request_sha256"] == h
        attempt = journal["attempts"][-1]
        row.update(receipt_sha256=first.digest(raw),status=attempt["state"])
        if row["status"] != "received":
            continue
        response = json.loads(attempt["raw_response"])
        row.update(status=response["status"], incomplete_details=response.get("incomplete_details"))
        if row["status"] != "completed":
            continue
        texts = [c["text"] for m in response["output"] if m["type"]=="message" for c in m["content"] if c["type"]=="output_text"]
        if len(texts)!=1:
            row["status"]="no_structured_answer"
            continue
        a=json.loads(texts[0])
        # Slot names cannot set the authority category or the final verdict.
        effects = [e for s in SLOTS for e in a[s]["effects"]]
        row.update(attribute(packets[k], dict(a,effects=effects)), choice=a["choice"])
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare","run","verify","inspect"])
    args=parser.parse_args()
    meta, _, bodies=setup()
    if args.action=="prepare":
        first.freeze(HERE/"manifest.json", first.encoded(meta))
    first.pinned(HERE/"manifest.json", first.digest(first.encoded(meta)))
    for k,b in bodies.items():
        first.check_request(b,meta["requests"][k])
    if args.action=="run":
        sys.exit(0 if dispatch(meta,bodies) else 1)
    if args.action=="inspect":
        print(json.dumps(reports(), ensure_ascii=False, indent=2))
    else:
        print(len(bodies),"requests verified")
