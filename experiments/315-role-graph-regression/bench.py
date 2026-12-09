"""Run an offline regression from pinned compiler IR, using fresh projection and Z3 answers."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from inputs import BASE, HERE, PARENT, ROOT, canonical, profiles, read, require_digest, sha
from local_accounts import Projection
from semantics import Projection as OriginalProjection
from solve import Program, SOLVER
from supplements import select_questions


def solve(raw, entry, state, compiler, job_profile, cls, spec=None):
    if raw is None:
        return dict(claims=[],checks=0,smt_sha256=None)
    if sha(raw) != entry["ir"]:
        raise ValueError(f"IR fingerprint mismatch in {entry['signature']}")
    ir = json.loads(raw)
    model = cls(ir,entry,state)
    questions = model.queries(compiler)
    if spec is not None:
        questions = select_questions(questions,ir,spec)
    if not questions:
        return dict(claims=[],checks=0,smt_sha256=None)
    program = Program(model)
    for q in questions:
        program.question(q)
    smt,answers,checks = program.run()
    claims = []
    for q,(indices,success,gap) in zip(questions,answers,strict=True):
        claim = {k:q[k] for k in ("effect_index","family","kind","at","frames","operands","basis")}
        op = [job_profile,entry["host_file"],entry["host"],entry["signature"],entry["ir"],
              q["effect_index"],q["family"],q["kind"]]
        verdict = ("risk" if gap == "sat" else "infeasible" if success == "unsat" else
                   "no_risk" if (success,gap) == ("sat","unsat") else "unknown")
        claim.update(id=sha(canonical(op))[:24],formula_sha256=sha(canonical([q["assume"],q["allowed"],q["varied"]])),
                     check_indices=indices,checks=[success,gap],verdict=verdict)
        pair = getattr(model,"transfers",{}).get(q["effect_index"])
        if pair and q["kind"] in ("ledger_debit","ledger_credit"):
            claim.update(account_pair=pair,allowed=json.loads(canonical(q["allowed"])))
        claims.append(claim)
    return dict(claims=claims,checks=checks,smt_sha256=sha(smt))


def implementation(rule):
    if rule == "314":
        return Projection
    if rule == "313":
        return OriginalProjection
    path = Path(rule).resolve()
    spec = importlib.util.spec_from_file_location("candidate_projection",path)
    if spec is None or spec.loader is None:
        raise ValueError(f"Cannot load projection from {path}")
    sys.path.insert(0,str(path.parent))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.Projection


def assessments(record, index, at):
    matches = [q for q in record["claims"] if q["kind"] == "ledger_debit" and q["effect_index"] == index]
    if not matches:
        return dict(status="no_obligation",pair=False)
    q, = matches
    assert q["at"] == at
    return dict(status=q["verdict"],id=q["id"],pair="account_pair" in q,
                holder=q["operands"]["holder"],checks=q["checks"],formula_sha256=q["formula_sha256"])


def fixture_controls(cls):
    pack = read(HERE/"fixture-ir.json.gz")
    cases = {}
    for row in pack["rows"]:
        entry,raw = row["entry"],row["rawIR"].encode()
        method = entry["signature"].split("(")[0]
        if method in ("fund","authorize"):
            continue
        assert entry["codegen"]
        debit, = [e for e in json.loads(raw)["effects"] if e.get("op") == "subtract" and
                  e.get("slot",{}).get("name") in ("units","ownerUnits")]
        result = solve(raw,entry,pack["state"],pack["compiler"],["SafeLedger",1],cls)
        cases[method] = dict(**assessments(result,debit["i"],debit["at"]),line=debit["at"][1])
    return cases


def check_positive(rows, positive):
    outcomes = {}
    for root,ref in positive["roots"].items():
        verified = []
        changed = False
        for op in ref["evidence_ids"]:
            target = positive["evidence"][op]
            key = tuple(target["key"])
            if key not in rows:
                continue
            for q in rows[key]["claims"]:
                if q["id"] != op or q["checks"] != ["sat","sat"] or q["verdict"] != "risk":
                    continue
                if rows[key]["smt_sha256"] == target["entry_smt_sha256"] and all(
                        q[k] == target[k] for k in ("family","operands","at","formula_sha256")):
                    verified.append(target["codegen"])
                else:
                    changed = True
        if any(verified):
            status = "strict"
        elif verified:
            status = "typed"
        elif changed:
            status = "review_changed_evidence"
        else:
            status = "no_matching_witness"
        outcomes[root] = status
    return outcomes


def compare_frozen(rows, version, profile_keys, exact, all_entries):
    parent = PARENT if version == "314" else BASE
    hashes = read(parent/("receipt-hashes.json" if version == "314" else "artifact-hashes.json"))
    changes = {"added":[],"removed":[],"changed_risk_evidence":[],"changed_entry_programs":[]}
    present = defaultdict(set)
    if all_entries:
        for key in rows:
            present[key[:2]].add(key)
    for job,n in sorted(profile_keys):
        rel = f"runs/{job}/{n:02}-solve.json.gz"
        require_digest(parent/rel,hashes[rel])
        saved = read(parent/rel)
        if all_entries:
            expected_keys = {(job,n,gi,ei) for gi,g in enumerate(saved["groups"]) for ei in range(len(g["entries"]))}
            assert expected_keys == present[job,n], (job,n)
        for gi,g in enumerate(saved["groups"]):
            for ei,entry in enumerate(g["entries"]):
                key = job,n,gi,ei
                if key not in rows:
                    continue
                expected = {k:entry.get(k) for k in ("claims","checks","smt_sha256")}
                if exact and expected != rows[key]:
                    raise ValueError(f"Frozen {version} differs at {job}/{n}/{entry['host']}/{entry['signature']}")
                if expected["smt_sha256"] != rows[key]["smt_sha256"]:
                    changes["changed_entry_programs"].append(dict(job=job,profile=n,host=entry["host"],signature=entry["signature"]))
                old,new = ({q["id"]:q for q in record["claims"] if q["verdict"] == "risk"}
                           for record in (expected,rows[key]))
                for label,ids in (("added",new.keys()-old.keys()),("removed",old.keys()-new.keys()),
                                  ("changed_risk_evidence",[i for i in old.keys() & new.keys() if
                                   any(new[i][k] != old[i][k] for k in ("operands","formula_sha256","basis"))])):
                    for i in sorted(ids):
                        changes[label].append(dict(id=i,job=job,profile=n,host=entry["host"],signature=entry["signature"],
                                                   at=(new.get(i) or old[i])["at"]))
    return changes


def run(mode="quick",rule="314",workers=4,jobs=(),parity=False,compare_to="314"):
    if workers < 1 or mode not in ("quick","all"):
        raise ValueError("Choose a positive worker count and a known panel")
    start = time.perf_counter()
    lock = read(HERE/"manifest.json")
    for name,digest in lock["verified_inputs"].items():
        require_digest(HERE/name,digest)
    for name,digest in lock["parent_checksums"].items():
        require_digest(ROOT/name,digest)
    require_digest(HERE/"SafeLedger.sol",lock["fixture_source_sha256"])
    require_digest(HERE/"legal-sources.json",lock["production_negative_reference_sha256"])
    cache = read(HERE/"cache.json")
    require_digest(HERE/"ir.zip",cache["ir_zip_sha256"])
    version = subprocess.check_output([SOLVER,"-version"],text=True).strip()
    if version != read(BASE/"manifest.json")["runtime"]["z3"]:
        raise ValueError("Unexpected Z3 version")
    legal = read(HERE/"legal-sources.json")
    positives = read(HERE/"positive-reference.json")
    legacy = read(HERE/"legacy-inputs.json.gz") if not jobs else {}
    shape = {tuple(x) for x in cache["shape_entries"]}
    mandatory = shape | {tuple(r["key"]) for r in positives["evidence"].values()}
    mandatory.update(tuple(s["key"]) for s in legacy.values() if "key" in s)
    by_entry = {(r["job"],r["profile"],r["host_file"],r["host"],r["signature"]):r for r in legal}
    selected, controls, known_jobs, scope = [],{},set(),set()
    for job,p,graph in profiles():
        known_jobs.add(job)
        if jobs and job not in jobs:
            continue
        scope.add((job,p["number"]))
        for gi,g in enumerate(graph["groups"]):
            for ei,e in enumerate(g["entries"]):
                k = job,p["number"],gi,ei
                r = by_entry.get((job,p["number"],e["host_file"],e["host"],e["signature"]))
                if r:
                    assert r["ir"] == e["ir"] and e["codegen"]
                    controls[k] = r
                if mode == "all" or k in mandatory or r:
                    selected.append((k,e,g.get("state",{}),p["compiler"]["version"]))
    if set(jobs)-known_jobs or (not jobs and len(controls) != len(legal)):
        raise ValueError("Unresolved scenario or negative control")
    cls = implementation(rule)
    with zipfile.ZipFile(HERE/"ir.zip") as archive, ThreadPoolExecutor(workers) as pool:
        def worker(item):
            k,e,state,compiler = item
            raw = archive.read(e["ir"]) if e.get("ir") else None
            return k,solve(raw,e,state,compiler,list(k[:2]),cls)
        rows = dict(pool.map(worker,selected))
        supplemental = {}
        selected_by_key = {item[0]:item[1:] for item in selected}
        for name,spec in legacy.items():
            if "component" in spec:
                c = spec["component"]
                record = solve(c["raw"].encode(),c["entry"],c["state"],c["compiler"],[c["job"],1],cls,spec)
            else:
                k = tuple(spec["key"])
                e,state,compiler = selected_by_key[k]
                record = solve(archive.read(e["ir"]),e,state,compiler,list(k[:2]),cls,spec)
            flags = {q["verdict"] for q in record["claims"]}
            status = "risk" if "risk" in flags else "no_risk" if "no_risk" in flags and "unknown" not in flags else "unmeasured"
            supplemental[name] = dict(status=status,checks=[[q["id"],q["checks"],q["verdict"]] for q in record["claims"]])
    ran = time.perf_counter()
    checked_profiles = scope if mode == "all" else {k[:2] for k in rows}
    if parity and rule not in ("313","314"):
        raise ValueError("Parity requires a frozen version")
    changes = compare_frozen(rows,compare_to,checked_profiles,parity and rule == compare_to,mode == "all")
    if parity and rule != compare_to:
        compare_frozen(rows,rule,checked_profiles,True,mode == "all")
    if parity and supplemental:
        saved = read(BASE/"controls/legal-operations.json.gz")
        for k,row in supplemental.items():
            assert row["status"] == saved[k]["result"] and row["checks"] == saved[k]["records"][0]["checks"]
    real = {}
    for k,r in controls.items():
        label = "/".join((r["job"],r["host"],r["signature"]))
        real[label] = assessments(rows[k],r["effect_index"],r["at"])
    fixture = fixture_controls(cls) if not jobs else {}
    targets = check_positive(rows,positives) if not jobs else {}
    metrics = dict(mode=mode,rule=rule,workers=workers,compared_to=compare_to,scenarios=len({k[0] for k in checked_profiles}),
                   profiles=len(checked_profiles),scenarios_with_selected_entries=len({k[0] for k in rows}),entries=len(rows),
                   shape_entries=len(shape & rows.keys()),checks=sum(r["checks"] for r in rows.values()),
                   obligations=sum(len(r["claims"]) for r in rows.values()),parity=parity,
                   project_seconds=round(ran-start,4),total_seconds=round(time.perf_counter()-start,4))
    return dict(metrics=metrics,production=real,fixture=fixture,legacy=supplemental,positive=targets,raw_risk_changes=changes)


def totals(panel):
    return dict(Counter(r["status"] for r in panel.values()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("quick","all"),nargs="?",default="quick")
    p.add_argument("--rule",default="314",help="313, 314, or a local Python file exporting Projection")
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--jobs",nargs="+",default=[])
    p.add_argument("--parity",action="store_true",help="compare all queries and solver programs with the frozen full run")
    p.add_argument("--compare-to",choices=("313","314"),default="314")
    p.add_argument("--output",type=Path)
    a = p.parse_args()
    if a.output and a.output.resolve().parent == HERE and a.output.name in read(HERE/"checkpoint.json").get("sha256",{}):
        p.error("This file is a frozen reference. Choose a separate output path for this run.")
    result = run(a.mode,a.rule,a.workers,a.jobs,a.parity,a.compare_to)
    baseline = HERE/(a.compare_to+"-quick.json")
    previous = read(baseline) if baseline.is_file() else None
    if a.output:
        a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result["metrics"]))
    print("Production",totals(result["production"]),"Fixtures",totals(result["fixture"]),
          "Legacy",totals(result["legacy"]),"Positive controls",dict(Counter(result["positive"].values())))
    print("Raw risk changes",{k:len(v) for k,v in result["raw_risk_changes"].items()})
    if previous and not a.jobs:
        for group in ("production","fixture","legacy"):
            new_fp = [name for name,r in result[group].items() if r["status"] == "risk" and previous[group][name]["status"] != "risk"]
            lost = [name for name,r in result[group].items() if r["status"] not in ("risk","no_risk") and previous[group][name]["status"] in ("risk","no_risk")]
            resolved = [name for name,r in result[group].items() if r["status"] == "no_risk" and previous[group][name]["status"] == "risk"]
            print(group,"new FP",new_fp,"resolved FP",resolved,"lost measurement",lost)
        print("Changed positive controls",[k for k,v in result["positive"].items() if previous["positive"][k] != v])
