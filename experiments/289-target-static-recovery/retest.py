"""Reconcile static entries on the frozen audit builds. GT labels are used only for scoring."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HISTORY = HERE.parent / "284-scanner-audit-scope"
RETEST = runpy.run_path(str(HERE.parent / "286-scanner-static-inputs/retest.py"))
SCENARIOS = runpy.run_path(str(HERE.parent / "288-scanner-instance-state/validate.py"))
MANIFEST = json.loads((HERE / "manifest.json").read_bytes())
EXISTING = [
    ("36", "token", "transReward", "C1"),
    ("57", "AnyswapV4Router",
     "anySwapOutUnderlyingWithPermit,anySwapOutExactTokensForTokensUnderlyingWithPermit,anySwapOutExactTokensForNativeUnderlyingWithPermit", "C2"),
    ("124", "SynthVault", "depositForMember", "A1"),
    ("131", "PublicLock", "initialize", "B1,B3"),
    ("AC-REDEEM-COOLDOWN-01", "Vader", "redeemToMember", "A2"),
    ("173", "PoolRouter", "batch", "C1"),
]


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_inputs():
    for path, expected in MANIFEST["pinned_inputs"].items():
        assert digest((ROOT / path).read_bytes()) == expected, path
    assert digest(gzip.decompress((ROOT / MANIFEST["registry_snapshot"]).read_bytes())) == MANIFEST["registry_sha256"]


def target_set():
    aligned = read(HERE.parent / "285-target-gt-alignment/alignment.json")
    missing = {key: value for key, value in aligned.items() if value["development_hits"] and not value["current_hits"]}
    rules = {key: (host, names.split(","), codes.split(","))
             for key, host, names, codes in RETEST["TARGETS"] + EXISTING}
    assert len(missing) == len(rules) == 30
    targets = {}
    for key, value in missing.items():
        host, names, codes = rules[key.split("/")[-1]]
        assert set(codes) == set(value["development_hits"]), key
        targets[key] = {"cases": sorted({finding.rsplit("/", 1)[0] for finding in value["findings"]}),
                        "host": host, "entries": names, "detectors": codes}
    return targets


def matches(report, target):
    return RETEST["matches"](report, target["host"], target["entries"], target["detectors"])


def check_report(report):
    assert report["version"] == MANIFEST["scanner_version"]
    assert report["implementation_sha256"] == MANIFEST["implementation_sha256"]
    assert report["run_config"]["mode"] == "static_only"


def static_scan(project, options, output):
    command = [sys.executable, "-m", "scanner", "scan", str(project), *map(str, options),
               "--static-only", "--output", str(output)]
    proc = subprocess.run(command, cwd=ROOT / "Scanner", capture_output=True, text=True)
    if proc.returncode not in (0, 2) or not (output / "report.json").is_file():
        raise RuntimeError(proc.stderr or proc.stdout)
    report = read(output / "report.json")
    check_report(report)
    return report


def audit_builds(folder, targets):
    ledger = {key: {"target": target, "builds": {}} for key, target in targets.items()}
    sources, controls = {}, {}
    jobs = []
    for group in ("deployments", "formal-c4"):
        for job in read(HISTORY / group / "index.json")["jobs"]:
            cases = {case.partition("/")[2] for case in job["cases"]}
            keys = [key for key, target in targets.items() if cases.intersection(target["cases"])]
            if keys:
                codes = {d for key in keys for d in targets[key]["detectors"]}
                jobs.append((group, job, codes, keys))
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(RETEST["run_job"], folder, group, job, codes) for group, job, codes, _ in jobs]
        for (_, job, _, keys), future in zip(jobs, futures, strict=True):
            _, report, previous = future.result()
            check_report(report)
            old = read(previous)
            pin = previous.parents[1] / "pin.json"
            sources[job["id"]] = {"pin": str(pin.relative_to(ROOT)), "pin_sha256": digest(pin.read_bytes()),
                                  "previous_report": str(previous.relative_to(ROOT)), "previous_sha256": digest(previous.read_bytes()),
                                  "scope_sha256": report["config_sha256"], "compiler": report["compiler"]}
            for key in keys:
                ledger[key]["builds"][job["id"]] = {"before": matches(old, targets[key]), "current": matches(report, targets[key])}
            if job["id"].endswith(".reward-bep20-token"):
                options = ["--config", HISTORY / job["build"], "--audit-scope", HISTORY / job["scope"],
                           "--solc-js", HISTORY / job["solc"], "--detectors", "A2"]
                plain = static_scan(HISTORY / job["project"], options, folder / "original-gfa-scope")
                assert plain["sources"] == report["sources"] and plain["compiler"] == report["compiler"]
                controls["gfa"] = {"job": job["id"], "edges": read(folder / job["id"] / "scope/provenance.json")["edges"],
                                   "roots": {key: {"original_scope": matches(plain, targets[key]),
                                                   "expanded_scope": matches(report, targets[key])} for key in keys}}
    assert all(row["builds"] for row in ledger.values()) and "gfa" in controls
    return {"roots": ledger, "builds": sources, "scope_control": controls["gfa"]}


def candidate_positions(report):
    return sorted((code, item["path"], item["contract"], item["entry"], item["line"])
                  for code, result in report["detectors"].items() for item in result["items"])


def state_controls(folder, targets):
    frozen = read(HERE.parent / "288-scanner-instance-state/results.json")
    rows = []
    for sample in frozen:
        case = sample["case_id"]
        keys = [key for key, target in targets.items() if case in target["cases"]]
        if not keys:
            continue
        simulated = sample["state"]["scenario"] == "hypothetical_pair"
        run = folder / str(len(rows))
        run.mkdir()
        generated = SCENARIOS["sample"](case, sample["compiler"], run, simulated_pool=simulated)
        assert generated == sample
        codes = sorted({code for key in keys for code in targets[key]["detectors"]})
        options = ["--config", run / "build.json", "--solc-js", run / "solc.cjs", "--detectors", ",".join(codes)]
        off = static_scan(run / "project", options, run / "off")
        on = static_scan(run / "project", [*options, "--instance-state", run / "state.json"], run / "on")
        assert off["sources"] == on["sources"] and off["compiler"] == on["compiler"]
        before, after = candidate_positions(off), candidate_positions(on)
        rows.append({"case": case, "scenario": sample["state"]["scenario"], "detectors": codes,
                     "state_sha256": on["run_config"]["instance_state_sha256"],
                     "off_count": len(before), "on_count": len(after), "same_positions": before == after,
                     "positions_sha256": [digest(json.dumps(pos).encode()) for pos in (before, after)],
                     "roots": {key: {"off": matches(off, targets[key]), "on": matches(on, targets[key])} for key in keys}})
    return rows


def verify_results(targets):
    for name, expected in MANIFEST["outputs"].items():
        assert digest((HERE / name).read_bytes()) == expected, name
    audit = read(HERE / "audit.json")
    assert {key: row["target"] for key, row in audit["roots"].items()} == targets
    for build in audit["builds"].values():
        assert digest((ROOT / build["pin"]).read_bytes()) == build["pin_sha256"]
        assert digest((ROOT / build["previous_report"]).read_bytes()) == build["previous_sha256"]
    prior_static = read(HERE.parent / "286-scanner-static-inputs/results/alignment.json")
    before, after = set(), set()
    for key, row in audit["roots"].items():
        builds = row["builds"]
        if any(item["before"] for item in builds.values()):
            before.add(key)
        if any(item["current"] for item in builds.values()):
            after.add(key)
        short = key.split("/")[-1]
        if short in prior_static:
            assert {job["job"]: job["after"] for job in prior_static[short]} == {
                job: item["current"] for job, item in builds.items()}, key
    state = read(HERE / "state.json")
    scenarios = read(HERE.parent / "288-scanner-instance-state/results.json")
    cases = {case for target in targets.values() for case in target["cases"]}
    assert [(s["case"], s["scenario"]) for s in state] == [
        (s["case_id"], s["state"]["scenario"]) for s in scenarios if s["case_id"] in cases]
    assert all(s["off_count"] == s["on_count"] and s["same_positions"]
               and len(set(s["positions_sha256"])) == 1 for s in state)
    gfa = audit["scope_control"]["roots"]
    expanded = [key for key, arms in gfa.items() if not arms["original_scope"] and arms["expanded_scope"]]
    print(f"{len(targets)} GT, {len(audit['builds'])} builds: {len(before)} -> {len(after)} with entries, "
          f"{len(after - before)} recovered, {len(before - after)} lost. "
          f"GFA scope +{len(expanded)}. {len(state)} state controls with identical candidate positions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("comparison", choices=["audit", "state", "verify"])
    parser.add_argument("output", type=Path, nargs="?", help="Write a rebuilt comparison to a new JSON file")
    args = parser.parse_args()
    verify_inputs()
    if args.comparison == "verify":
        if args.output:
            parser.error("verify reads the frozen results and takes no output path")
        verify_results(target_set())
    else:
        if args.output is None or args.output.exists():
            parser.error("supply a new JSON file path to save the comparison")
        with TemporaryDirectory() as temp:
            function = audit_builds if args.comparison == "audit" else state_controls
            result = function(Path(temp), target_set())
        with args.output.open("x") as output:
            json.dump(result, output, ensure_ascii=False, indent=2)
            output.write("\n")
