"""Verify source packages with Scanner's project reader and export a checked scope."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

from pack import HERE, ROOT, STORE, digest, frozen_rows, read_blob, target_names, unit_name, write_json
sys.path.insert(0, str(ROOT / "Scanner"))
from scanner.source import read_project


def checked_sources(doc):
    config = doc["config"]
    names = set(config["production"])
    deps = set(config["dependencies"])
    sources = {unit_name(n): read_blob(h) for n,h in doc["sources"].items()}
    if names & deps or names | deps != sources.keys() or names != config["contracts"].keys():
        raise ValueError("Scope must partition all sources, with explicit declarations for each target")
    registry = frozen_rows()[(doc["layer"], doc["case_id"])]
    for unit, path in doc["registered_sources"].items():
        record = registry[path]
        if digest(sources[unit]) != record["sha256"] or digest((ROOT/path).read_bytes()) != record["sha256"]:
            raise ValueError("Registered source differs: "+unit)
    if not names <= doc["registered_sources"].keys():
        raise ValueError("Unregistered production source")
    if not set(config["dependency_only_sections"]) <= names:
        raise ValueError("Unexpected target sections")
    for unit in names:
        path = doc["registered_sources"][unit]
        allowed, rows, _ = target_names(unit, path, sources[unit], registry[path], config["contracts"][unit])
        if not allowed or allowed != config["contracts"][unit]:
            raise ValueError("Unverified declaration in "+unit)
        expected = [{**r,"section_sha256":r["sha256"],"sha256":doc["sources"][unit]} for r in rows]
        if config["dependency_only_sections"].get(unit,[]) != expected:
            raise ValueError("Dependency-only sections differ: "+unit)
    return sources


def write_project(dest, doc, sources):
    project = dest / "project"
    project.mkdir()
    for name, raw in sources.items():
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    write_json(dest/"scope.json", doc["config"])
    return project


def make_job(path, doc=None):
    if doc is None:
        doc = json.loads(path.read_bytes())
    sources = checked_sources(doc)
    if doc["config"]["production"]:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            project = write_project(output, doc, sources)
            _, files, settings, _ = read_project(project, output/"scope.json")
        if {r["path"] for r in files if r["role"]=="production"} != set(doc["config"]["production"]):
            raise ValueError("Scanner target set differs from explicit scope")
        if {r["path"]:r["sha256"] for r in files} != doc["sources"]:
            raise ValueError("Scanner read back different source bytes")
    else:
        files = [dict(path=n, unit=n, text=v.decode(), sha256=doc["sources"][n], role="dependency",
                      target_scope={"dependency_only_sections":[]}, contracts=None) for n,v in sources.items()]
        settings = {**doc["config"]["compiler_settings"], "remappings":doc["config"]["remappings"]}
    return dict(id=str(path.relative_to(STORE)), compiler=doc["compiler"], sources=files, settings=settings)


def active_packages():
    current = set(STORE.glob("test_cases/*/*.json"))
    current.update(p for p in STORE.glob("pending_review/*/*.json") if not p.name.startswith("c4-"))
    c4_path = HERE/"c4-result.json"
    if c4_path.exists():
        for groups in json.loads(c4_path.read_bytes()).values():
            for g in groups:
                for name in ("bundle","closed_subset"):
                    if g.get(name):
                        current.add(ROOT/g[name])
    return sorted(current)


def verify(args):
    signature = digest(b"".join((p).read_bytes() for p in (
        HERE/"check.cjs", HERE/"compiler.cjs", HERE/"compilers.json", HERE/"pack.py", HERE/"scope-exceptions.json", Path(__file__),
        ROOT/"Scanner/scanner/compiler.cjs", ROOT/"Scanner/scanner/source.py",
        ROOT/"Scanner/scanner/rules/116-source-ast.cjs")))
    receipts = {}
    index_path = args.index or STORE/"index.json"
    if index_path.is_file():
        previous=json.loads(index_path.read_bytes())
        if previous["verifier_sha256"] == signature:
            receipts=previous["packages"]
    current = active_packages()
    result = {}
    todo = []
    for path in current:
        key = str(path.relative_to(STORE))
        previous = receipts.get(key,{})
        if previous.get("descriptor_sha256")==digest(path.read_bytes()) and previous.get("status") in {"ready","context_only"} and not args.fresh:
            checked_sources(json.loads(path.read_bytes()))
            result[key] = previous
        else:
            todo.append(path)
    def batch(paths):
        jobs, found, fingerprints, holds = [], {}, {}, {}
        for path in paths:
            key = str(path.relative_to(STORE))
            raw = path.read_bytes()
            fingerprints[key] = digest(raw)
            descriptor = json.loads(raw)
            holds[key] = {n: reason for n, reason in descriptor["decisions"].items()
                          if reason in {"explicit_declaration_requires_review","ambiguous_production_declarations"}}
            if path.stem.endswith("-partial"):
                checked_sources(json.loads(path.read_bytes()))
                found[key] = {"status":"incomplete_imports"}
            else:
                jobs.append(make_job(path, descriptor))
        if jobs:
            proc = subprocess.run(["node","--max-old-space-size=3500",str(HERE/"check.cjs")],
                                  input=json.dumps(jobs),capture_output=True,text=True,cwd=ROOT)
            if proc.returncode:
                raise RuntimeError(proc.stderr[-2500:])
            for line in proc.stdout.splitlines():
                r=json.loads(line)
                found[r.pop("id")]=r
        assert len(found)==len(paths)
        for p in paths:
            key = str(p.relative_to(STORE))
            if holds[key]:
                found[key]["scope_review"] = holds[key]
                if found[key]["status"] in {"ready", "context_only"}:
                    found[key]["status"] = "scope_review"
            found[key]["descriptor_sha256"]=fingerprints[key]
        return found
    # Batch a few projects per process so old solc-js modules can release memory.
    todo.sort(key=lambda p: (str(json.loads(p.read_bytes())["compiler"]), str(p)))
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for part in pool.map(batch,[todo[i:i+5] for i in range(0,len(todo),5)]):
            result.update(part)
    # Retain diagnostic progress if an acquisition worker publishes a newer
    # descriptor. Export requires an exact matching successful receipt.
    for key, receipt in result.items():
        if digest((STORE/key).read_bytes()) != receipt["descriptor_sha256"]:
            receipt["status"] = "updated_during_check"
    write_json(index_path,{"schema":1,"registry_version":405,"verifier_sha256":signature,"packages":result})
    from collections import Counter
    print(dict(Counter(r["status"] for r in result.values())))


def export(args):
    index = json.loads((STORE/"index.json").read_bytes())["packages"]
    key = args.package
    entry = index[key]
    path = STORE/key
    if entry["status"] != "ready" or digest(path.read_bytes()) != entry["descriptor_sha256"]:
        raise ValueError("Package has no current successful scan-scope receipt")
    doc = json.loads(path.read_bytes())
    sources = checked_sources(doc)
    dest = args.output.resolve()
    if dest.exists():
        raise ValueError("Choose a new output directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=dest.parent))
    try:
        project = write_project(tmp, doc, sources)
        read_project(project, tmp/"scope.json")
        loader=json.dumps(str(HERE/"compiler.cjs"))
        ver=json.dumps(entry["version"])
        (tmp/"solc.cjs").write_text(f"module.exports = require({loader}).load({ver});\n")
        os.rename(tmp,dest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    print(dest/"scope.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command",required=True)
    v=commands.add_parser("verify")
    v.add_argument("--workers",type=int,default=2)
    v.add_argument("--fresh",action="store_true")
    v.add_argument("--index",type=Path,help="Write a separate preflight receipt")
    e=commands.add_parser("export")
    e.add_argument("package")
    e.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    (verify if args.command=="verify" else export)(args)
