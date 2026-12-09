"""Compare the two independent inputs of the existing static scanner, without model calls."""
import argparse
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = json.loads((HERE / "manifest.json").read_bytes())
STATES = runpy.run_path(str(HERE.parent / "288-scanner-instance-state/validate.py"))
AUDIT = runpy.run_path(str(HERE.parent / "289-target-static-recovery/retest.py"))


def compare(folder):
    project_file = ROOT / MANIFEST["project"]
    assert sha256(project_file.read_bytes()).hexdigest() == MANIFEST["project_sha256"]
    registry = gzip.decompress((ROOT / MANIFEST["registry"]).read_bytes())
    assert sha256(registry).hexdigest() == MANIFEST["registry_sha256"]
    pack = json.loads(project_file.read_bytes())
    scenario = STATES["sample"](STATES["GYM"], MANIFEST["compiler"], folder, simulated_pool=True)
    frozen = AUDIT["read"](HERE.parent / "288-scanner-instance-state/results.json")
    assert scenario == next(row for row in frozen if row["state"]["scenario"] == "hypothetical_pair")
    target = AUDIT["read"](HERE.parent / "289-target-static-recovery/audit.json")["roots"]["13"]["target"]
    project = folder / "project"
    pool_file = scenario["state"]["instances"]["pool"]["source"]
    records = []
    for role in ("dependency", "production"):
        build = deepcopy(pack["config"])
        if role == "dependency":
            build["production"].remove(pool_file)
            build["dependencies"].append(pool_file)
        config = folder / (role + ".json")
        STATES["save"](config, build)
        for known in (False, True):
            state = deepcopy(scenario["state"])
            if not known:
                state["facts"] = []
            path = folder / ("known.json" if known else "unknown.json")
            STATES["save"](path, state)
            options = ["--config", str(config), "--solc-js", str(folder / "solc.cjs"), "--instance-state", str(path)]
            checked = subprocess.run(
                [sys.executable, "-m", "scanner", "state", str(project), *options, "--queries", str(folder / "queries.json")],
                cwd=ROOT / "Scanner", capture_output=True, text=True, check=True)
            read, = json.loads(checked.stdout)["reads"]
            assert (read["status"], read.get("target")) == (("known", "pool") if known else ("unknown", None))
            report = AUDIT["static_scan"](project, [*options, "--detectors", "A2"], folder / f"run-{role}-{known}")
            assert {s["path"]: s["sha256"] for s in report["sources"]} == pack["sources"]
            items = report["detectors"]["A2"]["items"]
            hits = [{"status": item["status"], "path": item["path"], "line": item["line"],
                     "resolution": sorted({edge["resolution"] for edge in item["evidence"]["edges"]})}
                    for item in items if item["contract"] == target["host"] and item["entry"].split("(")[0] in target["entries"]]
            records.append({"pool_role": role, "state_read": read["status"], "scope_sha256": report["config_sha256"],
                            "state_sha256": report["run_config"]["instance_state_sha256"],
                            "compiler": report["compiler"], "a2_candidates": len(items), "matching_entries": hits})
    return records


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--output", type=Path, help="Save to a new file; default compares with frozen results")
    args = cli.parse_args()
    if args.output and args.output.exists():
        cli.error("choose a new output path")
    with TemporaryDirectory() as temp:
        records = compare(Path(temp))
    if args.output:
        with args.output.open("x") as dest:
            json.dump(records, dest, ensure_ascii=False, indent=2)
            dest.write("\n")
    elif records != json.loads((HERE / "results.json").read_bytes()):
        raise SystemExit("Current results differ from the frozen comparison")
    for arm in records:
        print(arm["pool_role"], arm["state_read"], arm["a2_candidates"], arm["matching_entries"])
