"""Read-only verification of the frozen corpus, compiled source identity, scores and SMT transcripts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import subprocess
import sys

from corpus import HERE, ROOT, canonical, read, sha, source_bytes
from solve import SOLVER
sys.path.insert(0,str(HERE/"evaluation"))
from score import tally, matrix


def replay(entry):
    code = entry["smt2"].encode()
    assert sha(code) == entry["smt_sha256"]
    out = subprocess.run([SOLVER,"-in","-smt2"],input=code,check=True,capture_output=True,timeout=300)
    states = out.stdout.decode().splitlines()
    assert len(states) == entry["checks"]
    for q in entry["claims"]:
        assert [states[i] for i in q["check_indices"]] == q["checks"], q["id"]
    return len(states)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--replay",action="store_true")
    args=p.parse_args()
    manifest=read(HERE/"manifest.json")
    assert sha((ROOT/manifest["cohort"]).read_bytes()) == manifest["cohort_sha256"]
    assert sha(gzip.decompress((ROOT/manifest["registry_snapshot"]).read_bytes())) == manifest["registry_sha256"]
    for name,h in manifest["dependencies"].items():
        assert sha((ROOT/name).read_bytes()) == h, name
    for name,h in read(HERE/"artifact-hashes.json").items():
        assert sha((HERE/name).read_bytes()) == h, name
    cp=read(HERE/"checkpoint.json")
    for name,h in cp["sha256"].items():
        assert sha((HERE/name).read_bytes()) == h, name
    builds=read(HERE/"inputs.json.gz")
    source_ids=set(); compilers={}
    for sc in builds.values():
        for pf in sc["profiles"]:
            source_ids.update(s["sha256"] for s in pf["sources"])
            compilers[pf["compiler"]["path"]]=pf["compiler"]["sha256"]
    for h in source_ids:
        source_bytes(h)
    for f,h in compilers.items():
        assert sha((ROOT/f).read_bytes()) == h, f
    summary,roots=tally()
    assert summary == read(HERE/"results.json") and roots == read(HERE/"evaluation/roots.json")
    assert matrix(roots) == (HERE/"MATRIX.md").read_text()
    programs=[];controls=[]
    for job,sc in builds.items():
        for pf in sc["profiles"]:
            n=pf["number"]
            directory=HERE/"runs"/job
            files={s:directory/f"{n:02}-{s}.json.gz" for s in ("compile","graph","solve")}
            a,b,c=[read(f) for f in files.values()]
            dep=None
            for stage,receipt,scripts in [("compile",a,["compile.cjs"]),("graph",b,["frontend.cjs","graph.cjs","effects.cjs"]),
                                           ("solve",c,["solve.py","semantics.py"])]:
                expected=sha(canonical([pf,[sha((HERE/s).read_bytes()) for s in scripts],dep]))
                assert expected==receipt["input_sha256"], (job,n,stage)
                dep=sha(files[stage].read_bytes())
            assert pf["compiler"]["sha256"]==a["compiler_sha256"] and pf["config_sha256"]==a["config_sha256"]
            for cg,gg,sg in zip(a["groups"],b["groups"],c["groups"],strict=True):
                assert cg["ast_sha256"]==gg["ast_sha256"]==sg["ast_sha256"]
                for e,s in zip(gg["entries"],sg["entries"],strict=True):
                    assert all(s[k]==v for k,v in e.items())
                    if s["checks"]:
                        programs.append(s)
    for spec in read(HERE/"controls/inputs.json"):
        for s in spec.get("sources",[]):
            assert sha((ROOT/s["source_path"]).read_bytes()) == s["sha256"]
        saved=read(HERE/"controls"/(spec["key"]+".json.gz"))
        controls.extend(e for g in saved["groups"] for e in g["entries"] if e["checks"])
    for c in read(HERE/"controls/legal-operations.json.gz").values():
        for row in c["records"]:
            if "smt2" in row:
                controls.append(dict(smt2=row["smt2"],smt_sha256=row["smt_sha256"],checks=row["smt2"].count("(check-sat)"),
                    claims=[dict(id=q[0],checks=q[1],check_indices=idx) for q,idx in zip(row["checks"],row["check_indices"],strict=True)]))
    for row in programs+controls:
        assert sha(row["smt2"].encode())==row["smt_sha256"]
    if args.replay:
        assert subprocess.check_output([SOLVER,"-version"],text=True).strip()==manifest["runtime"]["z3"]
        with ThreadPoolExecutor(6) as pool:
            core=sum(pool.map(replay,programs))
            extra=sum(pool.map(replay,controls))
        assert core==summary["counts"]["distinct_checks_within_entries"]
        print(f"Replayed {core} corpus and {extra} supplementary check-sat answers.")
    print(f"Verified {len(builds)} scenarios, {len(compilers)} compilers, {len(source_ids)} distinct source hashes, "
          f"{len(roots)} roots, {sum(r['strict'] for r in roots.values())} strict matches.")


if __name__=="__main__":
    main()
