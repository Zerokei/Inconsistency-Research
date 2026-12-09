"""Freeze production roots and their compile-only imports without using evaluation labels."""
import argparse
import gzip
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / "284-scanner-audit-scope"
PREVIOUS = HERE.parent / "292-preaudit-miss-triage"
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from foundry_project import canonical, digest, export, imports, new_directory, save, verify_compilation
from project_inputs import installed_compiler


def read(path):
    return json.loads(path.read_bytes())


def inventory(sources, settings, compiler, target, abi):
    proc = subprocess.run(["node", OLD / "deployments/verify.cjs"],
                          input=json.dumps(dict(compiler=compiler, sources=sources, settings=settings,
                                                target=target, abi=abi, keccak={})), text=True, capture_output=True)
    if proc.returncode:
        raise ValueError(proc.stderr[-2000:])
    return json.loads(proc.stdout)


def deployment_build(sources, target, contract, version, settings, abi):
    if settings.get("libraries", {}) and any(settings["libraries"].values()):
        raise ValueError("本构建存在外部链接，需要保留原库链接验证")
    nodes = inventory(sources, settings, version, (target, contract), abi)
    prepare = runpy.run_path(str(OLD / "deployments/prepare.py"))
    mask = prepare["mask_other_sections"](sources[target].encode(), nodes, contract)
    config = {"dependencies": sorted(sources.keys() - {target}), "remappings": settings.get("remappings", []),
              "compiler_settings": {k: v for k,v in settings.items() if k in {"optimizer", "viaIR", "libraries", "evmVersion"}}}
    if mask:
        config["dependency_only_sections"] = {target: mask}
    return (target + "\n").encode(), config


def bundle(dest, sources, scope, build, version, origins, origin, legacy_abi=None):
    graph = {p: dict(imports(p, src, build["remappings"])) for p, src in sources.items()}
    if legacy_abi is None:
        compiled = verify_compilation(sources, {**build["compiler_settings"], "remappings": build["remappings"]},
                                      graph, version, installed_compiler(version))
    else:
        if len(graph) != 1 or any(graph.values()):
            raise ValueError("旧版无导入单文件的 ABI 验证不适用于此构建")
        compiled = {"graph_sha256": digest(canonical(graph)), "mode": "original_legacy_ast",
                    "verified_abi_entries": len(legacy_abi)}
    targets = set(scope.decode().splitlines())
    sources_zip = gzip.compress(canonical(sources), mtime=0)
    with new_directory(dest) as stage:
        (stage / "scope.txt").write_bytes(scope)
        save(stage / "build.json", build)
        (stage / "sources.json.gz").write_bytes(sources_zip)
        save(stage / "provenance.json", {
            "schema": "scanner-project-input/v1", "origin": origin, "scope_sha256": digest(scope),
            "build_sha256": digest((stage / "build.json").read_bytes()), "sources_archive_sha256": digest(sources_zip),
            "compiler": version, "compilation": compiled, "sources": {
                p: dict(sha256=digest(src.encode()), role="production" if p in targets else "dependency",
                        imports=graph[p], origin=origins[p]) for p, src in sources.items()}})
        with TemporaryDirectory() as tmp:
            export(stage, Path(tmp) / "readback")


def vader(dest):
    dependencies = runpy.run_path(str(PREVIOUS / "dependencies.py"))
    manifest = dependencies["M"]
    project = "vader-2021-04-production-v2"
    package = "hardhat@2.8.3"
    spec = manifest["projects"][project]
    files, scope, build = dependencies["original"](project, spec)
    packet = dependencies["checked"](PREVIOUS / "dependency-sources.json.gz", manifest["dependency_sources_sha256"])
    extra = json.loads(gzip.decompress(packet))[project][package]
    if extra.keys() & files.keys():
        raise ValueError("补充依赖与原源码重叠")
    original = read(OLD / "formal-c4/evidence" / project / "provenance.json")
    origins = {p: r["provenance"] for p, r in original["sources"].items()}
    origins.update({p: {"package": package, "archive_sha256": manifest["archives_sha256"][package]} for p in extra})
    bundle(dest, files | extra, scope, json.loads(build), spec["compiler"], origins, {
        "audit_commit": original["audit_commit"], "audit_provenance_sha256": spec["provenance_sha256"],
        "dependency_status": "compatible_unlocked", "declared_dependency": "hardhat ^2.2.0"})


def wallet(dest):
    manifest = read(PREVIOUS / "manifest.json")
    proof = manifest["wallet_archive"]
    data = subprocess.check_output(["git", "-C", ROOT, "show", proof["git_object"]])
    if digest(data) != proof["sha256"]:
        raise ValueError("历史 Explorer 回执指纹不符")
    record = json.loads(data)
    name = record["ContractName"]
    target = name + ".sol"
    files = {target: record["SourceCode"]}
    version = record["CompilerVersion"].lstrip("v")
    settings = {"optimizer": {"enabled": record["OptimizationUsed"] == "1", "runs": int(record["Runs"])}}
    abi = json.loads(record["ABI"])
    scope, build = deployment_build(files, target, name, version, settings, abi)
    pin, = (OLD / "runs/deployments/wallet-v1.explorer").glob("*/pin.json")
    signature = read(pin)["inputs"]
    if (digest(scope) != signature["scope"]
            or digest((json.dumps(build, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()) != signature["build"]):
        raise ValueError("重新构造的范围与原评测输入不符")
    bundle(dest, files, scope, build, version.split("+")[0], {target: proof}, proof, abi)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("source", choices=("vader", "wallet"))
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    {"vader": vader, "wallet": wallet}[args.source](args.output)
