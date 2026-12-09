import json
from pathlib import Path
import sys
from panel import PANEL

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "313-role-graph-project-solve"
sys.path.insert(0,str(BASE))
from corpus import read, sha, source_bytes

MODEL = "perplexity/pplx-decider-v1.3:free"
QUESTION = {"credit":{"type":"choice","instructions":"只判断 target 写入的账务含义。该写入是否为一个可识别账户新增或增加一项资产、可领取的余额或兑现权利（可稍后、满足条件时兑现）？","criteria":{"yes":"是：记增账户未清偿本金、资产余额，或建立以后据以领取的仓位或奖励记录。转移时收方的余额增加也算。","no":"否：消耗或清除已有权益，或仅更新历史、索引、计数、时间及其他辅助状态。"}}}

def wire(v):
    return (json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode()

def put(path,v):
    raw=wire(v)
    if path.exists() and path.read_bytes()!=raw:
        raise ValueError(f"Frozen output differs: {path}")
    if not path.exists():
        path.write_bytes(raw)

def prepare():
    builds=read(BASE/"inputs.json.gz")
    requests,sites={},[]
    for (job,file,host),entry,(lo,hi),context in PANEL:
        profile=builds[job]["profiles"][0]
        src=next(s for s in profile["sources"] if s["path"]==file)
        lines=source_bytes(src["sha256"]).decode().splitlines()
        def code(i): return lines[i-1].split("//",1)[0].strip()
        target=" ".join(code(i) for i in range(lo,hi+1))
        loc=dict(job=job,file=file,host=host,entry=entry,line=lo,end=hi,context=context,source_sha256=src["sha256"])
        for tier in ("write","slice"):
            state={"target":target}
            if tier=="slice":
                state["source_context"]=[code(i) for i in context]
            body=dict(model=MODEL,state=state,questions=QUESTION)
            key=sha(wire(body))
            loc[tier]=key
            requests[key]=body
        sites.append(loc)
    pointer=read(ROOT/"datasets/cohorts/current.json")
    cohort=read(ROOT/pointer["cohort"])
    assert sha((ROOT/pointer["cohort"]).read_bytes())==pointer["cohort_sha256"]
    assert all(str(n) in cohort["included"] for n in (13,31,34))
    put(HERE/"requests.json",dict(sorted(requests.items())))
    put(HERE/"sites.json",sites)
    put(HERE/"manifest.json",dict(registry_version=412,revision=2,**pointer,
        dataset_sha256=sha((ROOT/"datasets/manifest.json").read_bytes()),source_units="sites.json",profile=1,
        question="recognition of account credit, then compare authorization risk on selected production writes",
        selection="targeted development panel at statement level; reviewed lawful effects; no project-wide evaluation",
        baseline="314 original; 314 plus same append recovery; append recovery plus Decider (additive)",
        score="13 sites; root deduplication for GT; false positives on independently reviewed legal writes",
        benchmark_sha256=sha((BASE/"inputs.json.gz").read_bytes()),model=MODEL,endpoint="https://openrouter.ai/api/alpha/decisions",
        contexts=["write","slice"],request_limit=len(requests),retries="only requests without valid receipts",
        request_set_sha256=sha((HERE/"requests.json").read_bytes()),reference_sha256=sha((HERE/"reference.json").read_bytes())))
if __name__=="__main__": prepare()
