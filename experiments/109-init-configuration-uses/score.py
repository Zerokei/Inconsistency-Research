"""Score the completed replay using individually reviewed, answer-bound root labels."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BASE = EXP / "107-init-evidence-full-retest"
OLD = EXP / "99-initialization-audit"


def read(path):
    return json.loads(path.read_bytes())


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def evaluate():
    base = read(BASE / "matrix.json")
    prior = {x["task"]: x for x in base}
    roots = {tuple((m["case_id"], m["finding_id"])): m["mechanism"]
             for m in read(EXP.parent / "misc/planning/initialization-core-scope.json")["members"]}
    oracle = {r["task"]: r["candidate_refs"] for r in read(OLD / "matrix.json")}
    sites = {s["taskKey"]: s for e in read(OLD / "syntax-fix/entries.json") for s in e["instances"]}
    reviews = read(HERE / "root-review.json")
    actual = read(HERE / "results.json")
    packets = read(HERE / "inputs.json")
    assert {r["task"] for r in actual} == prior.keys() == sites.keys()
    assert {r["task"] for r in actual if r["final"] == "retain"} == reviews.keys()
    hits, fps, matrix = set(), set(), []
    for verdict in actual:
        k = verdict["task"]
        b = prior[k]
        r = dict(index=b["index"], task=k, entry=b["entry"], previous=b["final"],
                 final=verdict["final"], findings=[], unmatched=[])
        if k in reviews:
            rv = reviews[k]
            assert rv["reason_sha256"] == digest(verdict["reason"])
            tag, root = rv["tag"], rv["root"]
            r.update(tag=tag, root=root, note=rv["note"])
            if tag == "match":
                pairs = {tuple(x) for x in oracle[k]}
                assert pairs and all(roots[x] == int(root) for x in pairs)
                hits.update(pairs)
                r["findings"] = sorted(pairs)
            elif tag == "duplicate":
                pass
            else:
                assert tag == "fp"
                claims = {(Path(p).parts[2], root) for p in sites[k]["paths"]}
                fps.update(claims)
                r["unmatched"] = sorted(claims)
        r["slots"] = len(packets[k]["source_evidence"]["configuration_writes"])
        matrix.append(r)
    calls = [read(p) for p in (HERE / "receipts").glob("*.json") if not p.name.endswith(".dns.json")]
    assert len(calls) == len(actual) + sum(x["routed"] for x in actual)
    assert all(x["status"] == "completed" for x in calls)
    baseline = read(BASE / "scores.json")["107"]["first_auth"]
    old_fps = set(map(tuple,baseline["unmatched"]))
    old_hits = set(roots) - set(map(tuple,baseline["missing"]))
    score = dict(tp=len(hits), fp=len(fps), fn=len(roots)-len(hits),
                 precision=len(hits)/(len(hits)+len(fps)),recall=len(hits)/len(roots),
                 mechanisms=len({roots[h] for h in hits}), gained=sorted(hits-old_hits),
                 lost=sorted(old_hits-hits), added_fp=sorted(fps-old_fps), removed_fp=sorted(old_fps-fps),
                 verdicts=dict(Counter(x["final"] for x in actual)),
                 historical=dict(Counter(x["historical"] for x in actual)),calls=len(calls),
                 usage={k:sum(c["response"]["usage"][k] for c in calls)
                        for k in ("input_tokens","output_tokens","total_tokens")})
    return matrix, score


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true")
    for_save = ap.parse_args().save
    for name,value in zip(("matrix.json","scores.json"), evaluate()):
        dest = HERE/name
        if for_save and not dest.exists():
            dest.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n")
        assert read(dest) == json.loads(json.dumps(value))
