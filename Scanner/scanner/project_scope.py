"""Prepare one local audit scope from the verified builds of a project snapshot."""
from collections import defaultdict
from pathlib import Path, PurePosixPath
import json
import os
import re
import tempfile

from .source import auxiliary_source, canonical, digest, imports, load_audit_scope, read_project, remap_import


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def import_targets(source, settings):
    """Resolve import names within their original build, including solc context remappings."""
    for literal, name in imports(source["path"], source["text"], []):
        yield literal, name, remap_import(source["path"], name, settings["remappings"])


def read_build(record, base):
    if "member" in record:
        if set(record) - {"id", "member", "role"}:
            raise ValueError("部署成员引用只接受 id、member、role")
        path = (base / record["member"]).resolve(strict=True)
        member = read(path)
        if member.get("schema") != "scanner-project-member/v1":
            raise ValueError("无效的部署成员清单")
        record = {**member, "id": record["id"], "role": record.get("role", "production")}
        base = path.parent
    root = (base / record["root"]).resolve(strict=True)
    scope = (base / record["scope"]).resolve(strict=True)
    config = (base / record["config"]).resolve(strict=True) if record.get("config") else None
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,180}", record["id"]):
        raise ValueError("构建标识须为单个目录名")
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:\+[-\w.]+)?", record["compiler"]):
        raise ValueError("构建须登记 solc 版本")
    _, sources, settings, config_hash = read_project(root, config, load_audit_scope(scope))
    pins = {s["path"]: s["sha256"] for s in sources}
    if pins != record["sources"]:
        raise ValueError(f"{record['id']} 源码与登记指纹不符")
    if record["config_sha256"] != config_hash:
        raise ValueError(f"{record['id']} 审计范围或编译配置指纹不符")
    role = record.get("role", "production")
    if role not in {"production", "dependency"}:
        raise ValueError("构建角色应为 production 或 dependency")
    return {"id": record["id"], "compiler": record["compiler"], "config_sha256": config_hash,
            "settings": settings, "sources": sources, "role": role}


def masked_in_all(copies):
    """A line stays dependency-only if every production copy excluded it."""
    masks = copies[0]["target_scope"]["dependency_only_sections"]
    current = [(m["start_line"], m["end_line"]) for m in masks]
    for source in copies[1:]:
        other = source["target_scope"]["dependency_only_sections"]
        current = [(max(a, m["start_line"]), min(b, m["end_line"])) for a, b in current for m in other
                   if max(a, m["start_line"]) <= min(b, m["end_line"])]
    by_span = {(m["start_line"], m["end_line"]): m for source in copies
               for m in source["target_scope"]["dependency_only_sections"]}
    return [by_span.get((a, b), {"start_line": a, "end_line": b, "sha256": copies[0]["sha256"]})
            for a, b in sorted(set(current))]


def assemble(builds, output):
    versions, origins, edges = defaultdict(set), {}, []
    namespaces, seen = {}, {}
    for build in builds:
        paths = {s["path"]: s["sha256"] for s in build["sources"]}
        build_edges = []
        for source in build["sources"]:
            name = source["path"]
            versions[name].add(source["sha256"])
            for literal, request, target in import_targets(source, build["settings"]):
                edge = (build["id"], name, literal, request, target, paths.get(target))
                edges.append(edge)
                build_edges.append((name, literal, target))
                origins.setdefault((name, request), set()).add((target, paths.get(target)))
        identity = digest(canonical([paths, sorted(build_edges)]))
        namespaces[build["id"]] = seen.setdefault(identity, build["id"])
    # With incompatible bytes, import maps or a previously absent import, retain
    # the entire original directory tree of each build. Relative imports stay local.
    qualified = (any(len(hashes) > 1 for hashes in versions.values())
                 or any(len(endpoints) > 1 for endpoints in origins.values())
                 or any(sha is None and target in versions for *_, target, sha in edges))

    def unit(build, name):
        return f"{namespaces[build]}/{name}" if qualified else name

    mappings = set()
    for build, importer, literal, request, target, _ in edges:
        before = unit(build, request) if literal.startswith(".") else request
        after = unit(build, target)
        if before != after:
            mappings.add(f"{unit(build, importer)}:{before}={after}")

    copies = defaultdict(list)
    original = {}
    for build in builds:
        manifest = {}
        for s in build["sources"]:
            path = unit(build["id"], s["path"])
            if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
                raise ValueError("合并范围中的源码路径越界")
            copies[path].append(s if build["role"] == "production" else {**s, "role": "dependency"})
            manifest[s["path"]] = {"path": path, "sha256": s["sha256"], "role": s["role"]}
        original[build["id"]] = {"compiler": build["compiler"], "config_sha256": build["config_sha256"],
                                  "settings": build["settings"], "sources": manifest, "role": build["role"]}

    root = output / "project"
    root.mkdir()
    production, dependencies, masks = [], [], {}
    for path, items in sorted(copies.items()):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(items[0]["text"].encode("utf-8"))
        selected = [s for s in items if s["role"] == "production"]
        if selected:
            if auxiliary_source(PurePosixPath(path)):
                raise ValueError("辅助代码不能成为项目生产目标 " + path)
            production.append(path)
            excluded = masked_in_all(selected)
            if excluded:
                masks[path] = excluded
        else:
            dependencies.append(path)
    (output / "scope.txt").write_text("".join(path + "\n" for path in production))
    config = {"dependencies": dependencies, "dependency_only_sections": masks, "remappings": sorted(mappings)}
    # Every original compiler profile can analyze the same scope. Preserve original
    # settings for that pass, with remapped library source-unit names where necessary.
    profiles = {}
    for build in builds:
        settings = {k: v for k, v in build["settings"].items() if k != "remappings"}
        if "libraries" in settings:
            settings["libraries"] = {unit(build["id"], k): v for k, v in settings["libraries"].items()}
            if not settings["libraries"]:
                del settings["libraries"]
        profile = {"compiler": build["compiler"], "settings": settings}
        key = digest(canonical(profile))
        if key not in profiles:
            filename = "build.json" if not profiles else f"build-{len(profiles)+1}.json"
            save(output / filename, {**config, "compiler_settings": settings})
            profiles[key] = {"config": filename, "compiler": profile["compiler"], "builds": []}
        profiles[key]["builds"].append(build["id"])
    if not production:
        raise ValueError("项目范围须包含至少一份生产源码")
    expected = {p: (group[0]["sha256"], "production" if p in production else "dependency")
                for p, group in copies.items()}
    for profile in profiles.values():
        _, restored, settings, _ = read_project(root, output / profile["config"], load_audit_scope(output / "scope.txt"))
        if {f["path"]: (f["sha256"], f["role"]) for f in restored} != expected:
            raise ValueError("Scanner 读回的项目范围与部署来源不一致")
        graph = {s["path"]: dict(imports(s["path"], s["text"], settings["remappings"])) for s in restored}
        for build, importer, literal, _, target, original_hash in edges:
            restored_target = graph[unit(build, importer)][literal]
            restored_hash = expected.get(restored_target, (None,))[0]
            if restored_target != unit(build, target) or restored_hash != original_hash:
                raise ValueError(f"合并改变了 {build}/{importer} 的导入 {literal}")
    return {"schema": "scanner-project-provenance/v1", "qualified_paths": qualified,
            "production": production, "dependencies": dependencies, "builds": original,
            "analysis_profiles": list(profiles.values()), "scope_sha256": digest((output / "scope.txt").read_bytes())}


def prepare(manifest, destination):
    spec = read(manifest)
    if (spec.get("schema") != "scanner-project-scope/v1" or not isinstance(spec.get("project"), str)
            or not spec["project"].strip() or not isinstance(spec.get("builds"), list) or not spec["builds"]):
        raise ValueError("项目清单须给出项目标识和至少一个已核验构建")
    records = sorted(spec["builds"], key=lambda b: b["id"])
    if len({b["id"] for b in records}) != len(records):
        raise ValueError("项目内构建标识重复")
    builds = [read_build(record, manifest.parent) for record in records]
    destination = destination.absolute()
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Reserve the destination exclusively; a partial preparation is never published.
    destination.mkdir()
    try:
        with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
            staged = Path(staging) / "bundle"
            staged.mkdir()
            result = assemble(builds, staged)
            result["project"] = spec["project"]
            save(staged / "provenance.json", result)
            os.replace(staged, destination)
    except BaseException:
        destination.rmdir()
        raise
    return result
