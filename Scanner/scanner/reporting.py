"""Run-level accounting independent of each detector's frozen request protocol."""
import os
from pathlib import Path
from urllib.parse import quote

from . import identity_review
from .source import canonical, digest

FILTERED = {"filtered_owner", "filtered_decider", "folded_initialization", "filtered_first_initialization",
            "filtered_atomic_initialization"}
FINAL = {"confirmed", "excluded"} | FILTERED


def task_id(key, item):
    if not item.get("task"):
        return None
    # A shared location or an equal function name alone cannot identify the review.
    profile = item.get("evidence", {}).get("branch") if key == "A3" else None
    content = [key, profile, item.get("route"), item.get("decision"), item.get("instructions"), item["task"]]
    return digest(canonical(content))


def completion(key, item):
    status, task, answer = item["status"], item.get("task"), item.get("answer")
    if status in FILTERED:
        return {"status": "not_required", "remaining": []}
    if status == "static_candidate":
        return {"status": "not_requested", "remaining": []}
    if status == "incomplete_task_context":
        reasons = [s["reason"] for s in item.get("stages", []) if s.get("status") == "needs_evidence"]
        return {"status": "pending", "remaining": reasons or [item.get("context_error") or status]}
    if not answer or "error" in answer:
        return {"status": "pending", "remaining": [status]}

    remaining = []
    if key == "C2":
        summary = identity_review.summarize(task, answer["decisions"])
        remaining.extend({"id": i, "reason": "missing_or_invalid"} for i in summary["incomplete_ids"])
        remaining.extend({"id": i, "reason": "unresolved"} for i, p in summary["parameters"].items()
                         if p["verdict"] == "unresolved")
    elif key == "A2":
        remaining.extend({"effect": e["effect"], "reason": "unresolved"} for e in answer["effects"]
                         if e["verdict"] == "unresolved")
    elif key == "A3":
        remaining.extend({"id": axis, "reason": answer[axis]["status"]}
                         for axis, undecided in (("implementation","unknown"),("reportability","insufficient"))
                         if answer[axis]["status"] == undecided)
    if status == "unresolved" and not remaining:
        remaining.append("unresolved")
    return {"status": "complete" if not remaining else "partial" if status in FINAL else "unresolved",
            "remaining": remaining}


def entry_locations(detector, item, index):
    entries = {}
    for anchor in [item, *item.get("other_locations", [])]:
        path, line = anchor["path"], anchor["line"]
        entry = anchor.get("entry", item["entry"])
        for location in index.locations(path, line, line, {}):
            entries[(path, line, entry)] = {**location, "entry": entry}
    return list(entries.values())


def measures(items):
    locations, tasks, confirmed, partial = set(), set(), set(), set()
    for item in items:
        for loc in item["entry_locations"]:
            locations.add((loc["path"], loc["start_line"]))
        key = item["review_task_id"]
        if key is not None:
            tasks.add(key)
            if item["status"] == "confirmed":
                confirmed.add(key)
            if item["review_completion"]["status"] in {"partial", "unresolved", "pending"}:
                partial.add(key)
    return {"source_locations": len(locations), "unique_review_tasks": len(tasks),
            "confirmed_tasks": len(confirmed), "unfinished_review_tasks": len(partial)}


def frontend_status(coverage):
    modes = {s["mode"] for s in coverage}
    if modes == {"typed"}:
        return "typed"
    if modes == {"legacy_ast"}:
        return "legacy_declarations"
    if modes <= {"unavailable"}:
        return "unavailable"
    if modes == {"syntax"}:
        return "syntax_only"
    return "partial"

REFERENCE_STATUS = {"resolved":"源码依据", "ambiguous":"对应多个位置", "partial":"部分出处待定位", "unmapped":"出处待定位"}


def pending_label(item):
    if isinstance(item, str):
        return item
    return " ".join(str(item[key]) for key in ("id", "effect", "reason") if key in item)


def render_report(report, output):
    root = Path(report["source_root"])
    config, total = report["run_config"], report["counts"]
    lines=["# Scanner 审计结果","",f"源码目录 `{root}`，编译器 `{report['compiler']}`。","",
           ("Taint 终审按选版原预算离线回放。" if config["taint_budget_policy"]=="frozen" else
            f"Taint 终审单次输出上限为 {config['taint_max_output_tokens']:,} tokens。"),"",
           f"本次共定位 {total['source_locations']} 个源码位置，构造 {total['unique_review_tasks']} 个独立审查任务，"
           f"其中 {total['confirmed_tasks']} 个任务确认了发现。","",
           "| Detector | 版本 | 源码视图 | 静态检查 | 模型审查 | 运行状态 | 源码位置 | 独立任务 | 确认任务 | 未审完任务 | 引用缺口 |",
           "|---|---|---|---|---|---|---:|---:|---:|---:|---:|"]
    if config.get("authorization_graph"):
        lines[4:4] = ["五族按授权图判定。graph_risk 表示可行的授权缺口。各项决定与依据见 authorization-graphs.json。", ""]
    selection = config.get("source_selection")
    if state := report.get("instance_state"):
        tasks = sum(1 for detector in report["detectors"].values() for item in detector["items"]
                    if (item.get("task") or {}).get("instance_state"))
        lines[4:4] = [f"实例场景 `{state['scenario']}`，阶段 `{state['phase']}`。"
                      f"共 {state['facts']} 条已登记事实，{tasks} 个入口包附有该阶段的读取结果。", ""]
    if selection:
        labels = {"audit_scope":"审计范围清单", "contract_selection":"指定合约声明",
                  "source_paths":"指定源码路径", "discovery":"项目目录自动发现"}
        files = report["sources"]
        count = sum(f["role"] == "production" for f in files)
        lines[4:4] = [f"范围依据为{labels[selection['kind']]}，包含 {count} 份生产源码和 {len(files)-count} 份依赖。", ""]
    for key,r in report["detectors"].items():
        m=r["counts"]
        lines.append(f"| {key} {r['title']} | {r['version']} | {r['frontend_status']} | {r['analysis_status']} | "
                     f"{r['review_status']} | {r['status']} | {m['source_locations']} | {m['unique_review_tasks']} | "
                     f"{m['confirmed_tasks']} | {m['unfinished_review_tasks']} | {r['citation_gaps']} |")
    for d in report["diagnostics"]:
        lines.extend(["","编译诊断","",*d["errors"]])
    for key,r in report["detectors"].items():
        reduced=[s for s in r["source_coverage"] if s["mode"]!="typed"]
        if not (r["items"] or r["issues"] or reduced): continue
        lines.extend(["",f"## {key} {r['title']}","",*r["issues"]])
        for source in reduced:
            target=quote(os.path.relpath(root/source["path"],output),safe="/")
            lines.append(f"- [{source['path']}]({target}) · {source['role']} · {source['mode']}")
        for branch, status in r.get("branches",{}).items():
            if status!="analyzed":
                lines.append(f"- {branch} · {status}")
        for item in r["items"]:
            path=item["path"]; n=item["line"]
            rel=quote(os.path.relpath(root/path,output),safe="/")
            lines.append(f"- [{path} L{n}]({rel}#L{n}) `{item['contract']}.{item['entry']}` · {item['status']}")
            if item.get("status")=="graph_risk":
                file,first,*_ = item["site"]
                target=quote(os.path.relpath(root/file,output),safe="/")
                lines.append(f"  决定 {item['decision']} · [操作位置 {file} L{first}]({target}#L{first})")
            if proof := item.get("initialization_proof"):
                lines.append("  " + proof["reason"])
                for label, loc in (("守卫", proof["guard"]), ("锁定", proof["commit"])):
                    target = quote(os.path.relpath(root/loc["path"], output), safe="/")
                    lines.append(f"  - {label} [{loc['path']} L{loc['line']}]({target}#L{loc['line']})")
            if proof := item.get("atomic_initialization_proof"):
                lines.append(f"  {proof['instances']}。{proof['reason']}")
                for loc in proof["anchors"]:
                    target = quote(os.path.relpath(root/loc["path"], output), safe="/")
                    lines.append(f"  - {loc['kind']} [{loc['path']} L{loc['line']}]({target}#L{loc['line']})")
            remaining=item["review_completion"]["remaining"]
            if remaining:
                lines.append("  待完成项 "+"、".join(pending_label(o) for o in remaining))
            if item.get("unresolved_paths"):
                lines.append("  未决 SMT 路径 "+"、".join(item["unresolved_paths"]))
            for citation in item["citations"]:
                links=[]
                for loc in citation["locations"]:
                    first,last=loc["start_line"],loc["end_line"]
                    label=f"{loc['path']} L{first}" + (f"–{last}" if last!=first else "")
                    target=quote(os.path.relpath(root/loc["path"],output),safe="/")
                    links.append(f"[{label}]({target}#L{first})")
                detail="、".join(links) or str(citation["reference"])
                lines.append(f"  - {citation['subject']} · {REFERENCE_STATUS[citation['resolution']]} · {detail}")
            if isinstance(item.get("answer"),dict):
                a=item["answer"]
                for fld in ("root","effect","authorization","conditions","reason","error"):
                    if isinstance(a.get(fld),str) and a[fld].strip():
                        lines.append("  "+a[fld].strip().replace("\n"," ")+"  ")
                for effect in a.get("effects",[]) or a.get("decisions",[]):
                    detail=effect.get("effect") or effect.get("reason")
                    if detail: lines.append("  "+str(detail).strip().replace("\n"," ")+"  ")
                if isinstance(a.get("reportability"),dict): lines.append("  "+a["reportability"]["reason"].strip())
            if item.get("context_error"): lines.append("  "+item["context_error"])
    return "\n".join(lines)+"\n"
