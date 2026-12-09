#!/usr/bin/env python3
"""Build and maintain the local case workbench from the canonical v2 dataset."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixed_versions
import evaluation_references
import finding_origins
import pending_review
import source_supplements
import case_metadata
import metadata_layout
import storage_snapshots


def fixed_context() -> Any:
    return SimpleNamespace(**globals())


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "datasets"
WORKBENCH = ROOT / "misc" / "dataset-workbench"
DIST = WORKBENCH / "dist"
SNAPSHOTS = WORKBENCH / "snapshots"
PORTS = (8766, 8767)
STATUSES = ("classified", "excluded")


class WorkbenchError(RuntimeError):
    pass


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise WorkbenchError(f"缺少文件：{path.relative_to(ROOT)}") from exc
    except json.JSONDecodeError as exc:
        raise WorkbenchError(f"JSON 无效：{path.relative_to(ROOT)}:{exc.lineno}:{exc.colno}") from exc


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def escape_html(value: Any, *, quote: bool = False) -> str:
    return html.escape("" if value is None else str(value), quote=quote)


def rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def case_manifest(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    cases = manifest.get("cases")
    if isinstance(cases, dict):
        return cases
    if isinstance(cases, list):
        return {case["case_id"]: case for case in cases}
    raise WorkbenchError("manifest.json 的 cases 必须是对象或数组")


def case_directory(row: dict[str, Any]) -> Path:
    directory = row.get("directory")
    if isinstance(directory, str):
        return ROOT / directory
    for key in ("metadata_path", "case_json", "detail_path", "detail_ref", "description_html"):
        value = row.get(key)
        if isinstance(value, str):
            path = ROOT / value
            return path.parent.parent if path.parent.name == "description" else path.parent
    raise WorkbenchError("manifest case 缺少 directory 或详情/元数据路径")


def stored_hash(row: dict[str, Any], *keys: str) -> str | None:
    return next((row[key] for key in keys if isinstance(row.get(key), str)), None)


def categories_map(categories: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(categories, dict):
        raise WorkbenchError("ac_categories.json 顶层必须是对象")
    by_id: dict[str, dict[str, Any]] = {}
    for name, item in categories.items():
        if name == "_retired":
            continue
        if not isinstance(item, dict) or not item.get("id"):
            raise WorkbenchError(f"类别 {name!r} 缺少稳定 id")
        if item["id"] in by_id:
            raise WorkbenchError(f"类别 id 重复：{item['id']}")
        by_id[item["id"]] = {**item, "name": name}
    return by_id


def dataset_roots() -> dict[str, Path]:
    return {"classified": DATA / "test_cases", "excluded": DATA / "excluded_cases"}


def load_state() -> tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    manifest = read_json(DATA / "manifest.json")
    categories = read_json(DATA / "ac_categories.json")
    if manifest.get("schema_version") != 2:
        raise WorkbenchError("只支持 datasets/manifest.json schema_version=2")
    return manifest, categories, case_manifest(manifest)


def validate_case_html(path: Path, case_id: str) -> tuple[str, list[str], list[str]]:
    from html.parser import HTMLParser

    source = path.read_text(encoding="utf-8")
    errors: list[str] = []

    class ContractParser(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.root_seen = False
            self.root_id: str | None = None
            self.records: list[str] = []
            self.fields: list[str] = []
            self.local_urls: list[str] = []

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            values = dict(attrs)
            if tag == "article" and values.get("id") == "case":
                self.root_seen = True
                self.root_id = values.get("data-case-id")
            record = values.get("data-record-type")
            if record:
                self.records.append(record)
            field = values.get("data-field")
            if field:
                self.fields.append(field)
            for attribute in ("href", "src"):
                value = values.get(attribute)
                if value:
                    self.local_urls.append(value)

    parser = ContractParser()
    parser.feed(source)
    parser.close()
    if not parser.root_seen:
        errors.append("缺少 <article id=case>")
    if parser.root_id != case_id:
        errors.append(f"data-case-id={parser.root_id!r} 与目录 id 不符")
    if "classification" not in parser.records:
        errors.append("缺少 data-record-type=classification")
    if "snippet" not in parser.records and "ground_truth" not in parser.fields:
        # Cases without source may still have no snippets; the manifest declares that scope.
        pass
    return source, errors, parser.local_urls


def resolve_case_local(case_dir: Path, base_dir: Path, reference: str) -> Path | None:
    parsed = urlsplit(reference)
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    candidate = (base_dir / unquote(parsed.path)).resolve()
    try:
        candidate.relative_to(case_dir.resolve())
    except ValueError as exc:
        raise WorkbenchError(f"详情链接越出案例目录：{reference}") from exc
    return candidate


def nested_string_values(value: Any, key: str) -> list[str]:
    values: list[str] = []
    if isinstance(value, list):
        for item in value:
            values.extend(nested_string_values(item, key))
    elif isinstance(value, dict):
        for item_key, item in value.items():
            if item_key == key and isinstance(item, str):
                values.append(item)
            else:
                values.extend(nested_string_values(item, key))
    return values


def registered_source_path(case_dir: Path, value: str) -> Path | None:
    path = Path(value)
    if path.is_absolute():
        return path.resolve()
    if path.parts and path.parts[0] == "datasets":
        return (ROOT / path).resolve()
    # Relative values have several historical bases (case root, description,
    # attachments) and are validated by their owning record type.
    return None


def validate_dataset() -> list[str]:
    manifest, categories, records = load_state()
    root_by_status = dataset_roots()
    errors: list[str] = []
    by_category = categories_map(categories)
    retired = categories.get("_retired", [])
    if not isinstance(retired, list):
        errors.append("ac_categories.json _retired 必须是数组")
    else:
        for item in retired:
            if not isinstance(item, dict) or not item.get("id") or not item.get("retiredAt") or not item.get("reason"):
                errors.append("_retired 中每个分类必须保留 id、retiredAt 和 reason")
    if not isinstance(manifest.get("cases"), (dict, list)):
        return ["manifest.json cases 结构无效"]
    if len(records) != len(manifest["cases"]):
        errors.append("manifest 中 case_id 重复")
    errors.extend(evaluation_references.validate_manifest(fixed_context(), manifest, records))
    errors.extend(pending_review.validate(fixed_context(), manifest, records))

    classified_dirs: set[str] = set()
    excluded_dirs: set[str] = set()
    for status, root in root_by_status.items():
        actual = {p.name for p in root.iterdir() if p.is_dir()} if root.exists() else set()
        (classified_dirs if status == "classified" else excluded_dirs).update(actual)

    for case_id, row in records.items():
        prefix = f"{case_id}: "
        status = row.get("status")
        if status not in STATUSES:
            errors.append(prefix + f"unsupported status {status!r}")
            continue
        try:
            case_dir = case_directory(row)
        except WorkbenchError as exc:
            errors.append(prefix + str(exc))
            continue
        directory = rel(case_dir)
        if not case_dir.is_dir():
            errors.append(prefix + f"目录不存在：{directory}")
            continue
        expected_parent = root_by_status[status]
        if case_dir.parent.resolve() != expected_parent.resolve():
            errors.append(prefix + f"status={status} 与所在目录不符：{directory}")
        try:
            case_dir.resolve().relative_to(expected_parent.resolve())
        except ValueError:
            errors.append(prefix + f"案例目录越出 {status} 根目录：{directory}")
        expected_dirs = classified_dirs if status == "classified" else excluded_dirs
        expected_dirs.discard(case_dir.name)
        case_json = case_dir / "description" / "case.json"
        detail_html = case_dir / "description" / "index.html"
        if not case_json.is_file():
            errors.append(prefix + "缺少 description/case.json")
            continue
        if not detail_html.is_file():
            errors.append(prefix + "缺少 description/index.html")
            continue
        try:
            raw_metadata = read_json(case_json)
            layout_version = (manifest.get("metadata_layout") or {}).get("schema_version")
            if layout_version is not None and raw_metadata.get("metadata_schema_version") != layout_version:
                raise ValueError("case metadata 布局与 manifest 不符；不得写回旧格式")
            metadata = case_metadata.expand_metadata(raw_metadata, case_dir, row)
        except (ValueError, TypeError, KeyError, OSError) as exc:
            errors.append(prefix + "case metadata 详情无效：" + str(exc))
            continue
        for scope, value in (("manifest", row), ("case metadata", metadata)):
            for source_name in nested_string_values(value, "source_path"):
                source_path = registered_source_path(case_dir, source_name)
                if source_path is None:
                    continue
                try:
                    source_path.relative_to(case_dir.resolve())
                except ValueError:
                    errors.append(prefix + f"{scope} source_path 越出案例目录：{source_name}")
                    continue
                if not source_path.is_file():
                    errors.append(prefix + f"{scope} source_path 找不到：{source_name}")
        errors.extend(prefix + message for message in fixed_versions.validate(fixed_context(), row, metadata))
        errors.extend(prefix + message for message in evaluation_references.validate(fixed_context(), row, metadata))
        if metadata.get("case_id") != case_id:
            errors.append(prefix + "case.json case_id 与目录不符")
        for field in ("title", "project", "dataset", "audit", "severity", "sources", "source_records"):
            if field not in metadata:
                errors.append(prefix + f"case.json 缺少 {field}")
        for field, expected, path in (
            ("case_json_sha256/metadata_sha256", stored_hash(row, "case_json_sha256", "metadata_sha256"), case_json),
            ("description_sha256/detail_sha256", stored_hash(row, "description_sha256", "detail_sha256"), detail_html),
        ):
            if expected and sha256(path) != expected:
                errors.append(prefix + f"{field} mismatch")
        _, html_errors, local_urls = validate_case_html(detail_html, case_id)
        errors.extend(prefix + message for message in html_errors)
        case_base = case_dir / "description"
        for url in local_urls:
            try:
                local_path = resolve_case_local(case_dir, case_base, url)
            except WorkbenchError as exc:
                errors.append(prefix + str(exc))
                continue
            if local_path is not None and not local_path.is_file() and urlsplit(url).path:
                errors.append(prefix + f"详情引用的本地资源不存在：{url}")
        sources = metadata.get("sources", [])
        if not isinstance(sources, list):
            errors.append(prefix + "case.json sources 必须是数组")
            sources = []
        for source in sources:
            if not isinstance(source, dict) or not isinstance(source.get("path"), str):
                errors.append(prefix + "case.json source 条目必须包含 path")
                continue
            try:
                source_path = resolve_case_local(case_dir, case_base, source["path"])
            except WorkbenchError as exc:
                errors.append(prefix + str(exc))
                continue
            if source_path is None or not source_path.is_file():
                errors.append(prefix + f"case.json source 路径不存在：{source['path']}")
                continue
            if source.get("sha256") and sha256(source_path) != source["sha256"]:
                errors.append(prefix + f"source sha256 mismatch：{source['path']}")
            if source.get("line_count") is not None and len(source_path.read_text(encoding="utf-8").splitlines()) != source["line_count"]:
                errors.append(prefix + f"source line_count mismatch：{source['path']}")
        pattern_ids = row.get("pattern_ids", [])
        if not isinstance(pattern_ids, list) or any(pid not in by_category for pid in pattern_ids):
            errors.append(prefix + "pattern_ids 引用了未知类别")
        for source in row.get("source_files", []):
            source_record = source if isinstance(source, dict) else {"path": source}
            source_name = source_record.get("path")
            if not isinstance(source_name, str):
                errors.append(prefix + "manifest source_files 条目必须包含 path")
                continue
            source_path = ROOT / source_name
            if not source_path.is_file():
                errors.append(prefix + f"manifest source_files 找不到：{source_name}")
                continue
            if source_record.get("sha256") and sha256(source_path) != source_record["sha256"]:
                errors.append(prefix + f"manifest source_files sha256 mismatch：{source_name}")
            if source_record.get("line_count") is not None and len(source_path.read_text(encoding="utf-8").splitlines()) != source_record["line_count"]:
                errors.append(prefix + f"manifest source_files line_count mismatch：{source_name}")
            if source_record.get("target_scope") is not None:
                import source_target_scope
                try:
                    source_target_scope.validate_scope(source_path.read_bytes(), source_record["target_scope"])
                except ValueError as exc:
                    errors.append(prefix + f"source target_scope mismatch：{exc}")
        assets = row.get("assets", [])
        if not isinstance(assets, list):
            errors.append(prefix + "manifest assets 必须是数组")
            assets = []
        for asset in assets:
            if not isinstance(asset, dict) or not isinstance(asset.get("path"), str):
                errors.append(prefix + "manifest asset 条目必须包含 path")
                continue
            asset_path = (ROOT / asset["path"]).resolve()
            try:
                asset_path.relative_to(case_dir.resolve())
            except ValueError:
                errors.append(prefix + f"manifest asset 越出案例目录：{asset['path']}")
                continue
            if not asset_path.is_file():
                errors.append(prefix + f"manifest asset 找不到：{asset['path']}")
                continue
            if asset.get("sha256") and sha256(asset_path) != asset["sha256"]:
                errors.append(prefix + f"asset sha256 mismatch：{asset['path']}")
            if asset.get("bytes") is not None and asset_path.stat().st_size != asset["bytes"]:
                errors.append(prefix + f"asset bytes mismatch：{asset['path']}")
            if asset["path"].startswith(directory + "/" + storage_snapshots.DIRECTORY + "/"):
                try:
                    if asset_path != ROOT.resolve() / asset["path"]:
                        raise ValueError("快照路径经符号链接重定向")
                    validate_storage_attachment(asset_path.read_bytes(), {**row, "directory": directory})
                except ValueError as exc:
                    errors.append(prefix + f"storage 快照无效：{exc}")
    if classified_dirs:
        errors.append("test_cases 有未登记目录：" + ", ".join(sorted(classified_dirs)))
    if excluded_dirs:
        errors.append("excluded_cases 有未登记目录：" + ", ".join(sorted(excluded_dirs)))

    membership: dict[str, set[str]] = {case_id: set() for case_id in records}
    for category_id, category in by_category.items():
        if not isinstance(category.get("cases", {}), dict):
            errors.append(f"类别 {category_id} cases 必须是对象")
            continue
        for case_id, case_value in category.get("cases", {}).items():
            if case_id not in records:
                errors.append(f"类别 {category_id} 引用了未知 case {case_id}")
                continue
            if records[case_id].get("status") != "classified":
                errors.append(f"类别 {category_id} 将非 classified 案例 {case_id} 纳入分类")
            if not isinstance(case_value, dict) or not case_value.get("summary"):
                errors.append(f"类别 {category_id} 案例 {case_id} 缺少 summary")
            membership[case_id].add(category_id)
    for case_id, row in records.items():
        if set(row.get("pattern_ids", [])) != membership.get(case_id, set()):
            errors.append(f"{case_id}: manifest pattern_ids 与 ac_categories membership 不一致")
        if row.get("status") == "classified" and not membership.get(case_id):
            errors.append(f"{case_id}: classified 案例未归入任何类别")
    return errors


def site_document(title: str, *, base: str = "./", page: str = "index", current: str = "") -> str:
    """Use the original Atlas shell with the current canonical dataset."""
    favicon = "data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 32 32%22%3E%3Crect width=%2232%22 height=%2232%22 rx=%228%22 fill=%22%232d5bdf%22/%3E%3Cpath d=%22M10 10h4v4h-4zm8 0h4v4h-4zm-8 8h4v4h-4zm8 0h4v4h-4z%22 fill=%22white%22/%3E%3C/svg%3E"
    fallback = f'<a href="{base}cases/{quote(current, safe="-_.~")}/description/index.html">阅读完整案例详情</a>' if current and page == 'case' else '请启用 JavaScript 以搜索和浏览案例。'
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="description" content="智能合约漏洞分类笔记：漏洞模式、源码注释与来源追溯。"><title>{escape_html(title)} · 权限的边界</title><link rel="icon" href="{favicon}"><link rel="stylesheet" href="{base}assets/style.css"><link rel="stylesheet" href="{base}assets/formalization.css"></head><body data-base="{base}" data-page="{page}" data-current="{escape_html(current, quote=True)}"><a class="skip" href="#main">跳到主要内容</a><header class="site-header"><div class="site-header-inner"><a class="brand" href="{base}index.html"><span class="brand-mark" aria-hidden="true">[ ]</span><strong>权限的边界</strong></a><nav id="nav" aria-label="分类导航"></nav><span id="page-label" class="sr-only">Pattern 列表</span></div></header><main id="main" tabindex="-1"></main><noscript>{fallback}</noscript><footer class="site-footer"><span>漏洞归类笔记</span><span id="footer-note"></span></footer><script src="{base}assets/data.js"></script><script src="{base}assets/database.js"></script><script src="{base}assets/workbench.js"></script><script src="{base}assets/app.js"></script></body></html>'''


def site_redirect(target: str) -> str:
    safe_target = escape_html(target, quote=True)
    return f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={safe_target}"><title>权限的边界</title><a href="{safe_target}">前往案例列表</a></html>'


def build_site(*, include_coverage: bool = False) -> Path:
    """Compile canonical data into the restored frontend; never mutate datasets."""
    import importlib.util

    errors = validate_dataset()
    if errors:
        raise WorkbenchError("数据校验失败：\n- " + "\n- ".join(errors))
    manifest, categories_data, records = load_state()
    categories = categories_map(categories_data)
    if DIST.exists():
        shutil.rmtree(DIST)
    for directory in ("assets", "patterns", "cases", "sources", "reports"):
        (DIST / directory).mkdir(parents=True)
    frontend = Path(__file__).resolve().parent / "frontend"
    for name in ("style.css", "formalization.css", "app.js", "workbench.js", "database.js"):
        shutil.copyfile(frontend / name, DIST / "assets" / name)
    for case_id, row in records.items():
        shutil.copytree(case_directory(row), DIST / "cases" / case_id)

    spec = importlib.util.spec_from_file_location("dataset_site_data", Path(__file__).with_name("site_data.py"))
    assert spec and spec.loader
    compiler = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = compiler
    spec.loader.exec_module(compiler)
    atlas = compiler.compile_atlas(ROOT, DIST, manifest, categories, records)
    if include_coverage:
        from scanner import results
        results.write_page(DIST, *results.load_results(ROOT), workbench=True)
        atlas["coveragePage"] = "coverage.html"
    payload = json.dumps(atlas, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (DIST / "assets/data.js").write_text("window.ATLAS = " + payload + ";\n", encoding="utf-8")
    (DIST / "index.html").write_text(site_document("漏洞模式与对应案例"), encoding="utf-8")
    (DIST / "entries.html").write_text(site_document("漏洞条目", page="entries"), encoding="utf-8")
    for filename, target in (("excluded.html", "entries.html?status=excluded"), ("catalog.html", "entries.html"), ("pending.html", "entries.html")):
        (DIST / filename).write_text(site_redirect(target), encoding="utf-8")
    (DIST / "patterns/index.html").write_text(site_redirect("../index.html"), encoding="utf-8")
    for pattern in atlas["patterns"]:
        (DIST / "patterns" / f'{quote(pattern["id"], safe="-_.~")}.html').write_text(
            site_document(pattern["name"], base="../", page="pattern", current=pattern["id"]), encoding="utf-8")
        for alias in pattern.get("aliases", []):
            if alias != pattern["id"]:
                (DIST / "patterns" / f'{quote(alias, safe="-_.~")}.html').write_text(
                    site_redirect(f'{quote(pattern["id"], safe="-_.~")}.html'), encoding="utf-8")
    for case in atlas["cases"]:
        case_id = case["id"]
        (DIST / "cases" / f'{quote(case_id, safe="-_.~")}.html').write_text(
            site_document(f'{case["displayProject"]} {case["displayRef"]}', base="../", page="case", current=case_id), encoding="utf-8")
        (DIST / "reports" / f'{quote(case_id, safe="-_.~")}.html').write_text(
            site_redirect(f'../cases/{quote(case_id, safe="-_.~")}.html'), encoding="utf-8")
    return DIST


def split_pattern_ids(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        parsed = [part.strip() for part in value.split(",") if part.strip()]
    if not isinstance(parsed, list) or any(not isinstance(item, str) for item in parsed):
        return []
    return list(dict.fromkeys(parsed))


def classification_section(source: str) -> tuple[re.Match[str], str]:
    pattern = re.compile(r"<section\b(?=[^>]*data-record-type=[\"']classification[\"'])[^>]*>.*?</section>", re.S | re.I)
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise WorkbenchError(f"详情 HTML 中必须且只能有一个 classification section；找到 {len(matches)} 个")
    return matches[0], matches[0].group(0)


def tag_attribute(opening_tag: str, name: str) -> str | None:
    match = re.search(rf"\b{re.escape(name)}\s*=\s*([\"'])(.*?)\1", opening_tag, re.I | re.S)
    return html.unescape(match.group(2)) if match else None


def element_text(fragment: str) -> str:
    from html.parser import HTMLParser

    class Text(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.parts: list[str] = []

        def handle_data(self, data: str) -> None:
            self.parts.append(data)

    parser = Text()
    parser.feed(fragment)
    parser.close()
    return "".join(parser.parts).strip()


def field_value(section: str, field: str) -> str:
    container = re.search(
        rf"<(?P<tag>div|p)\b(?=[^>]*data-field=[\"']{re.escape(field)}[\"'])[^>]*>(.*?)</(?P=tag)>",
        section,
        re.S | re.I,
    )
    if not container:
        return ""
    paragraph = re.search(r"<p\b[^>]*>(.*?)</p>", container.group(2), re.S | re.I)
    return element_text(paragraph.group(1) if paragraph else container.group(2))


def update_field(section: str, field: str, value: str) -> str:
    pattern = re.compile(
        rf"(?P<open><(?P<tag>div|p)\b(?=[^>]*data-field=[\"']{re.escape(field)}[\"'])[^>]*>)(?P<body>.*?)(?P<close></(?P=tag)>)",
        re.S | re.I,
    )
    match = pattern.search(section)
    if not match:
        if field == "reason":
            legacy = escape_html(json.dumps(value, ensure_ascii=False), quote=True)
            rendered = (
                f'<div data-field="reason" data-legacy-json="{legacy}">'
                f'<h3>纳入或排除理由</h3><p>{escape_html(value)}</p></div>'
            )
            pattern_block = re.search(
                r"<div\b(?=[^>]*data-record-type=[\"']pattern-summary[\"'])",
                section,
                re.I,
            )
            position = pattern_block.start() if pattern_block else section.lower().rfind("</section>")
            if position < 0:
                raise WorkbenchError("classification section 结构不闭合")
            return section[:position] + rendered + section[position:]
        raise WorkbenchError(f"classification section 缺少 data-field={field}")
    opening = match.group("open")
    legacy = escape_html(json.dumps(value, ensure_ascii=False), quote=True)
    if re.search(r"\bdata-legacy-json\s*=", opening, re.I):
        opening = re.sub(r"\bdata-legacy-json\s*=\s*([\"']).*?\1", lambda _: f'data-legacy-json="{legacy}"', opening, count=1, flags=re.I | re.S)
    body = match.group("body")
    p = re.search(r"(?P<open><p\b[^>]*>).*?(?P<close></p>)", body, re.S | re.I)
    rendered = f"{p.group('open')}{escape_html(value)}{p.group('close')}" if p else escape_html(value)
    if p:
        body = body[:p.start()] + rendered + body[p.end():]
    else:
        body = rendered
    return section[:match.start()] + opening + body + match.group("close") + section[match.end():]


def pattern_summary_blocks(section: str) -> dict[str, tuple[str, str]]:
    blocks: dict[str, tuple[str, str]] = {}
    pattern = re.compile(r"<div\b(?=[^>]*data-record-type=[\"']pattern-summary[\"'])[^>]*>.*?</div>", re.S | re.I)
    for match in pattern.finditer(section):
        opening = match.group(0).split(">", 1)[0] + ">"
        pattern_id = tag_attribute(opening, "data-pattern-id")
        if pattern_id:
            blocks[pattern_id] = (match.group(0), field_value(match.group(0), "summary") or element_text(re.search(r"<p\b[^>]*>(.*?)</p>", match.group(0), re.S | re.I).group(1)) if re.search(r"<p\b[^>]*>(.*?)</p>", match.group(0), re.S | re.I) else "")
    return blocks


def update_pattern_block(block: str, pattern_id: str, label: str, summary: str) -> str:
    opening_end = block.find(">") + 1
    opening = block[:opening_end]
    legacy = escape_html(json.dumps(summary, ensure_ascii=False), quote=True)
    opening = re.sub(r"\bdata-legacy-json\s*=\s*([\"']).*?\1", lambda _: f'data-legacy-json="{legacy}"', opening, count=1, flags=re.I | re.S)
    opening = re.sub(r"\bdata-pattern-id\s*=\s*([\"']).*?\1", f'data-pattern-id="{escape_html(pattern_id, quote=True)}"', opening, count=1, flags=re.I | re.S)
    paragraph = re.search(r"(?P<open><p\b[^>]*>).*?(?P<close></p>)", block[opening_end:], re.S | re.I)
    body = block[opening_end:]
    if paragraph:
        start = opening_end + paragraph.start()
        end = opening_end + paragraph.end()
        body = block[opening_end:start] + paragraph.group("open") + escape_html(summary) + paragraph.group("close") + block[end:]
    else:
        body = f"<h3>{escape_html(label)}</h3><p>{escape_html(summary)}</p></div>"
    body = re.sub(r"(<h3\b[^>]*>).*?(</h3>)", lambda m: m.group(1) + escape_html(label) + m.group(2),
                  body, count=1, flags=re.I | re.S)
    return opening + body


def confirmation_block(source: str) -> re.Match[str] | None:
    pattern = re.compile(r"<details\b(?=[^>]*data-record-type=[\"']confirmation[\"'])[^>]*>.*?</details>", re.S | re.I)
    matches = list(pattern.finditer(source))
    if len(matches) > 1:
        raise WorkbenchError(f"详情 HTML 中 confirmation 块数量异常：{len(matches)}")
    return matches[0] if matches else None


def replace_json_attribute(opening_tag: str, value: dict[str, Any]) -> str:
    encoded = escape_html(json.dumps(value, ensure_ascii=False, separators=(",", ":")), quote=True)
    if re.search(r"\bdata-legacy-json\s*=", opening_tag, re.I):
        return re.sub(r"\bdata-legacy-json\s*=\s*([\"']).*?\1", lambda _: f'data-legacy-json="{encoded}"', opening_tag, count=1, flags=re.I | re.S)
    return opening_tag[:-1] + f' data-legacy-json="{encoded}">'


def render_inline_code(value: str) -> str:
    """Render the small inline-code subset used by curated case prose."""
    parts = value.split("`")
    if len(parts) % 2 == 0:
        return escape_html(value)
    return "".join(
        f"<code>{escape_html(part)}</code>" if index % 2 else escape_html(part)
        for index, part in enumerate(parts)
    )


def replace_legacy_json_attribute(opening_tag: str, value: Any) -> str:
    encoded = escape_html(json.dumps(value, ensure_ascii=False), quote=True)
    if re.search(r"\bdata-legacy-json\s*=", opening_tag, re.I):
        return re.sub(
            r"\bdata-legacy-json\s*=\s*([\"']).*?\1",
            lambda _: f'data-legacy-json="{encoded}"',
            opening_tag,
            count=1,
            flags=re.I | re.S,
        )
    return opening_tag[:-1] + f' data-legacy-json="{encoded}">'


def update_narrative_paragraph(source: str, field: str, value: str) -> str:
    pattern = re.compile(
        rf"(?P<open><p\b(?=[^>]*data-field=[\"']{re.escape(field)}[\"'])[^>]*>).*?(?P<close></p>)",
        re.S | re.I,
    )
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise WorkbenchError(f"详情 HTML 中必须且只能有一个 data-field={field} 段落；找到 {len(matches)} 个")
    match = matches[0]
    opening = replace_legacy_json_attribute(match.group("open"), value)
    replacement = opening + render_inline_code(value) + match.group("close")
    return source[:match.start()] + replacement + source[match.end():]


def update_narrative_list(source: str, field: str, items: list[str]) -> str:
    section_pattern = re.compile(
        rf"<section\b(?=[^>]*data-record-type=[\"']{re.escape(field)}[\"'])[^>]*>.*?</section>",
        re.S | re.I,
    )
    sections = list(section_pattern.finditer(source))
    if len(sections) != 1:
        raise WorkbenchError(f"详情 HTML 中必须且只能有一个 {field} section；找到 {len(sections)} 个")
    section_match = sections[0]
    section = section_match.group(0)
    container_pattern = re.compile(
        rf"(?P<open><div\b(?=[^>]*data-field=[\"']{re.escape(field)}[\"'])[^>]*>).*?(?P<close></div>)",
        re.S | re.I,
    )
    containers = list(container_pattern.finditer(section))
    if len(containers) != 1:
        raise WorkbenchError(f"{field} section 中必须且只能有一个同名内容容器；找到 {len(containers)} 个")
    container = containers[0]
    opening = replace_legacy_json_attribute(container.group("open"), items)
    list_tag = "ol" if field == "steps" else "ul"
    rendered_items = "".join(
        f'<li><span data-field="{escape_html(field, quote=True)}" '
        f'data-legacy-json="{escape_html(json.dumps(item, ensure_ascii=False), quote=True)}">'
        f'{render_inline_code(item)}</span></li>'
        for item in items
    )
    replacement = opening + f"<{list_tag}>{rendered_items}</{list_tag}>" + container.group("close")
    section = section[:container.start()] + replacement + section[container.end():]
    return source[:section_match.start()] + section + source[section_match.end():]


def update_case_narrative(
    source: str,
    *,
    short_description: str | None = None,
    description_items: list[str] | None = None,
    step_items: list[str] | None = None,
    fix_items: list[str] | None = None,
) -> str:
    if short_description is not None:
        source = update_narrative_paragraph(source, "shortDescription", short_description)
    for field, items in (
        ("description", description_items),
        ("steps", step_items),
        ("fix", fix_items),
    ):
        if items is not None:
            source = update_narrative_list(source, field, items)
    return source


def update_confirmation(source: str, status: str, summary: str, reason: str, review_note: str) -> tuple[str, dict[str, Any] | None]:
    match = confirmation_block(source)
    if not match:
        return source, None
    block = match.group(0)
    opening_end = block.find(">") + 1
    opening = block[:opening_end]
    legacy = tag_attribute(opening, "data-legacy-json")
    try:
        # Older writers expanded JSON escapes as regex replacement escapes,
        # leaving literal control characters in otherwise valid legacy JSON.
        # Read that format, then serialize the updated record as strict JSON.
        values = json.loads(legacy, strict=False) if legacy else {}
    except json.JSONDecodeError as exc:
        raise WorkbenchError("confirmation data-legacy-json 不是有效 JSON") from exc
    if not isinstance(values, dict):
        raise WorkbenchError("confirmation data-legacy-json 必须是对象")
    before_values = dict(values)
    updates = {
        "date": date.today().isoformat(),
        "basis": "user-decision",
        "classification": status,
        "mechanism": summary,
        "reason": reason,
        "scope": review_note,
    }
    values.update(updates)
    opening = replace_json_attribute(opening, values)
    for attr, value in (("data-date", updates["date"]), ("data-basis", updates["basis"]), ("data-classification", status)):
        if re.search(rf"\b{attr}\s*=", opening, re.I):
            opening = re.sub(rf"\b{attr}\s*=\s*([\"']).*?\1", f'{attr}="{escape_html(value, quote=True)}"', opening, count=1, flags=re.I | re.S)

    block = opening + block[opening_end:]
    nested = re.compile(r"<div\b(?=[^>]*data-field=[\"']confirmation[\"'])[^>]*>", re.I)
    nested_match = nested.search(block)
    if nested_match:
        nested_opening = replace_json_attribute(nested_match.group(0), values)
        block = block[:nested_match.start()] + nested_opening + block[nested_match.end():]

    field_pattern = re.compile(r"<div\b(?=[^>]*data-key=[\"'](?P<key>[^\"']+)[\"'])[^>]*>.*?</div>", re.S | re.I)
    for field_match in reversed(list(field_pattern.finditer(block))):
        key = field_match.group("key")
        if key not in updates:
            continue
        field_block = field_match.group(0)
        span = re.search(r"(?P<open><span\b(?=[^>]*data-field=[\"']confirmation[\"'])[^>]*>).*?(?P<close></span>)", field_block, re.S | re.I)
        if not span:
            continue
        span_open = replace_json_attribute(span.group("open"), {"value": updates[key]})
        rendered = span_open + escape_html(updates[key]) + span.group("close")
        field_block = field_block[:span.start()] + rendered + field_block[span.end():]
        block = block[:field_match.start()] + field_block + block[field_match.end():]
    source = source[:match.start()] + block + source[match.end():]
    return source, before_values


def append_review_event(source: str, before: dict[str, Any], status: str, summary: str, reason: str, pattern_ids: list[str], review_note: str) -> str:
    event = {
        "date": date.today().isoformat(),
        "before": before,
        "after": {"status": status, "summary": summary, "reason": reason, "patternIds": pattern_ids},
        "note": review_note,
    }
    legacy = escape_html(json.dumps(event, ensure_ascii=False, separators=(",", ":")), quote=True)
    rendered = (
        f'<details data-record-type="review-event" data-date="{date.today().isoformat()}" data-legacy-json="{legacy}">'
        f'<summary>分类复核记录 · {date.today().isoformat()}</summary>'
        f'<p data-field="note">{escape_html(review_note)}</p>'
        f'<p data-field="summary">{escape_html(summary)}</p><p data-field="reason">{escape_html(reason)}</p></details>'
    )
    history = re.compile(r"<section\b(?=[^>]*data-record-type=[\"']review-history[\"'])[^>]*>.*?</section>", re.S | re.I)
    matches = list(history.finditer(source))
    if matches:
        match = matches[-1]
        closing = match.group(0).lower().rfind("</section>")
        replacement = match.group(0)[:closing] + rendered + match.group(0)[closing:]
        return source[:match.start()] + replacement + source[match.end():]
    article_end = source.lower().rfind("</article>")
    if article_end < 0:
        raise WorkbenchError("详情 HTML 根 article 结构不闭合")
    return source[:article_end] + f'<section data-record-type="review-history"><h2>Review history</h2>{rendered}</section>' + source[article_end:]


def set_classification_html(
    source: str,
    status: str,
    pattern_ids: list[str],
    summary: str,
    reason: str,
    review_note: str,
    category_summaries: dict[str, tuple[str, str]],
    explicitly_updated_summaries: set[str],
) -> str:
    match, section = classification_section(source)
    original_opening = section.split(">", 1)[0] + ">"
    previous_state: dict[str, Any] = {
        "status": tag_attribute(original_opening, "data-status"),
        "summary": field_value(section, "summary"),
        "reason": field_value(section, "reason"),
        "patternIds": split_pattern_ids(tag_attribute(original_opening, "data-pattern-ids")),
    }
    section = re.sub(r"(\bdata-status\s*=\s*[\"'])[^\"']*([\"'])", lambda m: m.group(1) + escape_html(status, quote=True) + m.group(2), section, count=1, flags=re.I)
    pattern_json = escape_html(json.dumps(pattern_ids, ensure_ascii=False, separators=(",", ":")), quote=True)
    if re.search(r"\bdata-pattern-ids\s*=", section, re.I):
        section = re.sub(r"\bdata-pattern-ids\s*=\s*([\"']).*?\1", f'data-pattern-ids="{pattern_json}"', section, count=1, flags=re.I | re.S)
    else:
        section = re.sub(r"(<section\b)", rf'\1 data-pattern-ids="{pattern_json}"', section, count=1, flags=re.I)
    section = update_field(section, "summary", summary)
    section = update_field(section, "reason", reason)

    summary_pattern = re.compile(r"<div\b(?=[^>]*data-record-type=[\"']pattern-summary[\"'])[^>]*>.*?</div>", re.S | re.I)
    blocks = pattern_summary_blocks(section)
    section = summary_pattern.sub("", section)
    rendered_blocks = []
    for pattern_id in pattern_ids:
        label, tag_summary = category_summaries[pattern_id]
        old_block = blocks.get(pattern_id, ("", ""))[0]
        if old_block:
            rendered_blocks.append(
                update_pattern_block(old_block, pattern_id, label, tag_summary)
                if pattern_id in explicitly_updated_summaries else old_block
            )
        else:
            rendered_blocks.append(
                f'<div data-record-type="pattern-summary" data-pattern-id="{escape_html(pattern_id, quote=True)}" data-legacy-json="{escape_html(json.dumps(tag_summary, ensure_ascii=False), quote=True)}"><h3>{escape_html(label)}</h3><p>{escape_html(tag_summary)}</p></div>'
            )
    section = section.replace("</section>", "".join(rendered_blocks) + "</section>", 1)
    source = source[:match.start()] + section + source[match.end():]
    article = re.compile(r"(<article\b[^>]*\bid=[\"']case[\"'][^>]*\bdata-status=[\"'])[^\"']*([\"'])", re.I)
    source = article.sub(lambda m: m.group(1) + escape_html(status, quote=True) + m.group(2), source, count=1)
    source, previous_confirmation = update_confirmation(source, status, summary, reason, review_note)
    if previous_confirmation is not None:
        previous_state["confirmation"] = previous_confirmation
    source = append_review_event(source, previous_state, status, summary, reason, pattern_ids, review_note)
    return source


def current_classification(path: Path) -> tuple[dict[str, Any], set[str]]:
    from html.parser import HTMLParser

    source = path.read_text(encoding="utf-8")
    _, section = classification_section(source)
    opening = section.split(">", 1)[0] + ">"
    current = {
        "status": tag_attribute(opening, "data-status"),
        "pattern_ids": split_pattern_ids(tag_attribute(opening, "data-pattern-ids")),
        "summary": field_value(section, "summary"),
        "reason": field_value(section, "reason"),
        "pattern_summaries": {key: value[1] for key, value in pattern_summary_blocks(section).items()},
    }

    class Notes(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.record: str | None = None
            self.capture = False
            self.parts: list[str] = []
            self.notes: set[str] = set()

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            values = dict(attrs)
            if values.get("data-record-type") == "review-history":
                self.record = "review-history"
            if self.record == "review-history" and values.get("data-field") == "note":
                self.capture = True
                self.parts = []

        def handle_data(self, data: str) -> None:
            if self.capture:
                self.parts.append(data)

        def handle_endtag(self, tag: str) -> None:
            if self.capture and tag in ("p", "div", "span"):
                note = "".join(self.parts).strip()
                if note:
                    self.notes.add(note)
                self.capture = False
            if tag == "section" and self.record == "review-history":
                self.record = None

    parser = Notes()
    parser.feed(source)
    parser.close()
    return current, parser.notes


def rebase_manifest_paths(value: Any, old_prefix: Path, new_prefix: Path) -> Any:
    if isinstance(value, list):
        return [rebase_manifest_paths(item, old_prefix, new_prefix) for item in value]
    if isinstance(value, dict):
        rebased = {}
        for key, item in value.items():
            if key in ("path", "source_path", "asset_path", "source_ref") and isinstance(item, str):
                path = Path(item)
                try:
                    item = (new_prefix / path.relative_to(old_prefix)).as_posix()
                except ValueError:
                    pass
            else:
                item = rebase_manifest_paths(item, old_prefix, new_prefix)
            rebased[key] = item
        return rebased
    return value


def refresh_counts(manifest: dict[str, Any]) -> None:
    rows = case_manifest(manifest)
    counts = {status: sum(row.get("status") == status for row in rows.values()) for status in STATUSES}
    current = manifest.get("counts")
    if not isinstance(current, dict):
        current = {}
    current.update({
        "by_status": counts,
        "test_cases": counts["classified"],
        "excluded_cases": counts["excluded"],
        "total": sum(counts.values()),
    })
    manifest["counts"] = current
    policy = manifest.get("selection_policy")
    if not isinstance(policy, dict):
        return
    default_status = policy.get("default_status", "classified")
    if default_status in counts:
        policy["default_count"] = counts[default_status]
    policy["excluded_count"] = counts["excluded"]
    if "classified_count" in policy:
        policy["classified_count"] = counts["classified"]
    if "test_cases" in policy:
        policy["test_cases"] = counts["classified"]


def refresh_evaluation_reference_counts(manifest: dict[str, Any]) -> None:
    """Keep the active GT aggregate aligned with the classified case set."""
    registration = manifest.get("evaluation_references")
    if not isinstance(registration, dict):
        return
    targets = [row for row in case_manifest(manifest).values() if row.get("status") == "classified"]
    missing = [row.get("case_id", "<unknown>") for row in targets if "evaluation_reference" not in row]
    if missing:
        raise WorkbenchError("classified 案例缺少 evaluation_reference：" + ", ".join(sorted(missing)))
    review_counts = Counter()
    for row in targets:
        review_counts.update(row["evaluation_reference"]["review_statuses"])
    registration.update({
        "schema_version": 1,
        "cases": len(targets),
        "findings": sum(row["evaluation_reference"]["finding_count"] for row in targets),
        "by_review_status": dict(sorted(review_counts.items())),
        "historical_denominators_changed": False,
    })


def update_case(
    case_id: str,
    status: str,
    pattern_ids: list[str],
    summary: str,
    reason: str,
    review_note: str,
    category_summaries: dict[str, str] | None = None,
    short_description: str | None = None,
    description_items: list[str] | None = None,
    step_items: list[str] | None = None,
    fix_items: list[str] | None = None,
) -> None:
    if status not in STATUSES:
        raise WorkbenchError("status 只能是 classified 或 excluded")
    errors = validate_dataset()
    if errors:
        raise WorkbenchError("更新前数据校验失败：\n- " + "\n- ".join(errors))
    manifest, category_doc, records = load_state()
    if case_id not in records:
        raise WorkbenchError(f"未知案例：{case_id}")
    categories = categories_map(category_doc)
    if status == "excluded" and pattern_ids:
        raise WorkbenchError("excluded 案例不能挂接分类")
    if status == "classified" and not pattern_ids:
        raise WorkbenchError("classified 案例必须至少归入一个类别，避免遗漏分类映射")
    if not reason.strip() or not review_note.strip():
        raise WorkbenchError("reason 与 review-note 不能为空")
    if any(pid not in categories for pid in pattern_ids):
        raise WorkbenchError("指定了未知分类 id")
    narrative_values = {
        "short-description": None if short_description is None else short_description.strip(),
        "description-item": None if description_items is None else [item.strip() for item in description_items],
        "step-item": None if step_items is None else [item.strip() for item in step_items],
        "fix-item": None if fix_items is None else [item.strip() for item in fix_items],
    }
    if any(value == "" or value == [] or (isinstance(value, list) and any(not item for item in value))
           for value in narrative_values.values() if value is not None):
        raise WorkbenchError("叙述字段及其条目不能为空")

    row = records[case_id]
    old_dir = case_directory(row)
    new_root = dataset_roots()[status]
    new_dir = new_root / case_id
    if old_dir.resolve() != new_dir.resolve() and new_dir.exists():
        raise WorkbenchError(f"目标目录已存在：{rel(new_dir)}")
    detail_path = old_dir / "description/index.html"
    original_html_bytes = detail_path.read_bytes()
    narrative_html = update_case_narrative(
        original_html_bytes.decode("utf-8"),
        short_description=narrative_values["short-description"],
        description_items=narrative_values["description-item"],
        step_items=narrative_values["step-item"],
        fix_items=narrative_values["fix-item"],
    )
    current, prior_notes = current_classification(detail_path)
    normalized_ids = list(dict.fromkeys(pattern_ids))
    normalized_category_summaries = {key: value.strip() for key, value in (category_summaries or {}).items()}
    if any(key not in normalized_ids for key in normalized_category_summaries):
        raise WorkbenchError("category-summary 只能指定本次选中的类别")
    if any(not value for value in normalized_category_summaries.values()):
        raise WorkbenchError("category-summary 不能为空")
    effective_summary = summary.strip() or current.get("summary", "")
    if status == "classified" and not effective_summary:
        raise WorkbenchError("classified 案例需要类别摘要")
    desired_tag_summaries: dict[str, tuple[str, str]] = {}
    for pattern_id in normalized_ids:
        category = categories[pattern_id]
        old_entry = category.get("cases", {}).get(case_id, {})
        existing_tag = current.get("pattern_summaries", {}).get(pattern_id, "")
        tag_summary = normalized_category_summaries.get(pattern_id, existing_tag or (old_entry.get("summary") if isinstance(old_entry, dict) else "") or effective_summary)
        desired_tag_summaries[pattern_id] = (str(category.get("label", category["name"])), tag_summary)
    row_unchanged = (
        row.get("status") == status
        and row.get("pattern_ids", []) == normalized_ids
        and current.get("status") == status
        and current.get("pattern_ids") == normalized_ids
        and current.get("summary", "") == effective_summary
        and current.get("reason", "") == reason.strip()
        and review_note.strip() in prior_notes
        and all(current.get("pattern_summaries", {}).get(pid) == desired[1] for pid, desired in desired_tag_summaries.items())
        and all(
            isinstance(categories[pid].get("cases", {}).get(case_id), dict)
            and categories[pid]["cases"][case_id].get("summary") == desired[1]
            for pid, desired in desired_tag_summaries.items()
        )
        and narrative_html.encode("utf-8") == original_html_bytes
    )
    if row_unchanged:
        print(f"{case_id} 已是指定状态；未重复写入分类、快照或复核记录。")
        return
    old_version = int(manifest.get("registry_version", 1))
    snapshot_manifest = SNAPSHOTS / f"manifest.v{old_version}.json"
    snapshot_categories = SNAPSHOTS / f"ac_categories.v{old_version}.json"
    original_manifest_bytes = (DATA / "manifest.json").read_bytes()
    original_category_bytes = (DATA / "ac_categories.json").read_bytes()
    snapshot_originals = {
        snapshot_manifest: snapshot_manifest.read_bytes() if snapshot_manifest.exists() else None,
        snapshot_categories: snapshot_categories.read_bytes() if snapshot_categories.exists() else None,
    }
    snapshot_bytes = {snapshot_manifest: original_manifest_bytes, snapshot_categories: original_category_bytes}
    for snapshot, content in snapshot_bytes.items():
        if snapshot.exists() and snapshot.read_bytes() != content:
            raise WorkbenchError(f"版本快照已存在且內容不同，拒絕覆寫：{rel(snapshot)}")

    new_html = set_classification_html(
        narrative_html, status, normalized_ids, effective_summary,
        reason.strip(), review_note.strip(), desired_tag_summaries, set(normalized_category_summaries),
    )
    for category_name, category in category_doc.items():
        if category_name == "_retired":
            continue
        category.setdefault("cases", {}).pop(case_id, None)
    if status == "classified":
        for pattern_id, (_, tag_summary) in desired_tag_summaries.items():
            categories[pattern_id].setdefault("cases", {})[case_id] = {"summary": tag_summary}

    old_prefix = Path(rel(old_dir))
    new_prefix = Path(rel(new_dir))
    metadata_path = rel(new_dir / "description/case.json")
    detail_ref = rel(new_dir / "description/index.html")
    if "directory" in row:
        row["directory"] = rel(new_dir)
    for key in ("case_json", "metadata_path"):
        if key in row:
            row[key] = metadata_path
    for key in ("description_html", "detail_path", "detail_ref"):
        if key in row:
            row[key] = detail_ref
    if not any(key in row for key in ("case_json", "metadata_path")):
        row["metadata_path"] = metadata_path
    if not any(key in row for key in ("description_html", "detail_path", "detail_ref")):
        row["detail_path"] = detail_ref
    row["status"] = status
    row["pattern_ids"] = normalized_ids
    old_ground_truth = row.get("ground_truth")
    if isinstance(old_ground_truth, dict):
        row["ground_truth"] = {**old_ground_truth, "summary": effective_summary, "reason": reason.strip()}
    else:
        row["ground_truth"] = status == "classified"
    source_records_rel = Path("description/assets/source-records.json")
    source_records_path = old_dir / source_records_rel
    original_source_records_bytes = source_records_path.read_bytes() if source_records_path.is_file() else None
    rebased_source_records_bytes: bytes | None = None
    if original_source_records_bytes is not None:
        source_records = json.loads(original_source_records_bytes)
        rebased_source_records = rebase_manifest_paths(source_records, old_prefix, new_prefix)
        if rebased_source_records != source_records:
            rebased_source_records_bytes = json_bytes(rebased_source_records)

    for key in ("source_files", "fixed_source_files", "snippets", "reviewed_snippets", "assets"):
        if key in row:
            row[key] = rebase_manifest_paths(row[key], old_prefix, new_prefix)
    if rebased_source_records_bytes is not None:
        rebased_asset_path = rel(new_dir / source_records_rel)
        for asset in row.get("assets", []):
            if isinstance(asset, dict) and asset.get("path") == rebased_asset_path:
                asset["sha256"] = hashlib.sha256(rebased_source_records_bytes).hexdigest()
                asset["bytes"] = len(rebased_source_records_bytes)
    for key in ("case_json_sha256", "metadata_sha256"):
        if key in row:
            row[key] = sha256(old_dir / "description/case.json")
    for key in ("description_sha256", "detail_sha256"):
        if key in row:
            row[key] = hashlib.sha256(new_html.encode("utf-8")).hexdigest()
    manifest["registry_version"] = old_version + 1
    manifest["updated_at"] = date.today().isoformat()
    refresh_counts(manifest)
    refresh_evaluation_reference_counts(manifest)

    updated_category_bytes = json_bytes(category_doc)
    updated_manifest_bytes = json_bytes(manifest)
    snapshots_dir_existed = SNAPSHOTS.exists()
    new_root_existed = new_root.exists()
    moved = False
    try:
        SNAPSHOTS.mkdir(parents=True, exist_ok=True)
        for snapshot, content in snapshot_bytes.items():
            if snapshot_originals[snapshot] is None:
                atomic_write(snapshot, content)
        if old_dir.resolve() != new_dir.resolve():
            new_root.mkdir(parents=True, exist_ok=True)
            old_dir.rename(new_dir)
            moved = True
        if rebased_source_records_bytes is not None:
            atomic_write(new_dir / source_records_rel, rebased_source_records_bytes)
        atomic_write(new_dir / "description/index.html", new_html.encode("utf-8"))
        atomic_write(DATA / "ac_categories.json", updated_category_bytes)
        atomic_write(DATA / "manifest.json", updated_manifest_bytes)
        validation_errors = validate_dataset()
        if validation_errors:
            raise WorkbenchError("更新后数据校验失败：\n- " + "\n- ".join(validation_errors))
    except BaseException as exc:
        try:
            if moved and new_dir.exists() and not old_dir.exists():
                old_dir.parent.mkdir(parents=True, exist_ok=True)
                new_dir.rename(old_dir)
            if old_dir.exists():
                atomic_write(old_dir / "description/index.html", original_html_bytes)
                if original_source_records_bytes is not None:
                    atomic_write(old_dir / source_records_rel, original_source_records_bytes)
            atomic_write(DATA / "ac_categories.json", original_category_bytes)
            atomic_write(DATA / "manifest.json", original_manifest_bytes)
            for snapshot, old_content in snapshot_originals.items():
                if old_content is None:
                    snapshot.unlink(missing_ok=True)
                else:
                    atomic_write(snapshot, old_content)
            if not new_root_existed:
                try:
                    new_root.rmdir()
                except OSError:
                    pass
            if not snapshots_dir_existed:
                try:
                    SNAPSHOTS.rmdir()
                except OSError:
                    pass
        except BaseException as rollback_error:
            raise WorkbenchError(f"更新失败且回滚未完全成功：{rollback_error}") from exc
        raise WorkbenchError(f"更新失败，已回滚所有文件：{exc}") from exc


def port_is_workbench(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1) as response:
            return response.status == 200 and b'data-page="index"' in response.read(4096)
    except (OSError, urllib.error.URLError):
        return False


def preview() -> int:
    build_site(include_coverage=True)
    for port in PORTS:
        if port_is_workbench(port):
            print(f"复用本地预览：http://127.0.0.1:{port}/")
            return port
    for port in PORTS:
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), partial(SimpleHTTPRequestHandler, directory=str(DIST)))
            print(f"本地预览：http://127.0.0.1:{port}/ （Ctrl-C 停止）")
            server.serve_forever()
            return port
        except OSError:
            continue
    raise WorkbenchError("8766 和 8767 均被占用；未绑定到其他地址")


def register_instance_bindings(case_ids: list[str], *, with_imports: bool = False) -> int:
    sys.path.insert(0, str(ROOT / "experiments/_shared"))
    from src.detection.instance_bindings import CONFIG_PATH, IMPORTS_PATH, load_instance_bindings

    def validate(data, case):
        load_instance_bindings(case, root=ROOT, expected_sha256=hashlib.sha256(data).hexdigest())

    return register_case_assets(case_ids, CONFIG_PATH, validate, companion_paths=(IMPORTS_PATH,) if with_imports else ())


def validate_storage_attachment(data: bytes, case: dict) -> None:
    storage_snapshots.validate(data, case, case_dir=case_directory(case))


def register_storage_snapshot(case_id: str, name: str, *, check_only: bool = False) -> int:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,95}\.json", name):
        raise WorkbenchError("文件名须由小写字母、数字和短横线组成，以 .json 结尾")
    relative = f"{storage_snapshots.DIRECTORY}/{name}"
    return register_case_assets([case_id], relative, validate_storage_attachment, check_only=check_only)


def register_case_assets(case_ids: list[str], case_relative: str, validate: Callable[[bytes, dict], None],
                        *, check_only: bool = False, companion_paths: tuple[str, ...] = ()) -> int:
    """Register immutable attachments only after validating every selected case."""
    import fcntl
    # The directory inode stays stable when a registry writer atomically replaces manifest.json.
    lock = os.open(DATA, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_SH if check_only else fcntl.LOCK_EX)
        return _register_case_assets(case_ids, case_relative, validate, check_only=check_only, companion_paths=companion_paths)
    finally:
        os.close(lock)


def _register_case_assets(case_ids, case_relative, validate, *, check_only, companion_paths):
    path = DATA / "manifest.json"
    parent = path.read_bytes()
    manifest = json.loads(parent)
    cases = case_manifest(manifest)
    added = 0
    for case_id in dict.fromkeys(case_ids):
        case = cases.get(case_id)
        if not case or case["status"] != "classified":
            raise WorkbenchError(f"未找到纳入的案例：{case_id}")
        directory = case_directory(case).relative_to(ROOT).as_posix()
        # Stage attachments in memory; the validator sees the same digests a later
        # reader will use. No case or companion is committed until all validate.
        changed = False
        for attachment in (*companion_paths, case_relative):
            config = ROOT / directory / attachment
            relative = f"{directory}/{attachment}"
            if not config.is_file() or config.resolve() != ROOT.resolve() / relative:
                raise WorkbenchError(f"附件不存在或路径有误：{relative}")
            data = config.read_bytes()
            asset = dict(path=relative, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
            previous = [a for a in case["assets"] if a["path"] == relative]
            if previous and previous != [asset]:
                raise WorkbenchError(f"与已登记配置不一致：{relative}")
            if not previous:
                case["assets"].append(asset)
                changed = True
        try:
            validate(data, {**case, "directory": directory})
        except ValueError as exc:
            raise WorkbenchError(f"{case_id}: {exc}") from exc
        added += int(changed)
    if added and not check_only:
        version = manifest["registry_version"]
        snapshot = SNAPSHOTS / f"manifest.v{version}.json"
        if snapshot.exists() and snapshot.read_bytes() != parent:
            raise WorkbenchError(f"快照内容冲突：{snapshot.name}")
        if path.read_bytes() != parent:
            raise WorkbenchError("登记期间 manifest 已更新，请重新读取")
        if not snapshot.exists():
            atomic_write(snapshot, parent)
        manifest.update(registry_version=version + 1, updated_at=date.today().isoformat())
        atomic_write(path, json_bytes(manifest))
    return added


def main() -> int:
    parser = argparse.ArgumentParser(description="维护 datasets v2 本地静态案例工作台")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="校验 manifest、元数据、详情 HTML、来源文件和分类映射")
    bindings = sub.add_parser("register-instance-bindings", help="校验并按案例登记新的实例配置")
    bindings.add_argument("--case", action="append", dest="case_ids", required=True)
    bindings.add_argument("--with-imports", action="store_true", help="同时登记仅供声明校验的 Solidity 导入附件")
    storage = sub.add_parser("register-storage-snapshot", help="校验并按案例登记一份 storage 快照或执行观察")
    storage.add_argument("--case", dest="case_id", required=True)
    storage.add_argument("--file", dest="name", required=True, help="storage-snapshots/ 内的新文件名")
    storage.add_argument("--check", action="store_true", help="只读校验，不登记到当前清单")
    sub.add_parser("build", help="生成 misc/dataset-workbench/dist")
    sub.add_parser("preview", help="生成并预览，仅监听 127.0.0.1:8766/8767")
    fixed = sub.add_parser("sync-fixed", help="同步已调研的 fixed 来源、详情和 manifest，不改变 buggy 检测输入")
    fixed.add_argument("--case", action="append", dest="case_ids")
    fixed.add_argument("--refresh-context", action="store_true", help="显式刷新所选案例已登记的 fixed 工作上下文附件")
    references = sub.add_parser("sync-evaluation-references", help="导入冻结的全 test_cases 评估参考，不改变分类或源码")
    references.add_argument("--run", type=Path, required=True)
    references.add_argument("--reason", required=True)
    revisions = sub.add_parser("revise-evaluation-references", help="从新封存 run 修订已有参考，保持源码、分类和 finding 身份不变")
    revisions.add_argument("--run", type=Path, required=True)
    revisions.add_argument("--reason", required=True)
    revisions.add_argument("--split-finding", metavar="OLD_ID", help="按封存的人工决定将一个旧 finding 拆为多个新 ID")
    extensions = sub.add_parser("extend-evaluation-references", help="将用户人工确认的新漏洞追加到 GT，保留旧 finding、源码和分类")
    extensions.add_argument("--run", type=Path, required=True)
    extensions.add_argument("--reason", required=True)
    taxonomy = sub.add_parser("restructure-categories", help="按封存的用户决定原子调整分类定义、案例标签及本地详情")
    taxonomy.add_argument("--run", type=Path, required=True)
    taxonomy.add_argument("--reason", required=True)
    supplement = sub.add_parser("supplement-sources", help="从封存 run 补充同版本 buggy 源码并修订参考，不改变分类")
    supplement.add_argument("--run", type=Path, required=True)
    supplement.add_argument("--reason", required=True)
    reconstruction = sub.add_parser("revise-reconstructed-source", help="按显式授权与固定运行时证据修订已标记 reconstructed 的 buggy 源码及参考")
    reconstruction.add_argument("--run", type=Path, required=True)
    reconstruction.add_argument("--reason", required=True)
    normalization = sub.add_parser("normalize-solidity-source", help="按封存的精确替换与编译证明规范化 buggy Solidity 源码")
    normalization.add_argument("--run", type=Path, required=True)
    normalization.add_argument("--reason", required=True)
    compact = sub.add_parser("compact-metadata", help="将详细记录无损外置到统一 assets JSON，保持漏洞事实和历史输入")
    compact.add_argument("--run", type=Path, required=True)
    compact.add_argument("--reason", required=True)
    restore = sub.add_parser("restore-metadata-entry", help="按封存迁移恢复被原样写回旧布局的入口；事实变化时拒绝")
    restore.add_argument("--run", type=Path, required=True)
    restore.add_argument("--case", required=True, dest="case_id")
    relocate = sub.add_parser("relocate-poc", help="将已标记的公开攻击复现从 buggy 移入评估附件，保留历史来源与漏洞事实")
    relocate.add_argument("--run", type=Path, required=True)
    relocate.add_argument("--reason", required=True)
    scope_prune = sub.add_parser("prune-mock-sections", help="按封存计划删除展平源码中的明确 Mock 段，同步源码引用并保留历史")
    scope_prune.add_argument("--run", type=Path, required=True)
    scope_prune.add_argument("--reason", required=True)
    dependency_scope = sub.add_parser("scope-dependency-sections", help="登记仅作编译依赖的源码段，不改源码或GT")
    dependency_scope.add_argument("--run", type=Path, required=True)
    dependency_scope.add_argument("--reason", required=True)
    update = sub.add_parser("update", help="按用户明确决定更新一个案例分类")
    update.add_argument("case_id")
    update.add_argument("--status", choices=STATUSES, required=True)
    update.add_argument("--category", dest="pattern_ids", action="append", default=[])
    update.add_argument("--category-summary", action="append", default=[], metavar="ID=TEXT")
    update.add_argument("--summary", default="")
    update.add_argument("--reason", required=True)
    update.add_argument("--review-note", required=True)
    update.add_argument("--short-description")
    update.add_argument("--description-item", action="append")
    update.add_argument("--step-item", action="append")
    update.add_argument("--fix-item", action="append")
    args = parser.parse_args()
    if args.command == "sync-fixed" and args.refresh_context and not args.case_ids:
        parser.error("--refresh-context 必须至少搭配一个 --case")
    try:
        if args.command == "validate":
            errors = validate_dataset()
            if not errors:
                registry = read_json(DATA / "manifest.json")
                included = {cid for cid, case in case_manifest(registry).items() if case["status"] == "classified"}
                errors.extend(finding_origins.validate(ROOT, registry, included))
            if errors:
                print("\n".join(f"ERROR: {x}" for x in errors), file=sys.stderr)
                return 1
            print("数据集、详情 HTML、manifest、分类映射与 GT 补录台账有效。")
        elif args.command == "register-instance-bindings":
            print(f"新增实例绑定配置的案例数：{register_instance_bindings(args.case_ids, with_imports=args.with_imports)}")
        elif args.command == "register-storage-snapshot":
            added = register_storage_snapshot(args.case_id, args.name, check_only=args.check)
            print("storage 快照校验通过。" if args.check else f"新增 storage 快照数：{added}")
        elif args.command == "build":
            print(f"已生成：{rel(build_site())}")
        elif args.command == "preview":
            preview()
        elif args.command == "sync-fixed":
            print(f"fixed 同步完成；登记案例数：{fixed_versions.sync(fixed_context(), args.case_ids, refresh_context=args.refresh_context)}")
        elif args.command == "sync-evaluation-references":
            count = evaluation_references.sync(fixed_context(), args.run, args.reason)
            print(f"evaluation_reference 同步完成；案例数：{count}")
        elif args.command == "revise-evaluation-references":
            count = source_supplements.revise(fixed_context(), args.run, args.reason, split_finding=args.split_finding)
            print(f"evaluation_reference 修订完成；案例数：{count}")
        elif args.command == "extend-evaluation-references":
            count = source_supplements.extend(fixed_context(), args.run, args.reason)
            print(f"人工确认 Ground Truth 增补完成；案例数：{count}")
        elif args.command == "restructure-categories":
            import taxonomy_updates
            count = taxonomy_updates.apply(fixed_context(), args.run, args.reason)
            print(f"分类重组完成；调整案例数：{count}")
        elif args.command == "supplement-sources":
            count = source_supplements.sync(fixed_context(), args.run, args.reason)
            print(f"同版本源码补充完成；新增文件数：{count}")
        elif args.command == "revise-reconstructed-source":
            count = source_supplements.reconstruct(fixed_context(), args.run, args.reason)
            print(f"重建源码修订完成；替换文件数：{count}")
        elif args.command == "normalize-solidity-source":
            import source_normalizations
            count = source_normalizations.apply(fixed_context(), args.run, args.reason)
            print(f"Solidity 源码语法规范化完成；替换文件数：{count}")
        elif args.command == "compact-metadata":
            count = metadata_layout.migrate(fixed_context(), args.run, args.reason)
            print(f"元数据详情外置完成；案例数：{count}")
        elif args.command == "restore-metadata-entry":
            restored = metadata_layout.restore_entry(fixed_context(), args.run, args.case_id)
            print("已恢复封存的精简入口。" if restored else "入口已与封存内容一致。")
        elif args.command == "relocate-poc":
            import poc_relocations
            count = poc_relocations.relocate(fixed_context(), args.run, args.reason)
            print(f"公开攻击复现已移入评估附件；文件数：{count}")
        elif args.command == "scope-dependency-sections":
            import source_target_roles
            count = source_target_roles.apply(fixed_context(), args.run, args.reason)
            print(f"已登记仅依赖源码段；段数：{count}")
        elif args.command == "prune-mock-sections":
            plan = read_json(args.run / "plan.json")
            if plan.get("policy_id") == "explicit-flattened-test-sections-v4":
                import source_scope_pruning_v4 as pruning
            elif plan.get("policy_id") == "explicit-flattened-test-sections-v3":
                import source_scope_pruning_v3 as pruning
            elif plan.get("policy_id") == "explicit-flattened-test-sections-v2":
                import source_scope_pruning_v2 as pruning
            else:
                import source_scope_pruning as pruning
            count = pruning.apply(fixed_context(), args.run, args.reason)
            print(f"已剔除明确的测试源码段；段数：{count}")
        elif args.command == "update":
            per_category: dict[str, str] = {}
            for value in args.category_summary:
                if "=" not in value:
                    raise WorkbenchError("category-summary 格式应为 ID=TEXT")
                category_id, category_text = value.split("=", 1)
                if category_id in per_category:
                    raise WorkbenchError(f"category-summary 重复指定：{category_id}")
                per_category[category_id] = category_text
            update_case(
                args.case_id, args.status, args.pattern_ids, args.summary, args.reason,
                args.review_note, per_category, args.short_description,
                args.description_item, args.step_item, args.fix_item,
            )
            print(f"已更新 {args.case_id}；请运行 build/validate 检查结果。")
    except WorkbenchError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
