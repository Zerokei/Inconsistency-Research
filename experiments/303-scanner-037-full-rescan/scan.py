"""Run release 0.3.7 on each frozen audit scope, without any model calls."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
import gzip
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

from common import BASE, DEP, EX, HERE, INDEX, OVERLAY, PRODUCT, ROOT, atomic, digest, file_hash, manifest, read, rel, save, verify_scanner
from foundry_project import export_instance_state
from project_inputs import run as registered_scan


@lru_cache(maxsize=1)
def deployed():
    module = runpy.run_path(str(DEP / "projects.py"))
    return module["inventory"](), module["scan"], {(p["project"],p["scenario"]):p for p in read(DEP / "scopes.json")}


@lru_cache(maxsize=2)
def contests(group):
    return {j["id"]:j for j in read(BASE / group / "index.json")["jobs"]}


@lru_cache(maxsize=1)
def overlays():
    parent = read(OVERLAY / "manifest.json")
    archive = OVERLAY / "dependency-sources.json.gz"
    assert file_hash(archive) == parent["dependency_sources_sha256"]
    files = read(archive)
    return {k: files[k][spec["packages"][0]] for k, spec in parent["projects"].items()}


def original_contest(key, job, tmp):
    group = job["group"]
    old = contests(group)[key]
    build, scope = BASE / old["build"], BASE / old["scope"]
    if group == "pending-c4":
        project = BASE / old["project"]
        production = None
    else:
        meta = read(BASE / old["evidence"])
        archive = (BASE / old["evidence"]).parent / "sources.json.gz"
        units = read(archive)
        assert set(units) == set(meta["sources"])
        assert all(digest(s.encode())==meta["sources"][p]["sha256"] for p,s in units.items())
        provision = overlays().get(key.removeprefix("formal-c4-"), {})
        assert not units.keys() & provision.keys()
        project = tmp / "input/project"
        for name, code in (units | provision).items():
            target = project / name
            assert target.resolve().is_relative_to(project.resolve())
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(code.encode())
        production = {p for p,s in meta["sources"].items() if s["role"] == "production"}
    options = [sys.executable,"-m","scanner","scan",project,"--audit-scope",scope,"--config",build,
               "--static-only","--output",tmp/"run"]
    if compiler := job.get("compiler_archive"):
        module = ROOT / compiler["path"]
        assert file_hash(module / "soljson.js") == compiler["sha256"]
        options.extend(["--solc-js", module])
    elif old.get("solc"):
        options.extend(["--solc-js", BASE / old["solc"]])
    if state := job.get("instance_state"):
        export_instance_state(ROOT / state, project.parent, meta["sources"])
        options.extend(["--instance-state",project.parent/"instance-state.json"])
    proc = subprocess.run(options, cwd=PRODUCT, text=True, capture_output=True)
    report_file = tmp/"run/report.json"
    if proc.returncode not in (0,2) or not report_file.is_file():
        raise ValueError(f"Scanner {proc.returncode}: {proc.stderr[-700:]}")
    report = read(report_file)
    if production is not None:
        assert production == {s["path"] for s in report["sources"] if s["role"]=="production"}, key
    basepin = read(BASE/"scope-lock.json")["jobs"][group+"/"+key]["input_sha256"]
    previous = read(BASE/"runs"/group/key/basepin/"pin.json")
    assert file_hash(scope) == previous["inputs"]["scope"] == report["run_config"]["source_selection"]["sha256"]
    assert file_hash(build) == previous["inputs"]["build"]
    old_sources = {s["path"]:(s["role"],s["sha256"]) for s in previous["sources"]}
    current = {s["path"]:(s["role"],s["sha256"]) for s in report["sources"]}
    assert all(current[k]==v for k,v in old_sources.items())
    assert all(current[k][0]=="dependency" for k in current.keys()-old_sources.keys())
    return [report], project


def audit(key, job, plan):
    target = HERE / "runs" / key
    if (target/"index.json").exists():
        return "ready"
    with TemporaryDirectory(prefix="scanner303-") as folder:
        tmp = Path(folder)
        if job["kind"] == "registered":
            name = job.get("registered") or key
            state = ROOT / job["instance_state"] if job.get("instance_state") else None
            output = tmp/"run"
            code = registered_scan(name, output, mode="--static-only", instance_state=state)
            if code not in (0,2):
                raise ValueError(f"登记项目运行失败 {name} {code}")
            report_files = [output/"report.json"] if (output/"report.json").is_file() else sorted(output.glob("profile-*/report.json"))
            reports = [read(p) for p in report_files]
            source_root = tmp/"run.input/project"
        elif job["kind"] == "joint":
            groups, perform, inventory = deployed()
            project, scenario = job["project"], job["scenario"]
            members = groups[project][scenario]
            assert set(job["members"]) == {m["id"] for m in members}
            reports = perform(project, scenario, members, tmp/"joint")
            origin = read(tmp/"joint/deployment-origins.json")
            assert origin == inventory[project,scenario], key
            source_root = tmp/"joint/input/project"
        else:
            reports, source_root = original_contest(key, job, tmp)
        assert reports, key
        profiles = []
        for i, report in enumerate(reports,1):
            assert report["version"] == plan["scanner"] and report["implementation_sha256"] == plan["implementation"]
            assert set(report["detectors"]) == set(plan["detectors"]) and report["run_config"]["mode"] == "static_only"
            for unit in report["sources"]:
                sha = unit["sha256"]
                source = (source_root / unit["path"]).read_bytes()
                assert digest(source) == sha
                dest = HERE/"sources"/sha[:2]/(sha+".gz")
                if not dest.is_file():
                    atomic(dest,gzip.compress(source, compresslevel=4, mtime=0))
            file = target/f"profile-{i}.json.gz"
            save(file, report)
            profiles.append(dict(path=rel(file),sha256=file_hash(file),compiler=report["compiler"],
                                 scope_sha256=report["run_config"]["source_selection"]["sha256"],
                                 config_sha256=report["config_sha256"],production=sum(s["role"]=="production" for s in report["sources"]),
                                 stages={d:v["status"] for d,v in report["detectors"].items()},
                                 candidates=sum(len(d["items"]) for d in report["detectors"].values())))
        save(target/"index.json",dict(job=key,profiles=profiles))
    return "ready"


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers",type=int,default=4)
    cli.add_argument("--job",action="append")
    args=cli.parse_args()
    assert os.environ.get("PYTHONHASHSEED")=="0"
    plan=manifest()
    verify_scanner()
    for name, sha in plan["fingerprints"].items():
        assert file_hash(ROOT/name)==sha,name
    jobs=read(HERE/"projects.json")
    if args.job:
        jobs={k:jobs[k] for k in args.job}
    # Place the previously validated paths first so their normal review requests can be checked early.
    ordered=sorted(jobs,key=lambda k:(not jobs[k].get("instance_state"), jobs[k]["group"]=="pending-c4", k))
    failures={}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(audit,k,jobs[k],plan):k for k in ordered}
        for i,future in enumerate(as_completed(futures),1):
            k=futures[future]
            try:
                future.result()
            except Exception as exc:
                import traceback
                failures[k]=traceback.format_exc()
                print("error",k,type(exc).__name__,str(exc)[:170],flush=True)
            if i%10==0 or i==len(jobs):
                print(f"scanned {i-len(failures)}/{len(jobs)}; failures {len(failures)}",flush=True)
    save(HERE/"static-status.json",dict(examined=len(jobs),failures=failures))
    raise SystemExit(bool(failures))
