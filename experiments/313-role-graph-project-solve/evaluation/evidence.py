"""Join frozen solver answers to evaluation references only after the independent run."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from corpus import read, save


def normalize(signature):
    return re.sub(r"\b(?:struct|contract|enum) |\bpayable\b|\s+", "", signature)


def related(target, name, contract, owner):
    if target["contract"] not in (contract, owner):
        return False
    t = target["function"]
    return normalize(name) == normalize(t) if "(" in t else name.split("(", 1)[0] == t


@lru_cache
def scenario(job):
    rows, files = [], {}
    for p in sorted((HERE.parent / "runs" / job).glob("*-solve.json.gz")):
        n = int(p.name.split("-")[0])
        compiled = read(p.with_name(p.name.replace("-solve", "-compile")))
        files[n] = {"uncompiled": compiled["uncompiled"],
                    "codegen_errors": [r["target"] for r in compiled["codegen_errors"]],
                    "legacy": [f for g in compiled["groups"] if g["mode"] == "legacy" for f in g["production"]]}
        for g in read(p)["groups"]:
            rows.extend((n, row) for row in g["entries"])
    return rows, files


def build():
    mapping = read(HERE / "cohort-scenarios.json")
    for part in ("low", "mid", "high"):
        out = {}
        for ref in read(HERE / (part + "-reference.json")):
            root, targets = ref["root"], ref["entries"]
            candidates, files = [], {}
            for job in mapping[root]:
                rows, files[job] = scenario(job)
                for profile, e in rows:
                    direct = any(related(t, e["signature"], e["host"], e["owner"]) for t in targets)
                    claims = e["claims"] if direct else [q for q in e["claims"] if any(
                        t["contract"] + "." + t["function"].split("(")[0] in q["frames"] for t in targets)]
                    if direct or claims:
                        candidates.append(dict(job=job, profile=profile, direct=direct,
                            **{k:v for k,v in e.items() if k not in ("claims","roles","smt_sha256","smt2","checks")},
                            roles=e.get("roles", {}), claims=claims))
            out[root] = {"scope": files, "entries": candidates}
        save(HERE / (part + "-actual.json.gz"), out)


def show(root, full=False):
    for p in HERE.glob("*-actual.json.gz"):
        rows = read(p)
        if root not in rows:
            continue
        entry = rows[root]
        print("scope", entry["scope"])
        for e in entry["entries"]:
            print(e["job"],e["profile"],e["host"],e["signature"],e["file"],e["line"],
                  "bytecode",e["codegen"],"bounded",e.get("bounded"),"error",e.get("error"),
                  dict(Counter(q["verdict"] for q in e["claims"])))
            for q in e["claims"]:
                if full or q["verdict"] == "risk":
                    print(q["id"],q["verdict"],q["family"],q["kind"],q["operands"],q["at"][:3],q["frames"],q["basis"])
            if e["claims"]:
                print("roles",e["roles"])
        return
    raise KeyError(root)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", nargs="?")
    p.add_argument("--full",action="store_true")
    args = p.parse_args()
    show(args.root, args.full) if args.root else build()
