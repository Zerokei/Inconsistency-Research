"""Validate and register researched fixed versions without changing detection inputs."""

from __future__ import annotations

import hashlib
import base64
import binascii
import html
import json
import re
import copy
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

try:
    import case_metadata
except ModuleNotFoundError:  # Imported directly by the test suite.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import case_metadata


STATUSES = {"verified", "candidate_unverified", "not_found", "unavailable"}
LABELS = {"verified": "已核验修复", "candidate_unverified": "候选待核验", "not_found": "未找到公开修复", "unavailable": "来源不可获取"}
START = "<!-- fixed-version:start -->"
END = "<!-- fixed-version:end -->"

# Schema v2 is deliberately a source manifest only. Keep its accepted fields
# small so review notes cannot quietly become part of a dataset case.
V2_TOP_LEVEL_FIELDS = {"schema_version", "status", "case_id", "references", "versions", "files"}
V2_VERSION_FIELDS = {
    "repository", "commit", "pr_url", "chain", "address", "block_number",
    "package", "version", "resolved_url", "sha1", "integrity",
    "archive_sha256", "sha256", "creation_transaction", "deployment_transaction",
    "codehash", "implementation", "proxy", "upgrade_transaction",
    "proxy_implementation_window", "contract",
    "sourcify_verified_at", "source_verification", "source_relationship",
}
V2_FILE_FIELDS = {
    "path", "upstream_path", "source_url", "sha256", "line_count",
    "source_version", "source_package", "repository_historical_path", "repository",
    "commit", "git_blob_sha", "source_unit_path", "upstream_sha256",
    "byte_transform", "source_relationship",
}
V2_CHAIN_ID_FIELDS = {"chain", "address", "block_number"}
V2_PACKAGE_ID_FIELDS = {"package", "version", "resolved_url", "sha1", "integrity"}


def file_records(wb: Any, case_dir: Path, fixed: dict) -> list[dict]:
    return [
        {**item, "path": wb.rel((case_dir / "description" / item["path"]).resolve())}
        for item in fixed.get("files", [])
    ]


def _metadata_storage_version(manifest: dict, metadata: dict) -> int | None:
    """Return the envelope version and reject mutation through a reverted layout."""
    version = metadata.get("metadata_schema_version")
    layout = manifest.get("metadata_layout")
    if isinstance(layout, dict) and "schema_version" in layout:
        expected = layout["schema_version"]
        if version != expected:
            raise ValueError(
                f"metadata layout 已登记为 v{expected}，case.json 当前版本为 {version!r}"
            )
    if version is None:
        return None
    supported = getattr(case_metadata, "SUPPORTED_VERSIONS", {case_metadata.STORAGE_VERSION})
    if type(version) is not int or version not in supported:
        # Validate the envelope here rather than accidentally treating a newer
        # or malformed compact record as legacy inline metadata.
        case_metadata.detail_paths(metadata)
    case_metadata.detail_paths(metadata)
    return version


def _registered_chain_version(version: Any, versions: list[dict]) -> bool:
    """Check that a source's chain identity exactly matches a registered version."""
    if not isinstance(version, dict):
        return False
    chain = version.get("chain")
    address = version.get("address")
    block_number = version.get("block_number")
    if type(chain) is not int or type(block_number) is not int or block_number < 0:
        return False
    if not isinstance(address, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
        return False
    return any(
        isinstance(registered, dict)
        and type(registered.get("chain")) is int
        and registered.get("chain") == chain
        and isinstance(registered.get("address"), str)
        and registered["address"].lower() == address.lower()
        and type(registered.get("block_number")) is int
        and registered.get("block_number") == block_number
        for registered in versions
    )


def _sourcify_url_matches(source_url: Any, version: dict) -> bool:
    """Require the canonical Sourcify v2 chain/address endpoint, not a URL substring."""
    parsed = urlsplit(str(source_url or ""))
    if parsed.scheme != "https" or parsed.hostname != "sourcify.dev":
        return False
    if any(key.lower() == "commit" for key, _ in parse_qsl(parsed.query, keep_blank_values=True)):
        return False
    expected_path = f"/server/v2/contract/{version['chain']}/{version['address']}"
    return parsed.path.rstrip("/").lower() == expected_path.lower()


def _registered_package_version(version: Any, versions: list[dict]) -> bool:
    """Bind npm source files to one exact, integrity-pinned registry archive."""
    if not isinstance(version, dict):
        return False
    package, release = version.get("package"), version.get("version")
    if not isinstance(package, str) or not re.fullmatch(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*", package):
        return False
    numeric = r"(?:0|[1-9][0-9]*)"
    prerelease = rf"(?:{numeric}|[0-9]*[A-Za-z-][A-Za-z0-9-]*)"
    semver = rf"{numeric}\.{numeric}\.{numeric}(?:-{prerelease}(?:\.{prerelease})*)?(?:\+[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?"
    if not isinstance(release, str) or not re.fullmatch(semver, release):
        return False
    if not re.fullmatch(r"[0-9a-f]{40}", str(version.get("sha1", ""))):
        return False
    expected = f"/{package}/-/{package.rsplit('/', 1)[-1]}-{release}.tgz"
    canonical_urls = {
        f"https://{host}{expected}{fragment}"
        for host in ("registry.npmjs.org", "registry.yarnpkg.com")
        for fragment in ("", "#" + version["sha1"])
    }
    if not isinstance(version.get("resolved_url"), str) or version["resolved_url"] not in canonical_urls:
        return False
    integrity = version.get("integrity")
    if not isinstance(integrity, str) or not integrity.startswith("sha512-"):
        return False
    try:
        if len(base64.b64decode(integrity[7:], validate=True)) != 64:
            return False
    except (binascii.Error, ValueError):
        return False
    identity = ("package", "version", "resolved_url", "sha1", "integrity")
    return any(
        isinstance(registered, dict)
        and all(registered.get(key) == version.get(key) for key in identity)
        for registered in versions
    )


def validate(
    wb: Any,
    row: dict,
    metadata: dict,
    *,
    registered: bool = True,
    allow_excluded: bool = False,
) -> list[str]:
    fixed = metadata.get("fixed_version")
    if isinstance(fixed, str):
        try:
            metadata = case_metadata.expand_metadata(
                metadata, wb.case_directory(row), manifest_row=row if registered else None
            )
        except (OSError, ValueError, TypeError) as exc:
            return ["无法读取 metadata 详情：" + str(exc)]
        fixed = metadata.get("fixed_version")
    if fixed is None:
        return []
    if isinstance(fixed, dict) and fixed.get("schema_version") == 2:
        return _validate_source_manifest_v2(wb, row, fixed, registered=registered)
    errors: list[str] = []
    case_dir = wb.case_directory(row)
    if not allow_excluded and case_dir.parent.resolve() != (wb.DATA / "test_cases").resolve():
        errors.append("fixed 搜集只允许测试案例")
    if not isinstance(fixed, dict):
        return errors + ["fixed_version 必须为对象"]
    required = {"schema_version", "status", "checked_at", "case_id", "finding", "summary", "sources_reviewed", "search_log", "references", "versions", "files", "verification"}
    errors.extend("fixed_version 缺少 " + key for key in sorted(required - fixed.keys()))
    status = fixed.get("status")
    if fixed.get("schema_version") != 1 or status not in STATUSES:
        errors.append("fixed_version schema/status 无效")
    if fixed.get("case_id") != row["case_id"]:
        errors.append("fixed_version case_id 不一致")
    try:
        date.fromisoformat(fixed.get("checked_at", ""))
    except (ValueError, TypeError):
        errors.append("fixed_version checked_at 无效")
    for key in ("search_log", "references", "versions", "files"):
        if not isinstance(fixed.get(key), list):
            errors.append("fixed_version " + key + " 必须为数组")
    if errors:
        return errors
    if not fixed["search_log"] or not fixed["summary"]:
        errors.append("fixed 调研必须有实际搜索记录和结论")
    for reference in fixed["references"]:
        if not isinstance(reference, dict) or urlsplit(str(reference.get("url", ""))).scheme not in {"http", "https"}:
            errors.append("fixed 来源必须为 HTTP(S) 引用")
    verification = fixed.get("verification")
    if not isinstance(verification, dict) or not verification.get("method") or not isinstance(verification.get("results"), list) or not isinstance(verification.get("limitations"), list):
        errors.append("fixed 缺少核验方式、结果或限制")
    files = fixed["files"]
    commits = [v["commit"] for v in fixed["versions"] if isinstance(v, dict) and re.fullmatch(r"[0-9a-fA-F]{40}", str(v.get("commit", "")))]
    admission = fixed.get("test_admission")
    if "test_admission" in fixed:
        if not isinstance(admission, dict):
            errors.append("test_admission 必须为对象")
        else:
            if admission.get("included") is not True:
                errors.append("test_admission.included 只能为 true")
            if admission.get("expected_label") != "TN":
                errors.append("test_admission.expected_label 必须为 TN")
            if admission.get("decision_by") != "user":
                errors.append("test_admission.decision_by 必须为 user")
            decided_at = admission.get("decided_at")
            try:
                if not isinstance(decided_at, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", decided_at):
                    raise ValueError
                date.fromisoformat(decided_at)
            except ValueError:
                errors.append("test_admission.decided_at 必须为有效 YYYY-MM-DD 日期")
            if status != "verified" or not files:
                errors.append("test_admission 仅适用于有源码文件的 verified fixed")
            authorization_review = fixed.get("authorization_review")
            assumptions = authorization_review.get("assumptions") if isinstance(authorization_review, dict) else None
            if (not isinstance(authorization_review, dict)
                    or authorization_review.get("tn_eligibility") != "eligible_with_assumptions"
                    or not isinstance(assumptions, list)
                    or not assumptions
                    or any(not isinstance(item, str) or not item.strip() for item in assumptions)):
                errors.append("test_admission 要求 eligible_with_assumptions 且 assumptions 非空")
    if status == "verified":
        if not files or not fixed["references"] or not fixed["versions"]:
            errors.append("verified 必须有实际文件、来源和版本")
        if not any(
            isinstance(v, dict) and (
                re.fullmatch(r"[0-9a-fA-F]{40}", str(v.get("commit", "")))
                or (v.get("chain") and v.get("address") and isinstance(v.get("block_number"), int))
            ) for v in fixed["versions"]
        ):
            errors.append("verified 必须锁定完整 commit 或链上地址及区块")
    elif files:
        errors.append("未核验状态不能登记 fixed 文件")
    actual = {p.resolve() for p in (case_dir / "fixed").rglob("*") if p.is_file() and p.name != ".gitkeep"}
    listed: set[Path] = set()
    for item in files:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            errors.append("fixed 文件条目必须包含 path")
            continue
        path = (case_dir / "description" / item["path"]).resolve()
        try:
            path.relative_to((case_dir / "fixed").resolve())
        except ValueError:
            errors.append("fixed 文件路径越出 fixed 目录")
            continue
        if path in listed:
            errors.append("fixed 文件重复登记：" + item["path"])
        listed.add(path)
        if not path.is_file():
            errors.append("fixed 文件不存在：" + item["path"])
            continue
        if item.get("sha256") != wb.sha256(path):
            errors.append("fixed sha256 mismatch：" + item["path"])
        if item.get("line_count") != len(path.read_text(encoding="utf-8").splitlines()):
            errors.append("fixed line_count mismatch：" + item["path"])
        if urlsplit(str(item.get("source_url", ""))).scheme not in {"https", "http"} or not item.get("upstream_path"):
            errors.append("fixed 缺少原始来源 URL 或路径")
        source_version = item.get("source_version")
        source_package = item.get("source_package")
        if source_version is not None and source_package is not None:
            errors.append("fixed 来源不能同时登记链上版本与 npm 包：" + item["path"])
        elif source_package is not None:
            if not _registered_package_version(source_package, fixed["versions"]):
                errors.append("fixed npm 来源未精确匹配已登记的包版本、URL 与完整性哈希：" + item["path"])
            elif item.get("source_url") != source_package["resolved_url"]:
                errors.append("fixed npm 来源 URL 必须匹配已登记包归档：" + item["path"])
            upstream = str(item.get("upstream_path", ""))
            if upstream.startswith("/") or "\\" in upstream or ".." in upstream.split("/"):
                errors.append("fixed npm 包内来源路径越界：" + item["path"])
        elif source_version is not None:
            if not _registered_chain_version(source_version, fixed["versions"]):
                errors.append("fixed 来源链上版本未精确匹配已登记 chain/address/block：" + item["path"])
            elif not _sourcify_url_matches(item.get("source_url"), source_version):
                errors.append("fixed 链上来源 URL 必须是匹配地址的 Sourcify v2 HTTPS 路径：" + item["path"])
        elif commits:
            source_path = urlsplit(str(item.get("source_url", ""))).path.lower()
            if not any(commit.lower() in source_path for commit in commits):
                errors.append("fixed 来源 URL 未锁定已登记 commit：" + item["path"])
    if listed != actual:
        errors.append("fixed 实际文件与登记不一致")
    if status != "verified" and actual:
        errors.append("未核验状态不能保存 fixed 源码")
    if registered and not errors:
        if row.get("fixed_version_status") != status or row.get("fixed_source_files") != file_records(wb, case_dir, fixed):
            errors.append("fixed manifest 尚未同步；运行 sync-fixed")
    return errors


def _validate_source_manifest_v2(wb: Any, row: dict, fixed: dict, *, registered: bool) -> list[str]:
    """Validate the compact, source-only fixed-version schema."""
    errors: list[str] = []
    missing = V2_TOP_LEVEL_FIELDS - fixed.keys()
    extra = fixed.keys() - V2_TOP_LEVEL_FIELDS
    errors.extend("fixed_version 缺少 " + key for key in sorted(missing))
    errors.extend("fixed_version v2 禁止非来源字段：" + key for key in sorted(extra))
    if fixed.get("schema_version") != 2 or fixed.get("status") not in STATUSES:
        errors.append("fixed_version v2 schema/status 无效")
    if fixed.get("case_id") != row["case_id"]:
        errors.append("fixed_version case_id 不一致")
    for key in ("references", "versions", "files"):
        if not isinstance(fixed.get(key), list):
            errors.append("fixed_version " + key + " 必须为数组")
    if errors:
        return errors

    for reference in fixed["references"]:
        if not isinstance(reference, dict):
            errors.append("fixed v2 引用必须为对象")
            continue
        unknown = reference.keys() - {"url", "title"}
        if unknown:
            errors.append("fixed v2 引用只允许 url/title 字段")
        if "title" in reference and not isinstance(reference["title"], str):
            errors.append("fixed v2 引用 title 必须为字符串")
        parsed = urlsplit(str(reference.get("url", "")))
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            errors.append("fixed 来源必须为 HTTP(S) 引用")

    for version in fixed["versions"]:
        if not isinstance(version, dict):
            errors.append("fixed v2 版本身份必须为对象")
            continue
        unknown = version.keys() - V2_VERSION_FIELDS
        if unknown:
            errors.append("fixed v2 版本只允许来源身份字段：" + ", ".join(sorted(unknown)))
        if "source_relationship" in version and version["source_relationship"] != "reference_dependency":
            errors.append("fixed v2 source_relationship 只能为 reference_dependency")
        if "source_verification" in version and version["source_verification"] not in {"sourcify_exact_match", "sourcify_match"}:
            errors.append("fixed v2 source_verification 无效")

    files = fixed["files"]
    for item in files:
        if not isinstance(item, dict):
            errors.append("fixed 文件条目必须为对象")
            continue
        unknown = item.keys() - V2_FILE_FIELDS
        if unknown:
            errors.append("fixed v2 文件只允许来源身份字段：" + ", ".join(sorted(unknown)))
        for nested_key, allowed in (("source_version", V2_CHAIN_ID_FIELDS), ("source_package", V2_PACKAGE_ID_FIELDS)):
            nested = item.get(nested_key)
            if nested is None:
                continue
            if not isinstance(nested, dict):
                errors.append("fixed v2 " + nested_key + " 必须为来源身份对象")
            elif nested.keys() - allowed:
                errors.append("fixed v2 " + nested_key + " 含有非来源身份字段")
        if item.get("source_relationship") is not None and item["source_relationship"] != "reference_dependency":
            errors.append("fixed v2 source_relationship 只能为 reference_dependency")
        if item.get("byte_transform") is not None and item["byte_transform"] != "append_trailing_lf":
            errors.append("fixed v2 byte_transform 只能为 append_trailing_lf")

    # Reuse v1's established path, hash, line-count, npm, chain, commit and
    # manifest checks through an in-memory compatibility view. None of these
    # synthetic review-only fields are written to the v2 record.
    source_record = dict(fixed)
    source_record.update({
        "schema_version": 1,
        "checked_at": "2000-01-01",
        "finding": "source-only",
        "summary": "source-only",
        "sources_reviewed": 0,
        "search_log": [{"query": "source-only", "url": "https://example.invalid/", "outcome": "source-only"}],
        "verification": {"method": "source-only", "results": [], "limitations": []},
        "references": [
            {"url": ref.get("url", ""), "title": ref.get("title", ""), "supports": ""}
            for ref in fixed["references"] if isinstance(ref, dict)
        ],
    })
    # Source-only v2 records remain provenance when a case leaves the active
    # authorization GT. Keeping them does not make an excluded case a clean
    # negative; the manifest retains fixed_are_clean_negatives=false.
    errors.extend(validate(
        wb,
        row,
        {"fixed_version": source_record},
        registered=registered,
        allow_excluded=True,
    ))
    return errors


def render(fixed: dict) -> str:
    esc = lambda value: html.escape(str(value), quote=True)
    if fixed.get("schema_version") == 2:
        chunks = [
            START,
            '<section id="fixed-version" data-record-type="detail-field" data-field="fixedVersion">',
            "<h2>修复代码来源</h2>",
            f'<p>{esc(LABELS[fixed["status"]])}</p>',
        ]
        for version in fixed["versions"]:
            identity = [f"{key}: {value}" for key, value in version.items() if value is not None]
            chunks.append("<p>版本身份：" + esc(" · ".join(identity)) + "</p>")
        if fixed["files"]:
            chunks.append("<ul>" + "".join(
                f'<li><a href="{esc(item["path"])}">{esc(item["upstream_path"])}</a>'
                f' · SHA-256 <code>{esc(item["sha256"])}</code></li>'
                for item in fixed["files"]
            ) + "</ul>")
        if fixed["references"]:
            chunks.append("<h3>来源</h3><ul>" + "".join(
                f'<li><a href="{esc(ref["url"])}">{esc(ref.get("title") or ref["url"])}</a></li>'
                for ref in fixed["references"]
            ) + "</ul>")
        chunks.append("</section>" + END)
        return "\n".join(chunks)
    chunks = [START, '<section id="fixed-version" data-record-type="detail-field" data-field="fixedVersion"><h2>修复版本来源与核验</h2>', f'<p>{esc(LABELS[fixed["status"]])} · {esc(fixed["checked_at"])}</p>', f'<p>{esc(fixed["summary"])}</p>']
    admission = fixed.get("test_admission")
    if isinstance(admission, dict) and admission.get("included") is True:
        chunks.append(
            '<h3>测试集准入</h3>'
            f'<p>已按用户决定纳入真阴性（TN）测试 · {esc(admission.get("decided_at", ""))}</p>'
        )
        authorization_review = fixed.get("authorization_review")
        assumptions = authorization_review.get("assumptions", []) if isinstance(authorization_review, dict) else []
        if assumptions:
            chunks.append("<p>适用前提：</p><ul>" + "".join(f"<li>{esc(item)}</li>" for item in assumptions) + "</ul>")
    for version in fixed["versions"]:
        chunks.append("<dl>" + "".join(f"<dt>{esc(key)}</dt><dd>{esc(value)}</dd>" for key, value in version.items() if value is not None) + "</dl>")
    if fixed["files"]:
        chunks.append("<ul>" + "".join(f'<li><a href="{esc(item["path"])}">{esc(item["upstream_path"])}</a> · SHA-256 <code>{esc(item["sha256"])}</code></li>' for item in fixed["files"]) + "</ul>")
    chunks.append("<h3>来源</h3><ul>" + "".join(f'<li><a href="{esc(ref["url"])}">{esc(ref.get("title", ref["url"]))}</a>：{esc(ref.get("supports", ""))}</li>' for ref in fixed["references"]) + "</ul>")
    v = fixed["verification"]
    chunks.append(f'<h3>核验与范围</h3><p>{esc(v["method"])}</p><ul>' + "".join(f"<li>{esc(line)}</li>" for line in [*v["results"], *v["limitations"]]) + "</ul>")
    chunks.append("<details><summary>调研记录</summary><ul>" + "".join(f'<li>{esc(entry.get("query", ""))} · {esc(entry.get("url", ""))}：{esc(entry.get("outcome", ""))}</li>' for entry in fixed["search_log"]) + "</ul></details></section>" + END)
    return "\n".join(chunks)


def sync(wb: Any, selected: list[str] | None = None, *, refresh_context: bool = False) -> int:
    manifest, categories, rows = wb.load_state()
    original = (wb.DATA / "manifest.json").read_bytes()
    pending: dict[Path, bytes] = {}
    if refresh_context and not selected:
        raise wb.WorkbenchError("--refresh-context 必须至少指定一个 --case")
    unknown = set(selected or []) - rows.keys()
    if unknown:
        raise wb.WorkbenchError("未知案例：" + ", ".join(sorted(unknown)))
    for case_id, row in rows.items():
        if selected and case_id not in selected:
            continue
        case_dir = wb.case_directory(row)
        metadata_path = case_dir / "description/case.json"
        compact_metadata = wb.read_json(metadata_path)
        try:
            storage_version = _metadata_storage_version(manifest, compact_metadata)
            is_compact = storage_version is not None
            if is_compact:
                # sync-fixed is the one workflow allowed to accept an edited
                # fixed-version detail file. Keep manifest checks for all other
                # referenced detail assets by relaxing only that one binding in
                # an in-memory copy of the row.
                row_for_expand = copy.deepcopy(row)
                fixed_pointer = compact_metadata.get("fixed_version")
                if isinstance(fixed_pointer, str):
                    fixed_path = (case_dir / "description" / fixed_pointer).resolve()
                    description_dir = (case_dir / "description").resolve()
                    if not fixed_path.is_relative_to(description_dir) or not fixed_path.is_file():
                        raise ValueError("fixed_version 详情路径无效")
                    fixed_asset_path = wb.rel(fixed_path)
                    fixed_asset = next((asset for asset in row_for_expand.get("assets", []) if asset.get("path") == fixed_asset_path), None)
                    if fixed_asset is None:
                        raise ValueError("fixed_version 详情未登记在 manifest assets")
                    fixed_asset["sha256"] = wb.sha256(fixed_path)
                    fixed_asset["bytes"] = fixed_path.stat().st_size
                metadata = case_metadata.expand_metadata(compact_metadata, case_dir, manifest_row=row_for_expand)
            else:
                # Legacy inline metadata remains inline. Data-layout conversion
                # belongs to the explicit metadata migration transaction.
                metadata = compact_metadata
        except (OSError, ValueError, TypeError) as exc:
            raise wb.WorkbenchError(case_id + ": 无法读取详情文件：" + str(exc)) from exc
        fixed = metadata.get("fixed_version")
        if fixed is None:
            continue
        errors = validate(wb, row, metadata, registered=False)
        if errors:
            raise wb.WorkbenchError(case_id + ": " + "; ".join(errors))

        if is_compact:
            compact, detail_files = case_metadata.split_metadata(metadata, version=storage_version)
            fixed_detail_paths = {
                wb.rel((case_dir / "description" / path).resolve()) for path in detail_files
                if path.endswith("/fixed-version.json")
            }
        else:
            compact, detail_files = metadata, {}
            fixed_detail_paths = set()
        # sync-fixed may update the fixed-version detail file. Every other
        # registered asset must still match its manifest binding exactly.
        registered_assets = {asset.get("path"): asset for asset in row.get("assets", []) if isinstance(asset, dict)}
        context_prefix = (case_dir / "description/assets/fixed").relative_to(wb.ROOT).as_posix() + "/"
        for asset_path, asset in registered_assets.items():
            if asset_path in fixed_detail_paths:
                continue
            if refresh_context and asset_path.startswith(context_prefix):
                # Explicitly selected fixed-context attachments may be removed
                # or replaced as part of a context refresh. No other assets are
                # relaxed, and the candidate scan below rebuilds these bindings.
                continue
            path = (wb.ROOT / asset_path).resolve()
            if not path.is_relative_to(wb.ROOT.resolve()) or not path.is_file():
                raise wb.WorkbenchError(case_id + ": asset 不存在或路径越界：" + str(asset_path))
            if asset.get("sha256") != wb.sha256(path) or asset.get("bytes") != path.stat().st_size:
                raise wb.WorkbenchError(case_id + ": asset sha256/bytes mismatch：" + str(asset_path))

        detail = case_dir / "description/index.html"
        content = detail.read_text(encoding="utf-8")
        section = render(fixed)
        if START in content:
            content = re.sub(re.escape(START) + r"[\s\S]*?" + re.escape(END), lambda _: section, content)
        else:
            before_outer, closing, after_outer = content.rpartition("</article>")
            if not closing:
                raise wb.WorkbenchError(case_id + ": HTML 缺少 article 结束标签")
            content = before_outer + section + "\n</article>" + after_outer
        encoded = content.encode("utf-8")
        if encoded != detail.read_bytes():
            pending[detail] = encoded
        compact_bytes = wb.json_bytes(compact)
        if is_compact:
            if compact_bytes != metadata_path.read_bytes():
                pending[metadata_path] = compact_bytes
            for relative, data in detail_files.items():
                target = (case_dir / "description" / relative).resolve()
                if not target.is_relative_to((case_dir / "description").resolve()):
                    raise wb.WorkbenchError(case_id + ": 详情路径越界：" + relative)
                if not target.is_file() or target.read_bytes() != data:
                    pending[target] = data
        for key in ("case_json_sha256", "metadata_sha256"):
            if key in row:
                row[key] = hashlib.sha256(compact_bytes).hexdigest()
        for key in ("description_sha256", "detail_sha256"):
            if key in row:
                row[key] = hashlib.sha256(encoded).hexdigest()
        row["fixed_version_status"] = fixed["status"]
        row["fixed_source_files"] = file_records(wb, case_dir, fixed)
        # Refresh only canonical metadata detail assets; preserve unrelated
        # asset bindings and their provenance fields.
        if is_compact:
            case_metadata.register_details(row, case_dir, wb.ROOT, detail_files)
        candidate_root = case_dir / "description/assets/fixed"
        for ancestor in (candidate_root, *candidate_root.parents):
            if ancestor == case_dir.parent:
                break
            if ancestor.is_symlink():
                raise wb.WorkbenchError(case_id + ": fixed context 路径不能包含符号链接：" + str(ancestor))
        candidate_prefix = candidate_root.relative_to(wb.ROOT).as_posix() + "/"
        assets = [item for item in row.get("assets", []) if not item["path"].startswith(candidate_prefix)]
        candidate_resolved = candidate_root.resolve()
        assets_root = (case_dir / "description/assets").resolve()
        if candidate_root.is_symlink() or not candidate_resolved.is_relative_to(assets_root):
            raise wb.WorkbenchError(case_id + ": fixed context 路径越界或通过符号链接重定向")
        context_paths = sorted(candidate_root.rglob("*")) if candidate_root.exists() else []
        for path in context_paths:
            if path.is_symlink():
                raise wb.WorkbenchError(case_id + ": fixed context 不允许符号链接：" + str(path))
            resolved_path = path.resolve()
            if not resolved_path.is_relative_to(candidate_resolved):
                raise wb.WorkbenchError(case_id + ": fixed context 路径越界：" + str(path))
            if path.is_file():
                assets.append({"path": wb.rel(path), "sha256": wb.sha256(path), "bytes": path.stat().st_size})
        row["assets"] = assets
    recorded = [r for r in rows.values() if r.get("fixed_version_status")]
    manifest["fixed_versions"] = {"research_completed": len(recorded), "by_status": dict(sorted(Counter(r["fixed_version_status"] for r in recorded).items())), "source_files": sum(len(r["fixed_source_files"]) for r in recorded), "fixed_are_clean_negatives": False}
    if wb.json_bytes(manifest) == original and not pending:
        return 0
    old_version = int(manifest.get("registry_version", 1))
    manifest["registry_version"] = old_version + 1
    manifest["updated_at"] = date.today().isoformat()
    manifest_snapshot = wb.SNAPSHOTS / f"manifest.v{old_version}.json"
    category_snapshot = wb.SNAPSHOTS / f"ac_categories.v{old_version}.json"
    for path, data in ((manifest_snapshot, original), (category_snapshot, wb.json_bytes(categories))):
        if path.exists() and path.read_bytes() != data:
            raise wb.WorkbenchError("拒绝覆盖不同内容的快照：" + str(path))
        if not path.exists():
            wb.atomic_write(path, data)
    for path, data in pending.items():
        wb.atomic_write(path, data)
    wb.atomic_write(wb.DATA / "manifest.json", wb.json_bytes(manifest))
    return len(recorded)
