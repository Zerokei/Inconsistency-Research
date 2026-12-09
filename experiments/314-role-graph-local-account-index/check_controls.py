"""Re-run the seven legal operations registered in the parent experiment."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from detect import BASE, HERE, NODE, Projection, Program, build_graph, read, save, sha, solve_entry
from evaluation.controls import JOBS, SPECS
from semantics import both, path


def branch_claims(folder, entry, group, version, branches, claims):
    ir = read(folder/"ir"/(entry["ir"] + ".json.gz"))
    model = Projection(ir, entry, group["state"])
    guards = []
    for source, truth in branches:
        matches = [i for i,c in enumerate(ir["conds"]) if c and c["f"] == 1 and c["k"] == "branch"
                   and c["yes"] == truth and c.get("v") and ir["values"][c["v"]]["s"] == source]
        guard, = matches
        guards.append(guard)
    questions = {(q["effect_index"],q["family"],q["kind"]):q for q in model.queries(version)}
    program = Program(model)
    for claim in claims:
        q = questions[claim["effect_index"],claim["family"],claim["kind"]]
        program.question(dict(q, assume=both(q["assume"], path(guards))))
    smt, answers, _ = program.run()
    checks = []
    for q, (_,feasible,violation) in zip(claims, answers, strict=True):
        status = ("risk" if violation == "sat" else "infeasible" if feasible == "unsat" else
                  "no_risk" if (feasible,violation) == ("sat","unsat") else "unknown")
        checks.append([q["id"],[feasible,violation],status])
    return dict(branch=branches,smt2=smt.decode(),smt_sha256=sha(smt),
                check_indices=[a[0] for a in answers],checks=checks)


def run_controls():
    frozen = read(BASE/"controls/legal-operations.json.gz")
    projects = read(BASE/"inputs.json.gz")
    outcomes = {}
    for name, root, host, method, families, branches, frame in SPECS:
        records = []
        for previous in frozen[name]["records"]:
            rel = Path(previous["receipt"])
            with TemporaryDirectory(prefix="rolegraph314-control-") as temp:
                folder = Path(temp)
                if root:
                    job, number = rel.parent.name, int(rel.name.split("-")[0])
                    assert job in JOBS[root]
                    solved = read(HERE/rel)
                    if branches:
                        profile, = (p for p in projects[job]["profiles"] if p["number"] == number)
                        compiled, graph = build_graph(job,profile,folder)
                else:
                    key = rel.name.removesuffix(".json.gz")
                    (folder/"ir").mkdir()
                    packed = subprocess.check_output([NODE, BASE/"controls/components.cjs", key, folder], timeout=300)
                    graph = json.loads(gzip.decompress(packed))
                    baseline = read(BASE/rel)
                    assert all(graph[k] == baseline[k] for k in ("input_sha256","compiler","objects"))
                    solved = {"groups":[{"entries":[solve_entry(e, g["state"], graph["compiler"], [key,1], folder)
                                          for e in g["entries"] if e["host"] == host and e["signature"].split("(")[0] == method]}
                                        for g in graph["groups"]]}
                for gi, group in enumerate(solved["groups"]):
                    for entry in group["entries"]:
                        if entry["host"] != host or entry["signature"].split("(")[0] != method:
                            continue
                        claims = [q for q in entry["claims"] if q["family"] in families and
                                  (not frame or frame in q["frames"])]
                        row = dict(receipt=str(rel),bytecode=entry["codegen"],
                                   any_entry_risk=any(q["verdict"] == "risk" for q in entry["claims"]))
                        if branches:
                            row.update(branch_claims(folder,entry,graph["groups"][gi],compiled["compiler"],branches,claims))
                        else:
                            row["checks"] = [[q["id"],q["checks"],q["verdict"]] for q in claims]
                        records.append(row)
        states = {q[2] for row in records for q in row["checks"]}
        assert states, name
        result = ("risk" if "risk" in states else "no_risk" if "no_risk" in states and
                  "unknown" not in states else "unmeasured")
        outcomes[name] = dict(result=result,records=records)
    return outcomes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = run_controls()
    save(args.output,results)
    for key, result in results.items():
        print(key,result["result"])
