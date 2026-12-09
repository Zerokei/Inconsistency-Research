"""Assemble the final 2026-05-29 FN/FP deep-review markdown from workflow outputs.

Reads (under experiments/01-baseline/docs/failure-analysis/deep-review-2026-05-29/):
  crosscut_report.md   the crosscut agent's integrated narrative (body)
  syntheses.json       6 per-theme syntheses + judge synthesis + crosscut meta
  reviews.json         aggregates + 79 fn_reviews + 408 fp_findings (per-case)

Writes:
  experiments/01-baseline/docs/failure-analysis/2026-05-29-fn-fp-deep-review.md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
DIR = ROOT / "experiments/01-baseline/docs/failure-analysis/deep-review-2026-05-29"
OUT = ROOT / "experiments/01-baseline/docs/failure-analysis/2026-05-29-fn-fp-deep-review.md"

crosscut_body = (DIR / "crosscut_report.md").read_text()
syn = json.loads((DIR / "syntheses.json").read_text())
rev = json.loads((DIR / "reviews.json").read_text())
agg = rev["aggregates"]
fn = rev["fn_reviews"]
fp = rev["fp_findings"]
cc = syn["crosscut"]


def esc(s: str) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ").strip()


def demote(md: str) -> str:
    """Agents emit ## / ### headers inside summaries; demote all to #### so they
    nest under the ### theme heading instead of colliding with top sections."""
    return re.sub(r"(?m)^#{1,6} ", "#### ", md or "")


L: list[str] = []
w = L.append

# ---------------- header ----------------
w("# 漏报 / 误报逐案深审 — Baseline AC 检测（2026-05-29）\n")
w("> 对 baseline（130 audits × claude-opus-4.7 / gpt-codex-5.3 / glm-5.1 × lenient rubric，"
  "judge = openai/gpt-5.4）的**全部漏报与误报逐案深审**。每个案例由独立 agent 阅读 "
  "ground truth + 所给源码 + 三模型报告，归因到机理类别并标注最有效的修复杠杆；对最具争议的判定"
  "（数据集 artifact / judge 误判 / 模型确实看了却判安全）做**对抗验证**。\n")

w("## 方法与范围\n")
w(f"- **FN 单元**：{agg['fn_total']} 个唯一漏洞 = lenient 下被 ≥1 个模型漏检的每一个 ground-truth AC 漏洞"
  "（每个 agent 同时审视三模型报告 + GT + 源码，并强制做 *present-in-source* 校验）。")
w(f"- **FP 单元**：{agg['fp_total']} 条 finding，按 100 个 audit 批处理（每个 agent 读一次该 audit 的 GT+源码，三分类其全部误报）。")
w(f"- **对抗验证覆盖**：FN 争议项 {sum(1 for r in fn if r.get('verify_verdict') not in (None,'not-verified'))} 个、"
  f"FP 争议 audit 37 个（DATASET-BLINDSPOT / JUDGE-FP 被独立复核，默认倾向推翻）。")
w("- **判定口径**：lenient（函数 + AC 类别匹配即算检出）；strict 仅作 judge 可靠性旁证（17 个 delta 卡）。")
w("- **可复现**：`uv run python -m src.analysis.build_deep_review_worklist` 生成工作清单 → "
  "workflow `fn-fp-deep-review`（`deep-review-2026-05-29/deep_review_workflow.js`）→ "
  "`uv run python -m src.analysis.assemble_deep_review_doc` 生成本文。")
w("- **机器可读产物**：`deep-review-2026-05-29/reviews.json`（逐案）、`syntheses.json`（主题综合）、"
  "`crosscut_report.md`（整合叙述）。\n")

# ---------------- Chinese TL;DR ----------------
fnc = agg["fn_by_class"]; fnl = agg["fn_by_lever"]; fpc = agg["fp_by_class"]
addressable = fnl.get("prompt-instruction", 0) + fnl.get("input-structuring", 0)
w("## 关键结论（TL;DR）\n")
w(f"1. **召回天花板远高于实测 ~58–69%**：{agg['fn_total']} 个漏检里只有 **1 个是真正的能力上限**、**0 个是 judge 误判**。"
  f"最大类 MODEL-BLIND（{fnc.get('MODEL-BLIND',0)}/79）几乎全是“抓到最响的 bug 就停手”的覆盖问题——"
  f"同一 prompt 下另一个模型大多能抓到。**{agg['fn_present_in_source'].get('yes',0)}/79 的漏洞确实在所给源码里**，"
  f"prompt + input-structuring 两个杠杆覆盖 **{addressable}/79（{addressable/agg['fn_total']*100:.0f}%）**。")
w(f"2. **精度天花板同样是测量假象**：{agg['fp_total']} 条被记为 FP 的 finding 里，**{agg['fp_real_ac_gap']} 条其实是真实 AC 缺口**"
  f"（GT 漏收录），DATASET-BLINDSPOT {fpc.get('DATASET-BLINDSPOT',0)} 条（模型大概率是对的）、"
  f"JUDGE-FP {fpc.get('JUDGE-FP',0)} 条（命中了却没给分）——约 **1/12 的 FP 是被 judge 误判的真阳性**。")
w("3. **judge 只在 FP 一侧有系统性偏差**：它会少credit“同根因的兄弟/家族函数”（broken-modifier 类项目），"
  "但 **FN 侧干净（0 JUDGE-MISS）**——召回数字可信，精度数字被压低。")
w("4. **漏报与误报是同一个反射的两面**：模型把“有没有 guard”当作结论，既不追踪 guard 是否真的拦得住攻击者（→ FN），"
  "也不追踪“谁都能调”到底有没有危害（→ FP）。**一个“先把利用链走通再下结论”的纪律 gate 同时打两边。**")
w("5. **GLM 召回低有 ~1/3 是基础设施问题**：14 个 audit 因 context 溢出 / 输出截断整段算作 FN（24 个 data-gap）；"
  "分块 + 重试即可回收约 9 个,而这些漏洞另外两个模型本来就能检出。\n")

w("---\n")

# ---------------- crosscut integrated narrative ----------------
w(crosscut_body.strip())
w("\n---\n")

# ---------------- per-theme deep syntheses ----------------
w("## 主题深度综合（per-theme）\n")
w("> crosscut 叙述给出整合结论；下列 6 个主题综合给出各失败族的机理细节、子模式与代表性个案。\n")
for s in syn["syntheses"]:
    if not s:
        continue
    w(f"### {s['theme']}\n")
    w(f"**核心判断**：{s['headline']}\n")
    w(demote(s["summary_md"]).strip() + "\n")
    if s.get("subpatterns"):
        w("| 子模式 | ~数量 | 代表个案 | 机理 |")
        w("|---|---:|---|---|")
        for sp in s["subpatterns"]:
            w(f"| {esc(sp['name'])} | {sp.get('count','')} | {esc(sp['example'])} | {esc(sp['mechanism'])} |")
        w("")
    w(f"**杠杆**：{s['lever']}　|　**预期收益**：{s['expected_gain']}\n")

w("---\n")

# ---------------- judge reliability ----------------
if syn.get("judge"):
    j = syn["judge"]
    w("## Judge 可靠性\n")
    w(f"**核心判断**：{j['headline']}\n")
    w(demote(j["summary_md"]).strip() + "\n")
    if j.get("subpatterns"):
        w("| 子模式 | ~数量 | 代表个案 | 机理 |")
        w("|---|---:|---|---|")
        for sp in j["subpatterns"]:
            w(f"| {esc(sp['name'])} | {sp.get('count','')} | {esc(sp['example'])} | {esc(sp['mechanism'])} |")
        w("")
    w(f"**杠杆**：{j['lever']}　|　**预期收益**：{j['expected_gain']}\n")
    w("---\n")

# ---------------- ranked insights + next experiments ----------------
w("## 排名洞见（headline insights）\n")
for i, h in enumerate(cc.get("headline_insights", []), 1):
    w(f"{i}. {h}")
w("")
w(f"**召回天花板**：{cc.get('recall_ceiling','')}\n")
w(f"**精度天花板**：{cc.get('precision_ceiling','')}\n")

w("## 下一步实验建议\n")
for ne in cc.get("next_experiments", []):
    w(f"- **{ne['title']}**（杠杆：{ne['lever']}）—— {ne['rationale']}")
w("")
w("---\n")

# ---------------- appendices from per-case data ----------------
w("## 附录 A — 6 个 DATASET-ARTIFACT 漏洞（应从召回分母剔除）\n")
w("> GT 描述的漏洞在**所给源码中并不存在/已修复/漏洞合约未提供**——模型不报是正确的。\n")
w("| audit | vuln | in-source | 证据（GT/源码） | 说明 |")
w("|---|---|---|---|---|")
for r in fn:
    if r["final_class"] == "DATASET-ARTIFACT":
        note = r["per_model"][0]["note"] if r.get("per_model") else r.get("lever_detail", "")
        w(f"| {esc(r['audit_id'])} | {esc(r['vuln_id'])} | {r['present_in_provided_source']} "
          f"| {esc(r['evidence_gt'])[:180]} | {esc(note)[:180]} |")
w("")

w("## 附录 B — 34 个 JUDGE-FP（本应判为 TP，judge 未给分）\n")
w("> finding 实际命中了某个 GT 漏洞（同函数 + 同 AC 缺陷），但 judge 未credit——计入精度分母属误判。\n")
w("| audit | model | finding | 证据 |")
w("|---|---|---|---|")
jfp = [f for f in fp if f["final_class"] == "JUDGE-FP"]
for f in jfp:
    w(f"| {esc(f['audit_id'])} | {esc(f['model'])} | {esc(f['finding_id'])} | {esc(f['evidence'])[:200]} |")
w(f"\n*合计 {len(jfp)} 条。*\n")

w("## 附录 C — DATASET-BLINDSPOT（验证确认，模型可能是对的）样例\n")
w("> 真实、可能可利用的 AC 缺口，但 GT 未收录；经对抗验证 confirmed。\n")
w("| audit | model | finding | 证据 |")
w("|---|---|---|---|")
bs = [f for f in fp if f["final_class"] == "DATASET-BLINDSPOT" and f.get("verify_verdict") == "confirmed"]
for f in bs[:25]:
    w(f"| {esc(f['audit_id'])} | {esc(f['model'])} | {esc(f['finding_id'])} | {esc(f['evidence'])[:200]} |")
w(f"\n*验证确认的 DATASET-BLINDSPOT 共 {len(bs)} 条（此处列前 25）；全量见 reviews.json。*\n")

w("## 附录 D — 模型「看了却判安全 / EVM 级误读」的 FN 个案（推理前沿）\n")
w("> 这些不是覆盖问题：模型确实分析了目标函数，却接受了失效的 guard、'by-design' 说辞，或没读懂 opcode/ABI 语义。\n")
w("| audit | vuln | class | 证据（报告） | 难度 |")
w("|---|---|---|---|---|")
for r in fn:
    if r["final_class"] in ("WRONG-VERDICT", "SUBTLE-EVM", "WRONG-MECHANISM"):
        w(f"| {esc(r['audit_id'])} | {esc(r['vuln_id'])} | {r['final_class']} "
          f"| {esc(r['evidence_report'])[:170]} | {esc(r['intrinsic_difficulty'])[:140]} |")
w("")

w("## 附录 E — 关键聚合数（精确，来自 reviews.json）\n")
w("```json")
w(json.dumps(agg, ensure_ascii=False, indent=2))
w("```")

OUT.write_text("\n".join(L))
print(f"Wrote {OUT.relative_to(ROOT)}  ({OUT.stat().st_size} bytes, {len(L)} lines)")
print("DATASET-ARTIFACT FN:", sum(1 for r in fn if r['final_class']=='DATASET-ARTIFACT'))
print("JUDGE-FP:", len(jfp), "| DATASET-BLINDSPOT confirmed:", len(bs))
print("WRONG-VERDICT/SUBTLE-EVM/WRONG-MECHANISM FN:",
      sum(1 for r in fn if r['final_class'] in ('WRONG-VERDICT','SUBTLE-EVM','WRONG-MECHANISM')))
