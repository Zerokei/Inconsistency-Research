"""Verify pinned requests and calculate closed-benchmark precision and recall."""
import argparse
import hashlib
from collections import Counter
import gzip
import json
from inspect_results import here,read,outcome

root=here.parents[1]
names={"substep":"公开子步骤","debit":"第三方直接扣款","order":"代扣业务指令","forward":"受托执行","role":"鉴权地址写入","identity":"外部合约身份"}
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def ratio(x,y):
    return f"{x}/{y}（{100*x/y:.1f}%）" if y else "—"
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    write=parser.parse_args().write
    rows=read(here/"inventory.json")
    tasks=read(here/"inputs.json")
    refs=read(here/"reference.json")
    notes=read(here/"adjudications.json")
    m=read(here/"manifest.json")
    reused=set(read(here/"reused.json"))
    pilot=here.parent/"85-detector-e2e"
    assert len(rows)==len(tasks)==360 and rows.keys()==tasks.keys()
    assert set(rows)=={p.stem for p in (here/"receipts").glob("*.json")}
    for attr,name in [("tasks_sha256","inputs.json"),("prompt_sha256","prompt.txt")]:
        assert sha((here/name).read_bytes())==m[attr]
    for h,p in m["source_hashes"].items():
        assert sha((root/p).read_bytes())==h
    for rev,h in m["registry_sha256"].items():
        f=next(here.parent.glob(f"*/**/registry-{rev}.json.gz"))
        assert sha(gzip.decompress(f.read_bytes()))==h
    schema={"type":"object","properties":{"verdict":{"type":"string","enum":["confirmed","refuted","unresolved"]},
        **{k:{"type":"string"} for k in ["address_role","effect","authorization","legal_explanation","missing"]},
        "source_lines":{"type":"array","items":{"type":"integer"}}}}
    schema.update(required=list(schema["properties"]),additionalProperties=False)
    decisions={}
    usage=Counter()
    for k,task in tasks.items():
        path=here/"receipts"/(k+".json")
        rec=read(path)
        body={"model":m["model"],"reasoning":{"effort":m["effort"]},"tools":[],"store":False,
              "max_output_tokens":m["max_output_tokens"],"instructions":(here/"prompt.txt").read_text(),
              "input":json.dumps(task,ensure_ascii=False),"text":{"format":{
                  "type":"json_schema","name":"taint_review","strict":True,"schema":schema}}}
        assert rec["request_sha256"]==sha(json.dumps(body,ensure_ascii=False).encode()),k
        if k in reused:
            assert path.read_bytes()==(pilot/"receipts"/path.name).read_bytes()
        v,_=outcome(k)
        assert v not in ("started","not_started")
        decisions[k]=v
        for f in ("input_tokens","output_tokens"):
            usage[f]+=rec.get("response",{}).get("usage",{}).get(f,0)
    assert {k for k,v in decisions.items() if v=="confirmed"}==set(notes)
    tg={k:int(g) for inner in refs.values() for g,ks in inner.items() for k in ks}
    direct=set(tg.values())-{81}
    known={int(g) for inner in refs.values() for g in inner}-{81}
    assert len(known)==47 and len(direct)==46
    def summarize(keys):
        keys=set(keys)
        d=Counter(decisions[k] for k in keys)
        n=Counter(notes[k]["status"] for k in keys & notes.keys())
        hits={tg[k] for k in keys & notes.keys() if notes[k]["status"]=="target"}
        return dict(tasks=len(keys),decisions=dict(d),reviews=dict(n),hits=sorted(hits))
    results={f:summarize(k for k,r in rows.items() if r["family"]==f) for f in names}
    total=summarize(rows)
    cohort={g:summarize(keys) for g,keys in [("pilot",reused),("additional",rows.keys()-reused)]}
    summary={"families":results,"all":total,"groups":cohort,"usage":dict(usage),"direct_targets":sorted(known),
             "conditional_target":81,"runtime_universe":120,"initialization_separate":33}
    def emit(file,body):
        p=here/file
        if write:
            p.write_text(body)
        else:
            assert p.read_text()==body,file
    emit("summary.json",json.dumps(summary,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    matrix=["# 全量候选裁决","","| 项目 | 家族 | 入口 | 冻结机制 | 裁决 | 报警复核 |","|---|---|---|---|---|---|"]
    for k,r in sorted(rows.items(),key=lambda a:(a[1]["project"],a[1]["family"],a[1]["name"],a[0])):
        matrix.append(f'| {r["project"]} | {names[r["family"]]} | {r["name"]} L{r["line"]} | {tg.get(k,"—")} | [{decisions[k]}](receipts/{k}.json) | {notes.get(k,{}).get("reason","—")} |')
    emit("matrix.md","\n".join(matrix)+"\n")
    print(json.dumps(summary,ensure_ascii=False))
if __name__=="__main__":
    main()
