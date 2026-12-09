"""Freeze the paired request identities separately from the evaluation labels."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from runpy import run_path
import sys
from review import HERE,EX,api,apply_partition,bind,claims_for,request,classify,actions

B149 = EX / "149-receiver-declaration-evidence"
B150 = EX / "150-receiver-upstream-obligations"
B162 = EX / "162-receiver-partition-pending"


def jobs():
    previous = run_path(str(EX / "159-receiver-storage-partition/trial.py"))
    sys.path.insert(0,str(B150))
    duties = run_path(str(B150/"paired.py"))
    duty_rows = {p["id"]:(b,d) for p,b,d in duties["selected"](True)}
    book = api.read(HERE/"evidence.json")
    out = []
    for group,p,r,proof in previous["jobs"]():
        initial,_ = apply_partition(p,r["answer"],proof,B162)
        tests = bind(p,book)
        duty = None
        if tests and p["id"] in duty_rows:
            body,folder = duty_rows[p["id"]]
            duty = duties["decide"](p,body,folder,False)
        claims = claims_for(initial,duty["answer"] if duty and duty["status"] == "completed" else None) if tests else {}
        out.append((group,p,r,initial,tests,claims,duty))
    return out


def manifest(rows):
    base = api.read(B162/"manifest.json")
    files = [HERE/"evidence.json",HERE/"sources.py",HERE/"prompt.txt",HERE/"review.py",HERE/"trial.py",
             B162/"manifest.json",B162/"results.json",B150/"manifest.json",B150/"obligations.py",
             B149/"manifest.json",B149/"results.json"]
    requests = {}
    for group,p,r,initial,tests,claims,duty in rows:
        body = request(p,tests,claims)
        requests[p["id"]] = dict(cohort=group,primary=r["request_sha256"],
                                 duty=duty["request_sha256"] if duty else None,duty_status=duty["status"] if duty else None,
                                 keys=list(claims),review=api.sha(body) if body else None)
    return dict(experiment=163,registry_version=236,registry_snapshot=base["registry_snapshot"],registry_sha256=base["registry_sha256"],
                source_inventory=base["source_inventory"],targets=base["targets"],
                selection="149 全部 32 项及 155 的 7 项。对有同版本正常测试片段且接收端函数体逐字匹配的项目提交同项目相同证据。Vader 和 Decent 是按已知开发问题选择的两项目。",
                claims="复用 162 新回执保留的确认效果。另对这些项目中 150 已经产出、格式有效且标为待证的上游义务逐项检查。初判标签、原审、人工复核与 GT 不进入模型。",
                primary="仅两次有效且同一明确反证才排除原项；两次均判权益未立则移到待证。原未决义务须两次均确认才新增。其他情况保留上阶段。逐根因按 149 的冻结标准算分，新增项另据历史证据审定。",
                budget="每个触发入口两次 gpt-6-luna/high/10k。固定请求逐字相同，技术或语义失败保留。四并发。",
                hashes={str(f.relative_to(EX.parent)):api.sha(f.read_bytes()) for f in files},requests=requests)


def run(row,live):
    group,p,r,current,tests,claims,duty = row
    checks = classify(p,tests,claims,HERE,live)
    return dict(cohort=group,task=p["id"],checks=checks,actions=actions(claims,checks))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd",choices=("freeze","run","verify"))
    cmd = ap.parse_args().cmd
    rows = jobs()
    cfg = manifest(rows)
    if cmd == "freeze":
        api.write_once(HERE/"manifest.json",cfg)
    else:
        if cfg != api.read(HERE/"manifest.json"):
            raise ValueError("Frozen settings differ")
        if cmd == "run":
            directory = HERE/"receipts"
            directory.mkdir(exist_ok=True)
            with (directory/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
                fcntl.flock(lock,fcntl.LOCK_EX)
                outputs = list(pool.map(lambda r:run(r,True),rows))
            print(Counter(c["status"] for r in outputs for c in r["checks"]))
        else:
            print(json.dumps([run(r,False) for r in rows],indent=2,ensure_ascii=False))
