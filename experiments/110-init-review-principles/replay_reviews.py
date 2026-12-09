"""Closed replay. Only changed terminal instructions can generate new benchmark requests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import sys
from pathlib import Path
from controls import examples

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
BASE = EXP / "109-init-configuration-uses"
sys.path.insert(0, str(EXP/"103-init-full-replay"))
import replay as old

read = old.read

def run(version, action):
    dest = HERE/version
    parent = read(BASE/"manifest.json")
    packets = read(BASE/"inputs.json")
    rows = read(BASE/"results.json")
    prompt = (dest/"prompt.txt").read_text()
    cfg = {k:parent[k] for k in ("model","effort","max_output_tokens")}
    todo = {}
    for row in rows:
        k = row["task"]
        ctx = old.context(dict(entry_packet=packets[k],cards={}),[],[],2)
        first = read(BASE/"receipts"/f"{k}-first.json")
        assert old.unpack(first["response"]) == first["answer"]
        assert first["request_sha256"] == old.sha(old.encode(old.payload(ctx,(old.FIRST/"prompt.txt").read_text(),cfg,old.first_schema)))
        a = first["answer"]
        routed = a["local"]=="gap" and a["path"]=="unresolved"
        assert routed == row["routed"] and first["status"]=="completed"
        if routed:
            data = dict(source_context=ctx, initial_answer=a)
            previous = old.payload(data,(old.SECOND/"v3/prompt.txt").read_text(),cfg,old.review_schema)
            assert old.sha(old.encode(previous)) == read(BASE/"receipts"/f"{k}-review.json")["request_sha256"]
            todo[k] = old.encode(old.payload(data,prompt,cfg,old.review_schema))
    for source,_ in examples():
        k = "control-"+old.sha(source.encode())[:20]
        ctx = old.context(dict(entry_packet={"source":source},cards={}),[],[],2)
        a = dict(action="finish",ids=[],local="gap",path="unresolved",historical="unknown",cited=[],reason="首次配置的权限与同一实例的作用范围待终审。")
        todo[k] = old.encode(old.payload(dict(source_context=ctx,initial_answer=a),prompt,cfg,old.review_schema))
    assert len(rows)==119 and len(todo)==90
    pins = [BASE/"manifest.json",BASE/"results.json", BASE/"inputs.json", BASE/"matrix.json", BASE/"canonical-scores.json",
            EXP/"99-initialization-audit/matrix.json",ROOT/"misc/planning/initialization-core-scope.json",
            ROOT/"misc/dataset-workbench/canonical-finding-groups.v1.json", (HERE/"replay110.py" if version=="v1" else Path(__file__)), HERE/"controls.py",dest/"prompt.txt"]
    spec = dict(experiment=110,version=version,question="Can a general terminal judgment recover all current source GTs without a rise in spurious alerts?",
                selection="119 frozen tasks, 82 routed, plus four synthetic contrast pairs. Fixed first-stage responses. Historical source risk only.",
                scoring="Canonical 45 GT; reviewed root, any matching entry, one count per finding. Track FP against 18 and anti-overfit controls separately.",
                budget="90 fresh judgments per version; no semantic resampling. Revise only on an articulable general distinction. Controls are design checks, not an external test set.",
                registry_version=parent["registry_version"],registry_sha256=parent["registry_sha256"],
                dependency_registry_version=217,alias_registry_version=219, **cfg,
                artifacts={str(p.relative_to(ROOT)):old.digest(p) for p in pins},
                requests={k:old.sha(b) for k,b in todo.items()})
    if action=="freeze":
        old.write_once(dest/"manifest.json",spec)
        return
    assert read(dest/"manifest.json")==spec
    old.HERE=dest
    if action=="run": (dest/"receipts").mkdir(exist_ok=True)
    def decide(item):
        k,body=item
        receipt=old.request(k,"review",body,action=="verify")
        assert receipt["status"]=="completed", k
        b=receipt["answer"]
        if b["cited"]: final="incomplete"
        elif b["source"]=="refuted" or b["pending"]=="closure_shown": final="exclude"
        elif b["source"]=="established" and b["pending"]=="exposure_only": final="retain"
        else: final="unresolved"
        return k,dict(final=final,reason=b["evidence"],historical=b["historical"])
    with ThreadPoolExecutor(max_workers=8) as pool:
        answers=dict(pool.map(decide,todo.items()))
    for r in rows:
        if r["routed"]: r.update(answers[r["task"]])
    controls=[]
    for source,label in examples():
        k="control-"+old.sha(source.encode())[:20]
        controls.append(dict(task=k,expected="retain" if label else "exclude",**answers[k]))
    for name,value in [("results.json",rows),("control-results.json",controls)]:
        p=dest/name
        if action=="run" and not p.exists(): old.write_once(p,value)
        assert read(p)==value
    print(len(rows), "tasks;", len(answers)-len(controls),"fresh benchmark reviews;",sum(x["expected"]==x["final"] for x in controls),"/ 8 controls")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("action",choices=["freeze","run","verify"])
    a=parser.parse_args()
    run(a.version,a.action)
