"""Read only explicitly scoped, local Solidity sources. All names remain project-relative."""
from hashlib import sha256
import json
import os
import posixpath
from pathlib import Path, PurePosixPath
import re

IGNORE = {".git", ".venv", "out", "artifacts", "cache", "build", "dist", "coverage",
          "test", "tests", "mocks", "scripts", "script", "node_modules", "lib", "vendor"}


def digest(value):
    return sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def load_audit_scope(path):
    raw = Path(path).read_bytes()
    entries = []
    for line in raw.decode("utf-8-sig").splitlines():
        entry = line.strip()
        if entry and not entry.startswith("#"):
            entries.append(entry)
    if not entries:
        raise ValueError("审计范围清单为空")
    return {"paths": entries, "sha256": digest(raw)}


def auxiliary_source(path):
    return (any(part.lower() in {"test", "tests", "mock", "mocks", "script", "scripts", "fixture", "fixtures",
                                 "poc", "pocs", "exploit", "exploits", "harness", "harnesses", "example", "examples"}
                for part in path.parts) or path.name.endswith((".t.sol", ".s.sol")))


def read_project(source, config, audit_scope=None):
    path = Path(source).resolve(strict=True)
    root = path.parent if path.is_file() else path
    conf = json.loads(Path(config).read_text()) if config else {}
    unknown = set(conf) - {"production", "dependencies", "remappings", "contracts", "dependency_only_sections", "compiler_settings"}
    if unknown:
        raise ValueError(f"未知的配置项 {sorted(unknown)}")
    if audit_scope and (path.is_file() or {"production", "contracts"} & conf.keys()):
        raise ValueError("请传入项目目录，使用审计范围清单时请移除配置中的 production 和 contracts")
    def paths(key, default):
        items = conf.get(key, default)
        if not isinstance(items, list) or not all(isinstance(x, str) for x in items):
            raise ValueError(f"{key} 需要路径列表")
        found = set()
        for item in items:
            rel = PurePosixPath(item)
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError(f"路径超出项目 {item}")
            base = (root / item).resolve(strict=True)
            if not base.is_relative_to(root):
                raise ValueError(f"路径超出项目 {item}")
            if audit_scope and key == "production":
                if auxiliary_source(rel) or auxiliary_source(base.relative_to(root)) or (base.is_file() and base.suffix != ".sol"):
                    raise ValueError(f"审计清单中的路径不是生产 Solidity 源码 {item}")
            if base.is_file():
                discovered=[base]
            else:
                discovered=[]
                for location,dirs,names in os.walk(base):
                    ignored = IGNORE
                    if audit_scope and key == "production" and Path(location) != root:
                        ignored = IGNORE - {"lib", "vendor"}
                    dirs[:]=sorted(d for d in dirs if d not in ignored and not d.startswith("."))
                    discovered.extend(Path(location)/n for n in names if n.endswith(".sol"))
            scoped_files = set()
            for file in discovered:
                if file.suffix != ".sol" or not file.is_file(): continue
                if not file.resolve().is_relative_to(root):
                    raise ValueError(f"源码链接超出项目 {file.relative_to(root)}")
                if audit_scope and key == "production" and (auxiliary_source(file.relative_to(root)) or
                                                          auxiliary_source(file.resolve().relative_to(root))):
                    continue
                scoped_files.add(file.relative_to(root).as_posix())
            if audit_scope and key == "production" and not scoped_files:
                raise ValueError(f"审计路径中没有生产 Solidity 源码 {item}")
            found.update(scoped_files)
        return found
    production = audit_scope["paths"] if audit_scope else [path.name if path.is_file() else "."]
    targets = paths("production", production)
    deps = paths("dependencies", [])
    if targets & deps:
        if audit_scope:
            raise ValueError("生产和依赖范围重叠 " + ", ".join(sorted(targets & deps)))
        targets -= deps
    if not targets:
        raise ValueError("生产范围内没有 Solidity 源码")
    remappings = list(conf.get("remappings", []))
    if not all(isinstance(x,str) and x.count("=")==1 and x.split("=")[0] for x in remappings):
        raise ValueError("remappings 需要 prefix=path/ 格式的列表")
    files = {}
    todo = sorted(targets | deps, reverse=True)
    while todo:
        name=todo.pop()
        if name in files: continue
        raw = (root / name).read_bytes()
        code = raw.decode("utf-8")
        sections = conf.get("dependency_only_sections", {}).get(name, [])
        for row in sections:
            if (row.get("sha256") != digest(raw) or not 1 <= row["start_line"] <= row["end_line"] <= len(code.splitlines())):
                raise ValueError(f"依赖段位置或指纹无效 {name}")
        contracts=conf.get("contracts", {}).get(name)
        if contracts is not None and (not isinstance(contracts,list) or any(not isinstance(c,str) or not c for c in contracts)):
            raise ValueError(f"contracts 需要合约名列表 {name}")
        files[name]=dict(path=name, unit=name, sha256=digest(raw), text=code,
                         role="production" if name in targets else "dependency",
                         contracts=contracts, target_scope={"dependency_only_sections": sections})
        # Historical configs supply the full closure. Audit lists describe targets
        # only, so resolve their project-local imports even with a build config.
        if config and audit_scope is None: continue
        for original,resolved in imports(name,code,remappings):
            if not resolved.endswith(".sol") or PurePosixPath(resolved).is_absolute() or ".." in PurePosixPath(resolved).parts:
                continue
            if not (root/resolved).is_file() and not original.startswith(".") and resolved==original:
                installed="node_modules/"+resolved
                if (root/installed).is_file():
                    parts=original.split("/")
                    prefix="/".join(parts[:2] if original.startswith("@") else parts[:1])+"/"
                    remappings.append(prefix+"=node_modules/"+prefix)
                    resolved=installed
            target=root/resolved
            if target.is_file():
                if not target.resolve().is_relative_to(root): raise ValueError("导入路径超出项目 "+resolved)
                todo.append(resolved)
    for key in ("contracts", "dependency_only_sections"):
        if set(conf.get(key, {})) - files.keys():
            raise ValueError(f"{key} 包含范围外的文件")
    settings = conf.get("compiler_settings", {})
    if set(settings) - {"optimizer", "viaIR", "evmVersion", "libraries"}:
        raise ValueError("compiler_settings 仅接受 optimizer、viaIR、evmVersion、libraries")
    identity = conf if audit_scope is None else {"audit_scope": audit_scope, "build_config": conf}
    return root, [files[n] for n in sorted(files)], {**settings,"remappings":remappings}, digest(canonical(identity))



def remap_import(source, name, remappings):
    best = (-1, -1)
    resolved = name
    for mapping in remappings:
        left, _, target = mapping.partition("=")
        context, _, prefix = left.rpartition(":")
        priority = (len(context), len(prefix))
        if source.startswith(context) and name.startswith(prefix) and priority >= best:
            best = priority
            resolved = target + name[len(prefix):]
    return resolved


def imports(source,code,remappings):
    tokens=re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\bimport\b|;""")
    importing=False
    for match in tokens.finditer(code):
        token=match.group()
        if token=="import": importing=True
        elif token==";": importing=False
        elif importing and token[0] in "\"'":
            original=token[1:-1]
            name=posixpath.normpath(posixpath.join(posixpath.dirname(source),original)) if original.startswith(".") else original
            yield original,remap_import(source,name,remappings)


def import_graph(files, settings):
    paths = {s["path"] for s in files}
    return {s["path"]: {name for _, name in imports(s["path"], s["text"], settings["remappings"])
                        if name in paths} for s in files}


def components(files, settings, graph=None):
    """Group imported local files for partial compilation when a whole build fails."""
    paths={s["path"] for s in files}
    adjacent={p:set() for p in paths}
    for path, dependencies in (graph if graph is not None else import_graph(files, settings)).items():
        adjacent[path].update(dependencies)
        for name in dependencies:
            adjacent[name].add(path)
    groups = []
    while paths:
        queue = [min(paths)]
        group = set()
        while queue:
            n = queue.pop()
            if n not in group:
                group.add(n)
                queue.extend(adjacent[n]-group)
        paths -= group
        groups.append(sorted(group))
    return groups
