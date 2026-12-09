"""Compile, project and solve the locked audit corpus with the local account rule."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from local_accounts import BASE, Projection
from corpus import canonical, read, save, sha, source_bytes
from run import NODE, import_graph
from solve import Program, SOLVER

HERE = Path(__file__).resolve().parent


def build_graph(job, profile, folder):
    number = profile["number"]
    directory = BASE / "runs" / job
    sources = [{"path":s["path"], "text":source_bytes(s["sha256"]).decode()} for s in profile["sources"]]
    imports = {k:sorted(v) for k,v in import_graph(sources, profile["settings"]).items()}
    compiled = json.loads(subprocess.check_output(
        [NODE, "--stack-size=4096", BASE/"compile.cjs", job, str(number), folder],
        input=json.dumps(imports).encode(), timeout=1500))
    expected = read(directory / f"{number:02}-compile.json.gz")
    expected.pop("input_sha256")
    if compiled != expected:
        raise ValueError(f"{job}/{number}: compiler output differs from the locked baseline")
    packed = subprocess.check_output([NODE, "--stack-size=4096", "--max-old-space-size=4800", BASE/"graph.cjs",
                                      job, str(number), folder], timeout=1200)
    graph = json.loads(gzip.decompress(packed))
    expected = read(directory / f"{number:02}-graph.json.gz")
    expected.pop("input_sha256")
    if graph != expected:
        raise ValueError(f"{job}/{number}: graph or entry IR differs from the locked baseline")
    return compiled, graph


def solve_entry(entry, state, compiler, job_id, folder):
    result = dict(entry, checks=0, claims=[])
    if "ir" not in entry:
        return result
    raw = gzip.decompress((folder/"ir"/(entry["ir"]+".json.gz")).read_bytes())
    if sha(raw) != entry["ir"]:
        raise ValueError("IR fingerprint mismatch")
    model = Projection(json.loads(raw), entry, state)
    questions = model.queries(compiler)
    result["limits"] = model.ir["unknown"]
    if not questions:
        return result
    program = Program(model)
    for question in questions:
        program.question(question)
    smt, answers, result["checks"] = program.run()
    result.update(smt2=smt.decode(), smt_sha256=sha(smt))
    names = dict((*model.inputs.values(), *model.rs.values()))
    used = set()
    for question, (indices, feasible, violation) in zip(questions, answers, strict=True):
        q = {k:question[k] for k in ("effect_index","family","kind","at","frames","operands","basis")}
        operation = [job_id, entry["host_file"], entry["host"], entry["signature"], entry["ir"],
                     q["effect_index"], q["family"], q["kind"]]
        q["id"] = sha(canonical(operation))[:24]
        q["formula_sha256"] = sha(canonical([question["assume"],question["allowed"],question["varied"]]))
        q["checks"] = [feasible, violation]
        q["check_indices"] = indices
        q["verdict"] = ("risk" if violation == "sat" else "infeasible" if feasible == "unsat" else
                        "no_risk" if (feasible, violation) == ("sat", "unsat") else "unknown")
        pair = model.transfers.get(q["effect_index"])
        if pair and q["kind"] in ("ledger_debit", "ledger_credit"):
            q.update(account_pair=pair, allowed=question["allowed"])
            used.update(name for name, _ in model.inputs.values())
            used.update(re.findall(r"(?<![\w$])R\d+\b", str(pair)))
        used.update(re.findall(r"(?<![\w$])[AR]\d+\b", str(q["operands"])))
        result["claims"].append(q)
    result["roles"] = {k:v for k,v in names.items() if k in used}
    return result


def run_profile(job, profile, output):
    number = profile["number"]
    with TemporaryDirectory(prefix="rolegraph314-") as temp:
        folder = Path(temp)
        compiled, graph = build_graph(job, profile, folder)
        receipt = {"job":job, "profile":number, "config_sha256":profile["config_sha256"],
                   "compiler_sha256":compiled["compiler_sha256"], "compile_sha256":sha(canonical(compiled)),
                   "graph_sha256":sha(canonical(graph)), "uncompiled":graph["uncompiled"], "groups":[]}
        for group in graph["groups"]:
            entries = [solve_entry(e, group.get("state", {}), compiled["compiler"], [job, number], folder)
                       for e in group["entries"]]
            receipt["groups"].append({"ast_sha256":group["ast_sha256"], "entries":entries})
        save(output/job/f"{number:02}-solve.json.gz", receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", nargs="+")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path, default=HERE/"runs")
    args = parser.parse_args()
    lock = read(HERE/"manifest.json")
    source_list = BASE/"inputs.json.gz"
    if sha(source_list.read_bytes()) != lock["neutral_input_sha256"]:
        raise ValueError("Unexpected source manifest")
    if subprocess.check_output([SOLVER, "-version"], text=True).strip() != read(BASE/"manifest.json")["runtime"]["z3"]:
        raise ValueError("Unexpected Z3 version")
    corpus = read(source_list)
    jobs = args.jobs or list(corpus)
    if not set(jobs) <= corpus.keys() or len(set(jobs)) != len(jobs):
        parser.error("select distinct scenarios from the closed corpus")
    with ThreadPoolExecutor(args.workers) as pool:
        work = {pool.submit(run_profile, job, profile, args.output):(job,profile["number"])
                for job in jobs for profile in corpus[job]["profiles"]}
        for n, task in enumerate(as_completed(work), 1):
            task.result()
            if n % 10 == 0 or n == len(work):
                print(f"{n}/{len(work)} compiler profiles solved", flush=True)


if __name__ == "__main__":
    main()
