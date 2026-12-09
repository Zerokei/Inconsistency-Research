"""Compile the canonical v2 case records into the legacy Atlas frontend shape.

The canonical detail HTML remains the sole detail source: JSON is read from its
``data-legacy-json`` attributes at build time and is never persisted as a second
copy. Solidity blobs are copied byte-for-byte from the paths registered in the
manifest.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlsplit

try:
    import case_metadata
except ModuleNotFoundError:  # Imported directly by tests and tooling.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import case_metadata


DETAIL_FIELDS = {
    "background", "roles", "description", "steps", "fix", "fixCode",
    "relatedCases", "operationComparison", "evidence",
}
SUPPLEMENTAL_RECORDS = {"confirmation", "review-history", "attachments", "evaluation-reference"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
ALLOWED_TAGS = {
    "a", "article", "aside", "b", "blockquote", "br", "code", "dd", "del", "details", "div",
    "dl", "dt", "em", "figcaption", "figure", "h2", "h3", "h4", "hr", "i", "img", "li",
    "ol", "p", "pre", "section", "small", "span", "strong", "summary", "table", "tbody",
    "td", "th", "thead", "tr", "u", "ul",
}
ALLOWED_ATTRS = {
    "alt", "class", "data-case-id", "data-contains", "data-date", "data-field", "data-from",
    "data-legacy-json", "data-pattern-id", "data-record-type", "data-snippet-index", "data-source-file",
    "data-start", "data-status", "data-to", "download", "href", "id", "src", "style", "title",
}


def _json_attr(value: str | None, *, where: str) -> Any:
    if value is None:
        raise ValueError(f"missing data-legacy-json on {where}")
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid data-legacy-json on {where}: {exc}") from exc


class _DetailParser(HTMLParser):
    """Extract legacy JSON attributes and the already-rendered source lines."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.detail: dict[str, Any] = {}
        self.short_description = ""
        self.primary_sources: list[dict[str, Any]] = []
        self.snippets: list[dict[str, Any]] = []
        self.record_blocks: dict[str, list[str]] = {}
        self.supplemental_blocks: list[str] = []
        self._snippet: dict[str, Any] | None = None
        self._snippet_tag: str | None = None
        self._line: dict[str, Any] | None = None
        self._line_no_depth = 0
        self._line_text: list[str] = []
        self._li_line: dict[str, Any] | None = None
        self._li_text: list[str] = []
        self._note: dict[str, Any] | None = None
        self._note_text: list[str] = []
        self._capture: str | None = None
        self._capture_depth = 0
        self._active_target: tuple[str, int] | None = None
        self._snippet_counter = 0

    @staticmethod
    def _attrs(attrs: list[tuple[str, str | None]]) -> dict[str, str | None]:
        return dict(attrs)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = self._attrs(attrs)
        record_type = a.get("data-record-type")
        field = a.get("data-field")

        if field == "shortDescription" and a.get("data-legacy-json") is not None:
            self.short_description = str(_json_attr(a.get("data-legacy-json"), where="shortDescription"))
        elif field in DETAIL_FIELDS and a.get("data-legacy-json") is not None:
            # Prefer the first semantic owner for a field; nested presentation
            # spans (such as confirmation properties) are not detail fields.
            self.detail.setdefault(field, _json_attr(a.get("data-legacy-json"), where=field or "detail field"))

        if record_type == "primary-sources" and a.get("data-legacy-json") is not None:
            value = _json_attr(a.get("data-legacy-json"), where="primary-sources")
            if isinstance(value, list):
                self.primary_sources = [v for v in value if isinstance(v, dict)]

        if record_type == "snippet":
            payload: dict[str, Any]
            if a.get("data-legacy-json") is not None:
                candidate = _json_attr(a.get("data-legacy-json"), where="snippet")
                payload = candidate if isinstance(candidate, dict) else {}
            else:
                payload = {}
            payload.setdefault("file", a.get("data-source-file") or "")
            if a.get("data-start") is not None:
                payload.setdefault("start", _int_or_none(a.get("data-start")))
            if a.get("data-end") is not None:
                payload.setdefault("end", _int_or_none(a.get("data-end")))
            payload.setdefault("notes", [])
            payload["_index"] = _int_or_none(a.get("data-snippet-index"))
            payload["_has_legacy_json"] = a.get("data-legacy-json") is not None
            payload["_lines"] = []
            payload["_fallback_notes"] = []
            self._snippet = payload
            self._snippet_tag = tag
            self._snippet_counter += 1

        if self._snippet is not None and tag in {"ol", "ul"}:
            if self._snippet.get("start") is None and a.get("data-start") is not None:
                self._snippet["start"] = _int_or_none(a.get("data-start"))
            if self._snippet.get("end") is None and a.get("data-end") is not None:
                self._snippet["end"] = _int_or_none(a.get("data-end"))

        if tag == "span" and self._snippet is not None and "source-line" in (a.get("class") or "").split():
            self._line = {"number": _line_id_number(a.get("id")), "text": []}
            self._line_no_depth = 0
            self._line_text = []
        elif tag == "span" and self._line is not None and "line-no" in (a.get("class") or "").split():
            self._line_no_depth += 1

        if tag == "li" and self._snippet is not None and a.get("data-line") is not None:
            self._li_line = {"number": _int_or_none(a.get("data-line")), "text": []}
            self._li_text = []

        if record_type == "snippet-note" and self._snippet is not None:
            if a.get("data-legacy-json") is not None:
                note = _json_attr(a.get("data-legacy-json"), where="snippet-note")
                if isinstance(note, dict):
                    self._snippet["_fallback_notes"].append(note)
            else:
                self._note = {
                    "from": _int_or_none(a.get("data-from")),
                    "to": _int_or_none(a.get("data-to")),
                    "contains": a.get("data-contains") or "",
                }
                self._note_text = []

        if record_type in SUPPLEMENTAL_RECORDS:
            self._active_target = (tag, 1)
            self._capture = ""
        elif self._active_target is not None and tag not in VOID_TAGS:
            target_tag, depth = self._active_target
            self._active_target = (target_tag, depth + 1)
        if self._capture is not None:
            self._capture += self.get_starttag_text() or f"<{tag}>"

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self._line is not None and tag == "span":
            if self._line_no_depth:
                self._line_no_depth -= 1
            elif self._line.get("number") is not None:
                self._snippet["_lines"].append((self._line["number"], "".join(self._line_text)))
                self._line = None
                self._line_text = []

        if self._li_line is not None and tag == "li":
            self._snippet["_lines"].append((self._li_line.get("number"), "".join(self._li_text)))
            self._li_line = None
            self._li_text = []

        if self._note is not None and tag == "aside":
            text = "".join(self._note_text).strip()
            if text:
                self._note["text"] = text
            self._snippet["_fallback_notes"].append(self._note)
            self._note = None
            self._note_text = []

        if self._snippet is not None and tag == self._snippet_tag:
            self._finish_snippet()

        if self._active_target is not None:
            target_tag, depth = self._active_target
            if tag == target_tag and depth == 1:
                if self._capture is not None:
                    self.supplemental_blocks.append(self._capture + f"</{tag}>")
                self._active_target = None
                self._capture = None
            elif tag not in VOID_TAGS:
                self._active_target = (target_tag, max(1, depth - 1))
        if self._capture is not None:
            self._capture += f"</{tag}>"

    def handle_data(self, data: str) -> None:
        if self._line is not None and self._line_no_depth == 0:
            self._line_text.append(data)
        if self._li_line is not None:
            self._li_text.append(data)
        if self._note is not None:
            self._note_text.append(data)
        if self._capture is not None:
            self._capture += html.escape(data, quote=False)

    def handle_entityref(self, name: str) -> None:
        # convert_charrefs handles normal text; keep entity spelling only while
        # preserving selected HTML fragments.
        if self._capture is not None:
            self._capture += f"&{name};"

    def handle_charref(self, name: str) -> None:
        if self._capture is not None:
            self._capture += f"&#{name};"

    def _finish_snippet(self) -> None:
        assert self._snippet is not None
        snippet = self._snippet
        snippet["notes"] = snippet.get("notes") or snippet.get("_fallback_notes") or []
        snippet["_lines"].sort(key=lambda item: item[0] if item[0] is not None else -1)
        snippet["_lines"] = [line for _, line in snippet["_lines"]]
        snippet.pop("_fallback_notes", None)
        self.snippets.append(snippet)
        self._snippet = None
        self._snippet_tag = None


class _FragmentSanitizer(HTMLParser):
    """Keep semantic, inert tags in supplemental HTML; drop active content."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.drop_depth = 0
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "iframe", "object", "embed", "form", "style", "svg", "math"}:
            self.drop_depth += 1
            return
        if self.drop_depth:
            return
        if tag not in ALLOWED_TAGS:
            return
        safe = []
        for name, value in attrs:
            if name not in ALLOWED_ATTRS or value is None or name.lower().startswith("on"):
                continue
            if name in {"href", "src"} and value.strip().lower().startswith(("javascript:", "vbscript:")):
                continue
            safe.append(f' {name}="{html.escape(value, quote=True)}"')
        self.out.append(f"<{tag}{''.join(safe)}>")
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
            self.out.append(f"</{tag}>")

    def handle_endtag(self, tag: str) -> None:
        if self.drop_depth:
            if tag in {"script", "iframe", "object", "embed", "form", "style", "svg", "math"}:
                self.drop_depth -= 1
            return
        if tag in self.stack:
            while self.stack:
                popped = self.stack.pop()
                self.out.append(f"</{popped}>")
                if popped == tag:
                    break

    def handle_data(self, data: str) -> None:
        if not self.drop_depth:
            self.out.append(html.escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if not self.drop_depth:
            self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self.drop_depth:
            self.out.append(f"&#{name};")


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _line_id_number(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"-L(\d+)$", value)
    return int(match.group(1)) if match else None


def _read_json(root: Path, path: str) -> dict[str, Any]:
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root.resolve()):
        raise ValueError(f"case metadata path escapes repository: {path}")
    value = json.loads(candidate.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected case metadata object: {path}")
    return value


def _attr_fragments(source: str) -> _DetailParser:
    parser = _DetailParser()
    parser.feed(source)
    parser.close()
    return parser


def _source_type(dataset: str, metadata: dict[str, Any]) -> str:
    if dataset in {"Code4rena", "Secure3"}:
        return "audit"
    source_records = _source_record_map(metadata)
    identity = source_records.get("identity") or {}
    raw_rows = source_records.get("raw_metadata") or []
    if isinstance(raw_rows, dict):
        raw_rows = [raw_rows]
    for key in ("cveId", "CVE", "cve", "CVE ID", "CVE_ID"):
        if identity.get(key):
            return "cve"
    if any(any("cve" in str(k).lower() and v for k, v in row.items()) for row in raw_rows if isinstance(row, dict)):
        return "cve"
    return "incident"


def _raw_rows(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    raw_records = metadata.get("source_records")
    if isinstance(raw_records, list):
        rows = raw_records
    else:
        rows = _source_record_map(metadata).get("raw_metadata") or []
    if isinstance(rows, dict):
        rows = [rows]
    return [row for row in rows if isinstance(row, dict)]


def _source_record_map(metadata: dict[str, Any]) -> dict[str, Any]:
    records = metadata.get("source_records")
    return records if isinstance(records, dict) else {}


def _first_value(rows: Iterable[dict[str, Any]], keys: Iterable[str]) -> Any:
    wanted = {key.lower() for key in keys}
    for row in rows:
        for key, value in row.items():
            if key.lower() in wanted and value not in (None, "", "NA", "N/A"):
                return value
    return None


def _safe_local_url(case_id: str, value: str) -> str:
    """Rebase a local URL from description/index.html to the mirrored case."""
    parts = urlsplit(value)
    if parts.scheme or parts.netloc or value.startswith("/"):
        return value
    target = urljoin(f"cases/{case_id}/description/index.html", value)
    return target


def _rebase_fragment_links(fragment: str, case_id: str) -> str:
    def replace(match: re.Match[str]) -> str:
        attr, quote_char, value = match.group(1), match.group(2), match.group(3)
        if attr in {"href", "src"}:
            parts = urlsplit(value)
            if not parts.scheme and not parts.netloc and not value.startswith("/") and not value.startswith("#"):
                value = _safe_local_url(case_id, value)
        return f"{attr}={quote_char}{html.escape(value, quote=True)}{quote_char}"

    fragment = re.sub(r'\b(href|src)=(\"|\')([^\"\']*)\2', replace, fragment, flags=re.IGNORECASE)
    sanitizer = _FragmentSanitizer()
    sanitizer.feed(fragment)
    sanitizer.close()
    return "".join(sanitizer.out)


def _provenance_label(provenance: str | None, fallback: str = "已登记源码") -> str:
    labels = {
        "dataset": "数据集源码副本 · 原始行号",
        "audit-repository": "审计仓库原始源码 · 固定版本",
        "verified-contract": "链上验证源码 · 固定实现",
        "report-excerpt": "原始漏洞报告代码摘录 · 非完整合约",
        "public-reproduction": "公开攻击复现源码 · 原始 PoC",
        "reconstructed": "还原代码 · 非原始实现",
        "syntax-normalized": "语法规范化源码 · 源自登记历史版本",
    }
    return labels.get(provenance or "", fallback)


def _source_html(relative_path: str, source_bytes: bytes, digest: str, provenance_label: str) -> str:
    text = source_bytes.decode("utf-8", errors="replace")
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        rows.append(
            f'<span class="source-row" id="L{number}"><a href="#L{number}">{number}</a> '
            f'{html.escape(line)}</span>'
        )
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{html.escape(Path(relative_path).name)} · 源码</title>'
        '<link rel="stylesheet" href="../assets/style.css"></head>'
        '<body data-base="../" data-page="source"><main class="source-view">'
        '<a class="back" href="../index.html">← 返回 Pattern 列表</a>'
        f'<h1>{html.escape(Path(relative_path).name)}</h1><p>{html.escape(relative_path)}</p>'
        f'<p>{html.escape(provenance_label)} · SHA-256：{digest}</p>'
        f'<a class="back" href="{digest}.sol" download>下载 Solidity 文件</a><pre>'
        + "\n".join(rows)
        + "</pre></main></body></html>\n"
    )


def _patterns(categories: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    active = [item for item in categories.values() if item.get("id") and item.get("id") != "_retired"]
    active.sort(key=lambda item: (int(item.get("number") or 999), str(item.get("name", ""))))
    result = []
    for number, item in enumerate(active, 1):
        result.append({
            "id": item["id"], "name": item.get("name") or item.get("label") or item["id"],
            "label": item.get("label") or item.get("name") or item["id"],
            "definition": item.get("definition") or item.get("description") or "",
            "description": item.get("description") or item.get("definition") or "",
            "aliases": item.get("aliases") or [], "number": number,
        })
    return result


def _compile_formalization(
    root: Path,
    categories: dict[str, dict[str, Any]],
    records: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Load presentation-only formalization metadata and derive live progress.

    The file deliberately lives outside ``datasets/``: it describes a draft
    migration view and must not become a second Ground Truth source.
    """
    path = root / "misc" / "dataset-workbench" / "formalization.json"
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid formalization metadata: {exc}") from exc
    if not isinstance(document, dict) or document.get("schemaVersion") != 1:
        raise ValueError("formalization metadata must use schemaVersion 1")
    majors = document.get("majorPatterns")
    if not isinstance(majors, list) or not majors:
        raise ValueError("formalization metadata must define majorPatterns")
    formalization_version = document.get("formalizationVersion")
    if formalization_version is not None and not isinstance(formalization_version, str):
        raise ValueError("formalizationVersion must be a string")
    essence_definition = document.get("essenceDefinition")
    if essence_definition is not None and (
        not isinstance(essence_definition, str) or not essence_definition.strip()
    ):
        raise ValueError("formalization essenceDefinition must be a non-empty string")

    known_category_ids = set(categories)
    known_case_ids = set(records)
    major_ids: set[str] = set()
    all_source_ids: set[str] = set()
    all_candidate_ids: set[str] = set()
    all_reviewed_ids: set[str] = set()
    compiled_majors: list[dict[str, Any]] = []

    def category_summary(category_id: str) -> dict[str, Any]:
        category = categories[category_id]
        count = sum(category_id in (row.get("pattern_ids") or []) for row in records.values())
        return {
            "id": category_id,
            "name": category.get("name") or category.get("label") or category_id,
            "label": category.get("label") or category.get("name") or category_id,
            "caseCount": count,
        }

    for major in majors:
        if not isinstance(major, dict) or not isinstance(major.get("id"), str):
            raise ValueError("each formalization major pattern needs an id")
        major_id = major["id"]
        if major_id in major_ids:
            raise ValueError(f"duplicate formalization major pattern id: {major_id}")
        major_ids.add(major_id)
        minors = major.get("minorPatterns")
        if not isinstance(minors, list) or len(minors) < 2:
            raise ValueError(f"formalization major pattern {major_id} needs at least two minor patterns")
        if formalization_version in {"0.2", "0.3", "0.4"}:
            if not isinstance(major.get("formula"), str) or not major["formula"].strip():
                raise ValueError(f"formalization major pattern {major_id} needs a semantic formula")
            witness_model = major.get("witnessModel")
            witness_sets = witness_model.get("sets") if isinstance(witness_model, dict) else None
            if not isinstance(witness_sets, list) or len(witness_sets) != 2:
                raise ValueError(f"formalization major pattern {major_id} needs exactly two witness sets")
            if any(
                not isinstance(item, dict)
                or not isinstance(item.get("symbol"), str)
                or not isinstance(item.get("formula"), str)
                for item in witness_sets
            ):
                raise ValueError(f"formalization major pattern {major_id} has an invalid witness set")
        if formalization_version == "0.4":
            for field in ("plainDefinition", "eventDefinition", "expandedFormula"):
                if not isinstance(major.get(field), str) or not major[field].strip():
                    raise ValueError(f"formalization major pattern {major_id} needs {field}")
            for field in ("symbols", "expandedSymbols"):
                values = major.get(field)
                if not isinstance(values, list) or not values or any(
                    not isinstance(item, dict)
                    or not isinstance(item.get("symbol"), str)
                    or not isinstance(item.get("meaning"), str)
                    for item in values
                ):
                    raise ValueError(f"formalization major pattern {major_id} has invalid {field}")
            if not isinstance(witness_model.get("formula"), str) or not witness_model["formula"].strip():
                raise ValueError(f"formalization major pattern {major_id} needs a witness formula")
            if not isinstance(witness_model.get("partitionFormula"), str) or not witness_model["partitionFormula"].strip():
                raise ValueError(f"formalization major pattern {major_id} needs a witness partition formula")
            witness_symbols = witness_model.get("symbols")
            if not isinstance(witness_symbols, list) or not witness_symbols or any(
                not isinstance(item, dict)
                or not isinstance(item.get("symbol"), str)
                or not isinstance(item.get("meaning"), str)
                for item in witness_symbols
            ):
                raise ValueError(f"formalization major pattern {major_id} has invalid witness symbols")
        if formalization_version == "0.2":
            detector = major.get("detector")
            if not isinstance(detector, dict) or not isinstance(detector.get("formula"), str):
                raise ValueError(f"formalization major pattern {major_id} needs a detector formula")

        source_ids: list[str] = []
        minor_ids: set[str] = set()
        compiled_minors: list[dict[str, Any]] = []
        for minor in minors:
            if not isinstance(minor, dict) or not isinstance(minor.get("id"), str):
                raise ValueError(f"formalization major pattern {major_id} has a minor pattern without id")
            minor_id = minor["id"]
            if minor_id in minor_ids:
                raise ValueError(f"duplicate minor pattern id in {major_id}: {minor_id}")
            minor_ids.add(minor_id)
            if formalization_version in {"0.2", "0.3", "0.4"} and (
                not isinstance(minor.get("formula"), str)
                or not isinstance(minor.get("witnessFormula"), str)
            ):
                raise ValueError(f"formalization minor pattern {minor_id} needs finding and witness formulas")
            minor_sources = minor.get("sourceCategoryIds")
            if not isinstance(minor_sources, list) or not minor_sources:
                raise ValueError(f"formalization minor pattern {minor_id} needs sourceCategoryIds")
            unknown_sources = set(minor_sources) - known_category_ids
            if unknown_sources:
                raise ValueError(f"formalization minor pattern {minor_id} references unknown categories: {sorted(unknown_sources)}")
            duplicate_sources = set(minor_sources) & set(source_ids)
            if duplicate_sources:
                raise ValueError(
                    f"minor patterns in {major_id} must not share source categories: {sorted(duplicate_sources)}"
                )
            source_ids.extend(minor_sources)
            compiled_minors.append({
                **minor,
                "sourceCategories": [category_summary(category_id) for category_id in minor_sources],
            })

        related_ids = major.get("relatedCategoryIds") or []
        if not isinstance(related_ids, list):
            raise ValueError(f"formalization major pattern {major_id} relatedCategoryIds must be a list")
        unknown_related = set(related_ids) - known_category_ids
        if unknown_related:
            raise ValueError(f"formalization major pattern {major_id} references unknown related categories: {sorted(unknown_related)}")

        candidate_ids = {
            case_id for case_id, row in records.items()
            if set(row.get("pattern_ids") or []) & set(source_ids)
        }
        reviewed_ids = major.get("reviewedCaseIds") or []
        if not isinstance(reviewed_ids, list):
            raise ValueError(f"formalization major pattern {major_id} reviewedCaseIds must be a list")
        unknown_reviewed = set(reviewed_ids) - known_case_ids
        if unknown_reviewed:
            raise ValueError(f"formalization major pattern {major_id} references unknown reviewed cases: {sorted(unknown_reviewed)}")
        outside_candidates = set(reviewed_ids) - candidate_ids
        if outside_candidates:
            raise ValueError(f"reviewed cases in {major_id} are outside its mapped candidates: {sorted(outside_candidates)}")

        all_source_ids.update(source_ids)
        all_candidate_ids.update(candidate_ids)
        all_reviewed_ids.update(reviewed_ids)
        compiled_majors.append({
            **major,
            "minorPatterns": compiled_minors,
            "relatedCategories": [category_summary(category_id) for category_id in related_ids],
            "candidateCaseCount": len(candidate_ids),
            "mappedMembershipCount": sum(
                category_id in (row.get("pattern_ids") or [])
                for row in records.values()
                for category_id in source_ids
            ),
            "reviewedCaseCount": len(reviewed_ids),
        })

    return {
        **document,
        "majorPatterns": compiled_majors,
        "stats": {
            "majorPatternCount": len(compiled_majors),
            "mappedCategoryCount": len(all_source_ids),
            "totalCategoryCount": len(categories),
            "candidateCaseCount": len(all_candidate_ids),
            "reviewedCaseCount": len(all_reviewed_ids),
        },
    }


def _case_path(root: Path, row: dict[str, Any], metadata: dict[str, Any], field: str, fallback: str) -> Path:
    rel = row.get(field) or metadata.get(fallback)
    if not isinstance(rel, str):
        raise ValueError(f"case {row.get('case_id')} missing {field}")
    path = (root / rel).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"case path escapes repository: {rel}")
    return path


def _registered_sources(root: Path, case_id: str, row: dict[str, Any], metadata: dict[str, Any], dist: Path) -> tuple[list[dict[str, Any]], dict[tuple[str, int, int], dict[str, Any]], dict[str, bytes], dict[str, dict[str, Any]]]:
    by_path: dict[str, dict[str, Any]] = {}
    raw_by_digest: dict[str, bytes] = {}
    metadata_sources = metadata.get("sources") or []
    metadata_by_digest = {entry.get("sha256"): entry for entry in metadata_sources if isinstance(entry, dict)}
    for item in row.get("source_files", []) or []:
        path = item.get("path")
        if not isinstance(path, str):
            continue
        source_path = (root / path).resolve()
        if not source_path.is_relative_to(root.resolve()) or not source_path.is_file():
            raise ValueError(f"registered source file missing or escapes repository: {path}")
        raw = source_path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        expected = item.get("sha256")
        if expected and digest != expected:
            raise ValueError(f"registered source hash mismatch: {path}")
        rel_source = source_path.relative_to(root.resolve()).as_posix()
        info = {**item, "path": rel_source, "sha256": digest, "text": raw.decode("utf-8", errors="replace")}
        by_path[rel_source] = info
        raw_by_digest[digest] = raw
        source_dir = dist / "sources"
        source_dir.mkdir(parents=True, exist_ok=True)
        (source_dir / f"{digest}.sol").write_bytes(raw)
        source_record = metadata_by_digest.get(digest, {})
        source_label = _provenance_label(source_record.get("source_provenance"))
        (source_dir / f"{digest}.html").write_text(_source_html(rel_source, raw, digest, source_label), encoding="utf-8")

    snippets_by_range: dict[tuple[str, int, int], dict[str, Any]] = {}
    for item in row.get("snippets", []) or []:
        source_path = item.get("source_path")
        start, end = _int_or_none(item.get("start")), _int_or_none(item.get("end"))
        if isinstance(source_path, str) and start is not None and end is not None:
            snippets_by_range[(source_path, start, end)] = item

    sources: list[dict[str, Any]] = []
    for path, info in by_path.items():
        case_source = metadata_by_digest.get(info["sha256"], {})
        rel_case_source = case_source.get("path")
        # Metadata paths are relative to description/index.html (normally ../buggy/<file>).
        url = f'sources/{info["sha256"]}.html'
        display_path = Path(path).name
        snippets = [
            {"source_path": path, "start": a, "end": b, "sha256": info["sha256"]}
            for (candidate_path, a, b), _entry in snippets_by_range.items()
            if candidate_path == path
        ]
        sources.append({
            "file": display_path, "path": path, "casePath": rel_case_source or path, "url": url,
            "local": True, "kind": "code", "detail": _provenance_label(case_source.get("source_provenance")),
            "sha256": info["sha256"], "sourceOrigin": case_source.get("source_origin"),
            "sourceProvenance": case_source.get("source_provenance"), "sourceFlags": case_source.get("source_flags") or [],
            "registeredSnippets": snippets,
        })
    return sources, snippets_by_range, raw_by_digest, by_path


def _snippet_sources(
    case_id: str, parser: _DetailParser, row: dict[str, Any], source_infos: list[dict[str, Any]],
    snippets_by_range: dict[tuple[str, int, int], dict[str, Any]], registered_files: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    row_snippets = row.get("snippets", []) or []
    for index, raw in enumerate(parser.snippets):
        snippet = {key: value for key, value in raw.items() if not key.startswith("_")}
        registered = row_snippets[index] if index < len(row_snippets) else None
        # Older/minimal semantic snippets may expose a displayed range wider
        # than the exact reviewed input range. In that case use only the
        # manifest's registered range; the visible line must still match it.
        if not raw.get("_has_legacy_json") and isinstance(registered, dict):
            snippet["start"] = registered.get("start")
            snippet["end"] = registered.get("end")
        start = _int_or_none(snippet.get("start"))
        end = _int_or_none(snippet.get("end"))
        file = str(snippet.get("file") or "")
        source_path = registered.get("source_path") if isinstance(registered, dict) else None
        if not isinstance(source_path, str) or source_path not in registered_files:
            raise ValueError(f"snippet {index} for {case_id} has no exact registered source path: {file}:{start}-{end}")
        if start is None or end is None:
            raise ValueError(f"snippet {index} for {case_id} has no valid line range: {file}:{start}-{end}")
        range_record = snippets_by_range.get((source_path, start, end))
        if range_record is None:
            raise ValueError(f"snippet {index} for {case_id} is not registered at its exact source range: {source_path}:{start}-{end}")
        info = registered_files[source_path]
        expected_digest = registered.get("sha256") if isinstance(registered, dict) else None
        if expected_digest and expected_digest != info["sha256"]:
            raise ValueError(f"snippet SHA-256 does not match registered source for {case_id}: {source_path}")
        lines: list[str] = raw.get("_lines", [])
        full_lines = info["text"].splitlines()
        if not (1 <= start <= end <= len(full_lines)):
            raise ValueError(f"snippet range outside registered source for {case_id}: {file}:{start}-{end}")
        expected_lines = full_lines[start - 1:end]
        if raw.get("_has_legacy_json") and lines != expected_lines:
            raise ValueError(f"canonical snippet display differs from exact registered source for {case_id}: {file}:{start}-{end}")
        lines = expected_lines
        snippet["source"] = f'sources/{info["sha256"]}.html'
        snippet["sourceSha256"] = info["sha256"]
        snippet["sourcePath"] = source_path
        provenance = (registered or {}).get("provenance") or "dataset"
        snippet["provenance"] = provenance
        case_source = next((source for source in source_infos if source["path"] == source_path), {})
        if provenance == "reconstructed":
            snippet["provenanceLabel"] = snippet.get("provenanceLabel") or "还原代码 · 非原始实现"
        else:
            snippet["provenanceLabel"] = _provenance_label(provenance)
        snippet["lines"] = lines
        snippet["notes"] = snippet.get("notes") or []
        result.append(snippet)
    return result


def _supplemental_html(case_id: str, detail_html: str, parser: _DetailParser) -> str:
    # The parser captures only sections that have no dedicated legacy renderer.
    # Include additional generic detail-field sections, but not classification
    # (rendered from the current manifest/category decision) or source-snippets
    # (rendered interactively from the rehydrated snippet objects).
    fragments = list(parser.supplemental_blocks)
    for match in re.finditer(r'<section\b(?=[^>]*data-record-type="detail-field")[\s\S]*?</section>', detail_html):
        block = match.group(0)
        field_match = re.search(r'data-field="([^"]+)"', block[:500])
        field = field_match.group(1) if field_match else ""
        if field not in DETAIL_FIELDS:
            fragments.append(block)
    return "\n".join(_rebase_fragment_links(fragment, case_id) for fragment in fragments)


def _case_identity(metadata: dict[str, Any], row: dict[str, Any]) -> tuple[str, str, str, str]:
    case_id = str(row.get("case_id") or metadata.get("case_id"))
    raw_rows = _raw_rows(metadata)
    project = metadata.get("project") or _first_value(raw_rows, ("Project", "Protocol", "Name", "Target"))
    if not project:
        identity = _source_record_map(metadata).get("identity") or {}
        project = identity.get("project") or identity.get("protocol")
    if not project:
        address = _first_value(raw_rows, ("address", "Address", "Contract", "Contract Address"))
        project = str(address or case_id)
    project = str(project)
    if case_id in {"wallet-v1", "liquidx-v1"}:
        project = {"wallet-v1": "Wallet", "liquidx-v1": "LiquidX"}[case_id]
    identity = _source_record_map(metadata).get("identity") or {}
    ref = row.get("ref") or identity.get("finding") or _first_value(raw_rows, ("ref", "gtRef", "Findings Number", "No."))
    if ref is None:
        ref = case_id
    title = str(metadata.get("title") or f"{project} {ref}")
    audit = str(row.get("audit") or "/".join(str(metadata.get("audit") or "").split("/")[-2:]))
    return case_id, project, str(ref), title


def _latest_date(parser: _DetailParser, html_text: str) -> str | None:
    dates = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"', html_text)
    dates += re.findall(r'"date"\s*:\s*"(\d{4}-\d{2}-\d{2})"', html_text)
    return max(dates) if dates else None


def compile_atlas(root: Path, dist: Path, manifest: dict[str, Any], categories: dict[str, dict[str, Any]], records: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compile v2 records for the restored Atlas frontend.

    ``records`` is the ``case_id -> manifest row`` mapping returned by
    ``workbench.load_state()``. The ``dist/cases/<id>/`` mirror must already
    contain each case's canonical ``description/`` and ``buggy/`` resources.
    """
    root, dist = root.resolve(), dist.resolve()
    category_by_id = {item.get("id"): item for item in categories.values() if item.get("id")}
    patterns = _patterns(categories)
    pattern_summaries = {
        pattern["id"]: {
            case_id: (item.get("cases") or {}).get(case_id, {}).get("summary", "")
            for case_id in records
        }
        for pattern, item in ((p, category_by_id[p["id"]]) for p in patterns)
    }
    manifest_rows = manifest.get("cases", [])
    if isinstance(manifest_rows, dict):
        ordered_ids = list(manifest_rows)
    else:
        ordered_ids = [row.get("case_id") for row in manifest_rows]
    ordered_ids = [case_id for case_id in ordered_ids if case_id in records]
    if not ordered_ids:
        ordered_ids = list(records)

    cases: list[dict[str, Any]] = []
    entries: list[dict[str, Any]] = []
    updated_dates: list[str] = []
    source_hashes: dict[str, bytes] = {}
    status_counts: Counter[str] = Counter()

    for order, case_id in enumerate(ordered_ids):
        row = records[case_id]
        metadata_rel = row.get("case_json") or row.get("metadata_path") or row.get("directory", "") + "/description/case.json"
        metadata = _read_json(root, metadata_rel)
        case_dir_rel = row.get("directory")
        if isinstance(case_dir_rel, str):
            case_dir = (root / case_dir_rel).resolve()
        else:
            case_dir = (root / metadata_rel).resolve().parent.parent
        if not case_dir.is_relative_to(root):
            raise ValueError(f"case directory escapes repository: {case_dir_rel or metadata_rel}")
        try:
            metadata = case_metadata.expand_metadata(metadata, case_dir, manifest_row=row)
        except (OSError, ValueError, TypeError) as exc:
            raise ValueError(f"case {case_id} metadata detail invalid: {exc}") from exc
        detail_path = _case_path(root, row, metadata, "description_html", "") if row.get("description_html") else _case_path(root, row, metadata, "detail_path", "")
        detail_text = detail_path.read_text(encoding="utf-8")
        parser = _attr_fragments(detail_text)
        case_id, project, ref, title = _case_identity(metadata, row)
        status = row.get("status") or "unclassified"
        pattern_ids = row.get("pattern_ids") or []
        if status not in {"classified", "difficult", "excluded", "unclassified"}:
            raise ValueError(f"invalid classification status for {case_id}: {status}")
        status_counts[status] += 1
        ground_truth = row.get("ground_truth") or {}
        summary = str(ground_truth.get("summary") or parser.short_description or title)
        reason = str(ground_truth.get("reason") or "")
        per_pattern = {pid: pattern_summaries.get(pid, {}).get(case_id, "") for pid in pattern_ids}
        classification = {
            "status": status,
            "patternIds": list(pattern_ids),
            "summary": summary,
            "reason": reason,
            "patternSummaries": per_pattern,
        }

        source_links, snippets_by_range, case_source_bytes, registered_files = _registered_sources(root, case_id, row, metadata, dist)
        for digest, raw in case_source_bytes.items():
            prior = source_hashes.get(digest)
            if prior is not None and prior != raw:
                raise ValueError(f"SHA-256 collision for source {digest}")
            source_hashes[digest] = raw
        snippets = _snippet_sources(case_id, parser, row, source_links, snippets_by_range, registered_files)

        primary = parser.primary_sources
        if not primary:
            url = metadata.get("source_url") or _first_value(_raw_rows(metadata), ("DefiHacks", "Link", "URL", "Report", "Source"))
            if url:
                primary = [{"label": f"{project} · {ref} 原始来源", "url": str(url), "detail": "原始报告或事件资料"}]
        sources = [
            {"kind": "primary", "label": str(item.get("label") or item.get("url") or "原始来源"),
             "url": str(item.get("url") or ""), "detail": str(item.get("detail") or item.get("finding") or "")}
            for item in primary if item.get("url")
        ] + source_links
        source_type = _source_type(str(metadata.get("dataset") or row.get("dataset") or ""), metadata)
        source_records = _source_record_map(metadata)
        identity = source_records.get("identity") or {}
        verified_contract = identity.get("verifiedContract") or metadata.get("verifiedContract")
        raw_rows = _raw_rows(metadata)
        function = identity.get("functionDisplay") or _first_value(raw_rows, ("Function", "Function Name", "FunctionName", "function")) or ""
        address = None
        if isinstance(verified_contract, dict):
            address = verified_contract.get("address") or verified_contract.get("verifiedAddress")
        address = address or _first_value(raw_rows, ("address", "Address", "Contract Address", "contract")) or ""
        candidate_keys = list(source_records.get("candidateKeys") or [])
        candidate_keys.extend(
            entry.get("key") for entry in source_records.get("catalog_entries", []) or []
            if isinstance(entry, dict) and entry.get("key")
        )
        candidate_keys = list(dict.fromkeys(candidate_keys))

        detail = dict(parser.detail)
        detail.setdefault("background", [])
        detail.setdefault("roles", [])
        detail.setdefault("description", [])
        detail.setdefault("steps", [])
        detail.setdefault("fix", [])
        detail["primarySources"] = primary
        short_description = parser.short_description or summary
        supplemental = _supplemental_html(case_id, detail_text, parser)
        case = {
            "id": case_id,
            "caseId": case_id,
            "title": title,
            "displayProject": project,
            "displayRef": re.sub(r"^([HM])-?(\d+)$", lambda match: f"{match[1]}-{int(match[2]):02d}", ref),
            "project": project,
            "audit": metadata.get("audit") or row.get("audit") or "",
            "ref": ref,
            "severity": metadata.get("severity") or row.get("severity") or "—",
            "sourceType": source_type,
            "dataset": metadata.get("dataset") or row.get("dataset"),
            "sourceUrl": metadata.get("source_url"),
            "shortDescription": short_description,
            "classification": classification,
            "classificationStatus": status,
            "patternIds": list(pattern_ids),
            "patternSummaries": per_pattern,
            "detail": detail,
            "snippets": snippets,
            "sources": sources,
            "supplementalHtml": supplemental,
            "supplementalBase": "",
            "verifiedContract": verified_contract,
            "verifiedAddress": address,
            "functionDisplay": identity.get("functionDisplay") or function,
            "candidateKeys": candidate_keys,
            "order": order,
        }
        cases.append(case)

        entries.append({
            "id": case_id,
            "caseId": case_id,
            "url": f"cases/{case_id}.html",
            "title": title,
            "project": project,
            "audit": case["audit"],
            "ref": ref,
            "function": str(function),
            "verifiedAddress": str(address),
            "severity": case["severity"],
            "sourceType": source_type,
            "dataset": case["dataset"],
            "classificationStatus": status,
            "patternIds": list(pattern_ids),
            "candidateKeys": candidate_keys,
            "summary": summary,
            "reportReason": reason,
            "reportStatus": "complete",
            "batchId": "",
            "order": order,
        })
        latest = _latest_date(parser, detail_text)
        if latest:
            updated_dates.append(latest)

    if status_counts.get("classified", 0) != int(manifest.get("counts", {}).get("test_cases", status_counts.get("classified", 0))):
        # Tiny temporary fixtures may intentionally omit `counts`.
        if manifest.get("counts", {}).get("test_cases") is not None:
            raise ValueError(f"classified count mismatch: {status_counts}")
    if len(cases) != len(records):
        raise ValueError(f"compiled {len(cases)} records from {len(records)} manifest rows")

    return {
        "cases": cases,
        "catalog": [],
        "patterns": patterns,
        "formalization": _compile_formalization(root, categories, records),
        "updatedAt": max(updated_dates) if updated_dates else "",
        "preparedReports": [],
        "reports": [],
        "reportBatches": [],
        "entries": entries,
    }

