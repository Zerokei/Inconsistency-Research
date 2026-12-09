"""Export a registered audit scope or scan it with its authenticated compiler."""
import argparse
import filecmp
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from foundry_project import INDEX, ROOT, digest, export, registered_input, save

COMPILERS = ROOT / "experiments/17-generic-expansion-validation/environment/solcjs/node_modules"

def installed_compiler(version):
    name = "solc-" + version.replace(".", "-")
    for root in (COMPILERS, ROOT / "experiments/16-gt-evidence-sufficiency-audit/environment/solcjs/node_modules"):
        module = root / name
        if (module / "soljson.js").is_file():
            return module
    raise ValueError(f"请通过 --solc-js 指定已安装的 solc {version}")


def compiler_for(version, expected_hash, installed=None):
    module = (installed or installed_compiler(version)).resolve(strict=True)
    if digest((module / "soljson.js").read_bytes()) != expected_hash:
        raise ValueError(f"solc {version} 的编译器指纹与登记不符")
    actual = subprocess.check_output(["node", "-e", "process.stdout.write(require(process.argv[1]).version())",
                                     str(module)], text=True)
    if actual.split("+")[0] != version:
        raise ValueError(f"solc-js 返回 {actual}，登记版本为 {version}")
    return module


def project_coverage(meta, profiles, output):
    """Score a production source only in the build profiles that own it."""
    result = {}
    for i, profile in enumerate(profiles, 1):
        path = f"profile-{i}/report.json"
        report = json.loads((output / path).read_bytes())
        if (report["compiler"].split("+")[0] != profile["compiler"]
                or report["run_config"]["source_selection"]["sha256"] != meta["scope_sha256"]):
            raise ValueError("扫描回执使用了不同的范围或编译器")
        for key, stage in report["detectors"].items():
            by_source = result.setdefault(key, {})
            for source in stage["source_coverage"]:
                name = source["path"]
                if source["role"] != "production":
                    continue
                owners = {s["build"] for s in meta["sources"][name]["origins"] if s["production"]}
                if owners.intersection(profile["builds"]):
                    by_source.setdefault(name, []).append({"report":path, "version":profile["compiler"], "mode":source["mode"]})
    expected = {n for n, s in meta["sources"].items() if s["role"] == "production"}
    if any(set(by_source) != expected for by_source in result.values()):
        raise ValueError("存在未分配到自身编译配置的生产文件")
    return dict(scope_sha256=meta["scope_sha256"], production_coverage=result)


def materialize(bundle, folder, instance_state=None):
    if not folder.exists():
        export(bundle, folder, instance_state=instance_state)
        return
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"现有输入路径不是项目目录 {folder}")
    with TemporaryDirectory() as tmp:
        reference = Path(tmp) / "input"
        export(bundle, reference, instance_state=instance_state)
        expected = {p.relative_to(reference) for p in reference.rglob("*") if p.is_file()}
        if (any(p.is_symlink() for p in folder.rglob("*")) or
                {p.relative_to(folder) for p in folder.rglob("*") if p.is_file()} != expected or
                any(not filecmp.cmp(folder / p, reference / p, shallow=False) for p in expected)):
            raise ValueError(f"已有的项目输入与登记不符 {folder}")


def run(project, output, detectors=None, mode="--static-only", compiler=None, index=INDEX, cache=None, *, instance_state=None):
    registry = json.loads(index.read_bytes())
    project = registry.get("aliases", {}).get(project, project)
    bundle = registered_input(project, index)
    entry = registry["projects"][project]
    meta = json.loads((bundle / "provenance.json").read_bytes())
    profiles = meta.get("profiles") if meta["schema"] == "scanner-project-input/v1" else None
    profiles = profiles or [dict(config="build.json", compiler=meta["compiler"], soljson_sha256=entry["soljson_sha256"])]
    if compiler and len({p["compiler"] for p in profiles}) > 1:
        raise ValueError("--solc-js 只用于单版本项目；多版本项目按登记指纹选择各自的编译器")
    modules = {p["compiler"]: compiler_for(p["compiler"], p["soljson_sha256"], compiler) for p in profiles}
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"扫描输出目录已有内容 {output}")
    folder = output.with_name(output.name + ".input")
    materialize(bundle, folder, instance_state)
    if len(profiles) > 1:
        output.mkdir(parents=True, exist_ok=True)
    results = []
    folder = folder.resolve()
    for i, profile in enumerate(profiles, 1):
        target = output if len(profiles) == 1 else output / f"profile-{i}"
        args = [sys.executable, "-m", "scanner", "scan", folder / "project", "--audit-scope", folder / "scope.txt",
                "--config", folder / profile["config"], "--solc-js", modules[profile["compiler"]], "--output", target.resolve()]
        for version, module in modules.items():
            if version != profile["compiler"]:
                args.extend(["--fallback-solc-js", module])
        if mode:
            args.append(mode)
        if detectors:
            args.extend(["--detectors", detectors])
        if cache:
            args.extend(["--cache", cache.resolve()])
        if instance_state is not None:
            args.extend(["--instance-state", folder / "instance-state.json"])
        status = subprocess.run(args, cwd=ROOT / "Scanner").returncode
        if status not in (0, 2) or not (target / "report.json").is_file():
            raise RuntimeError(f"构建 {profile['config']} 扫描失败 {status}")
        results.append(status)
    if len(profiles) > 1:
        save(output / "project-coverage.json", project_coverage(meta, profiles, output))
    return max(results)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    choices = sub.add_parser("list", help="列出已登记的独立项目及审计时点")
    choices.add_argument("--index", type=Path, default=INDEX)
    extract = sub.add_parser("export", help="导出原始字节、生产清单和构建配置")
    scan = sub.add_parser("scan", help="按已登记的源码范围与编译器运行 Scanner")
    for command in (extract, scan):
        command.add_argument("project")
        command.add_argument("--index", type=Path, default=INDEX)
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--instance-state", type=Path, help="选用一份部署场景配置，同时导出其引用的依据文件")
    scan.add_argument("--solc-js", type=Path, help="另一个已安装的同指纹编译器")
    scan.add_argument("--detectors")
    modes = scan.add_mutually_exclusive_group()
    modes.add_argument("--static-only", action="store_true")
    modes.add_argument("--live", action="store_true")
    scan.add_argument("--cache", type=Path)
    args = cli.parse_args()
    if args.action == "list":
        registry = json.loads(args.index.read_bytes())
        for name in registry["projects"]:
            meta = json.loads((registered_input(name, args.index) / "provenance.json").read_bytes())
            provenance = meta.get("origin", {})
            link = provenance.get("historical_binding", {})
            origin = (f"chain {link['chain_id']}, block {link['block_number']}" if link else
                      meta.get("audit_pin") or provenance.get("audit_commit") or provenance.get("git_object", ""))
            print(name, origin, sep="\t")
    elif args.action == "export":
        registry = json.loads(args.index.read_bytes())
        name = registry.get("aliases", {}).get(args.project, args.project)
        export(registered_input(name, args.index), args.output, instance_state=args.instance_state)
    else:
        mode = "--live" if args.live else "--static-only" if args.static_only else None
        raise SystemExit(run(args.project, args.output, args.detectors, mode, args.solc_js, args.index,
                             args.cache, instance_state=args.instance_state))
