"""Offline replay of experiment 299 with the archived Scanner, followed by root-level scoring."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GAP = HERE.parent / "289-target-static-recovery/audit.json"
PREVIOUS = HERE.parent / "294-target-candidate-review/scores.json"
HISTORICAL = HERE.parent / "298-overgrant-evaluation-r409/results.json"
FAMILY = {"B1": "init", "B2": "role", "B3": "business-config-address", "C2": "identity"}


def read(path):
    return json.loads(path.read_bytes())


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def restore_scanner(manifest, directory):
    parent = HERE.parent / "295-project-input-recovery/manifest.json"
    assert file_hash(parent) == manifest["sha256"][parent.relative_to(ROOT).as_posix()]
    archive = parent.parent / f"scanner-{manifest['scanner_version']}.tar.gz"
    assert file_hash(archive) == read(parent)["files_sha256"][archive.relative_to(ROOT).as_posix()]
    with tarfile.open(archive) as data:
        data.extractall(path=directory, filter="data")
    sys.path.insert(0, directory)
    from scanner import review
    assert Path(review.__file__).resolve().is_relative_to(Path(directory).resolve())


def score(manifest):
    from run import run
    run(verify=True)
    queue = read(HERE / "queue.json")
    refs = read(HERE / "references.json")
    outcomes = read(HERE / "outcomes.json")
    judgments = read(HERE / "adjudications.json")
    active = read(ROOT / manifest["cohort"]["cohort"])["included"]
    old_gap = set(read(GAP)["roots"])
    prior = read(PREVIOUS)["roots"]
    historical = read(HISTORICAL)["roots"]
    registry = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert sha256(registry).hexdigest() == manifest["registry_sha256"]
    cases = {case["case_id"]: case for case in json.loads(registry)["cases"]}
    assert set(queue) == set(outcomes["results"]) == set(judgments)
    assert set(refs) == {item["root"] for item in queue.values()}
    assert set(prior) <= old_gap & set(active) and set(prior).isdisjoint(refs)

    roots = {}
    for gt, ref in refs.items():
        case, finding = ref["finding"].rsplit("/", 1)
        assert finding and ref["finding"] in active[gt]["findings"]
        assert cases[case]["evaluation_reference"]["sha256"] == ref["reference_sha256"]
        candidates = []
        for task, item in queue.items():
            if item["root"] != gt:
                continue
            result = outcomes["results"][task]
            judgment = judgments[task]
            family = item["detector"]
            assert isinstance(judgment["same_root"], bool) and judgment["basis"]
            assert family == result["detector"]
            assert not judgment["same_root"] or result["status"] == "confirmed"
            steps = []
            for stage in result["stages"]:
                record = read(HERE / "requests" / (stage["request_sha256"] + ".json"))
                steps.append(dict(stage=stage["stage"], choice=stage.get("choice"),
                                  receipt="receipts/" + record["receipt"]))
            candidates.append(dict(task=task, detector=family, contract=item["contract"], entry=item["entry"],
                                   line=item["line"], status=result["status"], same_root=judgment["same_root"],
                                   basis=judgment["basis"], stages=steps))
        matched = sorted({row["detector"] for row in candidates if row["same_root"]})
        targets = historical[gt]["detector_targets"]
        roots[gt] = dict(project=ref["project"], finding=ref["finding"], original_target_gap=gt in old_gap,
                         hit=bool(matched), hit_detectors=matched,
                         original_target_detectors_hit=[family for family in matched if FAMILY[family] in targets],
                         candidates=candidates)

    recovered = {gt for gt, row in roots.items() if row["hit"]}
    remaining = (old_gap & set(active)) - set(prior) - set(roots)
    summary = dict(tested_roots=len(roots), same_root=len(recovered), examined_candidates=len(queue),
                   matched_candidates=sum(row["same_root"] for row in judgments.values()),
                   by_status=dict(Counter(result["status"] for result in outcomes["results"].values())),
                   original_targets_tested=len(old_gap & set(roots)), original_targets_recovered=len(old_gap & recovered),
                   recovered_by_original_target_family=sum(bool(r["original_target_detectors_hit"])
                                                           for r in roots.values() if r["original_target_gap"]),
                   previous_hits=sum(bool(r["hit"]) for r in prior.values()), active_original_roots=len(old_gap & set(active)),
                   cumulative_original_hits=len(old_gap & recovered) + sum(bool(r["hit"]) for r in prior.values()),
                   previous_misses=sorted(gt for gt,r in prior.items() if not r["hit"]),
                   original_roots_without_review=sorted(remaining), retired_original_roots=sorted(old_gap - set(active)))
    counts, files = {}, {}
    for stage, wires in outcomes["requests"].items():
        counts[stage] = {"new": 0, "reused": 0}
        for wire in wires:
            path = HERE / "requests" / (wire + ".json")
            record = read(path)
            receipt = HERE / "receipts" / record["receipt"]
            assert read(receipt)["wire_sha256"] == wire == record["wire"] and record["stage"] == stage
            if record["origin"] == "299":
                assert record["transport"]["source"] == "live" and record["transport"]["request_sha256"] == wire
                counts[stage]["new"] += 1
            else:
                counts[stage]["reused"] += 1
            files[path] = file_hash(path)
            files[receipt] = file_hash(receipt)
    assert set((HERE / "requests").glob("*.json")) == {p for p in files if p.parent.name == "requests"}
    assert set((HERE / "receipts").rglob("*.json")) == {p for p in files if (HERE / "receipts") in p.parents}
    assert not list((HERE / "receipts").rglob("*.pending"))
    for path in [GAP, PREVIOUS, HISTORICAL, HERE/"manifest.json", HERE/"cache-probe.json", HERE/"outcomes.json",
                 HERE/"adjudications.json", HERE/"run.py", HERE/"verify.py"]:
        files[path] = file_hash(path)
    verification = {path.relative_to(ROOT).as_posix(): sha for path,sha in sorted(files.items())}
    return dict(summary=summary, requests=counts, roots=roots), verification


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze", action="store_true", help="首次保存计分、完成状态和文件指纹")
    args = cli.parse_args()
    manifest = read(HERE / "manifest.json")
    with TemporaryDirectory() as directory:
        restore_scanner(manifest, directory)
        results, pins = score(manifest)
    checkpoint = dict(stage="root_review_complete", roots=len(results["roots"]), reviewed=len(results["roots"]),
                      candidates=results["summary"]["examined_candidates"], same_root=results["summary"]["same_root"],
                      requests=results["requests"])
    tables = {"results.json": results, "checkpoint.json": checkpoint, "verification.json": pins}
    if args.freeze and not (HERE / "verification.json").exists():
        from run import save
        for name, data in tables.items():
            save(HERE / name, data)
    else:
        for name, data in tables.items():
            assert read(HERE / name) == data, name
    print(json.dumps(dict(summary=results["summary"], requests=results["requests"]), ensure_ascii=False))
