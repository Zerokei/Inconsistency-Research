"""Prepare and export pinned Foundry subprojects for a project-wide Scanner audit."""
import argparse
from collections import defaultdict
from contextlib import contextmanager
from functools import cache
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib

ROOT = Path(__file__).resolve().parents[2]
INTAKE = ROOT / "experiments/282-scanner-source-intake"
INDEX = ROOT / "datasets/scanner_inputs/r405/projects/index.json"
sys.path.insert(0, str(INTAKE / "c4"))
sys.path.insert(0, str(INTAKE))
sys.path.insert(0, str(ROOT / "Scanner"))
from git_tree import Tree, remote_pin
from pack import AUX_NAME, MARKER, declarations, unit_name
from scanner.instance_state import SCHEMA as STATE_SCHEMA, unique_object
from scanner.source import auxiliary_source, canonical, digest, imports, load_audit_scope, read_project


def git(folder, *args):
    return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", "-C", folder, *args], text=True).strip()


def save(path, value):
    path.write_text(json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n")


@contextmanager
def new_directory(output):
    output = output.absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir()
    try:
        with TemporaryDirectory(dir=output.parent) as tmp:
            work = Path(tmp) / "ready"
            work.mkdir()
            yield work
            os.replace(work, output)
    except BaseException:
        output.rmdir()
        raise


class Checkout:
    def __init__(self, root, pin):
        self.root = root.resolve(strict=True)
        self.members = {}
        self.add_member(self.root, pin)

    def add_member(self, folder, pin):
        """Bind each populated submodule to its parent's gitlink, including nested copies."""
        top, directory, commit = git(folder, "rev-parse", "--show-toplevel", "--absolute-git-dir", "HEAD").splitlines()
        if Path(top).resolve() != folder or pin.split("@")[1] != commit:
            raise ValueError(f"检出提交与原审 gitlink 不符 {folder}: {pin}")
        tree = Tree(Path(directory).parent, pin)
        tree.directory = Path(directory)
        self.members[folder] = tree
        config_paths = [".gitmodules", ":(glob)**/foundry.toml", ":(glob)**/remappings.txt", ":(glob)**/*.sol"]
        if git(folder, "status", "--porcelain", "--ignore-submodules=all", "--untracked-files=all", "--", *config_paths):
            raise ValueError(f"源码或导入配置与固定提交不同 {folder}")
        urls = {k.strip('"'): v.strip('"') for k, v in tree.links.items()}
        for path, (mode, oid) in tree.entries.items():
            child = folder / path
            if mode == "160000" and (child / ".git").exists():
                child_pin = remote_pin(pin, urls.get(path, ""), oid)
                if not child_pin:
                    raise ValueError(f"不能核实子模块来源 {pin}:{path}")
                self.add_member(child, child_pin)

    @cache
    def file(self, path):
        if path.resolve(strict=True) != path or not path.is_relative_to(self.root):
            raise ValueError(f"源码不在已核验的项目树中 {path}")
        owner = next(parent for parent in path.parents if parent in self.members)
        tree = self.members[owner]
        name = path.relative_to(owner).as_posix()
        if not tree.regular(name):
            raise ValueError(f"读取的文件不属于固定 Git 树 {tree.pin}:{name}")
        raw = path.read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if blob != tree.object(name):
            raise ValueError(f"源码字节与 Git 对象不符 {tree.pin}:{name}")
        return raw, (tree.pin.lower(), name), blob

    def close(self):
        for tree in self.members.values():
            tree.close()
        self.file.cache_clear()


def forge_maps(forge, root):
    # Read configuration only. Project hooks, tests and chain endpoints are never invoked.
    env = {"PATH": os.defpath, "FOUNDRY_OFFLINE": "true", "FOUNDRY_PROFILE": "default", "NO_COLOR": "1"}
    text = subprocess.check_output([forge, "remappings", "--root", root, "--color", "never"],
                                   cwd=root, env=env, text=True)
    rules = text.splitlines()
    if any(r.count("=") != 1 or not r.partition("=")[0] for r in rules):
        raise ValueError("Forge 返回了无效的导入映射")
    return rules


def check_source(name, raw):
    unit_name(name)
    if auxiliary_source(PurePosixPath(name)) or any(AUX_NAME.search(n) for n in declarations(raw)):
        raise ValueError(f"审计输入含测试或 mock 声明 {name}")
    markers = [next(path for path in marker.groups() if path) for marker in MARKER.finditer(raw.decode())]
    if any(auxiliary_source(PurePosixPath(marker)) for marker in markers):
        raise ValueError(f"源码段来自测试或 mock {name}")
    # A standalone OpenZeppelin source identifies its own path in its version header.
    if len(markers) > 1 or (markers and not ("/" + name).endswith("/" + markers[0])):
        raise ValueError(f"展平文件需要单独核验生产与依赖段 {name}")


def verify_compilation(sources, settings, graph, compiler, module):
    request = {"language": "Solidity", "sources": {p: {"content": s} for p, s in sources.items()},
               "settings": {**settings, "outputSelection": {"*": {"": ["ast"]}}}}
    result = json.loads(subprocess.check_output(["node", Path(__file__).with_name("foundry_imports.cjs"), module],
                                                input=json.dumps(request), text=True))
    if result["version"].split("+")[0] != compiler or result["graph"] != graph:
        raise ValueError("solc 的版本或实际绑定的导入与固定项目不同")
    return {"compiler": result["version"], "typed_files": len(graph),
            "imports": sum(map(len, graph.values())), "graph_sha256": digest(canonical(graph))}


def group_imports(units):
    """Merge copies only when their Git identities and transitive import bindings agree."""
    def partition(signatures):
        ids = {}
        return {key: ids.setdefault(signature, len(ids)) for key, signature in signatures.items()}

    groups = partition({k: v["git"] for k, v in units.items()})
    while True:
        refined = partition({k: (groups[k], tuple(sorted((literal, groups[target]) for literal, target in v["edges"].items())))
                             for k, v in units.items()})
        if refined == groups:
            return groups
        groups = refined


def collect(checkout, scope, forge, compiler, solc, settings):
    """Resolve in each source's owning build and retain the Git identity of every import."""
    roots = defaultdict(list)
    for name in sorted(scope):
        source = checkout.root / unit_name(name)
        project = next((p for p in source.parents if p.is_relative_to(checkout.root) and (p / "foundry.toml").is_file()), None)
        if project is None:
            raise ValueError(f"无法定位 Foundry 构建 {name}")
        roots[project].append(source.relative_to(project).as_posix())
    units, profiles = {}, {}
    for project, starts in sorted(roots.items()):
        profile = project.relative_to(checkout.root).as_posix()
        raw_config, _, config_blob = checkout.file(project / "foundry.toml")
        default = tomllib.loads(raw_config.decode()).get("profile", {}).get("default", {})
        declared = default.get("solc", default.get("solc_version"))
        if declared and declared != compiler:
            raise ValueError(f"{profile} 的 solc {declared} 与本构建 {compiler} 不一致")
        rules = forge_maps(forge, project)
        profiles[profile] = {"declared_solc": declared, "foundry_toml_blob": config_blob, "remappings": rules}
        local_sources, local_edges = {}, {}
        todo, seen = list(starts), set()
        while todo:
            unit = todo.pop()
            if unit in seen:
                continue
            seen.add(unit)
            path = project / unit
            raw, key, blob = checkout.file(path)
            local_sources[unit] = raw.decode()
            local_edges[unit] = {}
            name = path.relative_to(checkout.root).as_posix()
            if auxiliary_source(PurePosixPath(name)):
                raise ValueError(f"已解析到测试或 mock 路径 {name}")
            check_source(name, raw)
            resolved = {}
            for literal, target in imports(unit, raw.decode(), rules):
                target = unit_name(posixpath.normpath(target))
                try:
                    checkout.file(project / target)
                except FileNotFoundError as exc:
                    raise ValueError(f"固定构建缺少导入 {profile}/{unit}: {literal} → {target}") from exc
                resolved[literal] = (profile, target)
                local_edges[unit][literal] = target
                todo.append(target)
            units[(profile, unit)] = dict(git=key, path=name, blob=blob, raw=raw, edges=resolved,
                                          production=unit in starts)
        profiles[profile]["compilation"] = verify_compilation(
            local_sources, {**settings, "remappings": rules}, local_edges, compiler, solc)
    groups = group_imports(units)
    origins, paths, edges, targets = {}, defaultdict(set), {}, defaultdict(set)
    for location, source in units.items():
        key = (*source["git"], groups[location])
        origins[key] = (source["raw"], source["blob"])
        paths[key].add(source["path"])
        if source["production"]:
            targets[key].add(source["path"])
        edges[key] = {name: (*units[target]["git"], groups[target]) for name, target in source["edges"].items()}
    return origins, paths, edges, targets, profiles


def freeze(checkout, audit, forge, solc, dest):
    original = json.loads((audit / "provenance.json").read_bytes())
    scope_source = original["scope_source"]
    if digest((audit / scope_source["archive"]).read_bytes()) != scope_source["sha256"]:
        raise ValueError("原审范围说明的指纹不符")
    scope = load_audit_scope(audit / "scope.solidity.txt")
    scoped = set(scope["paths"])
    if (not original["scope_complete"] or original["normalized_scope_sha256"] != scope["sha256"]
            or scoped != {p for p, s in original["sources"].items() if s["role"] == "production"}):
        raise ValueError("生产范围与原审清单不符")
    build_bytes = (audit / "build.json").read_bytes()
    if digest(build_bytes) != original["build_config_sha256"]:
        raise ValueError("原审编译配置指纹不符")
    build = json.loads(build_bytes)
    if set(build) - {"compiler_settings", "remappings"}:
        raise ValueError("原构建含独立范围配置，需要保留并核对")
    compiler = original["compiler"]["selected"]
    origins, locations, edges, targets, profiles = collect(checkout, scoped, forge, compiler, solc, build["compiler_settings"])
    names, used = {}, set(scoped)
    for key, paths in sorted(locations.items()):
        production = targets[key]
        if len(production) > 1:
            raise ValueError(f"原审清单重复登记了同一版本文件 {sorted(production)}")
        available = production or (paths - used)
        if available:
            name = min(available, key=lambda p: (len(PurePosixPath(p).parts), p))
        else:
            name = f"build-dependencies/{key[2]}/{min(paths)}"
        if name in used and not production:
            raise ValueError(f"不同编译绑定的源码路径冲突 {name}")
        names[key] = name
        used.add(name)
    records, sources, mappings = {}, {}, set()
    for key, (raw, blob) in origins.items():
        name = names[key]
        targets = {literal: names[target] for literal, target in edges[key].items()}
        for literal, request in imports(name, raw.decode(), []):
            if request != targets[literal]:
                mappings.add(f"{name}:{request}={targets[literal]}")
        sha = digest(raw)
        if name in original["sources"]:
            if sha != original["sources"][name]["sha256"]:
                raise ValueError(f"文件与原审归档不符 {name}")
            for literal, old_path in imports(name, raw.decode(), build["remappings"]):
                old = original["sources"].get(old_path)
                if old and old["sha256"] != digest(origins[edges[key][literal]][0]):
                    raise ValueError(f"原审已核验的导入发生变化 {name}: {literal}")
        sources[name] = raw.decode()
        records[name] = {"pin": key[0], "repository_path": key[1], "blob": blob, "sha256": sha,
                         "imports": targets, "role": "production" if name in scoped else "dependency"}
    build["remappings"] = sorted(mappings)
    compiled = verify_compilation(sources, {**build["compiler_settings"], "remappings": build["remappings"]},
                                  {p: r["imports"] for p, r in records.items()}, compiler, solc)
    source_bytes = gzip.compress(canonical(sources), mtime=0)
    with new_directory(dest) as stage:
        shutil.copyfile(audit / "scope.solidity.txt", stage / "scope.txt")
        (stage / "sources.json.gz").write_bytes(source_bytes)
        save(stage / "build.json", build)
        save(stage / "provenance.json", {
            "schema": "foundry-project-input/v1", "audit_pin": original["audit_commit"],
            "scope_source": {k: scope_source[k] for k in ("url", "git_blob", "sha256")},
            "original_provenance_sha256": digest((audit / "provenance.json").read_bytes()), "scope_sha256": scope["sha256"],
            "sources_archive_sha256": digest(source_bytes), "build_sha256": digest((stage / "build.json").read_bytes()),
            "compiler": compiler, "compilation": compiled,
            "forge_version": subprocess.check_output([forge, "--version"], text=True).splitlines()[:2],
            "profiles": profiles, "submodules": {p.relative_to(checkout.root).as_posix(): t.pin for p, t in checkout.members.items()},
            "sources": records})
        with TemporaryDirectory() as local:
            export(stage, Path(local) / "test-readback")


def registered_input(project, index=INDEX):
    data = json.loads(index.read_bytes())
    if data.get("schema") != "scanner-project-input-index/v1" or project not in data["projects"]:
        raise ValueError(f"项目未登记 {project}")
    entry = data["projects"][project]
    bundle = (index.parent / entry["directory"]).resolve(strict=True)
    if not bundle.is_relative_to(index.parent.resolve()) or digest((bundle / "provenance.json").read_bytes()) != entry["provenance_sha256"]:
        raise ValueError(f"登记的项目路径或指纹不符 {project}")
    return bundle


def export_instance_state(state_file, stage, sources):
    """Pack the selected deployment evidence with the project that supplies its code."""
    state_file = Path(state_file).resolve(strict=True)
    raw = state_file.read_bytes()
    state = json.loads(raw, object_pairs_hook=unique_object)
    if (not isinstance(state, dict) or state.get("schema") != STATE_SCHEMA
            or not isinstance(state.get("sources"), dict) or not isinstance(state.get("evidence"), dict)):
        raise ValueError("需要 scanner-instance-state/v1 实例配置")
    for unit, sha in state["sources"].items():
        if unit not in sources or sources[unit]["sha256"] != sha or auxiliary_source(Path(unit)):
            raise ValueError(f"实例配置与项目源码不符 {unit}")
    project_root = (stage / "project").resolve(strict=True)
    for ref in state["evidence"].values():
        if not isinstance(ref, dict) or not isinstance(ref.get("path"), str):
            raise ValueError("实例依据缺少相对路径")
        relative = Path(ref["path"])
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError(f"实例依据路径越界 {relative}")
        target = project_root / relative
        origin = target if target.exists() else state_file.parent / relative
        if not origin.is_file() or origin.resolve() != origin:
            raise ValueError(f"实例依据缺失或路径重定向 {relative}")
        data = origin.read_bytes()
        if digest(data) != ref.get("sha256"):
            raise ValueError(f"实例依据指纹不符 {relative}")
        if origin != target:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    (stage / "instance-state.json").write_bytes(raw)


def export(bundle, dest, *, instance_state=None):
    meta = json.loads((bundle / "provenance.json").read_bytes())
    if meta.get("schema") not in {"foundry-project-input/v1", "scanner-project-input/v1"}:
        raise ValueError("无效的项目输入包")
    for filename, field in [("scope.txt", "scope_sha256"), ("build.json", "build_sha256"), ("sources.json.gz", "sources_archive_sha256")]:
        if digest((bundle / filename).read_bytes()) != meta[field]:
            raise ValueError(f"项目包指纹不符 {filename}")
    sources = json.loads(gzip.decompress((bundle / "sources.json.gz").read_bytes()))
    if set(sources) != meta["sources"].keys():
        raise ValueError("源码清单与归档不符")
    profiles = meta.get("profiles", []) if meta["schema"] == "scanner-project-input/v1" else []
    with new_directory(dest) as stage:
        for filename in ["scope.txt", "build.json"]:
            shutil.copyfile(bundle / filename, stage / filename)
        for profile in profiles:
            filename = profile["config"]
            if not re.fullmatch(r"build(?:-[0-9]+)?\.json", filename) or digest((bundle / filename).read_bytes()) != profile["build_sha256"]:
                raise ValueError(f"项目构建配置指纹不符 {filename}")
            shutil.copyfile(bundle / filename, stage / filename)
        root = stage / "project"
        for name, source in sources.items():
            file = root / unit_name(name)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(source.encode())
        if instance_state is not None:
            export_instance_state(instance_state, stage, meta["sources"])
        _, files, settings, _ = read_project(root, stage / "build.json", load_audit_scope(stage / "scope.txt"))
        if {f["path"] for f in files} != sources.keys():
            raise ValueError("Scanner 实际导入的源码集合不同")
        bound = {}
        for f in files:
            name = f["path"]
            row = meta["sources"][name]
            graph = dict(imports(name, f["text"], settings["remappings"]))
            if (f["sha256"] != row["sha256"] or f["role"] != row["role"] or graph != row["imports"]
                    or not set(graph.values()) <= sources.keys()):
                raise ValueError(f"导出的字节、范围或导入与固定树不同 {name}")
            bound[name] = graph
        if digest(canonical(bound)) != meta["compilation"]["graph_sha256"]:
            raise ValueError("导出的映射与原编译器实际绑定的导入不同")
        for profile in profiles:
            _, other, settings, _ = read_project(root, stage / profile["config"], load_audit_scope(stage / "scope.txt"))
            if ({f["path"]: (f["sha256"], f["role"], f["target_scope"]) for f in other}
                    != {f["path"]: (f["sha256"], f["role"], f["target_scope"]) for f in files}
                    or {f["path"]: dict(imports(f["path"], f["text"], settings["remappings"])) for f in other} != bound):
                raise ValueError(f"编译配置改变了审计范围或导入关系 {profile['config']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("checkout", type=Path)
    prepare.add_argument("--audit", required=True, type=Path)
    prepare.add_argument("--forge", required=True, type=Path)
    prepare.add_argument("--solc-js", required=True, type=Path)
    extract = commands.add_parser("export")
    extract.add_argument("project", help="项目索引中的 ID，或已冻结的项目包目录")
    extract.add_argument("--index", type=Path, default=INDEX)
    for command in (prepare, extract):
        command.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "export":
        bundle = Path(args.project)
        export(bundle if bundle.is_dir() else registered_input(args.project, args.index), args.output)
    else:
        pin = json.loads((args.audit / "provenance.json").read_bytes())["audit_commit"]
        checkout = Checkout(args.checkout, pin)
        try:
            freeze(checkout, args.audit, args.forge.resolve(strict=True), args.solc_js.resolve(strict=True), args.output)
        finally:
            checkout.close()
