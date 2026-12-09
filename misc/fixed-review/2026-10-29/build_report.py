"""Build a read-only, self-contained report from the reviewed fixed snapshots."""

from collections import Counter
import hashlib
import html
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LABELS = {
    "confirmed": "已确认原漏洞修复",
    "refuted": "原漏洞修复不成立",
    "inconclusive": "无法确认",
    "complete": "完整",
    "incomplete": "不完整",
    "not_applicable": "不适用",
    "issues_found": "发现问题或有条件风险",
    "no_additional_issue_found_in_reviewed_scope": "已审范围未见新增问题",
    "exclude_due_to_issue": "存在问题，排除负例",
    "needs_more_context": "须补上下文或身份依据",
    "bounded_candidate_only": "仅限已审范围的候选",
}


def esc(value):
    return html.escape(str(value), quote=True)


def label(value):
    return LABELS.get(value, value)


def paras(values):
    return "".join(f"<li>{esc(value)}</li>" for value in values)


def main():
    baseline = json.loads((HERE / "baseline.json").read_text())
    assignments = json.loads((HERE / "assignments.json").read_text())
    accepted = json.loads((HERE / "acceptance.json").read_text())
    inventory = json.loads((HERE / "context_inventory.json").read_text())
    imports_by_file = {}
    comment_or_string = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/')
    for assignment in assignments:
        for item in assignment["files"]:
            source = (ROOT / item["path"]).read_text()
            source = comment_or_string.sub(lambda m: m[0] if m[0].startswith(('"', "'")) else " " + "\n" * m[0].count("\n"), source)
            imports_by_file[item["path"]] = set(re.findall(r'\bimport\s+(?:[^;]*?\s+from\s+)?["\']([^"\']+)["\']\s*;', source))
    missing_imports = {}
    for item in inventory:
        missing_imports[item["case_id"]] = [
            i for i in item["imports"]
            if i["import"] in imports_by_file.get(i["importer"], set())
            and not i["physical_local_match"] and not i["logical_upstream_match"]
        ]
    cases = []
    for assignment in assignments:
        cid = assignment["case_id"]
        path = HERE / "reviews" / f"{cid}.json"
        if not path.exists():
            cases.append({"case_id": cid, "pending": True})
            continue
        review = json.loads(path.read_text())
        acceptance = accepted.get(cid)
        if acceptance:
            assert hashlib.sha256(path.read_bytes()).hexdigest() == acceptance["review_sha256"], cid
        strict_candidate = (
            review["context"]["local_import_closure"] == "complete"
            and review["context"]["sufficient_for_broader_access_control"]
            and review["original_fix"]["verdict"] == "confirmed"
            and review["authorization_review"]["result"] == "no_additional_issue_found_in_reviewed_scope"
        )
        cases.append({"case_id": cid, "pending": False, "review": review, "acceptance": acceptance, "missing_direct_fixed_imports": missing_imports.get(cid, []), "bounded_source_candidate_gate_passed": strict_candidate})

    available = [case for case in cases if not case["pending"]]
    stats = {
        "fixed_cases": len(assignments),
        "fixed_files": sum(len(a["files"]) for a in assignments),
        "reviewed": len(available),
        "root_accepted": sum(bool(c["acceptance"]) for c in available),
        "original_fix": dict(Counter(c["review"]["original_fix"]["verdict"] for c in available)),
        "local_import_closure": dict(Counter(c["review"]["context"]["local_import_closure"] for c in available)),
        "broader_context_sufficient": sum(c["review"]["context"]["sufficient_for_broader_access_control"] for c in available),
        "authorization_result": dict(Counter(c["review"]["authorization_review"]["result"] for c in available)),
        "negative_sample_recommendation": dict(Counter(c["review"]["negative_sample_recommendation"] for c in available)),
        "bounded_source_candidate_gate": [c["case_id"] for c in available if c["bounded_source_candidate_gate_passed"]],
    }
    data = {"schema_version": 1, "manifest_sha256": baseline["manifest_sha256"], "stats": stats, "cases": cases}
    (HERE / "report.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    rows = []
    sections = []
    for case in cases:
        cid = case["case_id"]
        if case["pending"]:
            rows.append(f'<tr data-search="{esc(cid)}" data-status="pending"><td>{esc(cid)}</td><td colspan="5">尚未完成</td></tr>')
            continue
        d = case["review"]
        ctx = d["context"]
        auth = d["authorization_review"]
        rec = d["negative_sample_recommendation"]
        rows.append(
            f'<tr data-search="{esc(cid + " " + d["summary"])}" data-status="{esc(rec)}">'
            f'<td><a href="#{esc(cid)}">{esc(cid)}</a></td><td>{esc(label(ctx["local_import_closure"]))}</td>'
            f'<td>{"足够（有限范围）" if ctx["sufficient_for_broader_access_control"] else "不足"}</td>'
            f'<td>{esc(label(d["original_fix"]["verdict"]))}</td><td>{esc(label(auth["result"]))}（{len(auth["findings"])}）</td>'
            f'<td><strong>{"仅源码候选" if case["bounded_source_candidate_gate_passed"] else "未就绪"}</strong><br>{esc(label(rec))}</td></tr>'
        )
        findings = []
        for f in auth["findings"]:
            findings.append(
                f'<article class="finding"><strong>{esc(f["severity"])} · {esc(f["title"])}</strong>'
                f'<p><code>{esc(f["path"])}:{f["start_line"]}</code> · confidence={esc(f["confidence"])}</p>'
                f'<p>{esc(f["impact"])}</p><p>前提：</p><ul>{paras(f["preconditions"])}</ul>'
                f'<p>调用路径：</p><ol>{paras(f["attack_path"])}</ol><p>{esc(f["validation"])}</p></article>'
            )
        root_notes = case["acceptance"]["notes"] if case["acceptance"] else "主审尚未接受，结论仍为初步记录。"
        direct_imports = "".join(f'<li><code>{esc(i["importer"])}</code> → <code>{esc(i["import"])}</code></li>' for i in case["missing_direct_fixed_imports"])
        evidence = []
        for phase in ("buggy_evidence", "fixed_evidence"):
            for item in d["original_fix"][phase]:
                evidence.append(f'<li><code>{esc(item["path"])}:{item["start_line"]}–{item.get("end_line", item["start_line"])}</code>：{esc(item["explanation"])}</li>')
        entrances = []
        for item in auth["entrypoints"]:
            entrances.append(f'<li><code>{esc(item["path"])}:{item["start_line"]}</code> · {esc(item.get("function", ""))}：{esc(item.get("assessment", item.get("policy", "")))}</li>')
        refs = []
        for ref in d["references"]:
            refs.append(f'<li><a href="{esc(ref["url"])}">{esc(ref["url"])}</a>：{esc(ref.get("supports", ""))}</li>')
        sections.append(
            f'<section id="{esc(cid)}"><h2>{esc(cid)}</h2><p>{esc(d["summary"])}</p>'
            f'<p class="root">主审：{esc(root_notes)}</p>'
            f'<h3>原漏洞</h3><p>{esc(label(d["original_fix"]["verdict"]))}：{esc(d["original_fix"]["reason"])}</p>'
            f'<h3>上下文缺口与前提</h3><ul>{paras(ctx["missing_files_or_assumptions"])}</ul>'
            f'<details><summary>fixed 目录未收录的直接 import（{len(case["missing_direct_fixed_imports"])} 条）</summary><p>按原上游逻辑路径匹配；已剔除注释中的 import。补充 context 不计入现有 fixed 包，外部实现与部署缺口另见上文。</p><ul>{direct_imports or "<li>未发现直接 import 缺口；这不证明编译成功或外部部署上下文完整。</li>"}</ul></details>'
            f'<h3>其他授权发现</h3>{"".join(findings) if findings else "<p>未记录可确认的新问题；这不等于整体安全。</p>"}'
            f'<details><summary>未解决问题</summary><ul>{paras(auth["unresolved_questions"])}</ul></details>'
            f'<details><summary>原漏洞行级证据</summary><ul>{"".join(evidence)}</ul></details>'
            f'<details><summary>关键入口清单（{len(entrances)}）</summary><ul>{"".join(entrances)}</ul></details>'
            f'<details><summary>来源与验证限制</summary><ul>{"".join(refs)}</ul><ul>{paras(d["validation"].get("limitations", []))}</ul></details>'
            f'<p><a href="reviews/{esc(cid)}.json">完整逐案 JSON（文件哈希、读取范围、来源）</a> · <a href="#top">返回表格</a></p></section>'
        )
    counts = "；".join(f"{label(k)} {v} 案" for k, v in stats["original_fix"].items())
    source_counts = "；".join(f"{label(k)} {v} 案" for k, v in stats["local_import_closure"].items())
    page = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fixed 代码与授权路径复核 · 2026-10-29</title>
<style>body{{font:16px/1.65 system-ui,sans-serif;color:#162231;background:#f6f8fa;max-width:1450px;margin:36px auto;padding:0 24px}}h1{{font-size:30px}}h2{{font-size:23px;overflow-wrap:anywhere}}h3{{font-size:18px}}p,li{{max-width:110ch}}a{{color:#145aaa}}table{{width:100%;border-collapse:collapse;background:white;font-size:14px}}th,td{{padding:12px;border:1px solid #d9e1e8;text-align:left;vertical-align:top}}th{{background:#e8eef4;position:sticky;top:0}}td:first-child{{max-width:410px;overflow-wrap:anywhere}}section{{background:white;border:1px solid #d9e1e8;border-radius:8px;padding:24px;margin:24px 0;scroll-margin-top:16px}}.finding{{border-left:4px solid #bd4d24;background:#fff6ef;padding:16px;margin:12px 0}}.root{{background:#edf4fc;padding:14px}}code{{overflow-wrap:anywhere;font-size:13px}}input,select{{font:inherit;padding:9px;margin:8px 12px 16px 0;max-width:90%}}details{{margin:12px 0}}summary{{cursor:pointer;color:#145aaa}}.muted{{color:#546475}}.table-wrap{{overflow:auto}}@media print{{input,select{{display:none}}details{{display:block}}th{{position:static}}section{{break-inside:avoid}}}}</style>
<main id="top"><h1>Fixed 代码与授权路径复核</h1>
<p>审查对象：冻结 manifest 中实际收录 fixed 的 {stats["fixed_cases"]} 案、{stats["fixed_files"]} 个文件。完成 {stats["reviewed"]} 案，主审接受 {stats["root_accepted"]} 案。其他 59 个测试案例没有已核验 fixed，本报告不对其安全性作结论。</p>
<p><strong>原漏洞：</strong>{esc(counts)}。<strong>现有 fixed 目录的导入闭包：</strong>{esc(source_counts)}。补充 context 后可支持较广授权静态审查的为 {stats["broader_context_sufficient"]} 案；不代表目录已可独立编译。</p>
<p>“原漏洞已修复”“本地源码齐全”“未发现其他授权问题”分别判定。修复一条漏洞不代表整个版本可以作为干净负例。报告中的风险必须连同前提、调用链和主审备注阅读；部署窗口或共享角色相关条件不等于已部署实例仍可被攻击。</p>
<p><strong>统一的源码候选最低门槛：</strong>fixed 本地导入闭包完整、较广授权上下文足够、原漏洞修复已确认、所审范围未发现其他问题，四项须同时满足。目前 {len(stats["bounded_source_candidate_gate"])} 案满足；仅表示可进入下一步源码负例评估，仍不是整体安全或部署安全保证。各 reviewer 的更窄范围建议原样保留于末列及完整记录。</p>
<p class="muted">本轮为源码静态复核，未执行 Solidity 编译、回归测试或 EVM PoC。本次复核未改数据集源码、分类与历史实验；补充源码仅保存在本轮 context。审查期间并行发生的 README 文档段落更新已单独留存差异，予以保留。冻结 manifest SHA-256：<code>{esc(baseline["manifest_sha256"])}</code>。</p>
<input id="query" type="search" placeholder="搜索案例或结论" aria-label="搜索案例或结论"><select id="status" aria-label="筛选结论"><option value="">全部结论</option><option value="exclude_due_to_issue">存在问题，排除负例</option><option value="needs_more_context">须补上下文或身份依据</option><option value="bounded_candidate_only">仅限已审范围的候选</option><option value="pending">尚未完成</option></select><span id="shown"></span>
<div class="table-wrap"><table><thead><tr><th>案例</th><th>fixed 本地导入闭包</th><th>较广授权上下文</th><th>原漏洞修复</th><th>授权审查</th><th>统一门槛 / reviewer 建议</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>
{"".join(sections)}</main>
<script>const q=document.querySelector('#query'),s=document.querySelector('#status'),rows=[...document.querySelectorAll('tbody tr')];function filter(){{let n=0;for(const r of rows){{const ok=r.dataset.search.toLowerCase().includes(q.value.toLowerCase())&&(!s.value||r.dataset.status===s.value);r.hidden=!ok;if(ok)n++}}document.querySelector('#shown').textContent=n+' 案'}}q.addEventListener('input',filter);s.addEventListener('change',filter);filter();</script></html>'''
    (HERE / "report.html").write_text(page)
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
