"""Resume pinned requests, treating missing model verdicts as incomplete without resampling."""
import sys
from concurrent.futures import ThreadPoolExecutor
from replay_reviews import HERE,ROOT,BASE,read,old,examples

def run(version,action):
    dest=HERE/version
    spec=read(dest/"manifest.json")
    for n,h in spec["artifacts"].items():
        assert old.digest(ROOT/n)==h,n
    old.HERE=dest
    offline=action=="verify"
    if not offline: (dest/"receipts").mkdir(exist_ok=True)
    send=old.request
    def final_request(k,stage,body,check):
        if stage=="first":
            r=read(BASE/"receipts"/f"{k}-first.json")
            assert old.sha(body)==r["request_sha256"] and old.unpack(r["response"])==r["answer"]
            return r
        assert spec["requests"][k]==old.sha(body)
        return send(k,"review",body,check)
    old.request=final_request
    old.cfg=spec
    old.offline=offline
    old.p1=(old.FIRST/"prompt.txt").read_text()
    old.p2=(dest/"prompt.txt").read_text()
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows=list(pool.map(old.review,read(BASE/"inputs.json").items()))
    def control(pair):
        source,label=pair
        k="control-"+old.sha(source.encode())[:20]
        ctx=old.context(dict(entry_packet={"source":source},cards={}),[],[],2)
        a=dict(action="finish",ids=[],local="gap",path="unresolved",historical="unknown",cited=[],reason="首次配置的权限与同一实例的作用范围待终审。")
        body=old.encode(old.payload(dict(source_context=ctx,initial_answer=a),old.p2,spec,old.review_schema))
        b=final_request(k,"review",body,offline).get("answer",{})
        if not b or b["cited"]: final="incomplete"
        elif b["source"]=="refuted" or b["pending"]=="closure_shown": final="exclude"
        elif b["source"]=="established" and b["pending"]=="exposure_only": final="retain"
        else: final="unresolved"
        return dict(task=k,expected="retain" if label else "exclude",final=final,reason=b.get("evidence",""),historical=b.get("historical","unknown"))
    with ThreadPoolExecutor(max_workers=8) as pool:
        controls=list(pool.map(control,examples()))
    for name,value in [("results.json",rows),("control-results.json",controls)]:
        p=dest/name
        if not offline and not p.exists(): old.write_once(p,value)
        assert read(p)==value
    assert len(rows)==119 and sum(r["routed"] for r in rows)==82
    print(len(rows), "tasks;",sum(c["final"]==c["expected"] for c in controls),"/8 controls")

if __name__=="__main__":run(*sys.argv[1:])
