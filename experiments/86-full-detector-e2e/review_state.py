"""Show pending verdict reviews or freeze reviewer dispositions. Does not contact model."""
import argparse
import sys
from inspect_results import here,read,outcome
import json

p=argparse.ArgumentParser()
p.add_argument("--add",action="store_true")
p.add_argument("--family")
p.add_argument("--target",choices=["yes","no"])
p.add_argument("--length",type=int,default=110)
args=p.parse_args()
notes_file=here/"adjudications.json"
notes=read(notes_file) if notes_file.exists() else {}
rows=read(here/"inventory.json")
refs=read(here/"reference.json")
expected={k:int(g) for inner in refs.values() for g,ks in inner.items() for k in ks}
if args.add:
    for line in sys.stdin:
        if not line.strip():
            continue
        prefix,tag,why=line.rstrip().split(" ",2)
        k,=[k for k in rows if k.startswith(prefix)]
        assert k not in notes and outcome(k)[0]=="confirmed",k
        assert tag in ("target","conditional","partial","different","refuted","pending")
        if tag in ("target","conditional","partial"):
            assert k in expected
        notes[k]=dict(status=tag,reason=why)
    notes_file.write_text(json.dumps(notes,indent=2,ensure_ascii=False,sort_keys=True)+"\n")
else:
    for k,r in sorted(rows.items(),key=lambda t:(t[1]["family"],t[1]["project"],t[1]["line"])):
        if k in notes or (args.family and r["family"]!=args.family) or (args.target and (args.target=="yes")!=(k in expected)):
            continue
        v,a=outcome(k)
        if v=="confirmed":
            print(k[:8],r["family"],expected.get(k,"-"),r["project"],r["name"].split("(")[0],a["effect"][:args.length],a["authorization"][:args.length],a["missing"][:args.length])
