"""Build the root-level review queues and totals from the actual Scanner reports."""
import json
import os
from hashlib import sha256

from run import HERE, ROOT, RUNS, read, write
from evaluation import assess_runs, score


def link(path):
    return os.path.relpath(path, HERE)


def reasons(refs, assessed, root, review):
    result = []
    for ref in refs:
        case, finding = ref.rsplit("/",1)
        case_run = assessed[root["cohort"]][case]
        context = case_run["root_context_review"]
        if context and finding in context["findings"]:
            result.append(context["note"])
        elif not context:
            result.extend(case_run["gaps"])
        pending_stages = set()
        job_errors = set()
        for job in case_run["jobs"].values():
            if job["status"] in {"report_missing","invalid_report"}:
                result.append("缺少有效的源码包运行报告")
            for detector,partial in job.get("incomplete_detectors",{}).items():
                for state,n in partial["statuses"].items():
                    if state in {"missing_receipt","incomplete_response","incomplete_task_context","unresolved",
                                 "invalid_response","provider_error","awaiting_receipt","truncated"} and n:
                        pending_stages.add(f"{detector} {state}")
                if partial["issues"] or partial["analysis_status"]=="incomplete" or partial["citation_gaps"]:
                    job_errors.add(detector)
        if pending_stages:
            result.append("未完成阶段 "+"、".join(sorted(pending_stages)))
        if job_errors:
            result.append("源码分析或引用有缺口 "+"、".join(sorted(job_errors)))
        def match_finished(alert):
            decision = review.get(alert["id"],{})
            if decision.get("duplicate_of"):
                decision = review.get(decision["duplicate_of"],{})
            return decision.get("root_matching_complete",decision.get("complete",False))
        if any(not match_finished(alert) for j in case_run["jobs"].values() for alert in j["alerts"]):
            result.append("已有报警待核对根因")
    return list(dict.fromkeys(result))


def build():
    inv = read(HERE/"evaluation-roots.json")
    plan = read(HERE/"plan.json")
    inputs = read(HERE/"formal-inputs.json")
    manifest = read(HERE/"manifest.json")
    program = manifest["scanner"], manifest["scanner_implementation_sha256"]
    cases = assess_runs(inv,plan,inputs,read(HERE/"formal-context-review.json"),read(HERE/"pending-input-audit.json"),program,RUNS)
    review = {}
    for p in sorted(HERE.glob("judgments-*.json")):
        batch = read(p)
        if review.keys() & batch.keys():
            raise ValueError("Overlapping adjudication batches: "+p.name)
        review.update(batch)
    results = score(inv,cases,review)
    files = [HERE/"manifest.json",HERE/"plan.json",HERE/"evaluation-roots.json",HERE/"formal-context-review.json",
             HERE/"pending-input-audit.json",*sorted(HERE.glob("judgments-*.json"))]
    results["inputs_sha256"] = {p.name:sha256(p.read_bytes()).hexdigest() for p in files}
    write(HERE/"scores.json",results)
    rows = []
    sections = {"paper":"原论文集","registered_outside_paper":"正式库内的论文范围外根因",
                "window":"窗内待复核","old_window":"旧窗补录"}
    for key,row in results["roots"].items():
        root = inv["roots"][key]
        refs = root["findings"]
        paths = []
        for ref in refs:
            cid = ref.rsplit("/",1)[0]
            case = inv["cases"][root["cohort"]][cid]
            page = ROOT/case["directory"]/"description/index.html"
            paths.append(f"[{case['project']} · {ref.split('/')[-1]}]({link(page)})")
        run_docs = []
        for cid in sorted({f.rsplit("/",1)[0] for f in refs}):
            for jid,j in cases[root["cohort"]][cid]["jobs"].items():
                if j.get("report_sha256"):
                    run_docs.append(f"[{jid}]({link(RUNS/root['cohort']/cid/jid/'report.md')})")
        notes = reasons(refs,cases,root,review) if row["status"]=="unresolved" else []
        if row["reference_coverage_gaps"]:
            notes.append("登记的主定位或生产范围尚待核实")
        rows.append((key,root["scope"],row["status"],"、".join(dict.fromkeys(paths)),"；".join(notes),"、".join(run_docs)))
    names = {"matched":"已核对命中","unmatched":"完整运行后未命中","unresolved":"尚不能判为漏报"}
    md=["# 逐根因核对表","", "登记根因保持冻结。窗内扩充项使用候选身份。每行可打开原案和本轮 Scanner 报告。",""]
    for scope,title in sections.items():
        md += [f"## {title}",""]
        for state in ("unmatched","unresolved","matched"):
            subset = [r for r in rows if r[1]==scope and r[2]==state]
            md += [f"### {names[state]}（{len(subset)}）",""]
            if not subset:continue
            md += ["| 根因 | 案例及 finding | 运行说明 | 本轮报告 |","|---|---|---|---|"]
            for key,_,_,project,note,docs in subset:
                md.append(f"| {key} | {project} | {note.replace('|','／') or names[state]} | {docs or '无可运行输入'} |")
            md.append("")
    (HERE/"ROOTS.md").write_text("\n".join(md)+"\n")
    print(json.dumps({k:{f:v for f,v in x.items() if f in ('root_count','TP','FN','candidate_matched','candidate_unmatched','unresolved_roots','adjudication_pending_alerts')} for k,x in results["statistics"].items()},ensure_ascii=False))


if __name__=="__main__":
    build()
