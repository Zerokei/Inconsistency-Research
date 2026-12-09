import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from runpy import run_path
from compare import HERE,P164,api,prepare,inspect,rule

p164=run_path(str(P164/"trial164.py"))


def config(rows,facts):
    parent=p164["config"](rows,facts)
    if parent!=api.read(P164/"manifest.json"):
        raise ValueError("Parent changed")
    files=[HERE/n for n in ("compare.py","trial165.py","prompt.txt")]
    files += [P164/"manifest.json",P164/"rule.py",P164/"results.json",P164/"reads.json"]
    requests={}
    for group,p,r,a,tests,claims,d in rows:
        raw=prepare(p,tests,claims,facts.get(p["id"],{}))
        requests[p["id"]]=dict(primary=r["request_sha256"],keys=list(claims),review=api.sha(raw) if raw else None)
    return dict(experiment=165,registry_version=236,registry_sha256=parent["registry_sha256"],registry_snapshot=parent["registry_snapshot"],
                source_inventory=parent["source_inventory"],targets=parent["targets"],selection=parent["selection"],claims=parent["claims"],
                question="把‘正常路径上履约’与‘直接路径仍负同一义务且未履约’分开核对，能否避免将正常业务计作新增授权缺陷？",
                policy="162 基线上复用 164 的已报效果读取门槛，新的测试行引用改为合法编号枚举。对全部旧待证义务，只有两份答复对三项分别均为肯定才晋升。全部触发项重新提交两次，不从两次中择优。另报告去掉读取门槛的同回执消融。",
                budget=parent["budget"],hashes={str(f.relative_to(HERE.parents[1])):api.sha(f.read_bytes()) for f in files},requests=requests)


def run(row,reads,live):
    group,p,rec,a,tests,claims,d=row
    checks=inspect(p,tests,claims,reads.get(p["id"],{}),HERE,live)
    return dict(cohort=group,task=p["id"],checks=checks,actions=rule.actions(claims,checks),
                unguarded=rule.actions(claims,checks,False))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("cmd",choices=("freeze","run","verify"))
    cmd=ap.parse_args().cmd
    rows=p164["prior"]["jobs"]()
    reads=api.read(P164/"reads.json")
    settings=config(rows,reads)
    if cmd=="freeze":
        api.write_once(HERE/"manifest.json",settings)
    else:
        if settings!=api.read(HERE/"manifest.json"):
            raise ValueError("Frozen inputs changed")
        if cmd=="run":
            directory=HERE/"receipts"
            directory.mkdir(exist_ok=True)
            with (directory/".lock").open("a") as lock,ThreadPoolExecutor(max_workers=4) as pool:
                fcntl.flock(lock,fcntl.LOCK_EX)
                rows=list(pool.map(lambda r:run(r,reads,True),rows))
            print(Counter(c["status"] for r in rows for c in r["checks"]))
        else:
            print(json.dumps([run(r,reads,False) for r in rows],indent=2,ensure_ascii=False))
