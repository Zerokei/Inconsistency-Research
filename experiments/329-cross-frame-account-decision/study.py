"""Compile, compose and solve both sides of each registered project pair."""
import gzip
from copy import deepcopy
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
PRIOR = EX / "328-instance-evidence-ablation"
sys.path[:0] = [str(ROOT / "Scanner"), str(PRIOR), str(EX / "324-scanner-authorization-graph")]
from frames import frame_links
from run_scope import materialize
from scanner.authorization.extract import Extractor
from scanner.authorization.rule import classify
from scanner.authorization.terms import path
from scanner.instance_state import load_state
from scanner.source import read_project
from compose import decisions, same_value_paths


def read(path):
    return json.loads(path.read_bytes())


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def compile_group(files, settings, compiler):
    proc = subprocess.run(["node", str(HERE / "frontend.cjs")],
                          input=json.dumps(dict(files=files, settings=settings, compiler=str(compiler))),
                          text=True, capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-2500:])
    return json.loads(proc.stdout)


def evaluate(groups, bindings, hashes):
    entries = [(r["entry"],group["state"],r.get("ir")) for group in groups for r in group["rows"]]
    links = frame_links(entries, bindings, hashes)
    models = {}
    for entry,state,ir in entries:
        if ir:
            models[entry["ir"]] = Extractor(ir,entry,state,{}, {}, None)
    receipts = []
    for link in links:
        parent,child = models[link["entry_ir"]], models[link["target_ir"]]
        for g,call,d,c,writes in decisions(parent,child,link):
            graph = deepcopy(g.export())
            row = dict(entry=parent.entry, callee=child.entry, callsite=call["at"],
                       debit=d["at"], credit=c["at"], operands=g.operands, bases=g.provenance,
                       instance=link["target"], receiver=link["member"], evidence=link["evidence"],
                       argument_roles=link["arguments"], graph=graph, **classify(graph), records=[])
            # Corroborate local accounting independently of classifying the call.
            amount_formal = child.val(d["delta"])
            amount_param = int(amount_formal[1:]) if amount_formal.startswith("A") and amount_formal[1:].isdigit() else None
            for w in writes:
                if amount_param is None:
                    continue
                actual = parent.frames[call["f"]]["args"][amount_param]
                for guards in same_value_paths(parent,w.get("delta"),actual):
                    extra = [g.predicate(parent.guards_for(w)), g.predicate(path(guards))]
                    combined = deepcopy(g.export())
                    combined["path"] = [*combined["path"],*extra]
                    answer = classify(combined)
                    if answer["feasible"]:
                        row["records"].append(dict(site=w["at"],keys=parent.keys(w),fields=[a for t,a in w["slot"]["seg"] if t=="field"],
                                                   value_path=guards, graph=combined, **answer))
            receipts.append(row)
    return dict(links=len(links), receipts=receipts)


def projects():
    prior = read(PRIOR / "results.json")
    results = {}
    for key, info in prior["measurements"].items():
        job = info["job"]
        fixture = ROOT / prior["roots"][key]["fixtures"][0]
        spec = read(fixture)
        with TemporaryDirectory() as tmp:
            w = Path(tmp)
            src,compiler = materialize(job,w,w/"cache")
            for ref in spec["evidence"].values():
                dest = src / ref["path"]
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes((fixture.parent/ref["path"]).read_bytes())
            root,files,settings,_ = read_project(src,w/"config.json")
            state = load_state(fixture,root,files,settings,str(compiler)).downstream_bindings()
            receipt = unpack(EX/"313-role-graph-project-solve/runs"/job/"01-compile.json.gz")
            groups = []
            for group in receipt["groups"]:
                selected = [dict(s,role="production" if s["path"] in group["production"] else "dependency")
                            for s in files if s["path"] in group["files"]]
                groups.append(compile_group(selected,settings,compiler))
            hashes = {s["path"]:s["sha256"] for s in files}
            results[job] = dict(sources=hashes,config=receipt["config_sha256"],compiler=receipt["compiler"],
                                entries=sum(len(g["rows"]) for g in groups), scenario=state["scenario"],
                                evidence=state["evidence"], source=evaluate(groups,{"hosts":[],"reads":[]},hashes),
                                bound=evaluate(groups,state,hashes))
    return results


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.write_text(json.dumps(projects(),indent=2,ensure_ascii=False)+"\n")
