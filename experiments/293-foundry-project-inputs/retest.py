"""Compare fixed production files with and without recovered dependencies and Foundry mappings."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from foundry_project import declarations, export, registered_input, verify_compilation
from scanner.source import auxiliary_source, canonical, digest, imports, load_audit_scope, read_project

M = json.loads((HERE / "manifest.json").read_bytes())
ORIGINAL = ROOT / M["original"]
BUNDLE = ROOT / M["bundle"]
SOLC = HERE.parent / "17-generic-expansion-validation/environment/solcjs/node_modules/solc-0-8-17"


def checked(path, sha):
    data = path.read_bytes()
    if digest(data) != sha:
        raise ValueError(f"冻结材料指纹不符 {path}")
    return data


def scan(arm, root, config, scope, dest):
    _, files, settings, _ = read_project(root, config, load_audit_scope(scope))
    hashes = {s["path"]: s["sha256"] for s in files}
    missing = [(f["path"], literal) for f in files for literal, path in imports(f["path"], f["text"], settings["remappings"])
               if path not in hashes]
    stage = dest / ("scan-" + arm)
    run = subprocess.run([sys.executable, "-m", "scanner", "scan", root, "--config", config, "--audit-scope", scope,
                          "--solc-js", SOLC, "--detectors", M["cohort"]["family"], "--static-only", "--output", stage],
                         cwd=ROOT / "Scanner", text=True, capture_output=True)
    if run.returncode not in (0, 2) or not (stage / "report.json").exists():
        raise RuntimeError(run.stderr or run.stdout)
    report = json.loads((stage / "report.json").read_bytes())
    assert report["implementation_sha256"] == M["scanner_sha256"] and report["run_config"]["mode"] == "static_only"
    assert report["run_config"]["source_selection"]["sha256"] == M["original_sha256"]["scope.solidity.txt"]
    assert report["compiler"].split("+")[0] == M["compiler"]
    assert {f["path"]: f["sha256"] for f in report["sources"]} == hashes
    assert all(not auxiliary_source(Path(p)) for p in hashes)
    detector = report["detectors"][M["cohort"]["family"]]
    roles = {f["path"]: f["role"] for f in report["sources"]}
    assert {p for p, role in roles.items() if role == "production"} == set(load_audit_scope(scope)["paths"])
    hosts = {name for s in files if s["role"] == "production" for name in declarations(s["text"].encode())}
    assert all(x["contract"] in hosts and x["path"] in roles for x in detector["items"])
    # Score only after the scanner has completed.
    matches = [{k: x[k] for k in ("path", "contract", "entry", "line", "status")} for x in detector["items"]
               if x["contract"] == M["cohort"]["host"] and x["entry"].split("(")[0] == M["cohort"]["entry"]]
    typed = Counter(f["role"] for f in detector["source_coverage"] if f["mode"] == "typed")
    return arm, {"compiler": report["compiler"], "scope_sha256": report["run_config"]["source_selection"]["sha256"],
                 "sources_sha256": digest(canonical(report["sources"])), "config_sha256": report["config_sha256"],
                 "production": sum(r == "production" for r in roles.values()), "dependency": sum(r == "dependency" for r in roles.values()),
                 "typed_production": typed["production"], "typed_dependency": typed["dependency"],
                 "unresolved_imports": len(missing), "distinct_missing_names": len({s for _, s in missing}),
                 "E3_candidates": len(detector["items"]), "reported_hosts": sorted({x["contract"] for x in detector["items"]}),
                 "entries_declared_in_dependency": sum(roles[x["path"]] == "dependency" for x in detector["items"]), "matches": matches}


def compare(folder):
    if digest(gzip.decompress((ROOT / M["registry_snapshot"]).read_bytes())) != M["registry_sha256"]:
        raise ValueError("registry 指纹不符")
    checked(SOLC / "soljson.js", M["soljson_sha256"])
    for directory, pins in [(ORIGINAL, M["original_sha256"]), (BUNDLE, M["bundle_sha256"])]:
        for name, sha in pins.items():
            checked(directory / name, sha)
    archived = json.loads(gzip.decompress((ORIGINAL / "sources.json.gz").read_bytes()))
    snapshot = json.loads((ORIGINAL / "provenance.json").read_bytes())
    old = folder / "old"
    for name, content in archived.items():
        assert digest(content.encode()) == snapshot["sources"][name]["sha256"]
        file = old / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content.encode())

    restored = folder / "restored"
    current = registered_input(M["project_id"])
    assert current == BUNDLE
    export(current, restored)
    metadata = json.loads((BUNDLE / "provenance.json").read_bytes())
    assert metadata["audit_pin"] == M["audit_pin"] and set(s.lower() for s in metadata["submodules"].values()) == {
        pin.lower() for pin in [M["audit_pin"], *M["library_pins"]]}
    scope = restored / "scope.txt"
    for name in load_audit_scope(scope)["paths"]:
        assert (restored / "project" / name).read_bytes() == (old / name).read_bytes()
    _, files, settings, _ = read_project(restored / "project", restored / "build.json", load_audit_scope(scope))
    compilation = verify_compilation({s["path"]: s["text"] for s in files}, settings,
                                     {p: r["imports"] for p, r in metadata["sources"].items()}, M["compiler"], SOLC)
    assert compilation == metadata["compilation"]
    jobs = [("original", old, ORIGINAL / "build.json"),
            ("sources_only", restored / "project", ORIGINAL / "build.json"),
            ("mappings_only", old, restored / "build.json"),
            ("restored", restored / "project", restored / "build.json")]
    with ThreadPoolExecutor(max_workers=2) as executor:
        calls = [executor.submit(scan, *args, scope, folder) for args in jobs]
        arms = dict(call.result() for call in calls)
    return {"registry_version": M["registry_version"], "gt": M["cohort"]["scored_gt"],
            "compiled_imports": compilation, "arms": arms}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="另存新结果，缺省复算并核对冻结结果")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        result = compare(Path(temp))
    if args.output:
        with args.output.open("x") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    elif result != json.loads(checked(HERE / "results.json", M["results_sha256"])):
        raise SystemExit("复测与冻结结果不符")
    for arm, row in result["arms"].items():
        print(arm, f"{row['typed_production']}/{row['production']} typed", len(row["matches"]), "matching")
