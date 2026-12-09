"""One final transfer check on archived whole creation evidence, outside the 119-task comparison."""
import sys
from concurrent.futures import ThreadPoolExecutor
from replay_reviews import BASE,HERE,EXP,old,read

def main(version,mode):
    parent=EXP/"101-creation-evidence-delivery"
    dest=HERE/version/"creation-controls"
    cfg=read(HERE/version/"manifest.json")
    prompt=(HERE/version/"prompt.txt").read_text()
    packets=read(parent/"packets.json")
    oracle=read(parent/"oracle.json")
    assert set(packets)==set(oracle)==set("ABCDEF")
    old.HERE=dest
    if mode=="run": (dest/"receipts").mkdir(parents=True,exist_ok=True)
    def check(name):
        packet=packets[name]
        ids=list(packet["cards"])
        ctx=old.context(packet,ids,[],2)
        a=dict(action="finish",ids=[],local="gap",path="unresolved",historical="unknown",cited=[],reason="请独立复核目标业务实例的首次设置，考虑已加载的创建路径。")
        body=old.encode(old.payload(dict(source_context=ctx,initial_answer=a),prompt,cfg,old.review_schema))
        receipt=old.request(name,"review",body,mode=="verify")
        assert receipt["status"]=="completed"
        b=receipt["answer"]
        allowed=set(b["cited"])<=set(ids)
        if not allowed: verdict="incomplete"
        elif b["source"]=="refuted" or b["pending"]=="closure_shown": verdict="exclude"
        elif b["source"]=="established" and b["pending"]=="exposure_only": verdict="retain"
        else: verdict="unresolved"
        return dict(sample=name,expected=oracle[name]["expected"],final=verdict,reason=b["evidence"])
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(check,sorted(packets)))
    out=dest/"results.json"
    if mode=="run" and not out.exists():old.write_once(out,rows)
    assert read(out)==rows
    print([(x["sample"],x["final"]) for x in rows])

if __name__=="__main__":
    main(*sys.argv[1:])
