"""Read confirmed verdicts and the frozen GT side by side, after the scan."""
import argparse
from functools import lru_cache
from experiment import HERE, OLD, read, write


@lru_cache(maxsize=2)
def report(path):
    return read(HERE/path)


def packets():
    inv=read(OLD/"evaluation-roots.json")
    roots={}
    for rid,r in inv["roots"].items():
        for ref in r["findings"]:
            case=r["cohort"]+"/"+ref.rsplit("/",1)[0]
            roots.setdefault(case,{})[rid]=ref
    queue=read(HERE/"review-queue.json")
    groups={}
    for row in queue:
        group=row["report"].split("/")[1]
        packet=groups.setdefault(group,{"cases":{},"alerts":[]})
        raw=report(row["report"])["detectors"][row["detector"]]["items"][row["index"]]
        for case,_ in row["cases"]:
            if case in packet["cases"]: continue
            cohort,cid=case.split("/")
            reference=inv["cases"][cohort][cid]
            entries={}
            for rid,ref in roots[case].items():
                f=reference["findings"][ref]
                entries[rid]={"finding":ref,"description":f["description"],
                              "operation":inv["roots"][rid].get("authorization"),
                              "anchors":[[x["contract"],x["function"],x["role"]] for x in f["locations"]]}
            packet["cases"][case]=entries
        packet["alerts"].append({**{k:v for k,v in row.items() if k!="answer"},"contract":raw["contract"],"entry":raw["entry"],
                                 "line":raw["line"],"verdict":row.get("answer",raw["answer"])})
    for group in ("deployments","formal-c4","pending-c4"):
        write(HERE/"evaluation"/("pending-"+group+".json"),groups.get(group,{"cases":{},"alerts":[]}))
    print({g:(len(d["cases"]),len(d["alerts"])) for g,d in groups.items()})


if __name__=="__main__": packets()
