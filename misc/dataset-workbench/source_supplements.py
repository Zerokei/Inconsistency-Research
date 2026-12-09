"""Append immutable audit sources and revise one reference in one transaction."""
from __future__ import annotations

import copy
import hashlib
import html
import json
import re
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any

import evaluation_references as refs
import case_metadata


class _TagAttributes(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tag: str | None = None
        self.attrs: dict[str, str | None] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.tag is None:
            self.tag = tag
            self.attrs = dict(attrs)


def _snippet_bounds(detail: str, basename: str) -> tuple[int, int, str, dict[str, str | None]]:
    opening_pattern = re.compile(r"<(article|section)\b[^>]*data-record-type=[\"']snippet[\"'][^>]*>",
                                 re.IGNORECASE | re.DOTALL)
    candidates = []
    for match in opening_pattern.finditer(detail):
        parser = _TagAttributes()
        parser.feed(match.group(0))
        if parser.attrs.get("data-source-file") == basename:
            candidates.append((match, parser.tag, parser.attrs))
    if len(candidates) != 1:
        raise ValueError(f"重建源码必须对应唯一 HTML snippet：{basename} (found {len(candidates)})")
    opening, tag, attrs = candidates[0]
    tokens = re.compile(rf"</?{tag}\b[^>]*>", re.IGNORECASE | re.DOTALL)
    depth, close_start, close_end = 1, None, None
    for token in tokens.finditer(detail, opening.end()):
        if token.group(0).startswith("</"):
            depth -= 1
            if depth == 0:
                close_start, close_end = token.start(), token.end()
                break
        elif not token.group(0).rstrip().endswith("/>"):
            depth += 1
    if close_start is None or close_end is None:
        raise ValueError(f"HTML snippet 缺少闭合标签：{basename}")
    return opening.start(), close_start, tag or "article", attrs | {"_open_end": str(opening.end()), "_close_end": str(close_end)}


def _render_source_snippet(tag: str, attrs: dict[str, str | None], basename: str,
                           source_path: str, source_text: str, snippet_index: int) -> str:
    stable_id = attrs.get("id")
    stable_index = attrs.get("data-snippet-index")
    if not isinstance(stable_id, str) or stable_index is None:
        raise ValueError("HTML snippet 缺少稳定 id 或 data-snippet-index")
    if stable_index != str(snippet_index):
        raise ValueError("HTML snippet index 与 manifest 登记顺序不一致")
    lines = source_text.splitlines()
    start, end = 1, len(lines)
    legacy = {"file": basename, "start": start, "end": end,
              "provenance": "reconstructed", "notes": []}
    esc = lambda value: html.escape(str(value), quote=True)
    attrs_text = (f' id="{esc(stable_id)}" data-record-type="snippet"'
                  f' data-snippet-index="{esc(stable_index)}" data-source-file="{esc(basename)}"'
                  f' data-start="{start}" data-end="{end}"'
                  f' data-legacy-json="{esc(json.dumps(legacy, ensure_ascii=False, separators=(",", ":")))}"')
    link = html.escape("../" + source_path + "#L1", quote=True)
    rendered = [f"<{tag}{attrs_text}><h3>{esc(basename)}:{start}-{end}</h3>",
                f'<a href="{link}">打开登记源码行 {start}–{end}</a>']
    for number, code in enumerate(lines, start=1):
        rendered.append(f'<span class="source-line" id="{esc(stable_id)}-L{number}">'
                        f'<span class="line-no">{number}</span>{html.escape(code, quote=False)}</span>')
    rendered.append(f"</{tag}>")
    return "\n".join(rendered)


def _replace_source_snippet(detail: str, basename: str, source_path: str,
                            source_text: str, snippet_index: int) -> str:
    """Refresh the code display without discarding nested sections or references."""
    ref_block = None
    if detail.count("<!-- evaluation-reference:start -->") == 1 and detail.count("<!-- evaluation-reference:end -->") == 1:
        ref_start = detail.index("<!-- evaluation-reference:start -->")
        ref_end = detail.index("<!-- evaluation-reference:end -->") + len("<!-- evaluation-reference:end -->")
        start, end, _, attrs = _snippet_bounds(detail, basename)
        if start <= ref_start < ref_end <= int(attrs["_close_end"]):
            ref_block = detail[ref_start:ref_end]
            detail = detail[:ref_start] + detail[ref_end:]
    start, close_start, tag, attrs = _snippet_bounds(detail, basename)
    close_end = int(attrs.pop("_close_end"))
    open_end = int(attrs.pop("_open_end"))
    if attrs.get("data-snippet-index") != str(snippet_index):
        raise ValueError("HTML snippet index 与 manifest 登记顺序不一致")
    stable_id = attrs.get("id")
    if not stable_id:
        raise ValueError("HTML snippet 缺少稳定 id")
    inside = detail[open_end:close_start]
    line_pattern = re.compile(rf'<span\b(?=[^>]*\bclass=["\'][^"\']*\bsource-line\b)[^>]*'
                              rf'\bid=["\']{re.escape(stable_id)}-L\d+["\'][^>]*>.*?</span\s*>\s*</span\s*>',
                              re.IGNORECASE | re.DOTALL)
    line_matches = list(line_pattern.finditer(inside))
    if not line_matches:
        fallback_line = re.compile(r"<li\b[^>]*data-line=[\"']\d+[\"'][^>]*>.*?</li\s*>",
                                   re.IGNORECASE | re.DOTALL)
        line_matches = list(fallback_line.finditer(inside))
    if not line_matches:
        raise ValueError("原 HTML snippet 没有可定位的源码行")
    display_end = line_matches[-1].end()
    notes_pattern = re.compile(r"(?:\s*<aside\b[^>]*data-record-type=[\"']snippet-note[\"'][^>]*>.*?</aside\s*>)*",
                               re.IGNORECASE | re.DOTALL)
    note_tail = notes_pattern.match(inside, display_end)
    if note_tail:
        display_end = note_tail.end()
    rendered = _render_source_snippet(tag, attrs, basename, source_path, source_text, snippet_index)
    tail = inside[display_end:]
    replacement = rendered + tail
    if ref_block is not None:
        # The source snippet's matching close was historically used as an outer
        # wrapper around all later sections. Keep that tail but hoist the Judge
        # block immediately after the wrapper so it survives this replacement.
        return detail[:start] + replacement + ref_block + detail[close_end:]
    return detail[:start] + replacement + detail[close_end:]


def _child(root: Path, name: str) -> Path:
    if not isinstance(name, str) or not name or "\\" in name:
        raise ValueError("路径必须是非空 POSIX 相对路径")
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or relative.as_posix() != name:
        raise ValueError("路径不可越界或使用非规范拼写")
    result = root / name
    result.resolve().relative_to(root.resolve())
    return result


def _sealed(wb: Any, run: Path) -> dict:
    seal = wb.read_json(run / "integrity.json")
    files = seal.get("files_sha256")
    if seal.get("schema_version") != 1 or not isinstance(files, dict) or not {"plan.json", "reference.json"} <= files.keys():
        raise ValueError("source supplement integrity seal 不完整")
    for name, digest in files.items():
        path = _child(run, name)
        if not path.is_file() or wb.sha256(path) != digest:
            raise ValueError("冻结输入哈希不符：" + name)
    return files


def _github_identity(repository: str, commit: str) -> tuple[str, str]:
    if isinstance(repository, str) and re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        repository = "https://github.com/" + repository
    if not isinstance(repository, str) or not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", repository) or not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("补充源码必须绑定 GitHub 仓库及完整 commit SHA")
    return repository, commit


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
        case_metadata.detail_paths(metadata)
    case_metadata.detail_paths(metadata)
    return version


def _validate_extension(plan: dict, previous: dict, reference: dict) -> list[str]:
    """Append only explicitly human-accepted findings; preserve every old fact."""
    decision = plan.get("user_decision")
    if (not isinstance(decision, dict) or decision.get("include_in_ground_truth") is not True
            or not isinstance(decision.get("request"), str) or not decision["request"].strip()
            or not isinstance(decision.get("reviewer"), str) or not decision["reviewer"].strip()):
        raise ValueError("新增 GT 必须记录用户明确纳入决定和审核者")
    added = plan.get("added_finding_ids")
    old_ids = {finding["id"] for finding in previous["findings"]}
    if (not isinstance(added, list) or not added
            or any(not isinstance(identity, str) or not identity.strip() for identity in added)
            or len(added) != len(set(added)) or old_ids.intersection(added)):
        raise ValueError("新增 finding ID 必须非空、唯一且不同于旧 ID")
    count = len(previous["findings"])
    if reference["findings"][:count] != previous["findings"]:
        raise ValueError("新增 GT 不得修改、删除或重排旧 finding")
    new_findings = reference["findings"][count:]
    if [finding["id"] for finding in new_findings] != added:
        raise ValueError("新增 finding 必须与 added_finding_ids 完全一致")
    for finding in new_findings:
        review = finding.get("review", {})
        if (review.get("status") != "human_reviewed" or review.get("review_type") != "human"
                or review.get("reviewer") != decision["reviewer"]):
            raise ValueError("新增 GT 必须绑定本次真实人工确认，不能以 agent 核验替代")
    return added


def _validate_revised_reviews(previous: dict, reference: dict) -> None:
    """Require fresh agent review only for findings changed by this revision."""
    previous_findings = {finding["id"]: finding for finding in previous["findings"]}
    for finding in reference["findings"]:
        if previous_findings.get(finding["id"]) == finding:
            # Preserve an unchanged prior decision, including a human review.
            continue
        review = finding.get("review", {})
        if review.get("review_type") != "agent_source_review" or review.get("status") == "human_reviewed":
            raise ValueError("本入口中发生变化的 finding 必须如实登记 agent_source_review")


def _validate_split(plan: dict, previous: dict, reference: dict, old_id: str) -> None:
    decision = plan.get("user_decision") or {}
    if (not isinstance(decision, dict) or decision.get("split_finding_id") != old_id
            or not all(isinstance(decision.get(k), str) and decision[k].strip() for k in ("request", "reviewer"))):
        raise ValueError("拆分须记录用户决定、原 finding ID 和审核者")
    mapping = {m["old_id"]: m["new_ids"] for m in plan["old_to_new_ids"]}
    children = mapping.get(old_id, [])
    if len(children) < 2 or set(children).intersection(mapping):
        raise ValueError("原 finding 必须拆为至少两个全新的 ID")
    current = {f["id"]: f for f in reference["findings"]}
    for f in previous["findings"]:
        identity = f["id"]
        if identity != old_id and (mapping[identity] != [identity] or current.get(identity) != f):
            raise ValueError("拆分不得改变其他 finding")
    expected = [i for f in previous["findings"] for i in mapping[f["id"]]]
    if [f["id"] for f in reference["findings"]] != expected:
        raise ValueError("新参考顺序与拆分映射不符")
    for child in children:
        review = current[child]["review"]
        if (review.get("review_type"), review.get("status"), review.get("reviewer")) != (
                "human", "human_reviewed", decision["reviewer"]):
            raise ValueError("拆分条目须绑定本次人工审核")


def _apply(wb: Any, run: Path, reason: str, *, reference_only: bool = False,
           reconstruction_only: bool = False, reference_extension: bool = False,
           split_finding: str | None = None) -> int:
    run = run.resolve()
    run_directory = ("evaluation-reference-extensions" if reference_extension else
                     "evaluation-reference-revisions" if reference_only else
                     "source-reconstruction-runs" if reconstruction_only else "source-supplement-runs")
    run.relative_to((wb.WORKBENCH / run_directory).resolve())
    if (run / "applied.json").exists() or (run / "events.pending.json").exists():
        raise ValueError("run 已应用或有未完成事务；不得覆盖")
    if not reason.strip():
        raise ValueError("必须说明补充来源的原因")
    sealed = _sealed(wb, run)
    seal_bytes = (run / "integrity.json").read_bytes()
    plan = wb.read_json(run / "plan.json")
    if plan.get("schema_version") != 1:
        raise ValueError("source supplement schema_version 必须为 1")
    manifest, _, rows = wb.load_state()
    cid = plan["case_id"]
    row = rows[cid]
    case_dir = wb.case_directory(row)
    if case_dir.parent.resolve() != (wb.DATA / "test_cases").resolve():
        raise ValueError("此入口仅用于现有 test_cases，不改变案例归属")
    meta_path = case_dir / "description/case.json"
    detail_path = case_dir / "description/index.html"
    manifest_path = wb.DATA / "manifest.json"
    categories_path = wb.DATA / "ac_categories.json"
    parent = plan["parent"]
    for key, path in (("manifest_sha256", manifest_path), ("categories_sha256", categories_path),
                      ("metadata_sha256", meta_path), ("html_sha256", detail_path)):
        if wb.sha256(path) != parent[key]:
            raise ValueError("集成父版本已变化：" + key)
    raw_metadata = wb.read_json(meta_path)
    storage_version = _metadata_storage_version(manifest, raw_metadata)
    metadata = case_metadata.expand_metadata(raw_metadata, case_dir, row)
    previous = metadata["evaluation_reference"]
    if previous["revision"] != parent["reference_revision"] or refs.digest(previous) != parent["reference_sha256"]:
        raise ValueError("reference 父版本不符")
    reference = wb.read_json(run / "reference.json")
    if reference.get("schema_version") != previous["schema_version"] or reference.get("revision") != previous["revision"] + 1:
        raise ValueError("reference 修订号必须递增 1，schema 保持一致")
    mapping = plan["old_to_new_ids"]
    if any(not isinstance(m.get("new_ids"), list) or not m["new_ids"] for m in mapping):
        raise ValueError("源码补充不得删除旧 finding：new_ids 必须为非空列表")
    if len(mapping) != len(previous["findings"]) or {m["old_id"] for m in mapping} != {f["id"] for f in previous["findings"]}:
        raise ValueError("旧 finding ID 映射不完整")
    mapped = [identity for m in mapping for identity in m["new_ids"]]
    added_ids = _validate_extension(plan, previous, reference) if reference_extension else []
    expected_mapped = {f["id"] for f in previous["findings"]} if reference_extension else {
        f["id"] for f in reference["findings"]}
    if len(mapped) != len(set(mapped)) or set(mapped) != expected_mapped:
        raise ValueError("新 finding ID 映射重复或不完整")
    if split_finding is not None:
        _validate_split(plan, previous, reference, split_finding)
    elif reference_only and any(m["new_ids"] != [m["old_id"]] for m in mapping):
        raise ValueError("纯参考修订须保持 finding 身份和数量")
    if reference_only and (plan.get("sources") or any(a.get("source_code") for a in plan.get("assets", []))):
        raise ValueError("纯参考修订不得改变检测源码或补充部署代码；请使用 supplement-sources")
    if not reference_extension and split_finding is None:
        _validate_revised_reviews(previous, reference)
    before = {path: path.read_bytes() for path in (manifest_path, meta_path, detail_path)}
    for name in case_metadata.detail_paths(raw_metadata).values():
        path = case_dir / "description" / name
        before[path] = path.read_bytes()
    original_sources = {wb.ROOT / s["path"]: s["sha256"] for s in row["source_files"]}
    for path, digest in original_sources.items():
        if wb.sha256(path) != digest:
            raise ValueError("原登记源码已变化：" + wb.rel(path))
    pending: dict[Path, bytes] = {}
    additions = []
    source_map = {path.relative_to(case_dir).as_posix(): digest for path, digest in original_sources.items()}
    source_reconstruction = None
    verified_archive = plan.get("source_provider") == "sourcify"
    repository, commit = ((None, None) if reference_only or reconstruction_only or verified_archive
                          else _github_identity(plan["repository"], plan["commit"]))
    if reconstruction_only:
        reconstruction = plan.get("reconstructed_source")
        decision = plan.get("user_decision")
        runtime = plan.get("runtime_evidence")
        if not isinstance(plan.get("assets", []), list):
            raise ValueError("重建源码 assets 必须为列表")
        if plan.get("sources") or any(a.get("source_code") is True for a in plan.get("assets", [])):
            raise ValueError("重建源码事务不得混入新增源码或部署代码")
        if (not isinstance(decision, dict) or decision.get("allow_reconstructed_ground_truth") is not True
                or not isinstance(decision.get("request"), str) or not decision["request"].strip()):
            raise ValueError("重建源码事务必须记录用户明确授权")
        if not isinstance(reconstruction, dict) or not isinstance(runtime, dict):
            raise ValueError("重建源码事务缺少重建源码或运行时证据绑定")
        if (not isinstance(runtime.get("chain"), str) or not runtime["chain"].strip()
                or not isinstance(runtime.get("address"), str)
                or not re.fullmatch(r"0x[0-9a-fA-F]{40}", runtime["address"])
                or type(runtime.get("pinned_block")) is not int or runtime["pinned_block"] < 0):
            raise ValueError("运行时证据必须绑定 chain、合约地址及 pinned_block")
        runtime_path = _child(case_dir, runtime.get("path"))
        if runtime_path.resolve() != case_dir.resolve() / runtime["path"]:
            raise ValueError("运行时证据不可通过符号链接重定向")
        if not runtime["path"].startswith("description/assets/"):
            raise ValueError("运行时证据必须位于 description/assets")
        staged_runtime = None
        for asset in plan.get("assets", []):
            if asset.get("path") == runtime["path"]:
                staged_runtime = asset
                break
        if staged_runtime is not None:
            if staged_runtime.get("sha256") != runtime.get("sha256"):
                raise ValueError("运行时证据与封存 asset 哈希不一致")
        elif not runtime_path.is_file() or wb.sha256(runtime_path) != runtime.get("sha256"):
            raise ValueError("运行时证据不存在或哈希不符")
        mappings = plan.get("old_to_new_ids")
        if (not isinstance(mappings, list) or len(mappings) != len(previous["findings"])
                or any(not isinstance(mapping_item, dict)
                       or mapping_item.get("new_ids") != [mapping_item.get("old_id")]
                       for mapping_item in mappings)):
            raise ValueError("重建源码事务必须保持 finding ID 与数量不变")
        target_name = reconstruction.get("path")
        if not isinstance(target_name, str) or not target_name.startswith("buggy/") or not target_name.endswith(".sol"):
            raise ValueError("重建目标必须是现有 buggy/*.sol 文件")
        target = _child(case_dir, target_name)
        if target.resolve() != case_dir.resolve() / target_name:
            raise ValueError("重建目标不可通过符号链接重定向")
        current_hash = hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None
        if (current_hash != reconstruction.get("old_sha256")
                or current_hash != parent.get("source_sha256")):
            raise ValueError("重建源码父版本哈希不符")
        metadata_matches = [s for s in metadata.get("sources", [])
                            if isinstance(s, dict) and s.get("path") == "../" + target_name]
        manifest_matches = [s for s in row.get("source_files", [])
                            if isinstance(s, dict) and s.get("path") == wb.rel(target)]
        if len(metadata_matches) != 1 or len(manifest_matches) != 1:
            raise ValueError("重建目标必须在 metadata 与 manifest 中分别唯一登记")
        metadata_source, manifest_source = metadata_matches[0], manifest_matches[0]
        for source_record in (metadata_source, manifest_source):
            if (not isinstance(source_record, dict) or source_record.get("sha256") != current_hash
                    or source_record.get("source_provenance") != "reconstructed"
                    or not isinstance(source_record.get("source_flags"), list)
                    or "reconstructed" not in source_record["source_flags"]):
                raise ValueError("只允许替换 metadata 与 manifest 均标记 reconstructed 的既有源码")
        staged_source = _child(run, reconstruction.get("staged_path"))
        if reconstruction.get("staged_path") not in sealed or not staged_source.is_file():
            raise ValueError("重建源码未在完整性封存中")
        new_source_bytes = staged_source.read_bytes()
        new_source_hash = hashlib.sha256(new_source_bytes).hexdigest()
        if new_source_hash != reconstruction.get("sha256") or new_source_hash == current_hash:
            raise ValueError("重建源码新哈希无效或未改变")
        new_source_text = new_source_bytes.decode("utf-8")
        if not new_source_text.strip():
            raise ValueError("重建源码不能为空")
        if (parent.get("source_path") != target_name or parent.get("source_sha256") != current_hash
                or reconstruction.get("old_sha256") != current_hash):
            raise ValueError("父版本未完整绑定重建目标路径和旧哈希")
        source_origin = wb.rel(runtime_path)
        source_line_count = len(new_source_text.splitlines())
        source_reconstruction = (reconstruction, target, new_source_bytes, new_source_hash,
                                 metadata_source, manifest_source, source_origin, source_line_count)
        source_map[target_name] = new_source_hash
        before[target] = target.read_bytes()
    elif not reference_only and not plan.get("sources") and not any(a.get("source_code") is True for a in plan.get("assets", [])):
        raise ValueError("补充源码及部署代码列表均为空")
    for item in plan.get("sources", []):
        target = _child(case_dir, item["path"])
        if not item["path"].startswith("buggy/") or target.suffix != ".sol":
            raise ValueError("补充源码必须在 buggy/ 下且为 .sol")
        staged = _child(run, item["staged_path"])
        upstream = PurePosixPath(item["upstream_path"])
        if upstream.is_absolute() or ".." in upstream.parts or upstream.as_posix() != item["upstream_path"]:
            raise ValueError("upstream_path 不规范")
        if item["staged_path"] not in sealed or target.exists() or target in pending or item["path"] in source_map:
            raise ValueError("源码未封存、目标重复或试图覆盖原文件")
        data = staged.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        git_blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if digest != item["sha256"]:
            raise ValueError("补充源码 SHA-256 不符")
        if verified_archive:
            archive_path = item["verification_file"]
            if archive_path not in sealed:
                raise ValueError("缺少已封存的历史源码核验记录")
            archive = wb.read_json(_child(run, archive_path))
            address, chain = archive["address"], archive["chainId"]
            if not re.fullmatch(r"0x[0-9a-fA-F]{40}", address) or not str(chain).isdecimal():
                raise ValueError("验证服务地址或链标识无效")
            runtime = archive["runtimeBytecode"]["onchainBytecode"]
            historical_path = item["historical_runtime_file"]
            if historical_path not in sealed:
                raise ValueError("历史区块读数未封存")
            historical = wb.read_json(_child(run, historical_path))
            if (archive["runtimeMatch"] not in {"match", "exact_match"}
                    or historical["address"].lower() != address.lower()
                    or historical["chain_id"] != int(chain)
                    or not re.fullmatch("0x[0-9a-f]{64}", historical["block_hash"])
                    or historical["runtime"] != runtime
                    or archive["sources"][str(upstream)]["content"].encode() != data
                    or not re.fullmatch(r"0x(?:[0-9a-fA-F]{2})+", runtime)
                    or hashlib.sha256(bytes.fromhex(runtime[2:])).hexdigest() != item["historical_runtime_sha256"]):
                raise ValueError("历史运行代码或验证源码不匹配")
            origin = f"https://sourcify.dev/server/v2/contract/{chain}/{address}"
            provenance = {"source_provenance": "sourcify", "historical_runtime_sha256": item["historical_runtime_sha256"]}
        else:
            source_repository, source_commit = _github_identity(item.get("repository", repository), item.get("commit", commit))
            if git_blob != item["git_blob_sha1"]:
                raise ValueError("补充源码 Git blob SHA-1 不符")
            origin = f"{source_repository}/blob/{source_commit}/{upstream}"
            provenance = {"source_provenance": "audit-repository", "commit": source_commit, "git_blob_sha1": git_blob}
        lines = len(data.decode("utf-8").splitlines())
        info = {"sha256": digest, "line_count": lines, "source_origin": origin,
                **provenance, "source_flags": [],
                "upstream_path": str(upstream),
                "reviewed_snippets": []}
        metadata["sources"].append(dict(info, path="../" + item["path"]))
        row["source_files"].append(dict(info, path=wb.rel(target)))
        source_map[item["path"]] = digest
        pending[target] = data
        additions.append({"path": item["path"], "sha256": digest, "origin_url": origin})
    code_assets = []
    for item in plan.get("assets", []):
        target = _child(case_dir, item["path"])
        staged = _child(run, item["staged_path"])
        if not item["path"].startswith("description/assets/") or target.exists() or target in pending or item["staged_path"] not in sealed:
            raise ValueError("补充证据未封存、目标重复或越界")
        data = staged.read_bytes()
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("补充证据哈希不符")
        asset_record = {"path": wb.rel(target), "sha256": item["sha256"], "bytes": len(data)}
        if item.get("source_code") is True:
            source_repository, source_commit = _github_identity(item.get("repository", repository), item.get("commit", commit))
            upstream = PurePosixPath(item["upstream_path"])
            if upstream.is_absolute() or ".." in upstream.parts or upstream.as_posix() != item["upstream_path"]:
                raise ValueError("部署代码 upstream_path 不规范")
            git_blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            if git_blob != item["git_blob_sha1"]:
                raise ValueError("部署代码 Git blob SHA-1 不符")
            origin = f"{source_repository}/blob/{source_commit}/{upstream}"
            asset_record.update(source_origin=origin, source_provenance="audit-repository",
                                upstream_path=str(upstream), commit=source_commit, git_blob_sha1=git_blob, role="deployment-code")
            code_assets.append({"path": item["path"], "sha256": item["sha256"], "origin_url": origin})
        pending[target] = data
        row.setdefault("assets", []).append(asset_record)
    if source_reconstruction is not None:
        (reconstruction, target, source_bytes, source_digest, metadata_source,
         manifest_source, source_origin, source_line_count) = source_reconstruction
        target_name = reconstruction["path"]
        ranges = set()
        for finding in reference["findings"]:
            for location in finding.get("locations", []):
                if location.get("path") == target_name:
                    ranges.add((location["start_line"], location["end_line"]))
            for item in finding.get("evidence", []):
                if item.get("path") == target_name:
                    ranges.add((item["start_line"], item["end_line"]))
        if not ranges:
            raise ValueError("新参考必须提供重建源码的行级位置或证据")
        merged_ranges = []
        for start, end in sorted(ranges):
            if merged_ranges and start <= merged_ranges[-1][1] + 1:
                merged_ranges[-1] = (merged_ranges[-1][0], max(merged_ranges[-1][1], end))
            else:
                merged_ranges.append((start, end))
        reviewed_snippets = [{"start": start, "end": end, "sha256": source_digest,
                              "source_origin": source_origin, "source_path": wb.rel(target),
                              "provenance": "reconstructed"}
                             for start, end in merged_ranges]
        for source_record in (metadata_source, manifest_source):
            source_record.update(sha256=source_digest, line_count=source_line_count,
                                 source_origin=source_origin, source_provenance="reconstructed",
                                 reviewed_snippets=copy.deepcopy(reviewed_snippets))
            source_record["source_flags"] = sorted(set(source_record.get("source_flags", [])) | {"reconstructed"})
        basename = target.name
        basename_matches = [record for record in row["source_files"]
                            if PurePosixPath(record.get("path", "")).name == basename]
        if len(basename_matches) != 1:
            raise ValueError("重建源码 basename 必须在 manifest 源文件中唯一")
        display_snippets = [(index, snippet) for index, snippet in enumerate(row.get("snippets", []))
                            if isinstance(snippet, dict) and snippet.get("source_path") == wb.rel(target)]
        if len(display_snippets) != 1:
            raise ValueError("重建源码必须对应唯一 manifest 展示 snippet")
        display_index, display_snippet = display_snippets[0]
        display_snippet.update(start=1, end=source_line_count, sha256=source_digest,
                               source_path=wb.rel(target), provenance="reconstructed")
        pending[target] = source_bytes
    # Validate all exact quotes, hashes and review-content bindings before writes.
    with tempfile.TemporaryDirectory() as temp:
        check_dir = Path(temp) / cid
        shutil.copytree(case_dir, check_dir)
        for path, data in pending.items():
            target = check_dir / path.relative_to(case_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        errors = refs.validate_reference(check_dir, reference, source_map)
    if errors:
        raise ValueError("新参考无效：" + "; ".join(errors))
    metadata["evaluation_reference"] = reference
    event = {"case_id": cid, "run": wb.rel(run), "reason": reason,
             "repository": repository, "commit": commit, "sources": additions,
             "scope_note": plan["scope_note"], "parent_revision": previous["revision"],
             "revision": reference["revision"], "parent_reference_sha256": refs.digest(previous),
             "reference_sha256": refs.digest(reference), "old_to_new_ids": mapping,
             "reviews": [dict(f["review"], finding_id=f["id"]) for f in reference["findings"]]}
    if code_assets:
        event["code_assets"] = code_assets
    if reference_only:
        event.pop("repository")
        event.pop("commit")
        event.pop("sources")
        event["event_type"] = "evaluation_reference_extension" if reference_extension else "evaluation_reference_revision"
        if reference_extension:
            event["added_finding_ids"] = added_ids
        if plan.get("user_decision"):
            event["user_decision"] = plan["user_decision"]
    elif source_reconstruction is not None:
        reconstruction, target, _, source_digest, _, _, source_origin, source_line_count = source_reconstruction
        event.pop("repository")
        event.pop("commit")
        event.pop("sources")
        event["event_type"] = "source_reconstruction"
        event["reconstructed_source"] = {"path": reconstruction["path"],
            "old_sha256": reconstruction["old_sha256"], "sha256": source_digest,
            "line_count": source_line_count, "source_origin": source_origin,
            "source_provenance": "reconstructed"}
        event["runtime_evidence"] = plan["runtime_evidence"]
        event["user_decision"] = plan["user_decision"]
    if not isinstance(metadata["source_records"], dict):
        raise ValueError("source_records 必须为对象")
    event_key = ("reference_extensions" if reference_extension else
                 "reference_revisions" if reference_only else
                 "source_reconstructions" if source_reconstruction is not None else "source_supplements")
    metadata["source_records"].setdefault(event_key, []).append(copy.deepcopy(event))
    detail = before[detail_path].decode("utf-8")
    if detail.count(refs.START) != 1 or detail.count(refs.END) != 1 or "</article>" not in detail:
        raise ValueError("HTML reference marker/结构异常")
    start, end = detail.index(refs.START), detail.index(refs.END) + len(refs.END)
    detail = detail[:start] + refs.render(reference) + detail[end:]
    if source_reconstruction is not None:
        reconstruction, target, source_bytes, _, _, _, _, _ = source_reconstruction
        basename = target.name
        display_indexes = [index for index, snippet in enumerate(row.get("snippets", []))
                           if isinstance(snippet, dict) and snippet.get("source_path") == wb.rel(target)]
        if len(display_indexes) != 1:
            raise ValueError("重建源码 HTML snippet 与 manifest 索引不唯一")
        detail = _replace_source_snippet(detail, basename, reconstruction["path"],
                                         source_bytes.decode("utf-8"), display_indexes[0])
    esc = wb.escape_html
    links = "".join(f'<li><a href="../{esc(a["path"], quote=True)}">{esc(a["path"])}</a></li>' for a in additions + code_assets)
    if reference_extension:
        section = f'<section data-record-type="evaluation-reference-extension"><h2>人工确认新增 Ground Truth</h2><p>新增：{esc(", ".join(added_ids))}。{esc(reason)}</p><p>{esc(plan["scope_note"])}</p></section>\n'
    elif reference_only:
        section = f'<section data-record-type="evaluation-reference-revision"><h2>Judge 参考修订记录</h2><p>修订 {previous["revision"]} → {reference["revision"]}。{esc(reason)}</p><p>{esc(plan["scope_note"])}</p></section>\n'
    elif source_reconstruction is not None:
        reconstruction, target, _, source_digest, _, _, source_origin, source_line_count = source_reconstruction
        runtime = plan["runtime_evidence"]
        section = (f'<section data-record-type="source-reconstruction"><h2>运行时证据驱动的源码重建修订</h2>'
                   f'<p>{esc(reason)}</p><p>路径：{esc(reconstruction["path"])}；'
                   f'旧哈希：{esc(reconstruction["old_sha256"])}；新哈希：{esc(source_digest)}；'
                   f'行数：{source_line_count}。</p><p>链：{esc(runtime["chain"])}；地址：{esc(runtime["address"])}；'
                   f'固定区块：{runtime["pinned_block"]}；证据：{esc(source_origin)}。</p>'
                   f'<p>{esc(plan["scope_note"])}</p></section>\n')
    else:
        source_label = "Sourcify 历史部署核验。" if verified_archive else f"审计提交：{esc(commit)}。"
        section = f'<section data-record-type="source-supplement"><h2>同版本调用链源码补充</h2><p>{esc(reason)}</p><p>{source_label}{esc(plan["scope_note"])}</p><ul>{links}</ul></section>\n'
    # Case pages may contain nested articles for source snippets; append to the
    # outer case article, whose closing tag is last, rather than the first one.
    prefix, closing, suffix = detail.rpartition("</article>")
    detail = prefix + section + closing + suffix
    if storage_version is not None:
        compact, details = case_metadata.split_metadata(metadata, version=storage_version)
        for name, data in details.items():
            pending[case_dir / "description" / name] = data
        case_metadata.register_details(row, case_dir, wb.ROOT, details)
        pending[meta_path] = wb.json_bytes(compact)
    else:
        pending[meta_path] = wb.json_bytes(metadata)
    pending[detail_path] = detail.encode("utf-8")
    for key in ("case_json_sha256", "metadata_sha256"):
        if key in row:
            row[key] = hashlib.sha256(pending[meta_path]).hexdigest()
    for key in ("description_sha256", "detail_sha256"):
        if key in row:
            row[key] = hashlib.sha256(pending[detail_path]).hexdigest()
    row["evaluation_reference"] = refs.summary(reference)
    registration = manifest.get("evaluation_references")
    if registration is not None:
        targets = [r for r in rows.values() if wb.case_directory(r).parent == wb.DATA / "test_cases"]
        counts = Counter()
        for target in targets:
            counts.update(target["evaluation_reference"]["review_statuses"])
        registration.update(cases=len(targets), findings=sum(r["evaluation_reference"]["finding_count"] for r in targets),
                            by_review_status=dict(sorted(counts.items())))
        registration.setdefault("revisions", []).append({"run": wb.rel(run), "case_id": cid,
            "parent_revision": previous["revision"], "revision": reference["revision"],
            "integrity_sha256": hashlib.sha256(seal_bytes).hexdigest()})
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    manifest["registry_version"] = int(manifest.get("registry_version", 1)) + 1
    manifest["updated_at"] = now[:10]
    if reference_extension:
        manifest.setdefault("reference_extension_runs", []).append({"run": wb.rel(run), "case_id": cid,
            "added_finding_ids": added_ids, "integrity_sha256": hashlib.sha256(seal_bytes).hexdigest()})
    elif reference_only:
        manifest.setdefault("reference_revision_runs", []).append({"run": wb.rel(run), "case_id": cid,
            "integrity_sha256": hashlib.sha256(seal_bytes).hexdigest()})
    elif source_reconstruction is not None:
        manifest.setdefault("source_reconstruction_runs", []).append({"run": wb.rel(run), "case_id": cid,
            "path": source_reconstruction[0]["path"],
            "old_sha256": source_reconstruction[0]["old_sha256"],
            "sha256": source_reconstruction[3],
            "runtime_evidence_sha256": plan["runtime_evidence"]["sha256"],
            "integrity_sha256": hashlib.sha256(seal_bytes).hexdigest()})
    else:
        manifest.setdefault("source_supplement_runs", []).append({"run": wb.rel(run), "case_id": cid,
            "commit": commit, "integrity_sha256": hashlib.sha256(seal_bytes).hexdigest()})
    pending[manifest_path] = wb.json_bytes(manifest)
    if (run / "integrity.json").read_bytes() != seal_bytes or _sealed(wb, run) != sealed:
        raise ValueError("准备期间冻结输入发生变化")
    if any(path.read_bytes() != data for path, data in before.items()) or wb.sha256(categories_path) != parent["categories_sha256"]:
        raise ValueError("准备期间发生并行更新，未写入")
    if any(wb.sha256(path) != digest for path, digest in original_sources.items()) or any(p.exists() for p in pending if p not in before):
        raise ValueError("准备期间源码或新目标发生并行更新")
    for path, data in before.items():
        wb.atomic_write(run / "before" / path.relative_to(wb.ROOT), data)
    wb.atomic_write(run / "before/datasets/ac_categories.json", categories_path.read_bytes())
    journal = {"schema_version": 1, "applied_at": now, "parent": parent,
               "input_integrity_sha256": hashlib.sha256(seal_bytes).hexdigest(), "event": event}
    wb.atomic_write(run / "events.pending.json", wb.json_bytes(journal))
    try:
        for path, data in pending.items():
            wb.atomic_write(path, data)
        errors = wb.validate_dataset()
        if errors:
            raise ValueError("同步后校验失败：" + "; ".join(errors[:20]))
        wb.atomic_write(run / "applied.json", wb.json_bytes(dict(journal, manifest_sha256=wb.sha256(manifest_path))))
    except BaseException as exc:
        for path in reversed(list(pending)):
            if path in before:
                wb.atomic_write(path, before[path])
            else:
                path.unlink(missing_ok=True)
        wb.atomic_write(run / "failed-attempts" / (now.replace(":", "-") + ".json"), wb.json_bytes(dict(journal, error=str(exc))))
        raise
    finally:
        (run / "events.pending.json").unlink(missing_ok=True)
    return 1 if reference_only or source_reconstruction is not None else len(additions)


def sync(wb: Any, run: Path, reason: str) -> int:
    try:
        return _apply(wb, run, reason)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise wb.WorkbenchError(str(exc)) from exc


def revise(wb: Any, run: Path, reason: str, *, split_finding: str | None = None) -> int:
    """Revise reference facts and add evidence without changing detector input."""
    try:
        return _apply(wb, run, reason, reference_only=True, split_finding=split_finding)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise wb.WorkbenchError(str(exc)) from exc


def extend(wb: Any, run: Path, reason: str) -> int:
    """Add human-confirmed GT with the same atomic integrity/rollback gates."""
    try:
        return _apply(wb, run, reason, reference_only=True, reference_extension=True)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise wb.WorkbenchError(str(exc)) from exc


def reconstruct(wb: Any, run: Path, reason: str) -> int:
    """Replace one explicitly reconstructed source under a user-authorized run."""
    try:
        return _apply(wb, run, reason, reconstruction_only=True)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise wb.WorkbenchError(str(exc)) from exc
