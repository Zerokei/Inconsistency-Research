"""Render the current or final aggregate from the closed-set root adjudications."""
from collections import Counter, defaultdict
import argparse
from experiment import HERE,OLD,GROUPS,read


def build(final):
    scores=read(HERE/"scores.json")
    stats=scores["statistics"]
    old=read(OLD/"scores.json")["statistics"]
    lines=["# Scanner 0.3.2 历史审计范围复测","",
           "本轮沿用 registry 405 和实验 283 的冻结根因。输入来自原审 Solidity 清单或有版本证据的历史生产部署。每份范围清单从项目根通过 Scanner CLI 运行全部 12 个 Detector，入口由 Scanner 自行生成。GT 单独用于扫描后的核对。","",
           ("本轮扫描、回执核验和逐根因复核已结束。" if final else "扫描、取回回执和逐根因核对正在进行。以下是阶段数字。"),"",
           "| 样本 | 冻结根因 | 283 命中 | 本轮确认命中 | 完整未命中 | 未决 | 全分母确认比例 |","|---|---:|---:|---:|---:|---:|---:|"]
    names={"paper":"论文主集","registered":"正式库整体（含论文主集）","pending_window":"窗内待复核","pending_old_window":"旧窗补录"}
    for key in names:
        s=stats[key];prev=old[key].get("TP",old[key].get("candidate_matched",0))
        lines.append(f"| {names[key]} | {s['total']} | {prev} | {s['matched']} | {s['unmatched']} | {s['unresolved']} | {s['matched']/s['total']:.2%} |")
    lines.extend(["","全分母确认比例按已确认命中除以全部冻结根因。缺少审计范围、源码定位、完整技术阶段或根因裁决的项计入未决。旧窗补录和新窗候选均保留待人工复核身份。","",
           "## 审计与部署范围","","| 来源 | 登记案例 | 有范围任务的案例 | 有本轮报告的案例 | 当前范围任务 | 有报告的任务 |","|---|---:|---:|---:|---:|---:|"])
    sizes={"formal-c4":("正式 Code4rena",60),"pending-c4":("扩充 Code4rena",124),"deployments":("历史生产部署",81)}
    reports=scores["reports"]
    for group,(name,total) in sizes.items():
        f=HERE/group/"index.json"
        jobs=read(f)["jobs"] if f.exists() else []
        cases=set(c for j in jobs for c in j["cases"])
        actual=[j for k,j in reports.items() if k.startswith(group+"/")]
        measured=set(c for j in actual for c in j["cases"])
        lines.append(f"| {name} | {total} | {len(cases)} | {len(measured)} | {len(jobs)} | {len(actual)} |")
    roots=scores["roots"]
    if final:
        groups_by_case={c:key.split("/")[0] for key,r in reports.items() for c in r["cases"]}
        lines.extend(["","| 样本 | 来源 | 根因 | 历史范围资料完备的根因 | 283 命中 | 284 命中 |","|---|---|---:|---:|---:|---:|"])
        for scope,title,group_name in [("paper","论文主集","formal-c4"),("paper","论文主集","deployments"),
                                      ("window","窗内待复核","pending-c4"),("window","窗内待复核","deployments")]:
            subset=[r for r in roots.values() if r["scope"]==scope and {groups_by_case[c] for c in r["cases"]}=={group_name}]
            lines.append(f"| {title} | {sizes[group_name][0]} | {len(subset)} | {sum('scope_incomplete' not in r['issues'] for r in subset)} | {sum(r['previous']=='matched' for r in subset)} | {sum(r['status']=='matched' for r in subset)} |")
    lines.extend(["","同一审计版本可对应多个 GT。部署范围仅涵盖有历史证据的生产单元及其上下文，分别统计比赛和部署来源。有多个编译版本的范围按构建拆分。源码和配置按 [实验清单](manifest.json) 与每份运行的 pin.json 核对。缺口详见[正式比赛](formal-c4/index.json)、[扩充比赛](pending-c4/index.json)和[历史部署](deployments/index.json)。","",
           "## 与上一轮逐项比较","","| 样本 | 两轮均确认 | 上轮完整未命中→本轮确认 | 上轮未决→本轮确认 | 上轮确认→本轮完整未命中 | 上轮确认→本轮未决 |","|---|---:|---:|---:|---:|---:|"])
    for key,scope in [("paper","paper"),("pending_window","window")]:
        sub=[r for r in roots.values() if r["scope"]==scope]
        moves=Counter((r["previous"],r["status"]) for r in sub)
        lines.append(f"| {names[key]} | {moves['matched','matched']} | {moves['unmatched','matched']} | {moves['unresolved','matched']} | {moves['matched','unmatched']} | {moves['matched','unresolved']} |")
    if final:
        paper=read(HERE.parent/"279-paper-overgrant-evaluation/results.json")["roots"]
        assert set(paper)=={rid for rid,r in roots.items() if r["scope"]=="paper"}
        lines.extend(["","论文主集还可与开发阶段各 Detector 的冻结成绩区分。下表按实验 279 预先登记的家族目标分组。三列均统计任意 Detector 报对根因，家族之间重复的根因只计一次。[实验 279 的评测口径](../279-paper-overgrant-evaluation/REPORT.md)","",
                      "| 论文根因 | 总数 | 279 合并冻结结果 | 283 登记组件复扫 | 284 审计范围复扫 |","|---|---:|---:|---:|---:|"])
        for is_target,label in [(True,"已列入至少一个家族的目标集"),(False,"未列入家族目标集")]:
            ids=[rid for rid,r in paper.items() if bool(r["detector_targets"])==is_target]
            lines.append(f"| {label} | {len(ids)} | {sum('scanner' in paper[rid]['hit_by'] for rid in ids)} | {sum(roots[rid]['previous']=='matched' for rid in ids)} | {sum(roots[rid]['status']=='matched' for rid in ids)} |")
    missing=scores["missing_requests"]
    lines.extend(["","## 未报对根因的入口对照","","对已有源码报告、GT 主定位可核实到生产范围的未命中和未决根因，检查 Scanner 的候选入口行是否落在 GT 的入口或根因行段中。跨函数报警可以在其他位置报对根因，因此该对照只用于区分后续复盘对象。","",
                  "| 样本 | 可作入口对照的未报对根因 | 有入口重合 | 未见入口重合 |","|---|---:|---:|---:|"])
    for key,scope in [("paper","paper"),("pending_window","window")]:
        checked=[r for r in roots.values() if r["scope"]==scope and r["status"]!="matched" and
                 not {"reference_source_unverified","report_pending"}.intersection(r["issues"])]
        aligned=sum(bool(r["aligned_entry_statuses"]) for r in checked)
        lines.append(f"| {names[key]} | {len(checked)} | {aligned} | {len(checked)-aligned} |")
    lost=[r for r in roots.values() if r["scope"]=="paper" and r["previous"]=="matched" and r["status"]!="matched"]
    reasons_lost=Counter()
    for r in lost:
        stages=set(r["aligned_entry_statuses"])
        if "reference_source_unverified" in r["issues"]:
            reason="登记源码主定位尚未核实到本轮生产文件"
        elif not stages:
            reason="已核实主定位，未见与登记位置重合的候选入口"
        elif "confirmed" in stages:
            reason="重合位置有确认报警，复核未报对该根因"
        elif stages<={"excluded","filtered_decider","filtered_owner"}:
            reason="重合位置的候选全部被筛除"
        else:
            reason="重合位置有候选，但裁决未能确认该根因"
        reasons_lost[reason]+=1
    if final and lost:
        lines.extend(["","上一轮报对、本轮未复现的论文根因，按上表的入口对照各归入一项。区分优先级依次为主定位可核实、存在重合入口、存在确认报警。","","| 观测结果 | 根因数 |","|---|---:|"])
        lines.extend(f"| {reason} | {number} |" for reason,number in reasons_lost.most_common())
    if final:
        incomplete_by_case=defaultdict(set)
        incomplete_counts=Counter()
        for desc in reports.values():
            detectors=read(HERE/desc["path"])["detectors"]
            pending=frozenset(d for d,r in detectors.items() if r["status"]!="complete")
            incomplete_counts[pending]+=1
            for case in desc["cases"]: incomplete_by_case[case].update(pending)
        a2=frozenset({"A2"})
        a2_only=sum(r["scope"]=="paper" and r["status"]=="unresolved" and set(r["issues"])=={"stages_incomplete"} and
                    set().union(*(incomplete_by_case[c] for c in r["cases"]))==a2 for r in roots.values())
        lines.extend(["","## 为什么仍有未决","",
                      f"{len(reports)} 个构建中，{incomplete_counts[frozenset()]} 个构建的 12 个 Detector 均标记完成，{incomplete_counts[a2]} 个构建仅 A2 标记未完成。A2 遇到无法从历史源码确定的接收合约或下游实现时，会保留该处的分析缺口。评测沿用上一轮的保守口径，只要关联构建有一个 Detector 未完成，该构建就无法独立证明整个案例完整未命中。",
                      "",f"论文主集中，{a2_only} 个未决根因的审计范围和登记位置已核实，关联构建除 A2 外的 Detector 均已完成。该数字只解释未决标签；确定哪一阶段漏报特定根因，还需核对该根因实际经过的候选及裁决。"])
    if final and (missing or scores["alerts_awaiting_root_review"] or len(reports)!=sum(len(read(HERE/group/"index.json")["jobs"]) for group in sizes)):
        raise ValueError("仍有报告、可达模型回执或根因裁决待收齐")
    progress=(f"本轮 {scores['cases_with_reports']} 个案例均已产生扫描报告。所有正常放行的模型请求均收到了服务端回执，{scores['item_states'].get('confirmed',0)} 条确认报警均已逐项核对根因。有回执的候选仍可因证据不足、输出不符合格式或触及预算上限而无法定案。" if final else
              f"本轮 {scores['cases_with_reports']} 个案例已有扫描报告。截至本次汇总，仍有 {sum(missing.values())} 个当前可达且未取得有效回执的独立请求，{scores['alerts_awaiting_root_review']} 条已确认报警有待完成根因核对。")
    lines.extend(["",progress,"",
           "两轮同时变更了范围与 Scanner 版本。覆盖变化按独立根因列示。历史裁决仅在本轮确认、源码锚点、Detector、裁决任务及回答一致时复用；其余报警按照登记的权限根因及受保护操作复核。源码重排时可用完整相邻行的唯一精确匹配定位。候选、同名函数或同一行均不能单独计为命中。","",
           "[逐根因对照](ROOTS.md) · [机器可读结果](scores.json) · [运行与核验](README.md) · [上次登记组件评测](../283-scanner-r405-evaluation/REPORT.md)"])
    if final: lines[-1]+=" · [只读核验结果](verification.json)"
    (HERE/"REPORT.md").write_text("\n".join(lines)+"\n")
    inv=read(OLD/"evaluation-roots.json")
    reports_by_case=defaultdict(list)
    for jid,desc in reports.items():
        for case in desc["cases"]:
            reports_by_case[case].append((jid.split("/")[-1],desc["path"].replace("report.json","report.md")))
    states={"matched":"确认命中","unmatched":"完整未命中","unresolved":"未决"}
    reasons={"scope_incomplete":"范围或构建材料有缺口","report_pending":"部分扫描未返回",
             "stages_incomplete":"部分技术阶段未完成","root_review_pending":"有确认报警待核根因",
             "reference_source_unverified":"登记主定位尚未核对到在审源码"}
    detail=["# 逐根因对照","","同一报警可以匹配同一案例下的多个登记根因。此表按独立根因各计一次，单元格中列出本轮已核对的 Detector。",""]
    for scope,name in [("paper","论文主集"),("registered_outside_paper","其他正式库根因"),("window","窗内待复核"),("old_window","旧窗补录")]:
        detail.extend(["## "+name,"","| 根因 | 项目 | 283 | 本轮 | 检测依据或未决原因 |","|---|---|---|---|---|"])
        members=[(rid,r) for rid,r in roots.items() if r["scope"]==scope]
        for rid,r in sorted(members,key=lambda pair:(pair[1]["status"]!="matched",pair[1]["previous"]=="matched",pair[0])):
            ref=inv["roots"][rid]
            projects=[]
            for c in r["cases"]:
                case=inv["cases"][ref["cohort"]][c.split("/")[1]]
                projects.append(f"[{case['project']}](../../{case['directory']}/description/index.html)")
            links={}
            for ev in r["evidence"]:
                group,jid,d,_=ev.split("/")
                file=reports[group+"/"+jid]["path"].replace("report.json","report.md")
                links[d,file]=f"[{d}]({file})"
            note="、".join(links.values()) or "、".join(reasons[k] for k in r["issues"])
            if not links:
                paths=dict.fromkeys(path for c in r["cases"] for _,path in reports_by_case[c])
                sources="、".join(f"[报告{n}]({path})" for n,path in enumerate(paths,1))
                note=" · ".join(x for x in (note,sources) if x)
            detail.append(f"| {rid} | {'、'.join(projects)} | {states[r['previous']]} | {states[r['status']]} | {note} |")
        detail.append("")
    (HERE/"ROOTS.md").write_text("\n".join(detail)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--final",action="store_true")
    build(p.parse_args().final)
