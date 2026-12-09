"""Run role-graph E3 on a registered project/build without case labels or entry names."""
import argparse
import gzip
import json
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "315-role-graph-regression"))
from inputs import BASE, CACHE, read, require_digest, sha
from run import one_compile
from solve import Program
from funding import AutoFunding, extract_bindings


def build_bindings(group, job, profile):
    digest = group["ast_sha256"]
    archive = CACHE / (digest + ".json.gz")
    if not archive.is_file():
        CACHE.mkdir(parents=True, exist_ok=True)
        one_compile(job, profile, None)
    raw = gzip.decompress(archive.read_bytes())
    if sha(raw) != digest:
        raise ValueError("AST fingerprint mismatch")
    return extract_bindings(json.loads(raw))


def scan(job, number):
    cache = HERE.parent / "315-role-graph-regression"
    profiles = read(BASE / "inputs.json.gz")[job]["profiles"]
    profile, = [p for p in profiles if p["number"] == number]
    rel = f"runs/{job}/{number:02}-graph.json.gz"
    require_digest(BASE/rel, read(BASE/"artifact-hashes.json")[rel])
    require_digest(cache/"ir.zip", read(cache/"cache.json")["ir_zip_sha256"])
    with zipfile.ZipFile(cache/"ir.zip") as archive:
        for group in read(BASE/rel)["groups"]:
            bindings = build_bindings(group, job, profile)
            for entry in group["entries"]:
                if not entry.get("ir"):
                    yield dict(entry=entry, status="no_ir")
                    continue
                raw = archive.read(entry["ir"])
                if sha(raw) != entry["ir"]:
                    raise ValueError("Entry IR fingerprint mismatch")
                model = AutoFunding(json.loads(raw),entry,group["state"],bindings)
                questions = [q for q in model.queries(profile["compiler"]["version"]) if q["family"] == "E3"]
                answers = []
                if questions:
                    prog = Program(model)
                    for question in questions:
                        prog.question(question)
                    _, checks, _ = prog.run()
                    answers = [dict(effect=q["effect_index"], at=q["at"], feasible=ok, gap=gap)
                               for q, (_,ok,gap) in zip(questions,checks,strict=True)]
                yield dict(entry=entry, status="evaluated", edges=dict(model.payee_edges), answers=answers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("--profile", type=int, default=1)
    args = parser.parse_args()
    for result in scan(args.project,args.profile):
        print(json.dumps(result))
