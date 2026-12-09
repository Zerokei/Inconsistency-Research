"""Read classification data from frozen receipts, without exposing incomplete model text."""
from collections import Counter
from pathlib import Path
import json
here=Path(__file__).resolve().parent
def read(p):
    return json.loads(p.read_bytes())
def outcome(k):
    p=here/"receipts"/(k+".json")
    if not p.exists():
        return "not_started",{}
    r=read(p)
    if r["status"]!="completed":
        return r["status"],{}
    try:
        d=json.loads(next(c["text"] for item in r["response"]["output"] for c in item.get("content",[]) if c["type"]=="output_text"))
        return d["verdict"],d
    except (StopIteration,KeyError,ValueError):
        return "invalid_output",{}
if __name__=="__main__":
    import argparse
    a=argparse.ArgumentParser()
    a.add_argument("--alerts",choices=["target","outside"])
    a.add_argument("--family")
    opts=a.parse_args()
    rows=read(here/"inventory.json")
    ref=read(here/"reference.json")
    targets={k:int(g) for f in ref.values() for g,ks in f.items() for k in ks}
    for k,row in sorted(rows.items(),key=lambda p:(p[1]["family"],p[1]["project"],p[1]["line"])):
        v,a=outcome(k)
        if v!="confirmed" or not opts.alerts or (k in targets)!=(opts.alerts=="target") or (opts.family and row["family"]!=opts.family):
            continue
        print(k,targets.get(k,"-"),row["family"],row["project"],row["name"],a["effect"],a["authorization"])
    print(dict(Counter(outcome(k)[0] for k in rows)))
