"""Run the closed corpus in resumable stages. No addresses, GT, or historical answers enter a worker."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
from pathlib import Path
import subprocess
import tempfile

from corpus import HERE, ROOT, canonical, read, save, sha, source_bytes
from scanner.source import import_graph

CACHE = Path(tempfile.gettempdir()) / "inconsistency-rolegraph-313-ast"
NODE = Path.home() / ".nvm/versions/node/v18.20.4/bin/node"


def stage_path(key, number, stage):
    return HERE / "runs" / key / f"{number:02}-{stage}.json.gz"


def one_compile(key, profile, tag):
    files = [dict(path=s["path"], text=source_bytes(s["sha256"]).decode()) for s in profile["sources"]]
    links = {k: sorted(v) for k, v in import_graph(files, profile["settings"]).items()}
    proc = subprocess.run([NODE, "--stack-size=4096", HERE / "compile.cjs", key, str(profile["number"]), CACHE],
                          input=json.dumps(links), text=True, capture_output=True, timeout=1500)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-2000:])
    return json.loads(proc.stdout)


def work(key, profile, stage, rerun):
    from hashlib import sha256
    number = profile["number"]
    path = stage_path(key, number, stage)
    scripts = {"compile": ["compile.cjs"], "graph": ["frontend.cjs", "graph.cjs", "effects.cjs"],
               "solve": ["solve.py", "semantics.py"]}[stage]
    dependency = None if stage == "compile" else stage_path(key, number, {"graph": "compile", "solve": "graph"}[stage])
    token = sha(canonical([profile, [sha((HERE / n).read_bytes()) for n in scripts],
                           sha(dependency.read_bytes()) if dependency else None]))
    if path.is_file() and not rerun:
        cached = read(path)
        if cached["input_sha256"] == token and (stage != "compile" or all(
                (CACHE / (g["ast_sha256"] + ".json.gz")).is_file() for g in cached["groups"])) and (
                stage != "graph" or all((CACHE / "ir" / (e["ir"] + ".json.gz")).is_file()
                    for g in cached["groups"] for e in g["entries"] if e.get("ir"))):
            return "cached"
    if stage == "compile":
        result = one_compile(key, profile, token)
    elif stage == "graph":
        proc = subprocess.run([NODE, "--stack-size=4096", "--max-old-space-size=4800", HERE / "graph.cjs",
                               key, str(number), CACHE], capture_output=True, timeout=1200)
        if proc.returncode:
            raise RuntimeError(proc.stderr.decode(errors="replace")[-2300:])
        result = json.loads(gzip.decompress(proc.stdout))
    else:
        from solve import solve_build
        result = solve_build(read(dependency), profile["compiler"]["version"], [key, number])
    save(path, dict(input_sha256=token, **result))
    return "completed"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=["compile", "graph", "solve"])
    ap.add_argument("--jobs", nargs="*", default=[])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--rerun", action="store_true")
    args = ap.parse_args()
    builds = read(HERE / "inputs.json.gz")
    if args.jobs and not set(args.jobs) <= set(builds):
        raise ValueError("Unknown closed-corpus scenario")
    CACHE.mkdir(parents=True, exist_ok=True)
    items = [(k, p) for k, job in builds.items() if not args.jobs or k in args.jobs for p in job["profiles"]]
    errors, count = {}, 0
    with ThreadPoolExecutor(args.workers) as pool:
        tasks = {pool.submit(work, k, p, args.stage, args.rerun): (k, p["number"]) for k, p in items}
        for task in as_completed(tasks):
            key, number = tasks[task]
            try:
                task.result()
                count += 1
            except Exception as err:
                errors[f"{key}/{number}"] = str(err)
                print(key, number, str(err)[-950:], flush=True)
            if count and count % 10 == 0:
                print(f"{args.stage}: {count}/{len(items)}", flush=True)
    print(f"{args.stage}: {count}/{len(items)}, failures {len(errors)}", flush=True)
    if errors:
        save(CACHE / (args.stage + "-failures.json"), errors)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
