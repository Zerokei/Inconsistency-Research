#!/usr/bin/env python3
"""Polish canonical case-detail presentation without changing dataset semantics."""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "datasets/manifest.json"
REPORT = ROOT / "misc/planning/datasets-flat-2026-10-29/html-polish-report.json"

CAPTIONS = {
    "carrot-sunsec-original-1.jpg": ("SunSec 发布的事件原始图片（1）；来自研究者公开资料，不是原始 Solidity 源码。", "https://x.com/1nf0s3cpt/status/1580116116151889920"),
    "carrot-sunsec-original-2.jpg": ("SunSec 发布的事件原始图片（2）；来自研究者公开资料，不是原始 Solidity 源码。", "https://x.com/1nf0s3cpt/status/1580116116151889920"),
    "carrot-blocksec-original.jpg": ("BlockSec 发布的 Carrot 事件图片，原帖关联公开交易记录。", "https://x.com/BlockSecTeam/status/1579908411235237888"),
    "whitepaper-page-3.png": ("Seal Finance 官方白皮书第 3 页：公开说明任何人可触发 rebase。", "https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=3"),
    "whitepaper-page-4.png": ("Seal Finance 官方白皮书第 4 页。", "https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=4"),
    "whitepaper-page-5.png": ("Seal Finance 官方白皮书第 5 页。", "https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=5"),
    "whitepaper-page-6.png": ("Seal Finance 官方白皮书第 6 页：说明持续触发机制。", "https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=6"),
}


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def json_attr(value: Any) -> str:
    return esc(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inline(value: Any) -> str:
    text = str(value)
    text = re.sub(r"`([^`]+)`", lambda m: f"<code>{esc(m.group(1))}</code>", text)
    return text


def primary_sources_section(source: str) -> str:
    pattern = re.compile(r'(<section\b(?=[^>]*data-record-type=["\']primary-sources["\'])[^>]*>)(.*?)(</section>)', re.S | re.I)
    match = pattern.search(source)
    if not match:
        return source
    open_tag = match.group(1)
    legacy = re.search(r'data-legacy-json="([^"]*)"', open_tag)
    if not legacy:
        raise ValueError("primary-sources block lacks data-legacy-json")
    rows = json.loads(html.unescape(legacy.group(1)))
    body = ['<h2>主要来源</h2><ul>']
    for row in rows:
        if isinstance(row, dict):
            label = row.get("label") or row.get("url") or "来源"
            url = row.get("url", "")
            detail = row.get("detail") or row.get("finding")
            link = f'<a href="{esc(url)}">{inline(label)}</a>' if url else inline(label)
            body.append(f'<li data-legacy-json="{json_attr(row)}">{link}')
            if detail:
                body.append(f'<p>{inline(detail)}</p>')
            body.append('</li>')
        else:
            body.append(f'<li data-legacy-json="{json_attr(row)}">{inline(row)}</li>')
    body.append('</ul>')
    return source[:match.start()] + open_tag + "".join(body) + match.group(3) + source[match.end():]


def image_figure(asset: dict[str, Any], relative_src: str) -> str:
    caption, source_url = CAPTIONS[Path(relative_src).name]
    return (
        f'<figure data-record-type="research-image" data-legacy-json="{json_attr(asset)}">'
        f'<a href="{esc(relative_src)}" download><img src="{esc(relative_src)}" alt="{esc(caption)}" '
        f'style="display:block;max-width:100%;height:auto"></a>'
        f'<figcaption>{inline(caption)} 来源：<a href="{esc(source_url)}">{esc(asset.get("source_origin", "原始证据记录"))}</a></figcaption>'
        f'</figure>'
    )


def polish_case(case: dict[str, Any]) -> tuple[bool, list[str]]:
    html_path = ROOT / case["description_html"]
    source = html_path.read_text(encoding="utf-8")
    before = source
    for old, new in {
        "fixCode": "修复代码",
        "Primary sources": "主要来源",
        "Registered source snippets and notes": "登记源码片段与逐行注释",
        "Review history": "复核记录",
        "Research attachments": "研究附件",
    }.items():
        source = re.sub(rf"<h2>\s*{re.escape(old)}\s*</h2>", f"<h2>{new}</h2>", source)
    source = primary_sources_section(source)

    folder = case["directory"]
    figures = []
    for asset in case.get("assets", []):
        basename = Path(asset["path"]).name
        if basename not in CAPTIONS:
            continue
        desc_root = Path(folder) / "description"
        rel_src = Path(asset["path"]).relative_to(desc_root).as_posix()
        figures.append(image_figure(asset, rel_src))
    attach = re.compile(r'(<section\b(?=[^>]*data-record-type=["\']attachments["\'])[^>]*>)(.*?)(</section>)', re.S | re.I)
    match = attach.search(source)
    if figures:
        if not match:
            raise ValueError(f"{case['case_id']}: missing attachments section")
        body = match.group(2)
        body = re.sub(r'<figure\b(?=[^>]*data-record-type=["\']research-image["\'])[^>]*>.*?</figure>', "", body, flags=re.S | re.I)
        heading = re.search(r"<h2>.*?</h2>", body, re.S | re.I)
        insert = heading.end() if heading else 0
        body = body[:insert] + "".join(figures) + body[insert:]
        source = source[:match.start(2)] + body + source[match.end(2):]
    if source != before:
        html_path.write_text(source, encoding="utf-8")
        return True, [f"{folder}/description/index.html"]
    return False, []


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    changed: list[str] = []
    for case in manifest["cases"]:
        was_changed, paths = polish_case(case)
        if was_changed:
            changed.extend(paths)
        path = ROOT / case["description_html"]
        digest = sha256(path)
        for key in ("description_sha256", "detail_sha256"):
            if key in case:
                case[key] = digest
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    REPORT.write_text(json.dumps({"schema_version": 1, "changed_html": changed, "changed_count": len(changed), "research_figures": 7}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"changed_html": len(changed), "research_figures": 7}, ensure_ascii=False))


if __name__ == "__main__":
    main()
