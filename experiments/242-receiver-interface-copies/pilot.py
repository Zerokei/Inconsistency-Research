"""Freeze source-only inputs. Keep diagnostic reviews separate from normal routing."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import httpx
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
sys.path[:0] = [str(EXP / "116-cross-contract-source-authorization"), str(EXP / "129-post-builder-decider"),
                str(EXP / "_shared")]
import stage
import taint
from src.detection import taint_budget

TARGETS = {"109": ("2022-08-mimo","MIMOProxyFactory","deployFor(address)"),
           "84": ("gondi","Pool","validateOffer(bytes,uint256)")}
BASE = EXP / "119-source-authorization-workload/inventory.json"

def read(p):
    return json.loads(p.read_bytes())

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def freeze(path, data):
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"Frozen file changed: {path.name}")
    else:
        with path.open("xb") as f:
            f.write(raw)

def wire(packet):
    body = json.loads(taint.make_request(packet))
    old = (ROOT / "misc/planning/cross-contract-public-substep-v2.prompt.txt").read_text()
    assert body["instructions"].startswith(old)
    prompt = (EXP / "139-receiver-effect-verdict/prompt.txt").read_text()
    body["instructions"] = prompt + body["instructions"][len(old):]
    return taint_budget.prepare_request(taint.transport.encode(body))

def inputs(create=False):
    folder = HERE / "packets"
    if create:
        folder.mkdir(exist_ok=True)
    entries, jobs = {}, {}
    for gt, args in TARGETS.items():
        packet_file = folder / (gt + ".json")
        if create:
            freeze(packet_file, json.loads(subprocess.check_output(["node", HERE / "compare.cjs", *args])))
        data = read(packet_file)
        stage_name, packet = data["stage"], data["packet"]
        body = wire(packet)
        dec_wire, _ = stage.inspect_packet(packet, HERE / "decider")
        entries[gt] = dict(project=args[0], receiver=args[1], signature=args[2], stage=stage_name,
                           task=packet["id"], packet_sha256=sha(packet_file.read_bytes()), taint_sha256=sha(body),
                           decider_sha256=sha(dec_wire))
        jobs[gt] = (packet,body)
    historical = read(BASE)
    snapshot = ROOT / historical["registry_snapshot"]
    assert sha(gzip.decompress(snapshot.read_bytes())) == historical["registry_sha256"]
    spec = dict(experiment=242, registry_version=235, registry_sha256=historical["registry_sha256"],
                source_inventory=str(BASE.relative_to(ROOT)), source_inventory_sha256=sha(BASE.read_bytes()),
                question="重复接口源码及编译器 selector 一致时，能否恢复跨合约生产边、通过 142 的原分流并确认两个登记根因？",
                baseline="116 → 117 → 120 → 128 → 132/134 → 139/142", family="跨合约来源授权",
                selection="两个已知开发根因；全库比较按实验119同一清单逐项目配对，候选以接收实现入口去重。",
                evaluation="同一正常生产边与已登记的具体根因须同时命中。未通过分流的强制单阶段诊断单列。",
                budget={"decider":stage.api.MODEL,"decider_max_tasks":2,"taint_model":json.loads(body)["model"],
                        "reasoning":json.loads(body)["reasoning"]["effort"],"max_output_tokens":taint_budget.MAX_OUTPUT_TOKENS,
                        "taint_max_tasks":2}, targets=entries,
                files={p.name:sha(p.read_bytes()) for p in (HERE/"build.cjs",HERE/"detector.cjs",HERE/"compare.cjs",
                  EXP/"139-receiver-effect-verdict/prompt.txt",EXP/"118-source-authorization-screening/decider-questions.json")})
    if create:
        freeze(HERE / "manifest.json",spec)
    assert read(HERE / "manifest.json") == spec
    return entries,jobs

def run(action):
    entries,jobs = inputs(action == "freeze")
    if action == "freeze":
        return
    if action == "decider":
        selected = [jobs[gt][0] for gt,row in entries.items() if row["stage"] == "review"]
        stage.CFG["budget"]["max_rate_limit_retries"] = 0
        rows = stage.decide(selected,HERE/"decider",True)
        print([(r["status"],r.get("choice"),r["route"]) for r in rows])
        return
    for gt, (packet,body) in jobs.items():
        digest = entries[gt]["taint_sha256"]
        taint_budget.check_request(body,digest)
        if action == "taint":
            sys.path.insert(0,str(EXP/"200-taint-orphan-recovery"))
            import recovery
            recovery.MAX_ATTEMPTS = 1
            load_dotenv(ROOT/".env")
            with httpx.Client(timeout=httpx.Timeout(360,connect=20), follow_redirects=False) as client:
                result = recovery.submit(body,HERE/"receipts",client,lambda: os.getenv("OPENAI_API_KEY"))
            print(gt,result["state"],flush=True)
        else:
            receipt = read(HERE/"receipts"/(digest+"-taint.json"))
            assert receipt["request_sha256"] == digest
            turn, = [a for a in receipt["attempts"] if a["state"] == "received"]
            response = json.loads(turn["raw_response"])
            verdict = None
            if response["status"] == "completed":
                answer, = [c["text"] for x in response["output"] for c in x.get("content",[]) if c["type"]=="output_text"]
                verdict = taint.validate_answer(packet,json.loads(answer))
            route = stage.inspect_packet(packet,HERE/"decider")[1] if entries[gt]["stage"]=="review" else None
            print(json.dumps(dict(gt=gt,static_stage=entries[gt]["stage"],decider=route,status=response["status"],
                                  answer=verdict),ensure_ascii=False))

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=["freeze","decider","taint","verify"])
    run(cli.parse_args().action)
