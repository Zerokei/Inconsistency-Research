"""Freeze the input plan, export scoped projects, and run the released CLI locally."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INTAKE = ROOT / "experiments/282-scanner-source-intake"
SCANNER = ROOT / "Scanner"
STORE = ROOT / "datasets/scanner_inputs/r405"
EXPORTS = HERE / "inputs"
RUNS = HERE / "runs"
CACHE = HERE / "receipts"
sys.path.insert(0, str(INTAKE))
import inputs as intake


def read(path):
    return json.loads(path.read_bytes())


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    Path(f.name).replace(path)


def freeze():
    from formal_inputs import formal_jobs, formal_gaps
    from pending_inputs import pending_jobs, pending_gaps
    registry = read(ROOT / "datasets/manifest.json")
    pending = read(ROOT / "datasets/pending_review/manifest.json")
    groups = (("test_cases", [r["case_id"] for r in registry["cases"] if r["status"] == "classified"],
               formal_jobs(), formal_gaps()),
              ("pending_review", [r["case_id"] for r in pending["cases"]], pending_jobs(), pending_gaps()))
    cases = {}
    for layer, ids, jobs, gaps in groups:
        cases[layer] = {}
        for cid in sorted(ids):
            items = []
            for job in jobs.get(cid, []):
                jid = job_id(job)
                items.append({**job, "id": jid})
            reasons = gaps.get(cid, [])
            if isinstance(reasons, str):
                reasons = [reasons] if reasons else []
            if len({j["id"] for j in items}) != len(items) or not (items or reasons):
                raise ValueError("Missing or conflicting input status for " + cid)
            cases[layer][cid] = {"jobs":items, "gaps":reasons}
    plan = {"registry_version":405, "detectors":[r["id"] for r in read(SCANNER / "scanner/catalog.json")],
            "cases":cases}
    path = HERE / "plan.json"
    if path.exists() and read(path) != plan:
        raise ValueError("Existing frozen plan differs")
    write(path, plan)


def job_id(job):
    return Path(job["package"]).stem if "package" in job else job["direct"]


def jobs(sidecars):
    if sidecars:
        # These jobs are frozen independently in 282. Start them while direct inputs are being verified.
        for path, result in read(STORE / "index.json")["packages"].items():
            if result["status"] == "ready":
                layer, cid, _ = path.split("/")
                yield layer, cid, {"id":Path(path).stem, "package":path}
    else:
        for layer, rows in read(HERE / "plan.json")["cases"].items():
            for cid, case in rows.items():
                for job in case["jobs"]:
                    yield layer, cid, job


def run_one(entry):
    layer, cid, job = entry
    rel = Path(layer) / cid / job["id"]
    report = RUNS / rel / "report.json"
    if report.exists():
        return "existing"
    dest = EXPORTS / rel
    if not dest.exists():
        if "package" in job:
            intake.export(SimpleNamespace(package=job["package"], output=dest))
        else:
            from formal_inputs import export_direct
            dest.parent.mkdir(parents=True, exist_ok=True)
            export_direct(cid, job["direct"], dest)
    args = [sys.executable, "-m", "scanner", "scan", str(dest / "project"),
            "--config", str(dest / "scope.json"), "--solc-js", str(dest / "solc.cjs"),
            "--output", str(report.parent), "--cache", str(CACHE)]
    if (dest / "fixture.json").exists():
        args.extend(["--audit-fixture", str(dest / "fixture.json")])
    result = subprocess.run(args, cwd=SCANNER, capture_output=True, text=True)
    if not report.exists():
        raise ValueError(f"Scanner exit {result.returncode}: "+result.stderr[-1300:])
    return "scanned"


def run(args):
    selected = [job for job in jobs(args.sidecars) if (not args.direct_only or "direct" in job[2])
                and not (RUNS/ job[0]/job[1]/job[2]["id"]/"report.json").is_file()]
    def weight(entry):
        path = entry[-1].get("package")
        if not path:
            return 0
        config = read(STORE / path)
        return sum(len(config["config"]["contracts"].get(n, [])) for n in config["config"]["production"])
    selected.sort(key=weight)
    if args.limit:
        selected = selected[:args.limit]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run_one, job): job for job in selected}
        failed = 0
        for f in as_completed(futures):
            layer, cid, job = futures[f]
            try:
                print(f.result(), layer, cid, job["id"], flush=True)
            except Exception as exc:
                failed += 1
                write(HERE/"errors"/layer/cid/(job["id"]+".json"), {"error":str(exc)})
                print("FAILED", layer, cid, job["id"], str(exc)[:180], flush=True)
    return bool(failed)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("freeze")
    s = sub.add_parser("run")
    s.add_argument("--sidecars", action="store_true")
    s.add_argument("--direct-only", action="store_true")
    s.add_argument("--workers", type=int, default=3)
    s.add_argument("--limit", type=int)
    a = p.parse_args()
    if a.command == "freeze":
        freeze()
    else:
        sys.exit(run(a))
