"""Prepare fixed control IR and evaluate the previously registered legal branches."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from inputs import BASE, HERE, read, save, sha
from evaluation.controls import SPECS
from run import NODE
from semantics import both, path


def prepare(output):
    output.mkdir(parents=True,exist_ok=True)
    fixture = json.loads(subprocess.check_output([NODE,HERE/"fixture.cjs"]))
    save(output/"fixture-ir.json.gz",fixture)
    controls = read(BASE/"controls/legal-operations.json.gz")
    refs = {}
    for name,root,host,method,families,branches,frame in SPECS:
        prior, = controls[name]["records"]
        rel = Path(prior["receipt"])
        if root:
            job,number = rel.parent.name,int(rel.name[:2])
            graph = read(BASE/rel.with_name(f"{number:02}-graph.json.gz"))
            key, = [[job,number,gi,ei] for gi,g in enumerate(graph["groups"]) for ei,e in enumerate(g["entries"])
                    if e["host"] == host and e["signature"].split("(")[0] == method]
            ref = dict(key=key)
        else:
            job = rel.name.removesuffix(".json.gz")
            with TemporaryDirectory() as temp:
                folder = Path(temp)
                (folder/"ir").mkdir()
                graph = json.loads(gzip.decompress(subprocess.check_output([NODE,BASE/"controls/components.cjs",job,folder])))
                base = read(BASE/rel)
                assert all(graph[k] == base[k] for k in ("input_sha256","objects","compiler"))
                (e,state), = [(e,g["state"]) for g in graph["groups"] for e in g["entries"]
                               if e["host"] == host and e["signature"].split("(")[0] == method]
                raw = gzip.decompress((folder/"ir"/(e["ir"]+".json.gz")).read_bytes())
                assert sha(raw) == e["ir"] and e["codegen"]
                ref = dict(component=dict(entry=e,state=state,raw=raw.decode(),compiler=graph["compiler"],job=job))
        refs[name] = dict(**ref,families=sorted(families),branches=branches,frame=frame)
    save(output/"legacy-inputs.json.gz",refs)


def select_questions(questions, ir, spec):
    chosen = [q for q in questions if q["family"] in spec["families"] and
              (not spec["frame"] or spec["frame"] in q["frames"])]
    if not spec["branches"]:
        return chosen
    ids = []
    for source,truth in spec["branches"]:
        i, = (i for i,c in enumerate(ir["conds"]) if c and c.get("v") and c["f"] == 1 and c["k"] == "branch"
              and c["yes"] == truth and ir["values"][c["v"]]["s"] == source)
        ids.append(i)
    return [dict(q,assume=both(q["assume"],path(ids))) for q in chosen]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    prepare(p.parse_args().output)
