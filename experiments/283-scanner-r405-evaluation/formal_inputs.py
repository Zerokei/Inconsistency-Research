"""Freeze and export the registered production inputs for the r405 Scanner evaluation."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INTAKE = HERE.parent / "282-scanner-source-intake"
PLAN = HERE / "formal-inputs.json"
CHECK = HERE / "formal-preflight.json"
sys.path.insert(0, str(INTAKE))
from formal import checked_bytes, frozen, source_input
from pack import BLOCK_FLAGS, STORE, digest, frozen_rows, target_names, write_json
from inputs import checked_sources, read_project, write_project

LAYER = "test_cases"
YIELD = "yield-m7"
PHOENIX = "dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report"
CARROT = "dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report"
GFA = "dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report"
TIME = "dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report"
ALP = "dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report"
BABY = "dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report"
P404 = "dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report"
FIXTURE = {
    "path": "datasets/test_cases/yield-m7/description/assets/audit-fixtures/pool-address-r1.json",
    "sha256": "8aa42ba034ad577dc2325681c189950042f0dafb64bee6b2ee947072021fb1f9",
}
DECLARATION_STATUS = {"explicit_declarations", "registered_filename", "single_registered_declaration", "dependency_only"}


def _rows():
    audit = HERE.parent / "281-scanner-source-readiness"
    ref = json.loads((audit / "manifest.json").read_bytes())["snapshots"]["datasets/manifest.json"]
    raw = gzip.decompress((audit / ref["snapshot"]).read_bytes())
    if digest(raw) != ref["sha256"]:
        raise ValueError("Frozen registry SHA-256 differs")
    return ref["sha256"], {r["case_id"]: r for r in json.loads(raw)["cases"]
                            if Path(r["directory"]).parent.name == LAYER}


def _package_jobs():
    raw = (STORE / "index.json").read_bytes()
    index = json.loads(raw)
    if index["registry_version"] != 405:
        raise ValueError("Expected r405 Scanner inputs")
    jobs = defaultdict(list)
    for path, entry in sorted(index["packages"].items()):
        if not path.startswith(LAYER + "/"):
            continue
        sha = entry["descriptor_sha256"]
        doc = json.loads(checked_bytes(STORE / path, sha))
        if doc["layer"] != LAYER or doc["case_id"] != Path(path).parts[1]:
            raise ValueError(f"Package identity differs: {path}")
        checked_sources(doc)
        jobs[doc["case_id"]].append({"package": path, "sha256": sha,
                                     "status": entry["status"]})
    return digest(raw), jobs


def _canonical_units(files):
    # The same registered flattened bytes can be indexed under more than one name.
    # Use one compiler identity per digest and retain every registered alias.
    unique = {}
    for unit, path, sha, names, sections in sorted(files):
        if sha in unique:
            binding = unique[sha]
            if binding["sections"] != sections:
                raise ValueError(f"Conflicting registered dependency scopes: {path}")
            binding["registered"].append(path)
            binding["contracts"] = sorted(set(binding["contracts"]) | set(names))
        else:
            unique[sha] = {"unit": unit, "registered": [path], "sha256": sha,
                           "contracts": names, "sections": sections}
    return sorted(unique.values(), key=lambda r: r["unit"])


def _direct_jobs(case, entries, evidence, decisions):
    case_id = case["case_id"]
    records = frozen_rows()[(LAYER, case_id)]
    groups = defaultdict(list)
    settings_by_compiler = {}
    used = set()
    for file in entries:
        path = file["path"]
        if BLOCK_FLAGS.intersection(records[path].get("source_flags", [])):
            raise ValueError(f"Blocked source in a direct compilation: {path}")
        unit, sources, settings, proof = source_input(file, evidence[path])
        if len(sources) != 1:
            raise ValueError(f"Unpackaged source requires an additional dependency closure: {path}")
        if Path(path).name in decisions:
            used.add(Path(path).name)
        requested = decisions.get(Path(path).name)
        names, sections, reason = target_names(unit, path, sources[unit], records[path], requested)
        if reason not in DECLARATION_STATUS:
            raise ValueError(f"Unconfirmed declaration scope: {path} ({reason})")
        compiler = proof["recorded_compiler"]
        saved_settings = settings_by_compiler.setdefault(compiler, settings)
        if saved_settings != settings:
            raise ValueError(f"Settings conflict for {case_id} {compiler}")
        groups[compiler].append((unit, path, file["sha256"], names, sections))
    if used != decisions.keys():
        raise ValueError(f"Scope overrides did not match the frozen registry: {case_id}")
    jobs = {}
    for compiler, files in sorted(groups.items()):
        units = _canonical_units(files)
        config = _scope(units, settings_by_compiler[compiler])
        if not config["production"]:
            raise ValueError(f"Direct job has no target: {case_id} {compiler}")
        name = "registry-" + compiler.split("+")[0]
        if name in jobs:
            raise ValueError(f"Direct job identity conflict: {case_id} {name}")
        jobs[name] = {"compiler": compiler, "sources": units, "scope": config}
        if case_id == YIELD:
            jobs[name]["fixture"] = FIXTURE
    return jobs


def _scope(units, settings):
    targets = {r["unit"]: r["contracts"] for r in units if r["contracts"]}
    return {
        "production": sorted(targets),
        "dependencies": sorted(r["unit"] for r in units if not r["contracts"]),
        "contracts": targets,
        "dependency_only_sections": {
            r["unit"]: [{**section, "section_sha256": section["sha256"], "sha256": r["sha256"]}
                         for section in r["sections"]]
            for r in units if r["sections"]
        },
        "remappings": settings.get("remappings", []),
        "compiler_settings": {key: settings[key] for key in ("optimizer", "viaIR", "evmVersion", "libraries")
                              if key in settings},
    }


def _context(case):
    assets = []
    for asset in case["assets"]:
        path = Path(asset["path"])
        if path.name == "instance-bindings.json" or path.parent.name == "storage-snapshots":
            raw = json.loads(checked_bytes(ROOT / path, asset["sha256"]))
            if "execution_observation" in raw or raw.get("kind") == "execution_observation":
                continue
            assets.append({"path": path.as_posix(), "sha256": asset["sha256"]})
    return assets


def build_plan():
    registry_sha, registry = _rows()
    sources = {r["case_id"]: r for r in frozen("cases.json")["cases"] if r["case_id"] in registry}
    evidence = {r["registered_source"]: r for r in frozen("formal-evidence.json.gz")["rows"]}
    specs = json.loads((HERE / "formal-scopes.json").read_bytes())
    index_sha, package_jobs = _package_jobs()
    if registry.keys() != sources.keys() or not package_jobs.keys() <= registry.keys():
        raise ValueError("Formal readiness and registry membership differ")
    result = {"registry_version": 405, "registry_sha256": registry_sha,
              "sidecar_index_sha256": index_sha, "cases": {}}
    known_gaps = json.loads((HERE / "formal-gaps.json").read_bytes())
    if not known_gaps.keys() <= registry.keys():
        raise ValueError("Context gap for unregistered case")
    for case_id, row in registry.items():
        ready_packages = package_jobs.get(case_id, [])
        direct = {} if ready_packages else _direct_jobs(
            row, sources[case_id]["sources"], evidence, specs["declarations"].get(case_id, {}))
        if not (any(r["status"] == "ready" for r in ready_packages) or direct):
            raise ValueError(f"No production job for {case_id}")
        excluded = [{k: f[k] for k in ("path", "sha256", "source_flags")}
                    for f in row["source_files"] if BLOCK_FLAGS.intersection(f.get("source_flags", []))]
        case = {"packages": ready_packages, "direct": direct, "excluded": excluded,
                "neutral_context_artifacts": _context(row), "gaps": known_gaps.get(case_id, [])}
        if direct:
            case["scope_basis"] = specs["basis"].get(case_id, specs["basis"]["default"])
            materialized = {source for job in direct.values() for item in job["sources"]
                            for source in item["registered"]}
        else:
            materialized = set()
            for job in ready_packages:
                descriptor = json.loads(checked_bytes(STORE / job["package"], job["sha256"]))
                materialized.update(descriptor["registered_sources"].values())
        expected = {f["path"] for f in row["source_files"]} - {f["path"] for f in excluded}
        if materialized != expected:
            raise ValueError(f"Registered scope differs for {case_id}: {sorted(expected ^ materialized)}")
        result["cases"][case_id] = case
    return result


@lru_cache(maxsize=1)
def _plan():
    return json.loads(PLAN.read_bytes())


def formal_jobs():
    return {
        case_id: [
            *({"package": r["package"]} for r in case["packages"] if r["status"] == "ready"),
            *({"direct": direct} for direct in case["direct"]),
        ]
        for case_id, case in _plan()["cases"].items()
    }


def formal_gaps():
    return {case_id: case["gaps"] for case_id, case in _plan()["cases"].items() if case["gaps"]}


def _load_direct(case_id, direct):
    spec = _plan()["cases"][case_id]["direct"][direct]
    registry = frozen_rows()[(LAYER, case_id)]
    sources = {}
    for item in spec["sources"]:
        for path in item["registered"]:
            r = registry[path]
            if (r["sha256"] != item["sha256"] or BLOCK_FLAGS.intersection(r.get("source_flags", []))):
                raise ValueError(f"Source is outside the direct input scope: {path}")
            raw = checked_bytes(ROOT / path, item["sha256"])
        sources[item["unit"]] = raw
    return spec, sources


def _fixture(spec, folder):
    record = spec.get("fixture")
    if not record:
        return
    data = json.loads(checked_bytes(ROOT / record["path"], record["sha256"]))
    unit, = (item["unit"] for item in spec["sources"] if item["sha256"] == data["source_sha256"])
    if data["kind"] != "synthetic_audit_fixture" or data["case_id"] != YIELD:
        raise ValueError("Unexpected Scanner fixture kind")
    # The adapter accepts the local lookup and exact source identity only.
    fixture = {key: data[key] for key in ("kind", "source_sha256", "instances", "lookup")}
    fixture["source_unit"] = unit
    write_json(folder / "fixture.json", fixture)


def _write_direct(spec, sources, folder):
    project = write_project(folder, {"config": spec["scope"]}, sources)
    _, files, settings, _ = read_project(project, folder / "scope.json")
    if {row["path"]: row["sha256"] for row in files} != {n: digest(raw) for n, raw in sources.items()}:
        raise ValueError("Scanner read back different input bytes")
    if {row["path"]: row["contracts"] for row in files if row["role"] == "production"} != spec["scope"]["contracts"]:
        raise ValueError("Scanner read back a different production allowlist")
    loader = json.dumps(str(INTAKE / "compiler.cjs"))
    version = json.dumps(spec["compiler"].split("+")[0])
    (folder / "solc.cjs").write_text(f"module.exports = require({loader}).load({version});\n")
    _fixture(spec, folder)
    return files, settings


def export_direct(case_id, direct, dest):
    spec, sources = _load_direct(case_id, direct)
    dest = Path(dest).resolve()
    if dest.exists():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=dest.parent))
    try:
        _write_direct(spec, sources, work)
        os.rename(work, dest)
    finally:
        if work.exists():
            shutil.rmtree(work)
    return dest


def verify_direct(workers):
    keys = [(case_id, j["direct"]) for case_id, jobs in formal_jobs().items()
            for j in jobs if "direct" in j]

    def batch(part):
        jobs = []
        for case_id, direct in part:
            spec, sources = _load_direct(case_id, direct)
            with tempfile.TemporaryDirectory() as folder:
                files, settings = _write_direct(spec, sources, Path(folder))
            jobs.append({"id": f"{case_id}/{direct}", "compiler": spec["compiler"],
                         "settings": settings, "sources": files})
        run = subprocess.run(["node", "--max-old-space-size=3500", str(INTAKE / "check.cjs")],
                             input=json.dumps(jobs), text=True, capture_output=True, cwd=ROOT, check=True)
        results = [json.loads(line) for line in run.stdout.splitlines()]
        if {j["id"] for j in jobs} != {r["id"] for r in results}:
            raise ValueError("Missing direct compilation receipt")
        return results

    chunks = [keys[i:i + 5] for i in range(0, len(keys), 5)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        status = {row["id"]: {k: v for k, v in row.items() if k != "id"}
                  for part in pool.map(batch, chunks) for row in part}
    return {"plan_sha256": digest(PLAN.read_bytes()), "jobs": status}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["freeze", "verify"])
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if args.mode == "freeze":
        plan = build_plan()
        write_json(PLAN, plan)
        print(f"{len(plan['cases'])} formal cases")
    else:
        result = verify_direct(args.workers)
        write_json(CHECK, result)
        failed = [name for name, r in result["jobs"].items() if r["status"] != "ready"]
        print(f"{len(result['jobs']) - len(failed)}/{len(result['jobs'])} ready direct jobs")
        if failed:
            print(*failed, sep="\n")
            sys.exit(1)
