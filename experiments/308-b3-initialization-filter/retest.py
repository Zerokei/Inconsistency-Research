"""Recompile the 91 frozen scopes, replay unchanged B3 requests and rescore their alert IDs."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = HERE.parent / "303-scanner-037-full-rescan"
sys.path.insert(0, str(PARENT))
import scan
from common import BASE, PRODUCT, canonical, digest, file_hash, read, rel, save
from scanner.review import review

PLAN = read(HERE / "manifest.json")
BASELINE = read(ROOT / PLAN["baseline"])
JOBS = read(PARENT / "projects.json")
FILTER = "filtered_first_initialization"


def contest(key, job, tmp, frozen, parent):
    spec = scan.contests(job["group"])[key]
    build, scope = BASE / spec["build"], BASE / spec["scope"]
    project = tmp / "project"
    for unit in frozen["sources"]:
        sha = unit["sha256"]
        path = project / unit["path"]
        assert path.resolve().is_relative_to(project.resolve())
        raw = gzip.decompress((parent / "sources" / sha[:2] / (sha + ".gz")).read_bytes())
        assert digest(raw) == sha
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    args = [sys.executable, "-m", "scanner", "scan", project, "--audit-scope", scope, "--config", build,
            "--detectors", "B3", "--static-only", "--output", tmp / "result"]
    if compiler := job.get("compiler_archive"):
        module = ROOT / compiler["path"]
        assert file_hash(module / "soljson.js") == compiler["sha256"]
        args.extend(["--solc-js", module])
    elif spec.get("solc"):
        args.extend(["--solc-js", BASE / spec["solc"]])
    if state := job.get("instance_state"):
        meta = read(BASE / spec["evidence"])
        scan.export_instance_state(ROOT / state, tmp, meta["sources"])
        args.extend(["--instance-state", tmp / "instance-state.json"])
    process = subprocess.run(args, cwd=PRODUCT, capture_output=True, text=True)
    if process.returncode not in (0, 2):
        raise ValueError(process.stderr[-900:])
    return [read(tmp / "result/report.json")]


def scan_project(key, job, tmp, frozen, parent):
    if job["kind"] == "contest":
        assert len(frozen) == 1
        return contest(key, job, tmp, frozen[0], parent)
    if job["kind"] == "joint":
        groups, perform, _ = scan.deployed()
        project, scenario = job["project"], job["scenario"]
        return perform(project, scenario, groups[project][scenario], tmp / "joint", detectors="B3")
    output = tmp / "run"
    state = ROOT / job["instance_state"] if job.get("instance_state") else None
    code = scan.registered_scan(job.get("registered") or key, output, detectors="B3", instance_state=state)
    assert code in (0, 2)
    paths = [output / "report.json"] if (output / "report.json").exists() else sorted(output.glob("profile-*/report.json"))
    return [read(p) for p in paths]


def one(key):
    parent = next(p for p in (PARENT / "runtime-retest", PARENT / "compiler-retest", PARENT)
                  if (p / "runs" / key / "index.json").is_file())
    job = read(parent / "projects.json")[key]
    index = read(parent / "runs" / key / "index.json")["profiles"]
    originals = []
    for profile in index:
        path = ROOT / profile["path"]
        assert file_hash(path) == profile["sha256"]
        originals.append(read(path))
    history = {(a["profile"], a["index"]): a for a in read(parent / "outcomes" / (key + ".json.gz"))["items"]
               if a["detector"] == "B3"}
    profiles = []
    with TemporaryDirectory(prefix="b3-308-") as folder:
        reports = scan_project(key, job, Path(folder), originals, parent)
        for number, (report, old) in enumerate(zip(reports, originals, strict=True), 1):
            assert set(report["detectors"]) == {"B3"} and report["version"] == "0.3.9"
            assert report["implementation_sha256"] == PLAN["scanner_sha256"]
            for field in ("sources", "config_sha256", "compiler", "scope_id", "instance_state"):
                assert report.get(field) == old.get(field), (key,field)
            assert report["run_config"]["source_selection"] == old["run_config"]["source_selection"]
            prior, current = old["detectors"]["B3"], report["detectors"]["B3"]
            # An unavailable unit's diagnostic describes all selected frontends. B3's
            # actual view, source identity and issues must agree when run on its own.
            def views(stage):
                return [(s["path"],s["mode"],s["role"]) for s in stage["source_coverage"]]
            assert views(current) == views(prior) and current["issues"] == prior["issues"], key
            rows = []
            for i, (item, before) in enumerate(zip(current["items"], prior["items"], strict=True)):
                keys = ("contract","path","entry","line")
                assert all(item[k] == before[k] for k in keys) and item["evidence"] == before["evidence"], (key,i)
                record = history[number,i]
                status, stages, answer = review("B3", item, parent / "receipts", False)
                wires = [s["request_sha256"] for s in stages]
                old_wires = [s["request_sha256"] for s in record["stages"]]
                row = {k:item[k] for k in keys}
                row.update(status=status, previous=record["status"], requests=wires, old_requests=old_wires,
                           request_stages=[s["stage"] for s in record["stages"]],
                           previous_task=before["review_task_id"], task=item["review_task_id"])
                if status == FILTER:
                    assert row["previous_task"] and not row["task"] and not stages and answer is None
                    row["proof"] = item["initialization_proof"]
                else:
                    assert row["task"] == row["previous_task"] and status == record["status"], (key,i,status,record["status"])
                    assert wires == old_wires and answer == record.get("answer"), (key,i)
                if "alert" in record:
                    row["previous_alert"] = record["alert"]
                    if status == "confirmed":
                        sha = next(s["sha256"] for s in report["sources"] if s["path"] == item["path"])
                        row["alert"] = digest(canonical(["B3",row["task"],sha,row["contract"],row["entry"],row["line"],answer]))
                        assert row["alert"] == row["previous_alert"]
                rows.append(row)
            profiles.append(dict(baseline=index[number-1]["path"], baseline_sha256=index[number-1]["sha256"],
                                 scanner_sha256=report["implementation_sha256"], compiler=report["compiler"],
                                 config=report["config_sha256"], source_list_sha256=digest(canonical(report["sources"])),
                                 scope=index[number-1]["scope_sha256"], frontend=current["frontend_status"],
                                 analysis=current["analysis_status"], items=rows))
    save(HERE / "runs" / (key+".json.gz"), profiles)
    return key


def score(*, verify=False):
    seen, retained = set(), set()
    previous_tasks, tasks, previous_requests, requests = set(), set(), set(), set()
    stage_requests = {name:(set(), set()) for name in ("decider","taint")}
    reasons, statuses, frontends, analyses = Counter(), Counter(), Counter(), Counter()
    implementations = set()
    profiles = rows = 0
    for key in BASELINE["projects"]:
        for p in read(HERE / "runs" / (key+".json.gz")):
            profiles += 1
            implementations.add(p["scanner_sha256"])
            frontends[p["frontend"]] += 1
            analyses[p["analysis"]] += 1
            for row in p["items"]:
                rows += 1
                statuses[row["status"]] += 1
                if row["status"] == FILTER:
                    reasons[row["previous"]] += 1
                if row["previous_task"]: previous_tasks.add(row["previous_task"])
                if row["task"]: tasks.add(row["task"])
                previous_requests.update(row["old_requests"])
                requests.update(row["requests"])
                for stage, wire in zip(row["request_stages"],row["old_requests"],strict=True):
                    stage_requests[stage][0].add(wire)
                    if wire in row["requests"]:
                        stage_requests[stage][1].add(wire)
                if "alert" in row: retained.add((key,row["alert"]))
                if "previous_alert" in row: seen.add((key,row["previous_alert"]))
    assert implementations == {PLAN["scanner_sha256"]}
    paper = read(HERE.parent / "306-scanner-retire-b1/results.json")
    targets = {k for k,v in paper["roots"].items() if "business-config-address" in v["detector_targets"]}
    def groups(collection):
        before, after = [], []
        for name, links in collection.items():
            matches = {(job,aid) for job,aid,det in links if det == "B3"}
            assert matches <= seen
            if matches: before.append(name)
            if matches & retained: after.append(name)
        return dict(before=before, after=after)
    hits = groups(BASELINE["hits"])
    results = dict(implementation=implementations.pop(), projects=len(BASELINE["projects"]), profiles=profiles, rows=rows,
                   frontend=frontends, analysis=analyses, statuses=statuses, filtered_previous_status=reasons,
                   unique_tasks=[len(previous_tasks),len(tasks)], unique_requests=[len(previous_requests),len(requests)],
                   requests_by_stage={k:list(map(len,v)) for k,v in stage_requests.items()},
                   target_tp={k:sorted(set(v) & targets) for k,v in hits.items()},
                   other_tp={k:sorted(set(v) - targets) for k,v in hits.items()},
                   outside_cohort=groups(BASELINE["outside_cohort_hits"]),
                   **{kind:groups(d) for kind,d in BASELINE["claim_groups"].items()})
    result_path = HERE / "results.json"
    archive = HERE / "scanner-0.3.8.zip"
    lock_path = HERE / "evaluation-lock.json"
    if verify:
        assert read(result_path) == results
    else:
        save(result_path, results)
    lock = {rel(p):file_hash(p) for p in [HERE / "manifest.json", Path(__file__).resolve(), archive, result_path,
                                          *(HERE / "runs" / (k+".json.gz") for k in BASELINE["projects"])]}
    if verify:
        assert read(lock_path) == lock
    else:
        save(lock_path, lock)
    print({k:results[k] for k in ("projects","profiles","rows","statuses","unique_tasks","unique_requests","target_tp","other_tp")})
    print("FP",*[len(v) for v in results["fp_groups"].values()])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--jobs", nargs="+", choices=BASELINE["projects"])
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument("--score-only", action="store_true")
    args = cli.parse_args()
    assert file_hash(ROOT / PLAN["cohort"]) == PLAN["cohort_sha256"]
    for name, expected in PLAN["inputs"].items():
        assert file_hash(ROOT / name) == expected, name
    assert os.environ.get("PYTHONHASHSEED") == "0"
    if not args.score_only:
        failures = {}
        with ThreadPoolExecutor(args.workers) as pool:
            futures = {pool.submit(one,key):key for key in args.jobs or BASELINE["projects"]}
            for task in as_completed(futures):
                key = futures[task]
                try:
                    task.result()
                    print("verified", key, flush=True)
                except Exception as exc:
                    failures[key] = repr(exc)
                    print("failed", key, repr(exc), flush=True)
        if failures:
            raise RuntimeError(failures)
    if not args.jobs:
        score(verify=args.score_only)
