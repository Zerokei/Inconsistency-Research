"""Reconstitute the registered project build scopes. Detector answers are never exported."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EX = ROOT / "experiments"
ARCHIVE = EX / "303-scanner-037-full-rescan"
BASE = EX / "284-scanner-audit-scope"
PROJECTS = ROOT / "datasets/scanner_inputs/r405/projects"
sys.path.insert(0, str(ROOT / "Scanner"))
from scanner.source import canonical, load_audit_scope


def read(path):
    raw = Path(path).read_bytes()
    return json.loads(gzip.decompress(raw) if str(path).endswith(".gz") else raw)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
    if path.suffix == ".gz":
        encoded = gzip.compress(encoded, compresslevel=4, mtime=0)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(encoded)
    temp.replace(path)


def source_bytes(digest):
    raw = gzip.decompress((ARCHIVE / "sources" / digest[:2] / (digest + ".gz")).read_bytes())
    if sha(raw) != digest:
        raise ValueError(digest)
    return raw


def compiler(version):
    short = version.split("+")[0]
    name = "solc-" + short.replace(".", "-")
    candidates = [EX / "17-generic-expansion-validation/environment/solcjs/node_modules" / name,
                  EX / "16-gt-evidence-sufficiency-audit/environment/solcjs/node_modules" / name]
    if short == "0.8.1":
        candidates.insert(0, EX / "17-generic-expansion-validation/environment/solcjs-exact/0.8.1")
    binary = next((p / "soljson.js" for p in candidates if (p / "soljson.js").is_file()), None)
    if not binary:
        raise ValueError(version)
    return {"path": str(binary.relative_to(ROOT)), "sha256": sha(binary.read_bytes()), "version": version}


@lru_cache
def deployments():
    impl = runpy.run_path(str(EX / "291-project-audit-scope/projects.py"))
    return impl["inventory"](), impl["export"]


@lru_cache
def contests(group):
    return {r["id"]: r for r in read(BASE / group / "index.json")["jobs"]}


def build_files(job, key, temp):
    if job["kind"] == "registered":
        names = read(PROJECTS / "index.json")
        name = job.get("registered") or key
        name = names["aliases"].get(name, name)
        folder = PROJECTS / names["projects"][name]["directory"]
        meta = read(folder / "provenance.json")
        profiles = meta.get("profiles") if meta["schema"] == "scanner-project-input/v1" else None
        profiles = profiles or [{"config": "build.json"}]
        return folder / "scope.txt", [folder / p["config"] for p in profiles]
    if job["kind"] == "contest":
        info = contests(job["group"])[key]
        return BASE / info["scope"], [BASE / info["build"]]
    inventory, export = deployments()
    folder = temp / "input"
    meta = export(job["project"], job["scenario"], inventory[job["project"]][job["scenario"]], folder)
    return folder / "scope.txt", [folder / p["config"] for p in meta["analysis_profiles"]]


def scenario(item):
    key, job = item
    parent = next(p for p in [ARCHIVE / "runtime-retest", ARCHIVE / "compiler-retest", ARCHIVE]
                  if (p / "runs" / key / "index.json").is_file())
    profiles = read(parent / "runs" / key / "index.json")["profiles"]
    with TemporaryDirectory(prefix="rg313-scope-") as folder:
        scopefile, builds = build_files(job, key, Path(folder))
        scope = load_audit_scope(scopefile)
        result = []
        for index, (meta, build) in enumerate(zip(profiles, builds, strict=True), 1):
            fp = ROOT / meta["path"]
            if sha(fp.read_bytes()) != meta["sha256"]:
                raise ValueError(meta["path"])
            # Only source identity, input selection and compiler settings leave the archive.
            locked = read(fp)
            config = read(build)
            identity = sha(canonical({"audit_scope": scope, "build_config": config}))
            if identity != meta["config_sha256"] or scope["sha256"] != meta["scope_sha256"]:
                raise ValueError(f"Scope/config fingerprint mismatch: {key}/{index}")
            result.append(dict(number=index, scope_sha256=scope["sha256"], config_sha256=identity,
                               compiler=compiler(locked["compiler"]), settings=locked["run_config"]["settings"],
                               sources=locked["sources"], sections=config.get("dependency_only_sections", {})))
        return key, {"scope_complete": job["scope_complete"], "profiles": result}


def freeze(workers=4):
    pointer = read(ROOT / "datasets/cohorts/current.json")
    path = ROOT / pointer["cohort"]
    if sha(path.read_bytes()) != pointer["cohort_sha256"]:
        raise ValueError("Cohort hash")
    cohort = read(path)
    cases = {f.split("/", 1)[0] for r in cohort["included"].values() for f in r["findings"]}
    inventory = read(ARCHIVE / "projects.json")
    projects = {k: v for k, v in inventory.items() if any(c in {"test_cases/" + n for n in cases} for c in v["cases"])}
    grouped = {r: sorted(k for k, v in projects.items()
                         if any("test_cases/" + f.split("/", 1)[0] in v["cases"] for f in info["findings"]))
               for r, info in cohort["included"].items()}
    if not all(grouped.values()):
        raise ValueError("Unmapped roots")
    save(HERE / "evaluation" / "cohort-scenarios.json", grouped)
    deployments()  # Prepare shared read-only inventory before accessing it from workers.
    with ThreadPoolExecutor(workers) as pool:
        projects = dict(pool.map(scenario, sorted(projects.items())))
    save(HERE / "inputs.json.gz", projects)
    print(f"{len(projects)} scenarios; {sum(len(v['profiles']) for v in projects.values())} builds")


if __name__ == "__main__":
    freeze()
