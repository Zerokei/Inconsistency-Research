"""Reconcile frozen root and detector identities. No detector or model is run."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEV = HERE.parent / "279-paper-overgrant-evaluation"
RUN = HERE.parent / "284-scanner-audit-scope"
ROOTS = HERE.parent / "283-scanner-r405-evaluation/evaluation-roots.json"
COHORT = ROOT / "datasets/cohorts/overgrant-r257.json"
NOTES = ["land.json", "deploy.json", "contest-early.json", "late.json"]
STAGE_GROUPS = {
    "范围、依赖角色或拆分构建": {"仅作依赖", "分构建未形成候选", "根因实现未进入生产范围", "范围外且依赖未恢复"},
    "编译或类型前端未取得所需输入": {"编译依赖缺失", "类型前端缺口，未产候选", "编译器与依赖缺口，未产候选",
                             "构建依赖缺口，未产候选", "历史编译兼容缺口，未产候选"},
    "已有相关源码，未生成对应静态候选": {"继承的公开入口未枚举", "静态未出候选", "静态阶段未形成候选",
                                "静态调用边未解析", "同一入口无候选"},
    "进入 Taint，未获可计分确认": {"Taint 否认同一操作", "Taint 引用校验失败", "取证缺口，Taint 未决",
                            "组包缺下游，Taint 未决", "Taint 达到输出上限"},
    "确认报警的根因归属不同": {"报警另根因，历史计分口径差异"},
}


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def rel(path):
    return path.relative_to(ROOT).as_posix()


def link(label, path):
    return f"[{label}]({quote(os.path.relpath(path, HERE), safe='/.-_')})"


def display(rid):
    return "#" + rid if rid.isdigit() else rid.rsplit("/", 1)[-1]


def labelled(codes):
    return "、".join(sorted(codes)) or "—"


@lru_cache(maxsize=8)
def verified_report(path, fingerprint):
    assert sha(path) == fingerprint, path
    return read(path)


def alignment():
    raw = read(DEV / "results.json")["roots"]
    families = read(DEV / "detector-evidence.json")
    current = read(RUN / "scores.json")
    assert sha(RUN / "scores.json") == read(RUN / "verification.json")["score_sha256"]
    inv = read(ROOTS)
    original = read(COHORT)["included"]
    assert set(raw) == set(original)
    ids = {slug: rec["title"].split()[0] for slug, rec in families.items()}
    decisions = {}
    for file in NOTES:
        notes = read(HERE / file)
        assert not notes.keys() & decisions.keys()
        decisions.update(notes)
    results = {}
    for rid, dev in raw.items():
        if not dev["detector_targets"]:
            continue
        ref, now = inv["roots"][rid], current["roots"][rid]
        assert now["scope"] == "paper" and set(original[rid]["findings"]) == set(ref["findings"])
        targets = sorted(ids[k] for k,v in families.items() if rid in v["targets"])
        hits = {ids[k]: v["hits"][rid] for k,v in families.items() if rid in v["hits"]}
        assert targets == sorted(ids[k] for k in dev["detector_targets"])
        assert hits == {ids[k]: reason for k,reason in dev["detector_hits"].items()}
        assert bool(hits) == ("scanner" in dev["hit_by"])
        alarms = defaultdict(list)
        for alarm in now["evidence"]:
            job, code, n = alarm.rsplit("/", 2)
            report = current["reports"][job]
            assert set(report["cases"]) & set(now["cases"])
            path = RUN / report["path"]
            item = verified_report(path, report["sha256"])["detectors"][code]["items"][int(n)]
            assert item["status"] == "confirmed"
            alarms[code].append({"report": rel(path), "index": int(n), "task": item["review_task_id"]})
        assert bool(alarms) == (now["status"] == "matched")
        missing = bool(hits) and not alarms
        assert not missing or rid in decisions, rid
        note = decisions.get(rid)
        if note:
            traced = {t["detector"] for t in note["traces"]}
            assert set(hits) <= traced <= set(ids.values()), rid
            for t in note["traces"]:
                assert t["stage"] and t["detail"] and t["refs"]
                for ref_path in t["refs"]:
                    assert (ROOT / ref_path).is_file(), (rid, ref_path)
        results[rid] = {"project": original[rid]["project"], "findings": ref["findings"],
                        "target_detectors": targets, "development_hits": hits,
                        "current_status": now["status"], "current_hits": dict(alarms),
                        "current_scope_issues": now["issues"], "review": note if missing else None}
        if missing:
            stages = {t["stage"] for t in note["traces"] if t["detector"] in hits}
            assert stages <= set.union(*STAGE_GROUPS.values()), (rid, stages)
            reached = [group for group, labels in STAGE_GROUPS.items() if stages & labels]
            # Report the furthest evidenced stage of a previously successful detector.
            results[rid]["comparison_group"] = reached[-1]
        if note and not missing:
            results[rid]["additional_family_checks"] = note
    assert set(decisions) <= set(results)
    return results


def render(rows):
    groups = Counter((bool(r["development_hits"]), bool(r["current_hits"])) for r in rows.values())
    assert len(rows) == 120 and sum(groups.values()) == 120
    lost = [rid for rid,r in rows.items() if r["review"]]
    preserved = [r for r in rows.values() if r["development_hits"] and r["current_hits"]]
    publication = read(DEV / "detector-evidence.json")
    family_ref = {v["title"].split()[0]: ROOT / v["report"] for v in publication.values()}
    overview = ["# 120 个目标 GT 的逐根因对照", "",
                "范围为实验 279 的论文主集中，已被至少一个 Detector 列为目标的全部独立根因。开发命中列含当时所有报对的家族；284 命中列只列本轮确认并已复核到该根因的报警。一个根因只占一行。","","| GT | 项目 | 目标 Detector | 开发阶段命中 | 284 命中 | 两轮结果 |","|---|---|---|---|---|---|"]
    report = ["# 开发阶段命中、本轮未复现的目标 GT", "",
              f"按同一根因身份对齐实验 279 与实验 284，{groups[True,True]} 项两轮都命中，{groups[True,False]} 项只在开发阶段命中，{groups[False,True]} 项只在本轮命中，{groups[False,False]} 项两轮均未命中。开发成绩取自 registry 257 的家族选版，复扫采用 Scanner 0.3.2、registry 405 和历史审计范围。下表的“未复现”表示没有确认报警报对这个根因。30 项在实验 284 中的正式状态均为未决。", "",
              "[全部 120 项](TARGETS.md) · [逐项机器可读结果](alignment.json) · [冻结材料指纹](manifest.json) · [开发阶段命中依据](../279-paper-overgrant-evaluation/detector-evidence.json) · [本次复扫](../284-scanner-audit-scope/REPORT.md)", "",
              "## 差异发生在哪一阶段", "",
              "按开发时曾报对的 Detector 核对同一操作。一个根因原先被多个 Detector 报对时，按本轮走得最远的那条路径计一次。下文保留其他路径；例如 #131 的 B1 已取得终审回执，B3 未生成相应候选。","",
              "| 已核实的阶段 | 根因数 | 目标 GT |","|---|---:|---|"]
    for group in STAGE_GROUPS:
        members = [display(rid) for rid in lost if rows[rid]["comparison_group"]==group]
        report.append(f"| {group} | {len(members)} | {'、'.join(members)} |")
    report.extend(["", "未发现同一根因的原命中路径被 Decider 直接分流排除。#39、#115、#131 的报告中另有被分流的候选，所查操作与对应 GT 不同。", "",
                   "## 30 项差异", "", "| GT | 项目 | 开发命中 | 本轮的证据 |","|---|---|---|---|"])
    details = ["","## 逐 Detector 的证据","","每个编号如 A2/10，表示对应构建最终 report.json 中 detectors.A2.items 的第 10 号记录，编号从 0 开始。家族的项目级候选总数、其他 Detector 的同名报警、其他位置的 Decider 裁决，均不足以定位这个根因。正文将直接观测到的结果与从规则和输入推断的原因分开。"]
    findings = read(ROOTS)["cases"]["test_cases"]
    for rid, r in rows.items():
        old, new = r["development_hits"], r["current_hits"]
        case = r["findings"][0].rsplit("/", 1)[0]
        project = link(r["project"], ROOT / findings[case]["directory"] / "description/index.html")
        old_links = "、".join(link(k,family_ref[k]) for k in sorted(old)) or "—"
        new_links = "、".join(link(k,(ROOT / new[k][0]["report"]).with_suffix(".md")) for k in sorted(new)) or "—"
        status = "均命中" if old and new else "仅开发阶段" if old else "仅本轮" if new else "均无确认命中"
        overview.append(f"| {display(rid)} | {project} | {labelled(r['target_detectors'])} | {old_links} | {new_links} | {status} |")
        if rid not in lost:
            continue
        note = r["review"]
        stops = "、".join(dict.fromkeys(t["stage"] for t in note["traces"] if t["detector"] in old))
        report.append(f"| {display(rid)} | {project} | {labelled(old)} | {stops}。{note['summary']} |")
        details.extend(["",f"### {display(rid)} · {r['project']}", ""])
        for t in note["traces"]:
            refs = []
            for n, raw in enumerate(dict.fromkeys(t["refs"]), 1):
                p = ROOT / raw
                refs.append(link(f"据{n}",p))
            origin = "" if t["detector"] in old else "（补查家族）"
            details.append(f"- **{t['detector']}{origin} · {t['stage']}**　{t['detail']} {' · '.join(refs)}")
    assert all(set(r["development_hits"]) & set(r["current_hits"]) for r in preserved)
    details.extend(["","## 两轮都没有确认命中的三个目标","","#23 属于 C1，#25 属于 C2，#80 属于 A2。这三项未进入上面的开发命中差异表。","",
                    "离线复核命令为 `uv run --offline python experiments/285-target-gt-alignment/align.py --verify`。"])
    return "\n".join(report + details)+"\n", "\n".join(overview)+"\n"


def freeze(rows):
    inputs = {COHORT, ROOT / "datasets/manifest.json", ROOTS, DEV / "manifest.json",
              DEV / "results.json", DEV / "detector-evidence.json", RUN / "manifest.json",
              RUN / "scores.json", RUN / "scope-lock.json", RUN / "verification.json"}
    inputs.update(ROOT / v["report"] for v in read(DEV/"detector-evidence.json").values())
    for r in rows.values():
        note = r["review"] or r.get("additional_family_checks")
        if note:
            inputs.update(ROOT / path for t in note["traces"] for path in t["refs"])
        inputs.update(ROOT / a["report"] for group in r["current_hits"].values() for a in group)
    return {"experiment":285, "development_registry":257, "rescan_registry":405,
            "question":"原选版已报对的家族目标在 284 中是否复现，哪些证据能定位到具体阶段？",
            "unit":"279 论文清单中至少一个家族预登记的独立根因，使用冻结 ID 与 finding 映射",
            "method":"离线核对输入范围、候选、路由、终审与事后根因裁决。模型调用与预算均为零。",
            "inputs_sha256":{rel(p):sha(p) for p in sorted(inputs)},
            "review_sha256":{name:sha(HERE/name) for name in NOTES}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify",action="store_true",help="重新对齐并比对已保存材料")
    args = parser.parse_args()
    results = alignment()
    summary, full = render(results)
    json_text = lambda obj: json.dumps(obj,ensure_ascii=False,indent=2)+"\n"
    outputs = {"alignment.json":json_text(results), "manifest.json":json_text(freeze(results)),
               "REPORT.md":summary, "TARGETS.md":full}
    for filename,content in outputs.items():
        path = HERE / filename
        if args.verify:
            assert path.read_text()==content, filename
        else:
            path.write_text(content)
    print(len(results),"targets;",sum(bool(r["review"]) for r in results.values()),"development-only roots")
