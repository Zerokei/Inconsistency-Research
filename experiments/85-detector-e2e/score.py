"""Read-only end-to-end accounting on the frozen five-project benchmark."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json

here=Path(__file__).resolve().parent
def read(p):
    return json.loads(p.read_bytes())
def sha(data):
    return sha256(data).hexdigest()

def main():
    m=read(here/"manifest.json")
    assert sha((here/"inputs.json").read_bytes())==m["tasks_sha256"]
    assert sha((here/"prompt.txt").read_bytes())==m["prompt_sha256"]
    for h,p in m["source_hashes"].items():
        assert sha((here.parents[1]/p).read_bytes())==h
    for rev,h in m["registry_sha256"].items():
        file=next(here.parent.glob(f"*/**/registry-{rev}.json.gz"))
        assert sha(gzip.decompress(file.read_bytes()))==h
    goals=read(here/"reference.json")
    tasks=read(here/"inputs.json")
    rows=read(here/"inventory.json")
    notes=read(here/"adjudications.json")
    assert rows.keys()==tasks.keys()=={p.stem for p in (here/"receipts").glob("*.json")}
    assert len(rows)==m["max_turns"]
    distinct=set()
    all_goals=set()
    totals=Counter()
    usage=Counter()
    for family,goals_for_family in goals.items():
        targets={k:g for g,ks in goals_for_family.items() for k in ks}
        assert all(rows[k]["family"]==family for k in targets)
        counts=Counter()
        hits=set()
        for key,row in rows.items():
            if row["family"]!=family:
                continue
            result=read(here/"receipts"/f"{key}.json")
            counts["tasks"]+=1
            assert result["status"]=="completed"
            data=result["response"]
            for field in ("input_tokens","output_tokens"):
                usage[field]+=data["usage"][field]
            output=json.loads(next(c["text"] for item in data["output"] for c in item.get("content",[]) if c["type"]=="output_text"))
            decision=output["verdict"]
            counts[decision]+=1
            if decision=="confirmed":
                review=notes[key]
                counts[review["status"]]+=1
                if review["status"]=="target":
                    hits.add(targets[key])
            else:
                assert key not in notes
        all_goals.update(goals_for_family)
        distinct.update(hits)
        totals.update(counts)
        print(family,dict(counts),"recovered",sorted(hits),"targets",len(goals_for_family))
    assert totals["confirmed"]==len(notes) and totals["target"]+totals["other_family"]+totals["pending"]+totals["false"]==len(notes)
    print("portfolio",dict(totals),"mechanisms",len(distinct),"/",len(all_goals),"usage",dict(usage))

if __name__=="__main__":
    main()
