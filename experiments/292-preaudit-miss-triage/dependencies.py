"""Compare original audit scopes with dependency-only overlays. No changes to Scanner."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
AUDITS = HERE.parent / "284-scanner-audit-scope/formal-c4/evidence"
COMPILERS = HERE.parent / "17-generic-expansion-validation/environment/solcjs/node_modules"
sys.path.insert(0, str(ROOT / "Scanner"))
from scanner.source import auxiliary_source, canonical, digest, imports

M = json.loads((HERE / "manifest.json").read_bytes())


def checked(file, sha):
    data = file.read_bytes()
    if digest(data) != sha:
        raise ValueError(f"输入指纹不符 {file}")
    return data


def original(project, spec):
    folder = AUDITS / project
    files = json.loads(gzip.decompress(checked(folder / "sources.json.gz", spec["sources_sha256"])))
    provenance = json.loads(checked(folder / "provenance.json", spec["provenance_sha256"]))
    if {p: digest(s.encode()) for p, s in files.items()} != {p: r["sha256"] for p, r in provenance["sources"].items()}:
        raise ValueError("原归档源码与原审提交记录不符")
    scope = checked(folder / "scope.solidity.txt", spec["scope_sha256"])
    build = checked(folder / "build.json", provenance["build_config_sha256"])
    return files, scope, build


def closure(project, spec, package, tar_dir):
    files, _, build = original(project, spec)
    remappings = json.loads(build)["remappings"]
    added = {}
    archive = tar_dir / (package + ".tgz")
    checked(archive, M["archives_sha256"][package])
    prefix = package.rsplit("@", 1)[0] + "/"
    todo = list(files)
    with tarfile.open(archive) as src:
        while todo:
            path = todo.pop()
            code = files[path] if path in files else added[path]
            for _, target in imports(path, code, remappings):
                if target in files or target in added or not target.startswith(prefix):
                    continue
                if ".." in PurePosixPath(target).parts or auxiliary_source(PurePosixPath(target)):
                    raise ValueError(f"异常依赖路径 {target}")
                try:
                    member = src.getmember("package/" + target.removeprefix(prefix))
                except KeyError:
                    continue
                if member.isfile() and target.endswith(".sol"):
                    added[target] = src.extractfile(member).read().decode()
                    todo.append(target)
    return added


def run(project, spec, added, folder):
    files, scope, build = original(project, spec)
    base = folder / "project"
    config = folder / "build.json"
    config.write_bytes(build)
    scope_path = folder / "scope.txt"
    scope_path.write_bytes(scope)
    if files.keys() & added.keys():
        raise ValueError("依赖与归档源码重叠")
    for path, content in (files | added).items():
        dest = base / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content.encode())
    compiler = COMPILERS / ("solc-" + spec["compiler"].replace(".", "-"))
    checked(compiler / "soljson.js", M["compilers_sha256"][spec["compiler"]])
    output = folder / "run"
    proc = subprocess.run([sys.executable, "-m", "scanner", "scan", base, "--config", config,
                           "--audit-scope", scope_path, "--solc-js", compiler, "--detectors", spec["detectors"],
                           "--static-only", "--output", output], cwd=ROOT / "Scanner", capture_output=True, text=True)
    if proc.returncode not in (0, 2) or not (output / "report.json").is_file():
        raise RuntimeError(proc.stderr or proc.stdout)
    report = json.loads((output / "report.json").read_bytes())
    assert report["implementation_sha256"] == M["implementation_sha256"]
    assert report["run_config"]["source_selection"]["sha256"] == spec["scope_sha256"]
    assert report["run_config"]["mode"] == "static_only"
    actual = {s["path"]: s for s in report["sources"]}
    assert {p for p, s in actual.items() if s["role"] == "production"} == set(scope.decode().splitlines())
    assert all(actual[p]["sha256"] == digest(s.encode()) for p, s in files.items())
    assert set(actual) == files.keys() | added.keys()
    assert all(actual[p]["role"] == "dependency" and actual[p]["sha256"] == digest(s.encode()) for p, s in added.items())
    return report


def measurement(job):
    project, package, added = job
    spec = M["projects"][project]
    with TemporaryDirectory() as d:
        report = run(project, spec, added, Path(d))
    # Anchors, read only after Scanner exits, serve solely to score these runs.
    anchors = json.loads((HERE.parent / "289-target-static-recovery/audit.json").read_bytes())["roots"]
    stage = report["detectors"][spec["detectors"]]
    targets = {k: v["target"] for k, v in anchors.items() if "formal-c4-" + project in v["builds"]
               and spec["detectors"] in v["target"]["detectors"]}
    matches = {k: [dict(path=x["path"], line=x["line"], contract=x["contract"], entry=x["entry"], status=x["status"])
                   for x in stage["items"] if x["contract"] == t["host"] and x["entry"].split("(")[0] in t["entries"]]
               for k, t in targets.items()}
    return dict(project=project, package=package, compiler=report["compiler"], scope_sha256=spec["scope_sha256"],
                compiler_input_sha256=digest(canonical(report["sources"])),
                dependency_overlay={p: digest(s.encode()) for p, s in sorted(added.items())},
                production_coverage=[{k: f[k] for k in ("path","mode")} for f in stage["source_coverage"] if f["role"] == "production"],
                candidates=len(stage["items"]), matches=matches)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--capture", type=Path, help="从已下载的 npm 归档冻结本次导入的依赖源码")
    cli.add_argument("--output", type=Path, help="结果写入一个新文件，默认复算并核对冻结结果")
    args = cli.parse_args()
    assert digest(gzip.decompress((ROOT / M["registry_snapshot"]).read_bytes())) == M["registry_sha256"]
    for path, sha in M["evaluation_inputs"].items():
        checked(HERE.parent / path, sha)
    packet = HERE / "dependency-sources.json.gz"
    if args.capture:
        records = {p: {k: closure(p, spec, k, args.capture) for k in spec["packages"]} for p, spec in M["projects"].items()}
        payload = gzip.compress(canonical(records), mtime=0)
        assert digest(payload) == M["dependency_sources_sha256"]
        with packet.open("xb") as out:
            out.write(payload)
    else:
        records = json.loads(gzip.decompress(checked(packet, M["dependency_sources_sha256"])))
    jobs = [(p, k, extra) for p, spec in M["projects"].items() for k, extra in
            [("original", {}), *[(key, records[p][key]) for key in spec["packages"]]]]
    with ThreadPoolExecutor(max_workers=3) as workers:
        result = list(workers.map(measurement, jobs))
    if args.output:
        with args.output.open("x") as out:
            json.dump(result, out, indent=2, ensure_ascii=False)
            out.write("\n")
    elif result != json.loads(checked(HERE / "results.json", M["outputs"]["results.json"])):
        raise SystemExit("复算的静态结果与冻结值不同")
    for row in result:
        print(row["project"], row["package"], {k: len(v) for k, v in row["matches"].items()})
