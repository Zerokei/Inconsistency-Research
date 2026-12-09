"""Score completed review receipts against an independent, frozen predicate-level adjudication."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from coverage_matrix import collect

def read(path):
    return json.loads(path.read_bytes())

def score():
    queue = read(HERE.parent / "205-all-pair-review/queue.json")
    results = read(HERE / "results.json")
    judgments = read(HERE / "judgments.json")
    raw = gzip.decompress((HERE.parent / "203-guarded-write-pair-volume/registry.json.gz").read_bytes())
    assert hashlib.sha256(raw).hexdigest() == read(HERE / "manifest.json")["registry_sha256"]
    matrix = collect(ROOT,json.loads(raw))
    baseline = {r["id"] for r in matrix["rows"] if r["hits"]}
    scope = {r["id"]: {f["case"] for f in r["items"]} for r in matrix["rows"]}
    development = set(read(HERE.parent / "203-guarded-write-pair-volume/summary.json")["development_replay"])
    rows = []
    for i,(q,r,j) in enumerate(zip(queue,results,judgments,strict=True),1):
        assert i == r["pair"] == j["pair"] and r["status"] == "completed"
        assert (j["applicability"] == "supported") == bool(j["gt"])
        if j["gt"]:
            assert set(q["cases"]) <= scope[j["gt"]]
        alarm = r["verdict"] == "confirmed"
        status = ("TP" if j["gt"] else "FP") if alarm else ("miss" if j["gt"] else "no_alarm")
        rows.append(dict(pair=i,development=bool(development.intersection(q["cases"])),
                         contract=q["contract"],a=q["a"],b=q["b"],verdict=r["verdict"],
                         gt=j["gt"],applicability=j["applicability"],status=status))
    def summary(items):
        c = Counter(x["status"] for x in items)
        roots = {x["gt"] for x in items if x["status"]=="TP"}
        possible = {x["gt"] for x in items if x["gt"]}
        return dict(pairs=len(items),verdicts=dict(Counter(x["verdict"] for x in items)),
                    tp=c["TP"],fp=c["FP"],other_tp=0,non_alarm_positive_pairs=c["miss"],
                    true_entries=len({(x["contract"],x["a"]) for x in items if x["status"]=="TP"}),
                    supported_pairs=sum(bool(x["gt"]) for x in items),reachable_gt=sorted(possible,key=int),
                    actual_gt=sorted(roots,key=int),missed_reachable_gt=sorted(possible-roots,key=int),
                    net_new=sorted(roots-baseline,key=int),false_alarm_pairs=[x["pair"] for x in items if x["status"]=="FP"])
    return dict(registry_version=matrix["registry"],registry_gt=len(scope),prior_covered=len(baseline),
                all=summary(rows),development=summary([r for r in rows if r["development"]]),
                outside=summary([r for r in rows if not r["development"]]),rows=rows)

if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--freeze", action="store_true")
    args=cli.parse_args()
    scores=score()
    path=HERE/"scores.json"
    if args.freeze:
        with path.open("x") as f:
            json.dump(scores,f,ensure_ascii=False,indent=2)
            f.write("\n")
    assert read(path)==scores
    print(scores["all"],scores["outside"])
