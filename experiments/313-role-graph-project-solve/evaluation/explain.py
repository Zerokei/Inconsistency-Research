"""Describe a saved obligation using the same neutral IR and compiler declarations."""
import argparse
import sys
from pathlib import Path

D = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(D))
from corpus import canonical, read, sha, source_bytes
from run import CACHE
from semantics import Projection


def explanation(job, number, identifier):
    prof = next(x for x in read(D / "inputs.json.gz")[job]["profiles"] if x["number"] == number)
    directory = D / "runs" / job
    graphs = read(directory / f"{number:02}-graph.json.gz")["groups"]
    answers = read(directory / f"{number:02}-solve.json.gz")["groups"]
    for group, ans in zip(graphs, answers, strict=True):
        for e, a in zip(group["entries"], ans["entries"], strict=True):
            hit = next((q for q in a["claims"] if q["id"] == identifier), None)
            if hit is None:
                continue
            data = read(CACHE / "ir" / (e["ir"] + ".json.gz"))
            s = Projection(data, e, group["state"])
            question = next(q for q in s.queries(prof["compiler"]["version"]) if
                (q["family"], q["kind"], q["effect_index"]) == (hit["family"], hit["kind"], hit["effect_index"]))
            assert sha(canonical([question["assume"], question["allowed"], question["varied"]])) == hit["formula_sha256"]
            seen = set()
            def guards(f):
                if f[0] == "g":
                    i = f[1]
                    if i not in seen:
                        seen.add(i)
                        yield i
                        yield from guards(s.guards[i])
                elif f[0] in ("and", "or", "not"):
                    for child in f[1:]:
                        yield from guards(child)
            facts = []
            for i in guards(question["assume"]):
                condition = data["conds"][i]
                facts.append((i, s.guards[i], (condition.get("at") or [])[:3]))
            file, start, end, *_ = hit["at"]
            source = next(x for x in prof["sources"] if x["path"] == file)
            lines = source_bytes(source["sha256"]).decode().splitlines()
            return {"entry": e, "question": question, "checks": hit["checks"], "roles": a["roles"],
                    "path": facts, "source_sha256": source["sha256"], "source": lines[start-1:end]}
    raise KeyError(identifier)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job"); p.add_argument("profile",type=int); p.add_argument("id")
    args=p.parse_args()
    import json
    print(json.dumps(explanation(args.job, args.profile, args.id),ensure_ascii=False,indent=1))
