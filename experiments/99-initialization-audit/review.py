"""Print an offline review worksheet. Model input never imports this module."""
from freeze import HERE, read

def rows():
    oracle=read(HERE/"oracle.json")
    for entry in read(HERE/"entries.json"):
        for s in entry["instances"]:
            key=s["taskKey"]
            receipt=HERE/"receipts"/(key+".json")
            replay=HERE/"budget-replay"/"receipts"/(key+".json")
            if replay.exists(): receipt=replay
            j=read(receipt).get("judgment",{}) if receipt.exists() else {}
            refs=[]
            for f in oracle:
                if any(r["path"] in s["paths"] and r.get("contract")==s["contract"]
                       and (r.get("function") or "").split("(")[0]==s["fn"]
                       and r["role"] in ("root_cause","entry_point") for r in f["refs"]):
                    refs.append(f)
            yield key, entry["project"], s, j, refs

if __name__=="__main__":
    for i,(k,p,s,j,refs) in enumerate(rows(),1):
        print(i,p,s["contract"]+"."+s["fn"],sorted({r["mechanism"] for r in refs}),
              j.get("source","-"),j.get("effect",""),j.get("authorization",""))
