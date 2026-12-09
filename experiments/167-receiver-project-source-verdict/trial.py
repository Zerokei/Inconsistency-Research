"""Apply archived default stages once on a fixed historical positive-control packet."""
import argparse
import fcntl
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
EX=HERE.parent
PRIOR=EX/"166-receiver-project-source-context"
sys.path.insert(0,str(EX/"148-receiver-origin-authority"))
from detector import api, make_request, decide


def route(action):
    raw=subprocess.check_output(["node",str(HERE/"route.cjs"),action],cwd=EX.parent)
    return json.loads(raw)


def config(packet):
    base=api.read(PRIOR/"manifest.json")
    files=[PRIOR/"manifest.json",PRIOR/"results.json",PRIOR/"target-packets.json",
           HERE/"route.cjs",HERE/"trial.py",EX/"149-receiver-declaration-evidence/build.cjs",
           EX/"129-post-builder-decider/manifest.json",EX/"148-receiver-origin-authority/prompt.txt",
           EX/"148-receiver-origin-authority/detector.py",EX/"164-receiver-asserted-state/reads.json",
           EX/"163-receiver-normal-tests/evidence.json"]
    return dict(experiment=167,registry_version=236,registry_sha256=base["registry_sha256"],registry_snapshot=base["registry_snapshot"],
                source_inventory=base["source_inventory"],cohort=base["cohort"],source_supplement=base["supplement"],
                question="只补入中性生产父合约后，冻结的默认 Decider 和 Taint 能否在两项原项目外阳性上形成真实命中？",
                budget="对补源后唯一任务用默认 Perplexity Decisions 一次，再按分流用 148 的 gpt-6-luna/high 10k。仅输出截断补到 20k。其他分支无候选。所有下游实验 163–165 的功能测试补充均未覆盖这两个项目。",
                evaluation="信号需识别同一已登记来源分支及其实际授权缺口。其他效果独立裁决。区分注册输入、补源输入和模型技术失败；两项目非新盲测。",
                route=route("prepare"),taint_requests={str(n):api.sha(make_request(packet,n)) for n in (10000,20000)},
                hashes={str(p.relative_to(EX.parent)):api.sha(p.read_bytes()) for p in files})


def run(packet,live):
    decider=route("run" if live else "verify")
    out=dict(decider=decider,checks=[])
    if decider["queued"]==0:
        return out
    for n in (10000,20000):
        body=make_request(packet,n)
        response=decide(packet,body,HERE,live)
        out["checks"].append(dict(budget=n,**response))
        if response["status"]!="incomplete":
            break
        rec=api.read(HERE/"receipts"/(api.sha(body)+"-taint.json"))
        if (rec.get("response",{}).get("incomplete_details") or {}).get("reason")!="max_output_tokens":
            break
    return out


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("cmd",choices=("freeze","run","verify"))
    cmd=ap.parse_args().cmd
    p,=api.read(PRIOR/"target-packets.json")
    cfg=config(p)
    if cmd=="freeze":
        api.write_once(HERE/"manifest.json",cfg)
    else:
        if cfg!=api.read(HERE/"manifest.json"):raise ValueError("Frozen inputs changed")
        if cmd=="run":
            directory=HERE/"receipts"
            directory.mkdir(exist_ok=True)
            with (directory/".lock").open("a") as handle:
                fcntl.flock(handle,fcntl.LOCK_EX)
                r=run(p,True)
            print(r["decider"]["status"],r["decider"]["queued"],[c["status"] for c in r["checks"]])
        else:
            print(json.dumps(run(p,False),ensure_ascii=False,indent=2))
