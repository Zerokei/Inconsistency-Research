"""Read-only verification of the 31-root scope review and 191 alert projection."""
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "183-business-config-corpus"
RUN = HERE.parent / "191-business-config-transfer-corpus"


def read(path):
    return json.loads(path.read_bytes())


def sha(content):
    return hashlib.sha256(content).hexdigest()


def project():
    manifest = read(HERE / "manifest.json")
    for path, digest in manifest["inputs_sha256"].items():
        assert sha((HERE / path).read_bytes()) == digest, path
    run = read(RUN / "manifest.json")
    registry = gzip.decompress((RUN / run["registry_snapshot"]).read_bytes())
    assert sha(registry) == run["registry_sha256"] and json.loads(registry)["registry_version"] == 237
    registry_roots = {r["id"]:r for r in read(BASE / "baseline.json")}
    former = {r["id"] for group in ("first", "middle", "last")
              for r in read(BASE / f"gt-{group}.json") if r["target"]}
    former -= read(HERE.parent / "189-business-config-smt-corpus/scope-review.json")["outside_current"].keys()
    units = {r["path"]:r["sha"] for r in read(BASE / "units.json")}
    records = read(HERE / "scope.json")
    scope = {r["root"]:r["scope"] for r in records}
    assert set(scope) == former and len(records) == len(scope) == 31
    for r in records:
        assert r["scope"] in ("in", "out", "pending") and r["sources"]
        assert r["registered"] == [{k:i[k] for k in ("case", "finding")}
                                    for i in registry_roots[r["root"]]["items"]]
        for s in r["sources"]:
            raw = (ROOT / s["path"]).read_bytes()
            assert sha(raw) == s["sha256"] == units[s["path"]]
            lines = raw.decode().splitlines()
            assert s["lines"] and all(lines[int(n)-1].strip() == code for n,code in s["lines"].items())

    old = read(RUN / "scores.json")["groups"]["all"]
    old_hits, old_fn = set(old["family_hits"]), set(old["misses"])
    assert old_hits.isdisjoint(old_fn) and old_hits | old_fn == former
    final = read(RUN / "taint/evaluated.json")
    previous = read(RUN / "adjudications.json")
    reviews = read(HERE / "alert-review.json")
    assert set(reviews) == set(previous) == {k for k,r in final.items() if r.get("verdict") == "confirmed"}
    groups = defaultdict(set)
    for k, r in reviews.items():
        old_review = previous[k]
        assert (r["root"], r["old"], r["entry"]) == (
            old_review["root"], old_review["category"], old_review["instance"]+"."+old_review["entry"])
        assert r["receipt_sha256"] == final[k]["receipt_sha256"] == sha((RUN / "taint/receipts" / f"{k}-taint.json").read_bytes())
        if r["narrow"] == "TP":
            assert scope.get(r["root"]) == "in", k
        groups[r["narrow"]].add(r["root"])
    target = {k for k,v in scope.items() if v == "in"}
    hits = groups["TP"]
    fp = groups["FP"]
    assert not (hits & groups["Other_TP"])
    return dict(registry_version=237, candidate_universe=len(scope), scope_counts=dict(Counter(scope.values())),
                old_TP_to_scope=dict(Counter(scope[k] for k in old_hits)),
                old_FN_to_scope=dict(Counter(scope[k] for k in old_fn)),
                target_roots=[k for k in scope if k in target], excluded_roots=[k for k in scope if scope[k]=="out"],
                FN_roots=[k for k in scope if k in target-hits],
                TP=len(hits), FN=len(target-hits), FP=len(fp), Other_TP=len(groups["Other_TP"]),
                external=len(groups["external"]), pending=len(groups["pending"]),
                recall=len(hits)/len(target), precision=len(hits)/(len(hits)+len(fp)),
                confirmed_entry_counts=dict(Counter(r["narrow"] for r in reviews.values())))


if __name__ == "__main__":
    scores = project()
    assert scores == read(HERE / "scores.json")
    print(f'{scores["TP"]} TP, {scores["FN"]} FN, {scores["FP"]} FP, {scores["Other_TP"]} Other_TP')
