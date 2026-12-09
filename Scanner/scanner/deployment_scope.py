"""Prepare one shared, source-only scope for a verified deployment build."""
import json
import os
from pathlib import Path
import subprocess

from .source import auxiliary_source, canonical, digest, load_audit_scope, read_project


def prepare(args, destination):
    original = load_audit_scope(args.audit_scope)
    _, files, settings, config_hash = read_project(args.project,args.config,original)
    compiler = str(Path(args.solc_js).resolve(strict=True)) if args.solc_js else None
    package = Path(__file__).parent
    request = dict(sources=files,settings=settings,compiler=compiler,
                   auxiliary=[f["path"] for f in files if auxiliary_source(Path(f["path"]))])
    # The 0.4.x solc-js builds recurse on the Node stack while emitting the typed AST.
    proc = subprocess.run(["node","--stack-size=4096",str(package/"created-contracts.cjs")],input=json.dumps(request),
                          text=True,capture_output=True,check=False)
    if proc.returncode:
        lines = (line.strip() for line in proc.stderr.splitlines() if len(line) < 1000)
        reason = next((line for line in lines if "Error:" in line or line.startswith("abort(")),
                      f"编译进程退出代码 {proc.returncode}")
        raise ValueError("部署范围编译失败 " + reason)
    result = json.loads(proc.stdout)
    provenance = dict(schema="scanner-deployment-construction/v1",input_sha256=config_hash,
                      original_scope_sha256=original["sha256"],compiler=result["compiler"],
                      sources=[{k:f[k] for k in ("path","role","sha256")} for f in files],
                      edges=result.get("edges",[]),errors=result["errors"])
    def save(name,obj):
        (destination/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
    if result["errors"]:
        save("provenance.json",provenance)
        raise ValueError("类型编译失败，已保存诊断 " + str(destination/"provenance.json"))
    children = {}
    for edge in result["edges"]:
        if not edge["excluded"]:
            child = edge["child"]
            children.setdefault(child["path"],set()).add((child["name"],child["start_line"],child["end_line"]))
    production, deps, sections = [], [], {}
    for f in files:
        path = f["path"]
        include = children.get(path,set())
        if not include and f["role"]=="dependency":
            deps.append(path)
        else:
            production.append(path)
        masks = []
        for s in f["target_scope"]["dependency_only_sections"]:
            span = (s["start_line"],s["end_line"])
            if any((a,b)==span and s.get("contracts")==[n] for n,a,b in include):
                continue
            if any(s["start_line"]<=a and b<=s["end_line"] for _,a,b in include):
                raise ValueError("创建声明与依赖段边界不一致 "+path)
            masks.append(s)
        if include and f["role"]=="dependency":
            for decl in result["declarations"][path]:
                name,a,b = decl["name"],decl["start_line"],decl["end_line"]
                if (name,a,b) in include:
                    continue
                if any(a<=end and start<=b for _,start,end in include):
                    raise ValueError("同一行含多个目标角色，无法按行冻结范围 "+path)
                if not any(s["start_line"]<=a and b<=s["end_line"] for s in masks):
                    masks.append(dict(contracts=[name],start_line=a,end_line=b,sha256=f["sha256"]))
        if masks:
            sections[path]=masks
    build=dict(dependencies=deps,dependency_only_sections=sections,remappings=settings["remappings"],
               compiler_settings={k:v for k,v in settings.items() if k!="remappings"})
    scope="".join(path+"\n" for path in sorted(production))
    provenance.update(effective_scope_sha256=digest(scope.encode()),effective_config_sha256=digest(canonical(build)))
    (destination/"scope.txt").write_text(scope)
    save("build.json",build)
    save("provenance.json",provenance)
    root, restored, _, effective_hash = read_project(args.project, destination/"build.json",
                                                    load_audit_scope(destination/"scope.txt"))
    save("member.json", dict(schema="scanner-project-member/v1", root=os.path.relpath(root, destination),
                             scope="scope.txt", config="build.json", compiler=result["compiler"].split("+")[0],
                             config_sha256=effective_hash, sources={f["path"]: f["sha256"] for f in restored}))
