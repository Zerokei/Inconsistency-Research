#!/usr/bin/env python3
"""Materialize the flat case-oriented dataset from the frozen curated registry.

This is a deterministic migration tool. It never edits the legacy curated inputs.
Run from the repository root with ``uv run --offline --no-project python
misc/dataset-workbench/migrate.py``.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CURATED = ROOT / "datasets/curated"
CONTENT = CURATED / "content"
RAW = ROOT / "datasets/raw/2021-2024"
INPUT_SCOPE = "reviewed source files, not guaranteed full project/import closure"
NO_SOURCE_NOS = [1, 2, 5, 14, 19, 20, 21, 25, 28, 29, 33, 35, 39, 45, 51, 54, 67]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def esc(v: Any) -> str:
    return html.escape(str(v), quote=True)


def slug_name(value: str) -> str:
    value = Path(value).name
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-")
    return value or "source.sol"


def json_attr(value: Any) -> str:
    return esc(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def inline_html(text: Any) -> str:
    """Render Markdown-like inline code and links without allowing markup injection."""
    raw = str(text)
    tokens: list[str] = []
    def keep(match: re.Match[str]) -> str:
        tokens.append(match.group(0))
        return f"@@TOKEN{len(tokens)-1}@@"
    raw = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", keep, raw)
    raw = re.sub(r"`([^`]+)`", lambda m: f"<code>{esc(m.group(1))}</code>", raw)
    raw = esc(raw).replace("&lt;code&gt;", "<code>").replace("&lt;/code&gt;", "</code>")
    for i, token in enumerate(tokens):
        m = re.fullmatch(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", token)
        if m:
            replacement = f'<a href="{esc(m.group(2))}">{esc(m.group(1))}</a>'
            raw = raw.replace(f"@@TOKEN{i}@@", replacement)
    return raw


def oldpath(v: str) -> Path:
    p = (ROOT / v).resolve()
    if not p.is_relative_to(ROOT.resolve()):
        raise ValueError(f"path escapes repository: {v}")
    return p


def element(tag: str, text: Any, **attrs: Any) -> str:
    attr_text = "".join(f' {k.replace("_", "-")}="{esc(v)}"' for k, v in attrs.items() if v is not None)
    if isinstance(text, (dict, list)):
        body = f'<pre>{esc(json.dumps(text, ensure_ascii=False, indent=2))}</pre>'
    else:
        body = f'<p>{esc(text)}</p>'
    return f"<{tag}{attr_text}>{body}</{tag}>"


def render_value(value: Any, field: str, *, level: int = 0) -> str:
    """Human-readable HTML while retaining the exact old JSON value on the node."""
    encoded = json_attr(value)
    if isinstance(value, list):
        tag = "ol" if field == "steps" else "ul"
        children = "".join(f"<li>{render_value(v, field, level=level + 1)}</li>" for v in value)
        return f'<div data-field="{esc(field)}" data-legacy-json="{encoded}"><{tag}>{children}</{tag}></div>'
    if isinstance(value, dict):
        if field == "roles" and {"actor", "role"}.issubset(value):
            return f'<dl data-field="roles" data-legacy-json="{encoded}"><dt>{inline_html(value["actor"])}</dt><dd>{inline_html(value["role"])}</dd></dl>'
        rows = []
        for k, v in value.items():
            rows.append(f'<div data-key="{esc(k)}"><strong>{esc(k)}</strong>{render_value(v, field, level=level + 1)}</div>')
        return f'<div data-field="{esc(field)}" data-legacy-json="{encoded}">{"".join(rows)}</div>'
    if field.lower().endswith("code") or "\n" in str(value):
        return f'<pre data-field="{esc(field)}" data-legacy-json="{encoded}"><code>{esc(value)}</code></pre>'
    return f'<span data-field="{esc(field)}" data-legacy-json="{encoded}">{inline_html(value)}</span>'


def source_manifest_by_case(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row.get("case", "")].append(row)
    return grouped


def build_html(case_id: str, case: dict[str, Any], detail: dict[str, Any], decision: dict[str, Any],
              classification: dict[str, Any], history: list[dict[str, Any]], source_rows: list[dict[str, Any]],
              source_links: dict[tuple[str, int, int], str], source_display: dict[tuple[str, int, int], list[tuple[int, str]]],
              attachments: list[dict[str, Any]],
              *, status: str) -> str:
    out = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<style>body{max-width:1100px;margin:2rem auto;padding:0 1.2rem;font:16px/1.65 system-ui,sans-serif;color:#20242a}h1,h2,h3{line-height:1.25}section{margin:2rem 0;padding:1rem;border:1px solid #d8dee7;border-radius:8px}code,pre{font-family:ui-monospace,SFMono-Regular,monospace}code{background:#f0f2f5;padding:.1em .25em;border-radius:3px}pre{overflow:auto;background:#f6f8fa;padding:1rem;border-radius:6px;max-width:100%}.source-line{display:block;white-space:pre;min-width:max-content}.line-no{display:inline-block;width:4.5em;color:#778196;text-align:right;margin-right:1em;user-select:none}table{border-collapse:collapse;width:100%;display:block;overflow-x:auto}th,td{border:1px solid #ccd3dd;padding:.55rem;vertical-align:top}th{background:#f3f5f8}aside{margin:.5rem 0 1rem 1rem;padding:.5rem .8rem;border-left:3px solid #8aa4c7;background:#f8faff}dl{display:grid;grid-template-columns:minmax(8rem,20%) 1fr;gap:.3rem 1rem}dt{font-weight:700}dd{margin:0}details{margin:.5rem 0}figure{margin:1.5rem 0;padding:1rem;background:#f7f8fa;border-radius:8px}figcaption{margin-top:.5rem;color:#536170}a{overflow-wrap:anywhere}</style>',
           f'<title>{esc(case.get("title", case_id))}</title><body>',
           f'<article id="case" data-record-type="case" data-case-id="{esc(case_id)}" data-status="{esc(status)}" data-legacy-id="{esc(case.get("id", case_id))}">',
           f'<h1>{esc(case.get("title", case_id))}</h1>']
    out.append(f'<p data-field="shortDescription" data-legacy-json="{json_attr(case.get("shortDescription", ""))}">{inline_html(case.get("shortDescription", ""))}</p>')
    for key in ("background", "roles", "description", "steps", "fix"):
        if key in detail:
            title = {"background": "背景", "roles": "角色", "description": "问题说明", "steps": "触发步骤", "fix": "修复与边界"}.get(key, key)
            out.append(f'<section data-record-type="{esc(key)}" data-field="{esc(key)}"><h2>{title}</h2>{render_value(detail[key], key)}</section>')
    # Preserve exact categorization decision and the complete pattern summaries.
    out.append(f'<section data-record-type="classification" data-status="{esc(status)}" data-pattern-ids="{esc(",".join(decision.get("patternIds", [])))}">')
    out.append('<h2>分类与排除理由</h2>')
    for field in ("summary", "reason"):
        if field in decision:
            field_name = "案例总结" if field == "summary" else "纳入或排除理由"
            out.append(f'<div data-field="{field}" data-legacy-json="{json_attr(decision[field])}"><h3>{field_name}</h3><p>{inline_html(decision[field])}</p></div>')
    pattern_map = {p["id"]: p for p in classification.get("patterns", [])}
    for pid in decision.get("patternIds", []):
        p = pattern_map.get(pid, {})
        pattern_summary = decision.get("patternSummaries", {}).get(pid, decision.get("summary", ""))
        out.append(f'<div data-record-type="pattern-summary" data-pattern-id="{esc(pid)}" data-legacy-json="{json_attr(pattern_summary)}"><h3>{esc(p.get("name", pid))}</h3><p>{esc(pattern_summary)}</p></div>')
    out.append('</section>')
    for key, value in detail.items():
        if key in {"background", "roles", "description", "steps", "fix", "primarySources", "confirmation"}:
            continue
        title = {"operationComparison": "操作对照", "relatedCases": "关联案例", "evidence": "证据", "fixCode": "修复代码"}.get(key, key)
        if key == "operationComparison" and isinstance(value, dict) and isinstance(value.get("columns"), list) and isinstance(value.get("rows"), list):
            out.append(f'<section data-record-type="operation-comparison" data-field="{esc(key)}" data-legacy-json="{json_attr(value)}"><h2>{esc(title)}</h2>')
            if value.get("title"):
                out.append(f'<h3>{inline_html(value["title"])}</h3>')
            if value.get("context"):
                out.append(f'<p>{inline_html(value["context"])}</p>')
            out.append('<table><thead><tr>')
            out.extend(f'<th>{inline_html(col)}</th>' for col in value["columns"])
            out.append('</tr></thead><tbody>')
            for row in value["rows"]:
                out.append('<tr>')
                vals = row.get("values", [])
                for idx, col in enumerate(value["columns"]):
                    cell = inline_html(vals[idx]) if idx < len(vals) else ""
                    if col in {"源码依据", "Evidence", "证据"} and row.get("evidence"):
                        links = []
                        for ev in row["evidence"]:
                            si, line = ev.get("snippet"), ev.get("line")
                            label = ev.get("label", f"snippet {si} L{line}")
                            links.append(f'<a href="#snippet-{esc(si)}-L{esc(line)}">{esc(label)}</a>')
                        cell = "<br>".join(links)
                    out.append(f'<td>{cell}</td>')
                out.append('</tr>')
            out.append('</tbody></table></section>')
        else:
            out.append(f'<section data-record-type="detail-field" data-field="{esc(key)}"><h2>{esc(title)}</h2>{render_value(value, key)}</section>')
    if "confirmation" in detail:
        out.append(f'<details data-record-type="confirmation" data-legacy-json="{json_attr(detail["confirmation"])}"><summary>确认记录</summary>{render_value(detail["confirmation"], "confirmation")}</details>')
    sources = detail.get("primarySources", [])
    out.append(f'<section data-record-type="primary-sources" data-legacy-json="{json_attr(sources)}"><h2>主要来源</h2><ul>')
    for src in sources:
        url = src.get("url", "") if isinstance(src, dict) else ""
        label = src.get("label", url) if isinstance(src, dict) else str(src)
        out.append(f'<li data-legacy-json="{json_attr(src)}"><a href="{esc(url)}">{inline_html(label)}</a>')
        if isinstance(src, dict):
            detail_text = src.get("detail") or src.get("finding")
            if detail_text:
                out.append(f'<p>{inline_html(detail_text)}</p>')
        out.append('</li>')
    out.append('</ul></section>')
    out.append('<section data-record-type="source-snippets"><h2>登记源码片段与逐行注释</h2>')
    for snippet_index, snippet in enumerate(case.get("snippets", [])):
        file = snippet.get("file", "")
        start, end = snippet.get("start"), snippet.get("end")
        link = source_links.get((file, start, end))
        attrs = f' data-source-file="{esc(file)}" data-start="{esc(start)}" data-end="{esc(end)}" data-legacy-json="{json_attr(snippet)}"'
        out.append(f'<article id="snippet-{snippet_index}" data-record-type="snippet" data-snippet-index="{snippet_index}"{attrs}><h3>{esc(file)}:{esc(start)}-{esc(end)}</h3>')
        if link:
            out.append(f'<a href="{esc(link)}#L{esc(start)}">打开登记源码行 {esc(start)}–{esc(end)}</a>')
            for line_no, code_line in source_display.get((file, start, end), []):
                out.append(f'<span class="source-line" id="snippet-{snippet_index}-L{line_no}"><span class="line-no">{line_no}</span>{esc(code_line)}</span>')
        else:
            out.append('<p>该片段不属于已登记实验输入源码；保留原始引用，不提供源码包链接。</p>')
        for note in snippet.get("notes", []):
            note_from = note.get("from")
            line_href = f"#snippet-{snippet_index}-L{note_from}" if note_from is not None else f"#snippet-{snippet_index}"
            out.append(f'<aside data-record-type="snippet-note" data-from="{esc(note.get("from"))}" data-to="{esc(note.get("to"))}" data-contains="{esc(note.get("contains", ""))}" data-legacy-json="{json_attr(note)}"><a href="{line_href}">行 {esc(note.get("from"))}–{esc(note.get("to", note.get("from")))}</a> <strong>{inline_html(note.get("title", ""))}</strong><p>{inline_html(note.get("text", ""))}</p></aside>')
        out.append('</article>')
    for row in source_rows:
        out.append(f'<div data-record-type="source-manifest-entry" data-legacy-json="{json_attr(row)}"></div>')
    out.append('</section>')
    out.append('<section data-record-type="review-history"><h2>复核记录</h2>')
    for event in history:
        out.append(f'<details data-record-type="review-event" data-date="{esc(event.get("date", ""))}" data-legacy-json="{json_attr(event)}"><summary>{esc(event.get("date", "复核记录"))}</summary>{render_value(event, "reviewEvent")}</details>')
    out.append('</section>')
    out.append('<section data-record-type="attachments"><h2>研究附件</h2>')
    image_captions = {
        "carrot-sunsec-original-1.jpg": ("SunSec 发布的事件原始图片（1）；来自研究者公开资料，不是原始 Solidity 源码。", "https://x.com/1nf0s3cpt/status/1580116116151889920"),
        "carrot-sunsec-original-2.jpg": ("SunSec 发布的事件原始图片（2）；来自研究者公开资料，不是原始 Solidity 源码。", "https://x.com/1nf0s3cpt/status/1580116116151889920"),
        "carrot-blocksec-original.jpg": ("BlockSec 发布的 Carrot 事件图片，原帖关联公开交易记录。", "https://x.com/BlockSecTeam/status/1579908411235237888"),
        "whitepaper-page-3.png": ("Seal Finance 官方白皮书第 3 页：公开说明任何人可触发 rebase。", "https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=3"),
        "whitepaper-page-4.png": ("Seal Finance 官方白皮书第 4 页。", "https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=4"),
        "whitepaper-page-5.png": ("Seal Finance 官方白皮书第 5 页。", "https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=5"),
        "whitepaper-page-6.png": ("Seal Finance 官方白皮书第 6 页：说明持续触发机制。", "https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=6"),
    }
    for attachment in attachments:
        rel = attachment.get("path", "")
        caption = image_captions.get(Path(rel).name)
        if caption:
            out.append(f'<figure data-record-type="research-image" data-legacy-json="{json_attr(attachment)}"><a href="{esc(rel)}" download><img src="{esc(rel)}" alt="{esc(caption[0])}" style="display:block;max-width:100%;height:auto"></a><figcaption>{inline_html(caption[0])} 来源：<a href="{esc(caption[1])}">{esc(attachment.get("source_origin", "原始证据记录"))}</a></figcaption></figure>')
        out.append(f'<article data-record-type="attachment" data-legacy-json="{json_attr(attachment)}"><a href="{esc(rel)}">{esc(attachment.get("label", rel))}</a><p>{esc(attachment.get("detail", ""))}</p></article>')
    out.append('</section></article></body></html>')
    return "\n".join(out) + "\n"


def infer_new_dhc_id(row: dict[str, Any]) -> str:
    chain = str(row.get("Chian", "unknown")).strip().lower()
    address = str(row.get("address", "")).lower()
    return f"dhc-{chain}-{address}"


def evidence_candidates() -> list[Path]:
    base = CURATED / "evidence"
    return list(base.rglob("*")) if base.exists() else []


def extract_case_ids(value: Any, known_ids: set[str]) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"caseId", "case_id", "case"} and isinstance(child, str) and child in known_ids:
                found.add(child)
            found.update(extract_case_ids(child, known_ids))
    elif isinstance(value, list):
        for child in value:
            found.update(extract_case_ids(child, known_ids))
    return found


def evidence_directory_cases(base: Path, case_by_id: dict[str, dict[str, Any]]) -> dict[Path, str]:
    """Map an evidence folder only when its own provenance identifies one case."""
    known = set(case_by_id)
    mapped: dict[Path, str] = {}
    addresses = {str(c.get("audit", "")).rsplit("@", 1)[-1].lower(): cid
                for cid, c in case_by_id.items() if "@" in str(c.get("audit", ""))}
    for folder in (p for p in base.iterdir() if p.is_dir()):
        ids: set[str] = set()
        for p in folder.rglob("*"):
            if not p.is_file() or p.name.lower() in {"before.json", "site-validation.json"} or "preview" in p.name.lower():
                continue
            if p.suffix.lower() == ".json" and p.stat().st_size < 2_000_000:
                try:
                    ids.update(extract_case_ids(read_json(p), known))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    pass
            if p.name.lower() == "readme.md" and p.stat().st_size < 500_000:
                text = p.read_text(encoding="utf-8", errors="replace")
                ids.update(cid for cid in known if cid in text)
            if p.suffix.lower() in {".json", ".md", ".txt"} and p.stat().st_size < 500_000:
                try:
                    text = p.read_text(encoding="utf-8", errors="replace").lower()
                    ids.update(cid for address, cid in addresses.items() if address and address in text)
                except OSError:
                    pass
        # These two folders identify the relevant case by its contract address rather than a caseId field.
        if "carrot-pool-reconstruction" in folder.name:
            ids.add("dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report")
        if "seal-farm-reanalysis" in folder.name:
            ids.add("dc-eth-0x89cce324de3f212b39d090375b3732a19ec54d30-01-report")
        ids.intersection_update(known)
        if len(ids) == 1:
            mapped[folder] = next(iter(ids))
    return mapped


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="replace generated flat-layout outputs")
    args = parser.parse_args()

    registry = read_json(CURATED / "registry.v1.json")
    cases = read_json(CONTENT / "cases.json")
    classification = read_json(CONTENT / "classification.json")
    details = read_json(CONTENT / "detail-pages.json")
    source_rows = read_json(CONTENT / "source-manifest.json")
    review_history = read_json(CONTENT / "review-history.json").get("entries", [])
    catalog = read_json(CONTENT / "catalog.json")
    catalog_notes = read_json(CONTENT / "catalog-import-notes.json").get("notes", [])
    c4raw = read_json(RAW / "metadata/code4rena.json")
    dhc_raw = read_json(RAW / "metadata/defi_hack_labs_cves.json")
    raw_c4_by_audit: dict[str, list[dict[str, Any]]] = defaultdict(list)
    raw_c4_by_no = {int(row["No."]): row for row in c4raw if isinstance(row, dict) and str(row.get("No.", "")).isdigit()}
    raw_dhc_by_address: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for raw_row in c4raw if isinstance(c4raw, list) else []:
        if not isinstance(raw_row, dict):
            continue
        for link_key in ("Repo", "Link", "File"):
            text = str(raw_row.get(link_key, ""))
            match = re.search(r"(?:code-423n4|code4rena\.com)/(20\d\d-\d\d-[^/?#]+)", text, re.I)
            if match:
                raw_c4_by_audit[match.group(1).lower()].append(raw_row)
                break
    for raw_row in dhc_raw if isinstance(dhc_raw, list) else []:
        if isinstance(raw_row, dict) and raw_row.get("address"):
            raw_dhc_by_address[str(raw_row["address"]).lower()].append(raw_row)
    case_by_id = {c["id"]: c for c in cases}
    decisions = classification["decisions"]
    catalog_entries = catalog.get("entries", [])
    source_rows_by_case = source_manifest_by_case(source_rows)
    registry_by_id = {x["case_id"]: x for x in registry["cases"]}
    if len(registry_by_id) != len(registry["cases"]):
        raise ValueError("duplicate case_id in registry.v1")

    target_dirs = [ROOT / "datasets/test_cases", ROOT / "datasets/excluded_cases"]
    if any(p.exists() and any(p.iterdir()) for p in target_dirs) and not args.force:
        raise SystemExit("target case directories already contain files; use --force to regenerate")
    if args.force:
        for p in target_dirs:
            if p.exists():
                shutil.rmtree(p)
    for p in target_dirs:
        p.mkdir(parents=True, exist_ok=True)

    mapping: list[dict[str, Any]] = []
    unassigned: list[dict[str, Any]] = []
    manifest_cases: list[dict[str, Any]] = []
    category_cases: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    pattern_by_id = {p["id"]: p for p in classification.get("patterns", [])}
    for p in classification.get("patterns", []):
        category_cases[p["name"]] = {}

    expected_ids = set(registry_by_id)
    # Add the 17 historical DHC metadata records whose original source was NA.
    dhc_rows = {int(x["No."]): x for x in dhc_raw if isinstance(x, dict) and str(x.get("No.", "")).isdigit()}
    added_rows = []
    for number in NO_SOURCE_NOS:
        row = dhc_rows[number]
        if row.get("SourceCode") != "NA":
            raise ValueError(f"DHC No.{number} is no longer explicitly marked source unavailable")
        cid = infer_new_dhc_id(row)
        if cid in expected_ids:
            raise ValueError(f"new metadata-only ID collides: {cid}")
        added_rows.append((cid, row))

    # Build a deterministic exact-file lookup for user-curated attachments.
    evidence_files = [p for p in evidence_candidates() if p.is_file()]
    evidence_by_name: dict[str, list[Path]] = defaultdict(list)
    for path in evidence_files:
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and any(t in path.name.lower() for t in ("preview", "classification", "exclusion-local")):
            continue
        evidence_by_name[path.name].append(path)
    evidence_root = CURATED / "evidence"
    folder_case_map = evidence_directory_cases(evidence_root, case_by_id) if evidence_root.exists() else {}
    archive_only: list[dict[str, str]] = []

    all_items: list[tuple[str, dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any] | None]] = []
    for cid, regcase in registry_by_id.items():
        case = case_by_id[cid]
        decision = decisions.get(cid, {})
        status = decision.get("status")
        if status not in {"classified", "excluded", "difficult", "unclassified"}:
            raise ValueError(f"invalid status for {cid}: {status!r}")
        if status == "classified":
            top = "test_cases"
        else:
            top = "excluded_cases"
        all_items.append((cid, case, regcase, details.get(cid, {}), None))
    for cid, rawrow in added_rows:
        newcase = {
            "id": cid, "title": f"DeFiHackLabsCVEs No.{rawrow['No.']} · source unavailable",
            "project": None, "audit": f"DeFiHackLabsCVEs/{str(rawrow.get('Chian', 'unknown')).lower()}@{rawrow.get('address', '')}",
            "dataset": "DeFiHackLabsCVEs", "ref": str(rawrow["No."]), "severity": None,
            "shortDescription": "原始 DHC metadata 将 SourceCode 标为 NA；保留来源身份供追溯，不作为源码测试样本。",
            "snippets": [], "candidateKeys": [], "evidenceFiles": []
        }
        fake_reg = {"case_id": cid, "status": "excluded", "pattern_ids": [], "ground_truth": {"summary": "原始记录未提供源码。", "reason": "SourceCode=NA；无法形成源码检测输入。"}, "source_files": [], "snippets": [], "reviewed_snippets": []}
        all_items.append((cid, newcase, fake_reg, {}, rawrow))

    # Alias source rows use case ID; preserve every matching original entry in the HTML.
    for cid, case, regcase, detail, rawmeta in all_items:
        if rawmeta is None:
            decision = decisions[cid]
            status = decision["status"]
            top = "test_cases" if status == "classified" else "excluded_cases"
        else:
            decision = {"status": "excluded", "summary": "原始 DHC metadata 标记 SourceCode=NA；该记录不含可供检测的源码。", "reason": "缺少登记源码，无法形成实验输入；排除不表示干净负例。", "patternIds": []}
            status = "excluded"
            top = "excluded_cases"
        case_root = ROOT / "datasets" / top / cid
        desc_dir = case_root / "description"
        asset_dir = desc_dir / "assets"
        buggy_dir = case_root / "buggy"
        fixed_dir = case_root / "fixed"
        for d in (desc_dir, asset_dir, buggy_dir, fixed_dir):
            d.mkdir(parents=True, exist_ok=True)

        source_files_out = []
        case_sources = []
        source_path_by_hash: dict[str, str] = {}
        source_links: dict[tuple[str, int, int], str] = {}
        source_display: dict[tuple[str, int, int], list[tuple[int, str]]] = {}
        seen_names: set[str] = set()
        for sf in regcase.get("source_files", []):
            src = oldpath(sf["path"])
            actual = sha256(src)
            if actual != sf["sha256"]:
                raise ValueError(f"registered source hash mismatch {cid}: {src}")
            base = slug_name(sf.get("source_origin") or sf.get("copied_source") or src.name)
            if base in seen_names:
                base = f"{Path(base).stem}-{actual[:10]}{Path(base).suffix}"
            seen_names.add(base)
            dest = buggy_dir / base
            shutil.copyfile(src, dest)
            if sha256(dest) != actual:
                raise ValueError(f"source copy hash mismatch: {dest}")
            canonical_repo_path = f"datasets/{top}/{cid}/buggy/{base}"
            source_path_by_hash[actual] = canonical_repo_path
            snippet_ranges = []
            for sn in regcase.get("snippets", []):
                if sn.get("sha256") == actual:
                    start, end = int(sn.get("start", 1)), int(sn.get("end", sn.get("start", 1)))
                    snippet_ranges.append({**sn, "start": start, "end": end, "source_path": canonical_repo_path})
                    source_lines = dest.read_text(encoding="utf-8", errors="replace").splitlines()
                    for displayed in case.get("snippets", []):
                        if (displayed.get("start"), displayed.get("end")) == (sn.get("start"), sn.get("end")):
                            source_links[(displayed.get("file", ""), displayed.get("start"), displayed.get("end"))] = f"../buggy/{base}"
                            source_display[(displayed.get("file", ""), displayed.get("start"), displayed.get("end"))] = [(n, source_lines[n - 1]) for n in range(start, end + 1) if 1 <= n <= len(source_lines)]
            source_item = {
                "path": f"../buggy/{base}", "sha256": actual,
                "line_count": sf.get("line_count", len(dest.read_text(errors="replace").splitlines())),
                "source_origin": sf.get("source_origin"), "source_provenance": sf.get("source_provenance"),
                "source_flags": sf.get("source_flags", []), "reviewed_snippets": snippet_ranges
            }
            case_sources.append(source_item)
            source_files_out.append({**source_item, "path": canonical_repo_path})
            mapping.append({"old": sf["path"], "new": f"datasets/{top}/{cid}/buggy/{base}", "case_id": cid, "sha256": actual, "kind": "registered-source"})
        (fixed_dir / ".gitkeep").write_text("", encoding="utf-8")
        if not source_files_out:
            (buggy_dir / ".gitkeep").write_text("", encoding="utf-8")

        # Copy explicitly associated research attachments only when a unique exact filename exists.
        attachment_records = []
        asset_records = []
        copied_evidence: set[Path] = set()
        for ev in case.get("evidenceFiles", []):
            name = Path(ev.get("file", "")).name
            direct = CONTENT / "supplemental-evidence" / cid / ev.get("file", "")
            matches = [direct] if direct.is_file() else evidence_by_name.get(name, [])
            # Prefer a path containing this stable case key when duplicate names occur.
            exact = [p for p in matches if cid in str(p)]
            if exact:
                matches = exact
            if len(matches) == 1:
                src = matches[0]
                ev_parts = [slug_name(part) for part in PurePosixPath(str(ev.get("file", src.name))).parts if part not in {"", ".", ".."}]
                dest = asset_dir / Path(*ev_parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    dest = dest.with_name(f"{dest.stem}-{sha256(src)[:10]}{dest.suffix}")
                shutil.copyfile(src, dest)
                copied_evidence.add(src.resolve())
                rel_asset = dest.relative_to(desc_dir).as_posix()
                rec = {**ev, "path": rel_asset, "sha256": sha256(src), "source_origin": str(src.relative_to(ROOT))}
                attachment_records.append(rec)
                asset_records.append({"path": f"datasets/{top}/{cid}/description/{rel_asset}", "sha256": sha256(src), "bytes": src.stat().st_size, "source_origin": str(src.relative_to(ROOT)), "role": "case-evidence"})
                mapping.append({"old": str(src.relative_to(ROOT)), "new": f"datasets/{top}/{cid}/description/{rel_asset}", "case_id": cid, "sha256": sha256(src), "kind": "evidence-attachment"})
            else:
                rec = {**ev, "path": None, "resolution": "ambiguous or missing evidence file; see reconciliation report"}
                attachment_records.append(rec)
                unassigned.append({"case_id": cid, "evidence_reference": ev, "matches": [str(p.relative_to(ROOT)) for p in matches], "reason": "ambiguous or missing exact filename"})

        # Preserve a research folder only when its own review/provenance record names this case.
        for folder, mapped_id in folder_case_map.items():
            if mapped_id != cid:
                continue
            for src in sorted(p for p in folder.rglob("*") if p.is_file()):
                low = src.name.lower()
                if src.name == "before.json" or "preview" in low or low == "site-validation.json":
                    archive_only.append({"path": str(src.relative_to(ROOT)), "case_id": cid, "reason": "legacy site snapshot or preview/cache; retained in frozen archive"})
                    continue
                if src.resolve() in copied_evidence:
                    continue
                relative = src.relative_to(folder)
                safe_parts = [slug_name(part) for part in relative.parts]
                outname = Path(*safe_parts)
                dest = asset_dir / outname
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    dest = dest.with_name(f"{dest.stem}-{sha256(src)[:10]}{dest.suffix}")
                shutil.copyfile(src, dest)
                copied_evidence.add(src.resolve())
                rel_asset = dest.relative_to(desc_dir).as_posix()
                origin = str(src.relative_to(ROOT))
                rec = {"file": relative.as_posix(), "label": relative.name, "detail": "迁移自与本案关联的研究证据目录。", "path": rel_asset, "sha256": sha256(src), "source_origin": origin}
                attachment_records.append(rec)
                asset_records.append({"path": f"datasets/{top}/{cid}/description/{rel_asset}", "sha256": sha256(src), "bytes": src.stat().st_size, "source_origin": origin, "role": "research-evidence"})
                mapping.append({"old": origin, "new": f"datasets/{top}/{cid}/description/{rel_asset}", "case_id": cid, "sha256": sha256(src), "kind": "research-evidence"})

        # Supplemental evidence was already partitioned by stable case ID in the curated source.
        supplemental_dir = CONTENT / "supplemental-evidence" / cid
        if supplemental_dir.is_dir():
            for src in sorted(p for p in supplemental_dir.rglob("*") if p.is_file()):
                if src.resolve() in copied_evidence:
                    continue
                relative = src.relative_to(supplemental_dir)
                safe_parts = [slug_name(part) for part in relative.parts]
                dest = asset_dir / "supplemental" / Path(*safe_parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    dest = dest.with_name(f"{dest.stem}-{sha256(src)[:10]}{dest.suffix}")
                shutil.copyfile(src, dest)
                copied_evidence.add(src.resolve())
                rel_asset = dest.relative_to(desc_dir).as_posix()
                origin = str(src.relative_to(ROOT))
                rec = {"file": relative.as_posix(), "label": relative.name, "detail": "迁移自按稳定 case_id 存放的补充研究证据。", "path": rel_asset, "sha256": sha256(src), "source_origin": origin}
                attachment_records.append(rec)
                asset_records.append({"path": f"datasets/{top}/{cid}/description/{rel_asset}", "sha256": sha256(src), "bytes": src.stat().st_size, "source_origin": origin, "role": "supplemental-evidence"})
                mapping.append({"old": origin, "new": f"datasets/{top}/{cid}/description/{rel_asset}", "case_id": cid, "sha256": sha256(src), "kind": "supplemental-evidence"})

        raw_records: dict[str, Any] = {}
        if rawmeta is not None:
            raw_records["raw_metadata"] = [rawmeta]
            raw_records["identity"] = {k: v for k, v in case.items() if k not in {"id", "project", "audit", "dataset", "ref", "severity", "title", "snippets", "shortDescription", "candidateKeys", "evidenceFiles"}}
        else:
            if case.get("dataset") == "Code4rena":
                audit_slug = str(case.get("audit", "")).split("/", 1)[-1].lower()
                audit_rows = raw_c4_by_audit.get(audit_slug, [])
                case_ref = re.sub(r"[^a-z0-9]", "", str(case.get("ref", "")).lower())
                matching_raw = [row for row in audit_rows if re.sub(r"[^a-z0-9]", "", str(row.get("Findings Number", "")).lower()) == case_ref]
                if not matching_raw:
                    matching_raw = audit_rows
                if matching_raw:
                    raw_records["raw_metadata"] = matching_raw
            elif case.get("dataset") == "DeFiHackLabsCVEs":
                addr = str(case.get("audit", "").rsplit("@", 1)[-1]).strip().lower()
                matching_raw = raw_dhc_by_address.get(addr, [])
                if matching_raw:
                    raw_records["raw_metadata"] = matching_raw
            raw_records["identity"] = {k: v for k, v in case.items() if k not in {"id", "project", "audit", "dataset", "ref", "severity", "title", "snippets", "shortDescription", "candidateKeys", "evidenceFiles"}}
            raw_records["candidateKeys"] = case.get("candidateKeys", [])
            ref_key = re.sub(r"[^a-z0-9]", "", str(case.get("ref", "")).lower())
            matched_catalog = []
            for entry in catalog_entries:
                by_case = entry.get("existingCaseId") == cid
                by_key = entry.get("key") in case.get("candidateKeys", [])
                entry_ref = re.sub(r"[^a-z0-9]", "", str(entry.get("gtRef", entry.get("ref", ""))).lower())
                by_identity = entry.get("audit") == case.get("audit") and ref_key and ref_key in {entry_ref, re.sub(r"[^a-z0-9]", "", str(entry.get("metadataRef", "")).lower())}
                if by_case or by_key or by_identity:
                    matched_catalog.append(entry)
            raw_records["catalog_entries"] = matched_catalog
            if case.get("dataset") == "Code4rena":
                metadata_rows = sorted({n for entry in matched_catalog for n in entry.get("metadataRows", []) if isinstance(n, int)})
                rows = [raw_c4_by_no[n] for n in metadata_rows if n in raw_c4_by_no]
                if rows:
                    raw_records["raw_metadata"] = rows
            matched_audits = {entry.get("audit") for entry in matched_catalog}
            matched_rows = {row for entry in matched_catalog for row in entry.get("metadataRows", []) if isinstance(row, int)}
            raw_records["catalog_import_notes"] = [note for note in catalog_notes if note.get("audit") in matched_audits or note.get("metadataRow") in matched_rows]
            raw_records["source_manifest_rows"] = source_rows_by_case.get(cid, [])
            raw_records["attachments"] = attachment_records

        # Audit/project names remain neutral identifiers; details and findings stay in HTML.
        source_url = next((x.get("url") for x in detail.get("primarySources", []) if isinstance(x, dict) and x.get("url")), None)
        if not source_url and rawmeta:
            source_url = rawmeta.get("DefiHacks")
        metadata = {
            "case_id": cid, "title": case.get("title", cid), "project": case.get("project"),
            "dataset": case.get("dataset"), "audit": case.get("audit"), "severity": case.get("severity"),
            "source_url": source_url, "sources": case_sources, "source_records": raw_records
        }
        dump_json(desc_dir / "case.json", metadata)
        html_text = build_html(cid, case, detail, decision, classification,
                               [h for h in review_history if h.get("caseId") == cid],
                               source_rows_by_case.get(cid, []), source_links, source_display, attachment_records, status=status)
        (desc_dir / "index.html").write_text(html_text, encoding="utf-8")

        pattern_ids = decision.get("patternIds", [])
        for pid in pattern_ids:
            pat = pattern_by_id.get(pid, {})
            category_cases[pat.get("name", pid)][cid] = {
                "summary": decision.get("patternSummaries", {}).get(pid, decision.get("summary", ""))
            }
        remapped_snippets = []
        for snippet in regcase.get("snippets", []):
            updated = dict(snippet)
            updated["source_path"] = source_path_by_hash.get(snippet.get("sha256"))
            remapped_snippets.append(updated)
        reviewed_snippets = []
        for snippet in regcase.get("reviewed_snippets", []):
            updated = dict(snippet)
            matched_hash = next((sf.get("sha256") for sf in regcase.get("source_files", [])
                                 if Path(str(sf.get("source_origin", ""))).name == snippet.get("file")), None)
            updated["source_path"] = source_path_by_hash.get(matched_hash)
            updated["sha256"] = matched_hash
            reviewed_snippets.append(updated)
        manifest_cases.append({
            "case_id": cid, "status": status, "directory": f"datasets/{top}/{cid}",
            "dataset": case.get("dataset"), "audit": case.get("audit"), "project": case.get("project"),
            "ref": case.get("ref"), "severity": case.get("severity"), "pattern_ids": pattern_ids,
            "ground_truth": {"summary": decision.get("summary", ""), "reason": decision.get("reason", "")},
            "source_files": source_files_out,
            "assets": asset_records,
            "snippets": remapped_snippets,
            "reviewed_snippets": reviewed_snippets,
            "metadata_path": f"datasets/{top}/{cid}/description/case.json",
            "case_json": f"datasets/{top}/{cid}/description/case.json",
            "metadata_sha256": sha256(desc_dir / "case.json"),
            "detail_path": f"datasets/{top}/{cid}/description/index.html",
            "description_html": f"datasets/{top}/{cid}/description/index.html",
            "detail_sha256": sha256(desc_dir / "index.html"),
            "description_sha256": sha256(desc_dir / "index.html"),
            "detail_ref": f"datasets/{top}/{cid}/description/index.html"
        })
        mapping.append({"old": f"datasets/curated/content/cases.json#{cid}", "new": f"datasets/{top}/{cid}", "case_id": cid, "kind": "case-record"})

    # Category definitions are declarative and include each current per-case tag summary.
    categories: dict[str, Any] = {}
    for p in classification.get("patterns", []):
        categories[p["name"]] = {"id": p["id"], "number": p.get("number"), "label": p.get("label"),
                                  "description": p.get("definition", ""), "definition": p.get("definition", ""),
                                  "aliases": p.get("aliases", []), "cases": category_cases.get(p["name"], {})}
    categories["_retired"] = classification.get("retiredPatterns", [])
    dump_json(ROOT / "datasets/ac_categories.json", categories)

    counts = Counter(x["status"] for x in manifest_cases)
    if len(manifest_cases) != 170:
        raise ValueError(f"expected 170 cases after adding metadata-only DHC records, got {len(manifest_cases)}")
    if counts["classified"] != 120 or counts["excluded"] + counts["difficult"] + counts["unclassified"] != 50:
        raise ValueError(f"classification count mismatch: {dict(counts)}; expected 120 test and 50 non-test")
    manifest = {
        "schema_version": 2, "registry_version": 2,
        "input_scope": INPUT_SCOPE,
        "selection_policy": {"default_status": "classified", "default_directory": "datasets/test_cases", "default_count": 120,
                             "excluded_directory": "datasets/excluded_cases", "excluded_count": 50,
                             "excluded_are_clean_negatives": False},
        "source_registry": {"legacy_registry_version": registry.get("registry_version"),
                            "source_registry_sha256": sha256(CURATED / "registry.v1.json"),
                            "curation_inputs": registry.get("curation_input_sha256", {})},
        "counts": {"total": len(manifest_cases), "test_cases": counts["classified"],
                   "excluded_cases": len(manifest_cases) - counts["classified"], "by_status": dict(sorted(counts.items()))},
        "cases": sorted(manifest_cases, key=lambda x: x["case_id"])
    }
    dump_json(ROOT / "datasets/manifest.json", manifest)
    report_dir = ROOT / "misc/planning/datasets-flat-2026-10-29"
    report_dir.mkdir(parents=True, exist_ok=True)
    dump_json(report_dir / "file-mapping.json", mapping)
    dump_json(report_dir / "unassigned-evidence.json", unassigned)
    dump_json(report_dir / "archive-only-evidence.json", archive_only)
    all_catalog_keys = {entry.get("key") for entry in catalog_entries}
    assigned_catalog_keys = set()
    for item in manifest_cases:
        metadata = read_json(ROOT / item["case_json"])
        assigned_catalog_keys.update(entry.get("key") for entry in metadata["source_records"].get("catalog_entries", []))
    catalog_unassigned = sorted(all_catalog_keys - assigned_catalog_keys)
    catalog_duplicate_count = len(assigned_catalog_keys) - sum(
        len(read_json(ROOT / item["case_json"])["source_records"].get("catalog_entries", [])) for item in manifest_cases
    )
    dump_json(report_dir / "catalog-assignment.json", {
        "catalog_entries": len(all_catalog_keys), "assigned_unique_keys": len(assigned_catalog_keys),
        "unassigned_keys": catalog_unassigned, "duplicate_assignment_count": -catalog_duplicate_count
    })
    dump_json(report_dir / "migration-report.json", {
        "schema_version": 1, "input_registry_sha256": sha256(CURATED / "registry.v1.json"),
        "counts": {"cases": len(manifest_cases), "classified": counts["classified"], "excluded_directory": len(manifest_cases)-counts["classified"], "registry_source_files": sum(len(x["source_files"]) for x in manifest_cases), "research_assets": sum(len(x["assets"]) for x in manifest_cases), "unassigned_evidence_references": len(unassigned), "archive_only_legacy_snapshots": len(archive_only), "catalog_entries_mapped": len(assigned_catalog_keys), "catalog_entries_unassigned": len(catalog_unassigned)},
        "mapping_file": "file-mapping.json", "unassigned_evidence_file": "unassigned-evidence.json", "archive_only_evidence_file": "archive-only-evidence.json", "catalog_assignment_file": "catalog-assignment.json",
        "note": "Excluded cases are not clean negatives. New metadata-only DHC rows preserve original source records and have no source input."
    })
    print(json.dumps({"counts": manifest["counts"], "output": "datasets/manifest.json", "unassigned_evidence": len(unassigned)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
