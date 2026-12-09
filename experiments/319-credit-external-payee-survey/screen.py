"""Screen compiled production IR for direct user-to-other transfers and later credit-shaped operations."""
from pathlib import Path
import sys
import json
import zipfile
from collections import defaultdict
HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / "315-role-graph-regression"
sys.path.insert(0,str(CACHE))
from inputs import profiles, sha
from local_accounts import Projection
from semantics import MINT

def screen():
    found=[]
    count=jobs=builds=0
    with zipfile.ZipFile(CACHE/"ir.zip") as z:
        seen=set()
        for job,profile,graph in profiles():
            seen.add(job)
            builds+=1
            for group in graph["groups"]:
                for entry in group["entries"]:
                    count+=1
                    if not entry.get("ir") or not entry.get("codegen"): continue
                    raw=z.read(entry["ir"])
                    assert sha(raw)==entry["ir"]
                    ir=json.loads(raw)
                    if not any(e["k"]=="asset_transfer_intent" and e.get("from") for e in ir["effects"]):continue
                    m=Projection(ir,entry,group["state"])
                    pays=[e for e in m.pulls if e["k"]=="asset_transfer_intent" and m.val(e["from"])=="U"
                          and m.val(e.get("to")) not in ("S","U","missing") and e.get("at")]
                    if not pays:continue
                    for e in m.own:
                        if e["k"] in MINT:
                            who=m.val(e.get("to") or e.get("share_receiver") or e.get("receiver"))
                        elif "slot" in e and e["op"] in ("add","set") and m.eligible_ledger(e):
                            who=m.principal(e)
                        else:continue
                        if not who or not m.actor(who) or not e.get("at"):continue
                        for p in pays:
                            if p["i"]>=e["i"]: continue
                            found.append([job,profile["number"],entry["host"],entry["signature"],
                                p["at"][:2],m.val(p["to"]), e["at"][:2],e.get("slot",{}).get("name",e["k"]),who])
    return dict(jobs=len(seen),profiles=builds,entries=count,rows=found)

if __name__=="__main__":
    result=screen()
    dest=HERE/"candidates.json"
    if "--freeze" in sys.argv:
        with dest.open("x") as f: json.dump(result,f,indent=2)
    else: assert json.loads(dest.read_bytes())==result
    byjob=defaultdict(set)
    for j,n,h,func,p,to,c,k,w in result["rows"]:
        byjob[j].add(h+"."+func.split("(")[0])
    print({k:v for k,v in result.items() if k!="rows"})
    for j,items in sorted(byjob.items()): print(j,len(items),sorted(items)[:9])
