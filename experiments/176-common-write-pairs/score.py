"""Read an immutable source-only ranking, then match the prior case-level references."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def volume(counts):
    return dict(contracts=len(counts), pairs=sum(counts), mean=sum(counts)/len(counts),
                median=median(counts), minimum=min(counts), maximum=max(counts),
                top1=sum(min(1,n) for n in counts), top2=sum(min(2,n) for n in counts))


def score():
    for path, hexdigest in read(HERE/"lock.json").items():
        assert sha256((ROOT/path).read_bytes()).hexdigest() == hexdigest, path
    spec = read(HERE/"manifest.json")
    for sample in spec["samples"]:
        for unit in sample["sources"]:
            assert sha256((ROOT/unit["path"]).read_bytes()).hexdigest() == unit["sha256"]
    expected = {i:(contract,targets,refs) for i,contract,targets,refs in read(HERE/"reference.json")}
    baseline = read(ROOT/"misc/planning/detector-gt-coverage-r235.json")
    missing = set(baseline["uncovered_mechanism_ids"])
    cases, all_counts, target_counts, modes = [], [], [], Counter()
    for sample in spec["samples"]:
        key = sample["mechanism"]
        runtime,targets,refs = expected[key]
        data = read(HERE/"rankings"/(sample["sample"]+".json"))
        modes.update(r["mode"] for r in data["modes"])
        all_counts.extend(len(c["candidates"]) for c in data["contracts"])
        c, = [c for c in data["contracts"] if c["contract"] == runtime]
        names = [e["signature"].partition("(")[0] for e in c["entries"]]
        # The original 153 evidence at LiquidityPool.sol:148 is the ERC-4626 overload.
        if key == 7:
            targets = ["mint(uint256,address)" if n == "mint" else n for n in targets]
            names = [e["signature"] if n == "mint" else n for n,e in zip(names,c["entries"])]
        assert all(names.count(n) == 1 for n in targets+refs), (key,names)
        ranked = c["candidates"]
        target_counts.append(len(ranked))
        matches = {}
        def scores(row):
            return row["weight"],row["jaccard"],row["direct"]
        for a in targets:
            found = None
            for i,row in enumerate(ranked,1):
                pair = {names[row["i"]],names[row["j"]]}
                if a in pair and pair.intersection(refs):
                    ties = [j for j,r in enumerate(ranked,1) if scores(r)==scores(row)]
                    found = dict(rank=i, tie=[min(ties),max(ties)], b=next(iter(pair.intersection(refs))))
                    break
            matches[a] = found
        pos = [r["rank"] for r in matches.values() if r]
        cases.append(dict(id=key,contract=runtime,previously_uncovered=key in missing,
                          pairs=len(ranked),matches=matches,first=min(pos,default=None),
                          complete=max(pos) if len(pos)==len(targets) else None,
                          top2=[[names[r["i"]],names[r["j"]]] for r in ranked[:2]]))
    assert len(cases) == len(expected) == 16
    outcomes = {}
    for label,group in [("all",cases),("uncovered",[c for c in cases if c["previously_uncovered"]])]:
        outcomes[label] = {k:{metric:[c["id"] for c in group if c[metric] is not None and c[metric]<=limit]
                              for metric in ["first","complete"]}
                           for k,limit in [("top1",1),("top2",2),("unlimited",float("inf"))]}
    return dict(all_contracts=volume(all_counts),nonempty=volume([n for n in all_counts if n]),
                target_contracts=volume(target_counts),modes=dict(modes),outcomes=outcomes,cases=cases)


if __name__ == "__main__":
    result = score()
    path = HERE/"scores.json"
    if "--freeze" in sys.argv:
        with path.open("x") as out:
            json.dump(result,out,ensure_ascii=False,indent=2)
            out.write("\n")
    else:
        assert result == read(path)
    print(json.dumps({k:v for k,v in result.items() if k!="cases"},ensure_ascii=False))
    for r in result["cases"]:
        print(r["id"], r["pairs"], r["matches"], r["top2"])
