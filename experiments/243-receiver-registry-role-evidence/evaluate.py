"""Run the unchanged Decider and Taint in series on normally admitted project packets."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/"242-receiver-interface-copies"
sys.path.insert(0,str(BASE))
from pilot import TARGETS, read, sha, wire, freeze, stage, taint, taint_budget
import httpx
from dotenv import load_dotenv

def prepare(create=False):
    jobs,targets={},{}
    for gt,args in TARGETS.items():
        path=HERE/"packets"/(gt+".json")
        if create:
            path.parent.mkdir(exist_ok=True)
            freeze(path,json.loads(subprocess.check_output(["node",HERE/"project.cjs",*args])))
        data=read(path)
        row={"project":args[0],"receiver":args[1],"signature":args[2],"stage":data["stage"],
             "packet_sha256":sha(path.read_bytes())}
        packet=data["packet"]
        if packet is not None:
            assert data["stage"]=="review" and packet["receiver"]==args[1] and packet["signature"]==args[2]
            body=wire(packet)
            dec_request,_=stage.inspect_packet(packet,HERE/"decider")
            row.update(task=packet["id"],decider_sha256=sha(dec_request),taint_sha256=sha(body))
            jobs[gt]=(packet,body)
        targets[gt]=row
    exp=HERE.parent
    reference=read(BASE/"current.json")
    assert sha(gzip.decompress((BASE/"registry-252.json.gz").read_bytes()))==reference["manifest_sha256"]
    paths=[HERE/n for n in ("build.cjs","evidence.cjs","project.cjs","evaluate.py","corpus.py")]
    paths.extend([BASE/"build.cjs", BASE/"manifest.json",BASE/"detector.cjs",BASE/"pilot.py",
                  exp/"119-source-authorization-workload/inventory.json",exp/"139-receiver-effect-verdict/prompt.txt",
                  exp/"118-source-authorization-screening/decider-questions.json"])
    spec=dict(experiment=243,family="跨合约来源授权",baseline=242,registry_version=reference["registry_version"],
              registry_snapshot="../242-receiver-interface-copies/registry-252.json.gz",
              registry_sha256=reference["manifest_sha256"],source_inventory="../119-source-authorization-workload/inventory.json",
              corpus="同 242 的 117 个纳入案例、99 个项目包，按 252 附加生产源码，逐文件校验 SHA-256 和目标范围。",
              question="登记结果的下游读取与获准角色集合的写入证据能否使两案经正常流水线命中？",
              selection="两个已知开发目标，GT 仅用于选择评估样本和事后计分，不参与静态规则、分流与终审。",
              criterion="正常分流到终审后，目标入口、业务效果、登记根因均匹配且有有效 confirmed 回执才计 TP。",
              models={"decider":stage.api.MODEL,"taint":"gpt-6-luna","reasoning":"high","taint_max_output":taint_budget.MAX_OUTPUT_TOKENS},
              budget={"decider_max":2,"taint_max":2,"diagnostic_requests":0},targets=targets,
              file_sha256={str(p.relative_to(exp)):sha(p.read_bytes()) for p in paths})
    if create:
        freeze(HERE/"manifest.json",spec)
    assert read(HERE/"manifest.json")==spec
    return spec,jobs

def normal_route(packet,expected):
    _,r=stage.inspect_packet(packet,HERE/"decider")
    assert r["request_sha256"]==expected["decider_sha256"]
    return r

def execute(action):
    spec,jobs=prepare(action=="freeze")
    if action=="freeze":
        return
    if action=="decider":
        stage.CFG["budget"]["max_rate_limit_retries"]=0
        for gt,(packet,_) in jobs.items():
            r,=stage.decide([packet],HERE/"decider",True)
            print(gt,r["status"],r.get("choice"),r["route"],flush=True)
        return
    output={}
    for gt,expected in spec["targets"].items():
        outcome={"stage":expected["stage"]}
        output[gt]=outcome
        if gt not in jobs:
            continue
        packet,body=jobs[gt]
        route=normal_route(packet,expected)
        outcome.update(decider=route["status"],choice=route.get("choice"),route=route["route"],packet_complete=route["packet_complete"])
        # Missing or failed model responses are recorded separately from a measured decision.
        if route["status"]!="answered" or route["route"]!="taint":
            continue
        digest=expected["taint_sha256"]
        taint_budget.check_request(body,digest)
        if action=="taint":
            sys.path.insert(0,str(HERE.parent/"200-taint-orphan-recovery"))
            import recovery
            recovery.MAX_ATTEMPTS=1
            load_dotenv(HERE.parents[1]/".env")
            with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
                result=recovery.submit(body,HERE/"receipts",client,lambda:os.getenv("OPENAI_API_KEY"))
            print(gt,result["state"],flush=True)
        else:
            path=HERE/"receipts"/(digest+"-taint.json")
            journal=read(path)
            assert journal["request_sha256"]==digest
            attempt=journal["attempts"][-1]
            outcome["taint_state"]=attempt["state"]
            if attempt["state"]=="received":
                response=json.loads(attempt["raw_response"])
                outcome.update(status=response["status"],receipt_sha256=sha(path.read_bytes()))
                if response["status"]=="completed":
                    answer,=[c["text"] for item in response["output"] for c in item.get("content",[]) if c["type"]=="output_text"]
                    outcome["answer"]=taint.validate_answer(packet,json.loads(answer))
    if action=="verify":
        print(json.dumps(output,ensure_ascii=False,indent=2))

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("freeze","decider","taint","verify"))
    execute(cli.parse_args().action)
