"""Run the frozen holder branch on the complete registry, preserving per-input failures."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
import subprocess

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
V1 = EXP/"235-a-first-pair-corpus"
A = EXP/"236-holder-policy-a"
B = EXP/"237-holder-policy-pairs"
COHORT = EXP/"203-guarded-write-pair-volume"
base = run_path(str(A/"run.py"))
volume = run_path(str(COHORT/"run.py"))
read = base["read"]
digest = base["digest"]
checked = base["checked"]


def archive(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def persist(path, obj):
    data = (json.dumps(obj,ensure_ascii=False,separators=(",",":"))+"\n").encode()
    if path.suffix == ".gz":
        data = gzip.compress(data,mtime=0)
    if path.exists():
        assert path.read_bytes() == data, path
    else:
        with path.open("xb") as stream:
            stream.write(data)


def units(batch):
    assert digest(volume["serialized"](batch["units"])) == batch["key"]
    sources = []
    for spec, origin in zip(batch["units"],batch["origins"],strict=True):
        raw = (ROOT/origin).read_bytes()
        volume["validate"](spec,raw)
        sources.append({**{k:spec[k] for k in ("unit","path","target_scope")},"text":raw.decode()})
    return sources


def setup():
    source = read(COHORT/"manifest.json")
    for path, sha in (read(A/"manifest.json")["code_sha256"] | read(B/"manifest.json")["code_sha256"]).items():
        checked(ROOT/path,sha)
    for line in (V1/"SHA256SUMS").read_text().splitlines():
        sha, name = line.split(maxsplit=1)
        checked(V1/name,sha)
    reg = (ROOT/"datasets/manifest.json").read_bytes()
    assert digest(reg) == read(V1/"results/current-source-scope.json")["checked_registry_sha256"]
    assert gzip.decompress((A/"registry.json.gz").read_bytes()) == reg
    case_ids = {c["case_id"] for c in json.loads(reg)["cases"] if c["directory"].startswith("datasets/test_cases/")}
    assert case_ids == {c for batch in source["bundles"] for c in batch["cases"]}
    return source["bundles"]


def js(script,payload):
    p = subprocess.run(["node",str(script)],input=json.dumps(payload).encode(),capture_output=True,timeout=300)
    if p.returncode:
        reason = p.stderr.decode(errors="replace")
        if "Complete typed AST required" in reason:
            raise ValueError("complete_typed_ast_unavailable")
        raise RuntimeError(reason[-1600:] or f"node exit {p.returncode}")
    return json.loads(p.stdout)


def stage_a(batch, prior):
    raw = units(batch)
    try:
        holder = js(A/"select.cjs",raw)
        groups = base["combine"](holder,prior["groups"])
        preselected = sum(bool(e["witnesses"]) for g in groups for e in g["entries"])
        anchors = js(B/"pairs.cjs",dict(units=raw,seeds=groups)) if preselected else [
            dict(contract=g["contract"],entries=[]) for g in groups]
        return dict(status="ok",groups=groups,anchors=anchors)
    except (ValueError,RuntimeError,subprocess.TimeoutExpired) as exc:
        return dict(status="unsupported" if str(exc)=="complete_typed_ast_unavailable" else "error",reason=str(exc))


def stage_b(batch, saved):
    if saved["status"]!="ok":
        return {k:saved[k] for k in ("status","reason")}
    if not any(g["entries"] for g in saved["anchors"]):
        return dict(status="ok",holder_policy=[])
    result=js(B/"pairs.cjs",dict(units=units(batch),seeds=saved["groups"],anchors=saved["anchors"]))
    return dict(status="ok",holder_policy=result)


def run(out):
    batches=setup()
    previous=archive(V1/"results/seeds.json.gz")
    config=dict(experiment=240,registry_version=249,registry_snapshot=str((A/"registry.json.gz").relative_to(ROOT)),
                registry_sha256=read(A/"manifest.json")["registry_sha256"],bundles=batches,
                target_roots=["7","53","76","82","89","94","97","171"],
                broad_targets=read(EXP/"229-pair-gt-census/summary.json")["strict"],model="gpt-6-luna",effort="high",
                prompt_sha256=read(EXP/"228-pair-reportability/manifest.json")["prompt_sha256"],
                budget="Reuse V1/228 as frozen (8000), holder/239 at current 20000; at most one new request per distinct uncached holder obligation.",
                selection="All registered production buggy source inputs, preserving target scope; independent root-level and alarm-level scoring, see protocol.md.",
                dependencies={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in
                (Path(__file__), HERE/"protocol.md",B/"manifest.json",V1/"SHA256SUMS",EXP/"239-holder-policy-taint/manifest.json",
                EXP/"229-pair-gt-census/cohort.json",EXP/"229-pair-gt-census/summary.json",COHORT/"manifest.json")})
    persist(out/"manifest.json",config)
    for name,fn in (("seeds",stage_a),("candidates",stage_b)):
        items={}
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs={pool.submit(fn,b,previous[b["key"]]):b["key"] for b in batches}
            for i,future in enumerate(as_completed(jobs),1):
                key=jobs[future]
                items[key]=future.result()
                if i%20==0 or i==len(jobs):
                    print(name,i,len(jobs),flush=True)
        previous={b["key"]:items[b["key"]] for b in batches}
        path=out/(name+".json.gz")
        persist(path,previous)
        previous=archive(path)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=HERE)
    dest=cli.parse_args().out
    dest.mkdir(exist_ok=True)
    run(dest)
