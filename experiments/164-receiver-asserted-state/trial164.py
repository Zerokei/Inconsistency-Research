import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from runpy import run_path
from rule import HERE,PREV,api,request,classify,actions

prior = run_path(str(PREV/"trial.py"))


def config(rows,reads):
    prev = prior["manifest"](rows)
    if prev != api.read(PREV/"manifest.json"):
        raise ValueError("Frozen parent changed")
    files = [HERE/n for n in ("reads.cjs","reads.json","rule.py","prompt.txt","trial164.py","test-files.json.gz")]
    files += [PREV/"manifest.json",PREV/"evidence.json",PREV/"decisions.json",PREV/"results.json",PREV/"score.py"]
    requests = {}
    for group,p,rec,a,t,claims,d in rows:
        body = request(p,t,claims,reads.get(p["id"],{}))
        requests[p["id"]]=dict(primary=rec["request_sha256"],review=api.sha(body) if body else None,keys=list(claims))
    return dict(experiment=164,registry_version=236,registry_sha256=prev["registry_sha256"],registry_snapshot=prev["registry_snapshot"],
                source_inventory=prev["source_inventory"],targets=prev["targets"],selection=prev["selection"],claims=prev["claims"],
                question="限制只有读到原主张字段的测试才可降级既有报警，能否降低误报并保留邻近真阳性？",
                policy="既有报警只有在两次有效的同类反证或权益未证之外，均引用读取该命题所指字段的断言才可降级。技术错误按效果回退，不拖累无关项。旧未决义务维持两次均确认规则。与去掉读取门槛的同回执消融对照。",
                budget=prev["budget"],parser={"name":"acorn","version":"8.15.0"},
                hashes={str(f.relative_to(HERE.parents[1])):api.sha(f.read_bytes()) for f in files},requests=requests)


def run(row,reads,live):
    group,p,rec,a,tests,claims,d = row
    checks=classify(p,tests,claims,reads.get(p["id"],{}),HERE,live)
    return dict(cohort=group,task=p["id"],checks=checks,actions=actions(claims,checks),unguarded=actions(claims,checks,False))


if __name__ == "__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("cmd",choices=("freeze","run","verify"))
    cmd=ap.parse_args().cmd
    rows=prior["jobs"]()
    reads=api.read(HERE/"reads.json")
    cfg=config(rows,reads)
    if cmd=="freeze":
        api.write_once(HERE/"manifest.json",cfg)
    else:
        if api.read(HERE/"manifest.json") != cfg:
            raise ValueError("Frozen inputs changed")
        if cmd=="run":
            directory=HERE/"receipts"
            directory.mkdir(exist_ok=True)
            with (directory/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
                fcntl.flock(lock,fcntl.LOCK_EX)
                out=list(pool.map(lambda r:run(r,reads,True),rows))
            print(Counter(c["status"] for r in out for c in r["checks"]))
        else:
            print(json.dumps([run(r,reads,False) for r in rows],indent=2,ensure_ascii=False))
