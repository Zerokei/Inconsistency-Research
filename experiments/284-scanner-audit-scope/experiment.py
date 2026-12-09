"""Run Scanner on the frozen historical cohorts. Inputs are independent scope inventories."""
import argparse
import fcntl
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRODUCT = ROOT / "Scanner"
OLD = ROOT / "experiments/283-scanner-r405-evaluation"
CACHE = HERE / "receipts"
GROUPS = ("deployments", "formal-c4", "pending-c4")
sys.path.insert(0, str(PRODUCT))
from scanner.source import canonical, digest, load_audit_scope, read_project
from scanner.review import atomic, model_settings, review
from scanner.reporting import render_report


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.write("\n")
    Path(out.name).replace(path)


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=None)
def compiler_hash(path):
    if path.is_file():
        return fingerprint(path)
    return digest(canonical({p.name:fingerprint(p) for p in sorted(path.iterdir())
                             if p.is_file() and p.suffix in {".js",".cjs",".json"}}))


def product_hash():
    src = PRODUCT / "scanner"
    return digest(canonical({p.relative_to(src).as_posix(): fingerprint(p) for p in src.rglob("*")
                             if p.suffix in {".py", ".cjs", ".json", ".txt"} and p.is_file()}))


def manifest():
    prior = read(OLD / "manifest.json")
    detectors = [d["id"] for d in read(PRODUCT / "scanner/catalog.json")]
    paths = [ROOT / "datasets/manifest.json", ROOT / "datasets/pending_review/manifest.json",
             ROOT / "datasets/cohorts/overgrant-r257.json", OLD / "evaluation-roots.json", OLD / "scores.json"]
    result = dict(experiment=284, registry_version=405, scanner="0.3.2", implementation=product_hash(),
                  question="固定 GT 和已发布的 Scanner，改用独立于 finding 的审计范围，按根因复测检出比例。",
                  detectors=detectors, models=model_settings(detectors, False), model_budget=prior["model_budget"].copy(),
                  cohorts=prior["cohorts"], fingerprints={p.relative_to(ROOT).as_posix():fingerprint(p) for p in paths},
                  unit="冻结独立根因。按全分母列出命中、完整未命中和未决；另列可核实范围的分母。单部署和竞赛范围分层。")
    result["model_budget"]["batch_scope"] = "Only ordinarily routed, distinct requests for frozen historical audit or production deployment snapshots in the two cohorts. Cache by complete serialized request; one initial submission per new request."
    if (HERE/"manifest.json").exists() and read(HERE/"manifest.json") != result:
        raise ValueError("Experiment manifest changed")
    write(HERE/"manifest.json", result)


def jobs():
    rows = []
    allowed = read(OLD / "evaluation-roots.json")["cases"]
    for group in GROUPS:
        index = HERE/group/"index.json"
        if not index.exists():
            continue
        seen = set()
        for entry in read(index)["jobs"]:
            jid = entry["id"]
            if jid in seen or not re.fullmatch(r"[\w.-]+",jid) or jid in {".",".."}:
                raise ValueError(f"Invalid job id {group}/{jid}")
            seen.add(jid)
            if not entry["cases"] or not entry["basis"]:
                raise ValueError(f"Missing sample or independent scope basis {jid}")
            for case in entry["cases"]:
                layer, cid = case.split("/")
                if cid not in allowed[layer]:
                    raise ValueError(f"Outside frozen cohorts {case}")
            rows.append((group,entry))
    return rows


def file_arg(job, key):
    return (HERE/job[key]).resolve(strict=True) if job.get(key) else None


def freeze(group, job):
    scope, project = file_arg(job,"scope"), file_arg(job,"project")
    build, solc, fixture = (file_arg(job,k) for k in ("build","solc","fixture"))
    selection = load_audit_scope(scope)
    _, sources, settings, config_hash = read_project(project, build, selection)
    inputs = {k:fingerprint(p) for k,p in (("scope",scope),("build",build),("fixture",fixture)) if p}
    if solc: inputs["solc"]=compiler_hash(solc)
    pin = dict(inputs=inputs, config_sha256=config_hash, compiler_settings=settings,
               sources=[{k:s[k] for k in ("role","path","sha256")} for s in sources])
    identity = digest(canonical(pin))
    folder = HERE/"runs"/group/job["id"]/identity
    return folder, pin


def command(job, dest):
    args = [sys.executable,"-m","scanner","scan",str(file_arg(job,"project")),"--audit-scope",str(file_arg(job,"scope")),
            "--cache",str(CACHE),"--output",str(dest)]
    for key, opt in (("solc","--solc-js"),("build","--config"),("fixture","--audit-fixture")):
        if job.get(key):
            args += [opt,str(file_arg(job,key))]
    return args


def scan(entry, replay, settled=False):
    group, job = entry
    folder, pin = freeze(group,job)
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return scan_locked(job,folder,pin,replay,settled)


def scan_locked(job, folder, pin, replay, settled):
    phase = "final" if replay else "initial"
    output = folder/phase
    if not (folder/"pin.json").exists():
        write(folder/"pin.json",pin)
    if read(folder/"pin.json") != pin:
        raise ValueError("Input pin conflict")
    if not replay and (output/"report.json").exists():
        return "existing"
    if replay:
        initial = folder/"initial/report.json"
        if not initial.exists(): return "initial_pending"
        old = read(output/"report.json") if (output/"report.json").exists() else read(initial)
        missing = [item["stages"][-1] for d in old["detectors"].values() for item in d["items"]
                   if item["status"]=="missing_receipt"]
        if not any((CACHE/s["cache_key"]/(s["request_sha256"]+".json")).is_file() for s in missing):
            return "initial_current"
        if settled and any(review(det,item,CACHE,False)[0]=="missing_receipt"
                           for det,d in old["detectors"].items() for item in d["items"]
                           if item["status"]=="missing_receipt"):
            return "receipt_pending"
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".run-",dir=output.parent) as temp:
        dest = Path(temp)/phase
        for delay in (1,3,9,0):
            try:
                run = subprocess.run(command(job,dest),cwd=PRODUCT,capture_output=True,text=True)
            except BlockingIOError:
                if not delay: raise
            else:
                if "Resource temporarily unavailable" not in run.stderr or (dest/"report.json").exists() or not delay: break
            time.sleep(delay)
        if run.returncode not in (0,2) or not (dest/"report.json").is_file():
            raise RuntimeError(f"Scanner exit {run.returncode}: "+run.stderr[-800:])
        report = read(dest/"report.json")
        if (report["sources"] != pin["sources"] or report["config_sha256"]!=pin["config_sha256"]
                or report["implementation_sha256"]!=read(HERE/"manifest.json")["implementation"]
                or report["run_config"]["source_selection"]["kind"]!="audit_scope"):
            raise ValueError("Runtime does not match frozen sources or selection")
        if replay and report["run_config_sha256"]!=old["run_config_sha256"]:
            raise ValueError("Replay settings changed")
        atomic(dest/"report.md",render_report(report,output).encode())
        if output.exists():
            for name in ("report.md","report.json"):
                (dest/name).replace(output/name)
        else:
            dest.rename(output)
    return "scanned"


def seed():
    CACHE.mkdir(parents=True,exist_ok=True)
    for record in (OLD/"receipts").glob("*/*.json"):
        target = CACHE/record.relative_to(OLD/"receipts")
        if target.exists(): continue
        target.parent.mkdir(parents=True,exist_ok=True)
        # Cache files are immutable by request identity. Atomic replacements
        # in the new experiment never modify a historical hard-linked receipt.
        try: os.link(record,target)
        except OSError: shutil.copyfile(record,target)


def lock_scopes():
    rows={}
    for group,job in jobs():
        folder,pin=freeze(group,job)
        rows[group+"/"+job["id"]]=dict(cases=job["cases"],kind=job["scope_kind"],complete=job["complete"],
            scope_sha256=pin["inputs"]["scope"],input_sha256=folder.name,source_files=len(pin["sources"]),
            production_files=sum(f["role"]=="production" for f in pin["sources"]),basis=job["basis"])
    snapshot={"registry_version":405,"sources":{g:fingerprint(HERE/g/"index.json") for g in GROUPS},"jobs":rows}
    path=HERE/"scope-lock.json"
    if path.exists():
        old=read(path)
        if old==snapshot: return
        write(HERE/"scope-history"/(digest(canonical(old))+".json"),old)
    write(path,snapshot)


def run(scopes, workers, replay, selected, settled=False):
    batch = [row for row in jobs() if (not scopes or row[0] in scopes) and
             (not selected or row[1]["id"] in selected)]
    state = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(scan,row,replay,settled):row for row in batch}
        for f in as_completed(futures):
            group,job = futures[f]
            key = group+"/"+job["id"]
            try: status = f.result()
            except (ValueError,OSError,RuntimeError,KeyError) as exc: status = "error: "+str(exc)
            state[key] = status
            if status not in {"existing","receipt_pending","initial_current"}: print(key,status,flush=True)
    write(HERE/("replay-status.json" if replay else "scan-status.json"),state)
    return any(s.startswith("error:") for s in state.values())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["init","lock","scan","replay"])
    parser.add_argument("--group",choices=GROUPS,action="append")
    parser.add_argument("--workers",type=int,default=2)
    parser.add_argument("--job",action="append")
    parser.add_argument("--settled",action="store_true",help="仅刷新已取得全部正常可达模型回执的构建")
    args=parser.parse_args()
    if args.action=="init":
        manifest()
        seed()
    elif args.action=="lock":
        lock_scopes()
    else:
        sys.exit(run(args.group,args.workers,args.action=="replay",args.job,args.settled))
