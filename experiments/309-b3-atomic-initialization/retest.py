"""Rerun B3 on the frozen 308 scopes and verify the exact identities of retained alerts."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "308-b3-initialization-filter"
sys.path.insert(0, str(PREVIOUS))
from retest import BASELINE, PARENT, ROOT, canonical, digest, file_hash, read, rel, review, save, scan_project

PLAN = read(HERE / "manifest.json")
ATOMIC = "filtered_atomic_initialization"


def one(key):
    source = next(p for p in (PARENT / "runtime-retest", PARENT / "compiler-retest", PARENT)
                  if (p / "runs" / key / "index.json").is_file())
    job = read(source / "projects.json")[key]
    baseline_path = PREVIOUS / "runs" / (key+".json.gz")
    baseline = read(baseline_path)
    originals = []
    for profile in baseline:
        path = ROOT / profile["baseline"]
        assert file_hash(path) == profile["baseline_sha256"]
        originals.append(read(path))
    historical = {(a["profile"], a["index"]): a
                  for a in read(source / "outcomes" / (key+".json.gz"))["items"] if a["detector"] == "B3"}
    profiles = []
    with TemporaryDirectory(prefix="b3-309-") as folder:
        reports = scan_project(key, job, Path(folder), originals, source)
        for number, (report, old, prior) in enumerate(zip(reports, originals, baseline, strict=True), 1):
            assert report["version"] == PLAN["scanner"] and report["implementation_sha256"] == PLAN["scanner_sha256"]
            assert set(report["detectors"]) == {"B3"}
            for field in ("sources", "config_sha256", "compiler", "scope_id", "instance_state"):
                assert report.get(field) == old.get(field), (key, field)
            assert report["run_config"]["source_selection"] == old["run_config"]["source_selection"]
            stage = report["detectors"]["B3"]
            assert (stage["frontend_status"], stage["analysis_status"]) == (prior["frontend"], prior["analysis"]), key
            source_hashes = {s["path"]:s["sha256"] for s in report["sources"]}
            rows = []
            for i, (item, before, original) in enumerate(zip(stage["items"], prior["items"],
                                                             old["detectors"]["B3"]["items"], strict=True)):
                keys = ("contract", "path", "entry", "line")
                assert all(item[k] == before[k] for k in keys) and item["evidence"] == original["evidence"], (key, i)
                status, stages, answer = review("B3", item, source / "receipts", False)
                wires = [s["request_sha256"] for s in stages]
                row = {k:item[k] for k in keys}
                row.update(status=status, previous_status=before["status"], previous_task=before["task"],
                           task=item["review_task_id"], requests=wires, previous_requests=before["requests"],
                           request_stages=[s["stage"] for s in stages],
                           previous_request_stages=before["request_stages"][:len(before["requests"])])
                if proof := item.get("atomic_initialization_proof"):
                    assert all(source_hashes[a["path"]] == a["sha256"] for a in proof["anchors"])
                    assert proof["audit_config_sha256"] == report["config_sha256"]
                    row["atomic_initialization_proof"] = proof
                if status == ATOMIC:
                    assert before.get("alert") and not wires and not row["task"] and answer is None, (key, i)
                    assert proof["coverage"] == "canonical_instances" and item["review_completion"]["status"] == "not_required"
                else:
                    assert status == before["status"] and row["task"] == before["task"] and wires == before["requests"], (key, i)
                    if status == "filtered_first_initialization":
                        assert item["initialization_proof"] == before["proof"], (key, i)
                    else:
                        assert answer == historical[number,i].get("answer"), (key, i)
                if aid := before.get("alert"):
                    row["previous_alert"] = aid
                    if status == "confirmed":
                        row["alert"] = digest(canonical(["B3", row["task"], source_hashes[item["path"]],
                                                          item["contract"], item["entry"], item["line"], answer]))
                        assert aid == row["alert"]
                rows.append(row)
            profiles.append(dict(baseline=rel(baseline_path), baseline_sha256=file_hash(baseline_path),
                                 scanner_sha256=report["implementation_sha256"], compiler=report["compiler"],
                                 config=report["config_sha256"], source_list_sha256=digest(canonical(report["sources"])),
                                 scope=prior["scope"], frontend=stage["frontend_status"], analysis=stage["analysis_status"], items=rows))
    save(HERE / "runs" / (key+".json.gz"), profiles)


def score(verify):
    seen, retained = set(), set()
    tasks = [set(), set()]
    calls = {k:[set(), set()] for k in ("decider", "taint")}
    proofs = []
    profiles = rows = 0
    frontend, analysis = Counter(), Counter()
    paths = [HERE / "runs" / (key+".json.gz") for key in BASELINE["projects"]]
    for key, path in zip(BASELINE["projects"], paths, strict=True):
        for p in read(path):
            profiles += 1
            assert p["scanner_sha256"] == PLAN["scanner_sha256"]
            assert file_hash(ROOT / p["baseline"]) == p["baseline_sha256"]
            frontend[p["frontend"]] += 1
            analysis[p["analysis"]] += 1
            for r in p["items"]:
                rows += 1
                for index, prefix in enumerate(("previous_", "")):
                    if task := r[prefix+"task"]:
                        tasks[index].add(task)
                    for stage, request in zip(r[prefix+"request_stages"], r[prefix+"requests"], strict=True):
                        calls[stage][index].add(request)
                if aid := r.get("previous_alert"):
                    seen.add((key, aid))
                if aid := r.get("alert"):
                    retained.add((key, aid))
                if proof := r.get("atomic_initialization_proof"):
                    proofs.append(dict(job=key, contract=r["contract"], entry=r["entry"], status=r["status"], proof=proof))
    before = read(PREVIOUS / "results.json")
    def groups(ledger, old):
        by_group = {name:{(job, alert) for job, alert, d in locations if d == "B3"} for name, locations in ledger.items()}
        assert sorted(name for name, aliases in by_group.items() if aliases & seen) == sorted(old)
        return {"before":old, "after":[name for name in old if by_group[name] & retained]}
    families = {k:groups({name:BASELINE["hits"][name] for name in before[k]["after"]}, before[k]["after"])
                for k in ("target_tp","other_tp")}
    metrics = {k:groups(BASELINE["claim_groups"][k], before[k]["after"]) for k in ("fp_groups","pending","other")}
    metrics["outside_cohort"] = groups(BASELINE["outside_cohort_hits"], before["outside_cohort"]["after"])
    task_counts = list(map(len,tasks))
    call_counts = {k:list(map(len,v)) for k,v in calls.items()}
    assert task_counts[0] == before["unique_tasks"][1]
    assert all(v[0] == before["requests_by_stage"][k][1] for k,v in call_counts.items())
    assert len(proofs) == 3 and all(x["before"] == x["after"] for x in families.values())
    result = dict(projects=len(paths), profiles=profiles, rows=rows, frontend=frontend, analysis=analysis,
                  **families, **metrics, unique_tasks=task_counts, requests_by_stage=call_counts, proofs=proofs)
    output = HERE / "results.json"
    pinned = HERE / "evaluation-lock.json"
    if verify:
        assert read(output) == result
    else:
        save(output, result)
    hashes = {rel(path):file_hash(path) for path in [HERE / "manifest.json", Path(__file__).resolve(), output, *paths]}
    if verify:
        assert hashes == read(pinned)
    else:
        save(pinned, hashes)
    print(f"{len(paths)} projects, {profiles} profiles; FP {len(metrics['fp_groups']['before'])} -> "
          f"{len(metrics['fp_groups']['after'])}; TP {len(families['target_tp']['after'])} + Other_TP {len(families['other_tp']['after'])}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--jobs", nargs="+", choices=BASELINE["projects"])
    cli.add_argument("--workers", type=int, default=6)
    cli.add_argument("--score-only", action="store_true")
    args = cli.parse_args()
    for name, checksum in PLAN["inputs"].items():
        assert file_hash(ROOT / name) == checksum, name
    locked = read(PREVIOUS / "evaluation-lock.json")
    for key in (args.jobs or BASELINE["projects"]):
        p = PREVIOUS / "runs" / (key+".json.gz")
        assert file_hash(p) == locked[rel(p)]
    if not args.score_only:
        failures = {}
        with ThreadPoolExecutor(args.workers) as pool:
            work = {pool.submit(one, key):key for key in args.jobs or BASELINE["projects"]}
            for task in as_completed(work):
                key = work[task]
                try:
                    task.result()
                    print("verified", key, flush=True)
                except Exception as exc:
                    failures[key] = repr(exc)
                    print("failed", key, repr(exc), flush=True)
        if failures:
            raise RuntimeError(failures)
    if not args.jobs:
        score(args.score_only)
