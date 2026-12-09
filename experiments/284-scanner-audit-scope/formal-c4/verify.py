"""Verify frozen Code4rena audit scope and optionally check typed solc AST coverage."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

from prepare import EXPERIMENT, HERE, ROOT, digest, write_atomic
from scanner.source import imports, load_audit_scope, read_project

COMPILE = """
const fs = require("node:fs");
const solc = require(process.argv[1]);
const raw = fs.readFileSync(0, "utf8");
const compile = solc.compileStandardWrapper || solc.compile;
const output = JSON.parse(compile.call(solc, raw));
console.log(JSON.stringify({
  compiler: solc.version(),
  asts: Object.keys(output.sources || {}).filter(s => output.sources[s].ast).sort(),
  errors: (output.errors || []).filter(e => e.severity === "error").slice(0, 8)
    .map(e => ({file:e.sourceLocation?.file, message:e.message}))
}));
"""


def verify(job, restore, compile_sources):
    scope = EXPERIMENT / job["scope"]
    build = EXPERIMENT / job["build"]
    provenance = json.loads((EXPERIMENT / job["evidence"]).read_text())
    project = Path(job["project"])
    expected = provenance["sources"]
    archive = json.loads(gzip.decompress((scope.parent / "sources.json.gz").read_bytes()))
    expected_hash = {name: row["sha256"] for name, row in expected.items()}
    if expected_hash != {name: digest(raw.encode()) for name, raw in archive.items()}:
        raise ValueError(f"{job['id']} archive source hashes differ")
    for name, unit in expected.items():
        proof = unit["provenance"]
        if proof["kind"] == "git_blob":
            raw = archive[name].encode()
            if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != proof["blob"]:
                raise ValueError(f"{job['id']} Git object fingerprint differs for {name}")
    if not (scope.parent / provenance["scope_source"]["archive"]).read_bytes():
        raise ValueError(f"{job['id']} scope evidence is empty")
    for path, fingerprint in ((scope, provenance["normalized_scope_sha256"]),
                              (build, provenance["build_config_sha256"]),
                              (scope.parent / provenance["scope_source"]["archive"], provenance["scope_source"]["sha256"])):
        if digest(path.read_bytes()) != fingerprint:
            raise ValueError(f"{job['id']} changed evidence file {path.name}")
    if mirror := provenance.get("secondary_source_archive"):
        if digest((scope.parent / mirror["archive"]).read_bytes()) != mirror["sha256"]:
            raise ValueError(f"{job['id']} mirror archive evidence changed")
    if restore:
        for location, raw in archive.items():
            target = (project / location).resolve()
            if not target.is_relative_to(project.resolve()):
                raise ValueError(f"{job['id']} source path leaves project")
            write_atomic(target, raw.encode())
    _, units, settings, _ = read_project(project, build, load_audit_scope(scope))
    expected_roles = {name: (data["sha256"], data["role"]) for name, data in expected.items()}
    actual_roles = {unit["path"]: (unit["sha256"], unit["role"]) for unit in units}
    if actual_roles != expected_roles:
        raise ValueError(f"{job['id']} scanner-readable units differ from frozen inputs: "
                         f"{sorted(set(actual_roles) ^ set(expected_roles))}")
    named_units = {unit["path"]: unit["text"] for unit in units}
    missing = sorted({(unit, name) for unit, text in named_units.items()
                      for name, resolved in imports(unit, text, settings["remappings"]) if resolved not in named_units})
    result = {"id": job["id"], "scope_complete": job["complete"],
              "production": sum(unit["role"]=="production" for unit in units),
              "sources": len(units), "missing_imports": [list(item) for item in missing]}
    if compile_sources:
        module = job.get("solc", str(ROOT / "Scanner/node_modules/solc"))
        standard_input = {
            "language": "Solidity",
            "sources": {unit: {"content": text} for unit, text in named_units.items()},
            "settings": {**settings, "outputSelection": {"*": {"": ["ast"]}}},
        }
        process = subprocess.run(["node", "--max-old-space-size=4096", "-e", COMPILE, module],
                                 input=json.dumps(standard_input), capture_output=True, text=True,
                                 timeout=60, check=False)
        if process.returncode:
            result["compiler_error"] = [line[:240] for line in process.stderr.splitlines()[:6]]
        else:
            observed = json.loads(process.stdout)
            result.update(observed)
            result["typed_production"] = sum(expected[name]["role"] == "production" for name in observed["asts"])
            del result["asts"]
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--restore", action="store_true", help="Materialize sources from locally frozen archives.")
    ap.add_argument("--compile", action="store_true", help="Invoke only solc-js to verify AST coverage.")
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    jobs = [job for job in json.loads((HERE / "index.json").read_bytes())["jobs"]
            if not args.only or job["id"].removeprefix("formal-c4-") in args.only]

    def run(job):
        try:
            return verify(job, args.restore, args.compile)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            return {"id": job["id"], "verification_error": str(exc)}

    with ThreadPoolExecutor(max_workers=3) as pool:
        failures = []
        for result in pool.map(run, jobs):
            print(json.dumps(result, ensure_ascii=False), flush=True)
            if result.get("verification_error"):
                failures.append(result["id"])
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
