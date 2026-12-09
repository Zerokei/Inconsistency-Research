"""Transactional relocation of a public reproduction out of detector inputs."""
from __future__ import annotations

import copy
import hashlib
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import re

import case_metadata
import evaluation_references as refs
import metadata_layout


SOURCE = "buggy/ALP_exp.sol"
ATTACHMENT = "description/assets/ALP_exp.sol"
SOURCE_METADATA_PATH = "../buggy/ALP_exp.sol"
ATTACHMENT_METADATA_PATH = "assets/ALP_exp.sol"
SENSITIVE_ROLES = {"root_cause", "entry_point", "affected_operation"}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_relative(value: object) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("路径必须为非空 POSIX 相对路径")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value or "." in path.parts:
        raise ValueError("路径越界或非规范")
    return value


def _no_symlink_path(root: Path, relative: str, *, allow_missing_leaf: bool = False) -> Path:
    relative = _canonical_relative(relative)
    path = root
    for index, part in enumerate(PurePosixPath(relative).parts):
        path = path / part
        if path.is_symlink():
            raise ValueError("拒绝符号链接路径：" + relative)
        if not path.exists() and not (allow_missing_leaf and index == len(PurePosixPath(relative).parts) - 1):
            # Missing intermediate directories are permitted only for a new attachment.
            if allow_missing_leaf and index < len(PurePosixPath(relative).parts) - 1:
                continue
            raise ValueError("路径不存在：" + relative)
    resolved = path.resolve(strict=False)
    resolved.relative_to(root.resolve())
    return path


def _verify_seal(wb, run: Path) -> tuple[dict, bytes, dict]:
    if run.is_symlink():
        raise ValueError("run 不可为符号链接")
    workbench_root = (wb.WORKBENCH / "poc-relocation-runs").resolve()
    run_resolved = run.resolve(strict=True)
    run_resolved.relative_to(workbench_root)
    if not run_resolved.is_dir():
        raise ValueError("run 必须是已封存目录")
    for component in (workbench_root, *run_resolved.parents):
        if component == workbench_root.parent:
            break
        if component.is_symlink():
            raise ValueError("run 路径祖先不可为符号链接")
    plan_path, integrity_path = run_resolved / "plan.json", run_resolved / "integrity.json"
    if plan_path.is_symlink() or integrity_path.is_symlink():
        raise ValueError("封存文件不可为符号链接")
    plan_bytes, seal_bytes = plan_path.read_bytes(), integrity_path.read_bytes()
    plan, seal = wb.read_json(plan_path), wb.read_json(integrity_path)
    files = seal.get("files_sha256") if isinstance(seal, dict) else None
    if seal.get("schema_version") != 1 or not isinstance(files, dict) or files.get("plan.json") != _sha(plan_bytes):
        raise ValueError("PoC relocation integrity seal 缺失或 plan 哈希不符")
    actual = set()
    for path in run_resolved.rglob("*"):
        if path.is_symlink():
            raise ValueError("封存 run 内不允许符号链接")
        if path.is_file():
            actual.add(path.relative_to(run_resolved).as_posix())
    if actual != set(files) | {"integrity.json"}:
        raise ValueError("封存 run 文件集合与 integrity 不一致")
    for name, digest in files.items():
        _canonical_relative(name)
        candidate = _no_symlink_path(run_resolved, name)
        if not candidate.is_file() or wb.sha256(candidate) != digest:
            raise ValueError("封存输入哈希不符：" + name)
    return plan, seal_bytes, files


def _expected_plan(plan: dict) -> None:
    if not isinstance(plan, dict) or plan.get("schema_version") != 1:
        raise ValueError("plan schema_version 必须为 1")
    if plan.get("case_id") != "dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report":
        raise ValueError("此事务只接受固定 ALP case_id")
    if plan.get("source_path") != SOURCE or plan.get("attachment_path") != ATTACHMENT:
        raise ValueError("PoC relocation 计划路径不符合固定入口")
    if not isinstance(plan.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", plan["sha256"]):
        raise ValueError("计划缺少有效源码 SHA-256")
    parent_keys = {"manifest_sha256", "categories_sha256", "metadata_sha256", "html_sha256",
                   "reference_revision", "reference_sha256", "source_records_sha256", "reference_file_sha256"}
    parent = plan.get("parent")
    if not isinstance(parent, dict) or not parent_keys <= parent.keys():
        raise ValueError("计划缺少完整父版本绑定")
    for key in parent_keys - {"reference_revision"}:
        if not isinstance(parent[key], str) or not re.fullmatch(r"[0-9a-f]{64}", parent[key]):
            raise ValueError("父版本哈希格式无效：" + key)
    if type(parent["reference_revision"]) is not int or parent["reference_revision"] < 1:
        raise ValueError("父 reference revision 无效")
    mapping = plan.get("old_to_new_ids")
    if (not isinstance(mapping, list) or not mapping
            or any(not isinstance(item, dict) or item.get("new_ids") != [item.get("old_id")]
                   for item in mapping)
            or len({item["old_id"] for item in mapping}) != len(mapping)):
        raise ValueError("old_to_new_ids 必须逐 finding 保持身份 1:1")


def _guard_reference(reference: dict, source_path: str) -> None:
    for finding in reference.get("findings", []):
        scope = finding.get("source_scope", {})
        if any(isinstance(item, dict) and item.get("path") == source_path and item.get("role") in SENSITIVE_ROLES
               for item in finding.get("locations", [])):
            raise ValueError("PoC 被标为 root_cause/entry_point/affected_operation，拒绝迁移")
        if any(isinstance(item, dict) and item.get("path") == source_path for item in scope.get("bindings", [])):
            raise ValueError("PoC 被 source_scope binding 引用，拒绝迁移")
        if any(isinstance(item, dict) and item.get("path") == source_path
               and set(item.get("supports", [])) & (SENSITIVE_ROLES | {"authorization_boundary"})
               for item in finding.get("evidence", [])):
            raise ValueError("PoC 证据支持漏洞根因或授权边界，拒绝迁移")
        if any(isinstance(item, dict) and item.get("path") == source_path
               and item.get("role") != "context" for item in finding.get("locations", [])):
            raise ValueError("PoC 存在非 context location，拒绝迁移")


def _source_record(metadata: dict, source_path: str) -> dict:
    matches = [s for s in metadata.get("sources", []) if isinstance(s, dict) and s.get("path") == "../" + source_path]
    if len(matches) != 1:
        raise ValueError("metadata.sources 中须唯一登记目标 PoC")
    source = matches[0]
    if (source.get("source_provenance") != "public-reproduction"
            or not isinstance(source.get("source_flags"), list)
            or "public-reproduction" not in source["source_flags"]):
        raise ValueError("仅允许迁移明确标记 public-reproduction 的 PoC")
    return source


def _refresh_snippet_paths(row: dict, old_root_path: str, new_root_path: str,
                           keys: tuple[str, ...] = ("snippets", "reviewed_snippets")) -> None:
    for key in keys:
        for snippet in row.get(key, []) if isinstance(row.get(key), list) else []:
            if isinstance(snippet, dict) and snippet.get("source_path") == old_root_path:
                snippet["source_path"] = new_root_path


def _demote_poc_snippet(detail: str, row: dict, old_root_path: str, new_root_path: str) -> str:
    """Keep the displayed code as evidence while removing it from detector snippets."""
    opening = re.compile(r"<(?:article|section)\b[^>]*data-record-type=[\"']snippet[\"'][^>]*>",
                         re.IGNORECASE | re.DOTALL)
    matches = list(opening.finditer(detail))
    matching = []
    for match in matches:
        tag = match.group(0)
        if re.search(r"\bdata-source-file=[\"']ALP_exp\.sol[\"']", tag, re.IGNORECASE):
            matching.append(match)
    if len(matching) != 1:
        raise ValueError("ALP_exp.sol HTML snippet 必須唯一")
    poc_match = matching[0]
    # Move the exact manifest snippet record to evidence-only metadata.
    snippets = row.get("snippets", [])
    moved = [copy.deepcopy(item) for item in snippets
             if isinstance(item, dict) and item.get("source_path") == old_root_path]
    if not moved:
        raise ValueError("manifest.snippets 中缺少 ALP PoC snippet")
    for item in moved:
        item["source_path"] = new_root_path
        item["provenance"] = "public-reproduction"
    row["evidence_snippets"] = list(row.get("evidence_snippets", [])) + moved
    row["snippets"] = [item for item in snippets
                       if not (isinstance(item, dict) and item.get("source_path") == old_root_path)]

    start, end = poc_match.start(), poc_match.end()
    tag = detail[start:end]
    tag = re.sub(r"(data-record-type\s*=\s*)([\"'])snippet\2", r"\1\2evidence-snippet\2", tag,
                 count=1, flags=re.IGNORECASE)
    tag = re.sub(r"\s+data-snippet-index\s*=\s*([\"'])[^\"']*\1", "", tag,
                 flags=re.IGNORECASE)
    detail = detail[:start] + tag + detail[end:]

    # Re-index the remaining detector snippets in HTML order to match row.snippets.
    cursor = 0
    output = []
    remaining = list(opening.finditer(detail))
    index = 0
    for match in remaining:
        output.append(detail[cursor:match.start()])
        tag = match.group(0)
        if re.search(r"\bdata-record-type=[\"']snippet[\"']", tag, re.IGNORECASE):
            if not re.search(r"\bdata-snippet-index=", tag, re.IGNORECASE):
                raise ValueError("detector snippet 缺少 data-snippet-index")
            tag = re.sub(r"(data-snippet-index\s*=\s*[\"'])[^\"']*([\"'])",
                         lambda m: m.group(1) + str(index) + m.group(2), tag, count=1, flags=re.IGNORECASE)
            index += 1
        output.append(tag)
        cursor = match.end()
    output.append(detail[cursor:])
    if index != len(row["snippets"]):
        raise ValueError("HTML detector snippets 与 manifest.snippets 数量不一致")
    return "".join(output)


def _apply(wb, run: Path, reason: str) -> int:
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("必须说明迁移原因")
    plan, seal_bytes, sealed_files = _verify_seal(wb, run)
    _expected_plan(plan)
    if (run / "applied.json").exists() or (run / "events.pending.json").exists():
        raise ValueError("run 已应用或存在未完成事务；不得覆盖")

    manifest, _, rows = wb.load_state()
    case_id = plan["case_id"]
    if case_id not in rows:
        raise ValueError("manifest 未登记目标 ALP case")
    row = rows[case_id]
    case_dir = wb.case_directory(row)
    if case_dir.parent.resolve() != (wb.DATA / "test_cases").resolve():
        raise ValueError("PoC relocation 只适用于 test_cases")
    source_local = _no_symlink_path(case_dir, SOURCE)
    attachment = _no_symlink_path(case_dir, ATTACHMENT, allow_missing_leaf=True)
    metadata_path = case_dir / "description/case.json"
    html_path = case_dir / "description/index.html"
    manifest_path = wb.DATA / "manifest.json"
    categories_path = wb.DATA / "ac_categories.json"
    raw_metadata = wb.read_json(metadata_path)
    if raw_metadata.get("metadata_schema_version") not in case_metadata.SUPPORTED_VERSIONS:
        raise ValueError("仅支持已登记的 compact metadata 版本")
    attachment_paths = case_metadata.detail_paths(raw_metadata)
    if not {"source_records", "evaluation_reference"} <= attachment_paths.keys():
        raise ValueError("缺少 source_records 或 evaluation_reference 详情")
    source_records_path = case_dir / "description" / attachment_paths["source_records"]
    reference_path = case_dir / "description" / attachment_paths["evaluation_reference"]
    source_bytes = source_local.read_bytes()
    source_hash = _sha(source_bytes)
    if source_hash != plan["sha256"]:
        raise ValueError("buggy PoC 与计划哈希不符")
    attachment_bytes = attachment.read_bytes() if attachment.is_file() else None
    if attachment.exists():
        if not attachment.is_file() or attachment_bytes != source_bytes:
            raise ValueError("已有附件与 buggy PoC 不同字节或哈希；拒绝覆盖")

    # Freeze every integration parent before building outputs. Later checks use
    # these exact bytes, so a concurrent update cannot become the transaction's
    # accidental new baseline.
    before: dict[Path, bytes | None] = {source_local: source_bytes, attachment: attachment_bytes}
    tracked = {manifest_path, categories_path, metadata_path, html_path, source_records_path,
               reference_path, source_local, attachment}
    tracked.update(case_dir / "description" / name for name in attachment_paths.values())
    for path in tracked:
        if path not in before:
            before[path] = path.read_bytes() if path.exists() else None
    expected_parents = {
        "manifest_sha256": _sha(before[manifest_path]),
        "categories_sha256": _sha(before[categories_path]),
        "metadata_sha256": _sha(before[metadata_path]),
        "html_sha256": _sha(before[html_path]),
        "source_records_sha256": _sha(before[source_records_path]),
        "reference_file_sha256": _sha(before[reference_path]),
    }
    for key, actual in expected_parents.items():
        if plan["parent"][key] != actual:
            raise ValueError("集成父版本已变化：" + key)

    metadata = case_metadata.expand_metadata(raw_metadata, case_dir, row)
    source = _source_record(metadata, SOURCE)
    if source.get("sha256") != source_hash:
        raise ValueError("完整 source record SHA 与源码不符")
    reference = metadata["evaluation_reference"]
    _guard_reference(reference, SOURCE)
    if reference["revision"] != plan["parent"]["reference_revision"] or refs.digest(reference) != plan["parent"]["reference_sha256"]:
        raise ValueError("evaluation reference 父版本不符")
    old_to_new = {item["old_id"]: item["new_ids"] for item in plan["old_to_new_ids"]}
    if set(old_to_new) != {item["id"] for item in reference["findings"]}:
        raise ValueError("old_to_new_ids 与 reference finding 身份不一致")
    for finding in reference["findings"]:
        finding["source_scope"]["files"] = [item for item in finding["source_scope"]["files"]
                                              if item.get("path") != SOURCE]
        finding["locations"] = [item for item in finding["locations"]
                                if not (item.get("path") == SOURCE and item.get("role") == "context")]
        for item in finding["evidence"]:
            if item.get("kind") == "source" and item.get("path") == SOURCE:
                item["kind"] = "secondary"
                item["path"] = ATTACHMENT
        finding["review"].update({
            "review_type": "agent_source_review",
            "reviewer": "Codex/poc_relocation_v1",
            "reviewed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "reviewed_content_sha256": None,
            "note": "仅修正 public reproduction 的文件角色与引用路径；未执行该 PoC。",
        })
        finding["review"]["reviewed_content_sha256"] = refs.content_hash(finding)
    reference["revision"] += 1

    metadata["sources"] = [item for item in metadata["sources"] if item is not source]
    records = metadata["source_records"]
    if not isinstance(records, dict) or not isinstance(records.get("attachments"), list):
        raise ValueError("source_records.records.attachments 必须为列表")
    matching_attachments = [item for item in records["attachments"]
                            if isinstance(item, dict) and item.get("path") == ATTACHMENT_METADATA_PATH]
    if len(matching_attachments) > 1:
        raise ValueError("PoC 附件记录重复")
    transferred = copy.deepcopy(source)
    transferred["path"] = ATTACHMENT_METADATA_PATH
    transferred["source_path"] = wb.rel(attachment)
    for snippet in transferred.get("reviewed_snippets", []):
        if isinstance(snippet, dict):
            snippet["source_path"] = wb.rel(attachment)
    if matching_attachments:
        old_attachment = matching_attachments[0]
        prior_origin = old_attachment.get("source_origin")
        old_attachment.update(transferred)
        if prior_origin and prior_origin != transferred.get("source_origin"):
            old_attachment["asset_source_origin"] = prior_origin
        old_attachment.update(path=ATTACHMENT_METADATA_PATH, file=Path(ATTACHMENT).name,
                              source_path=wb.rel(attachment))
    else:
        transferred.update(path=ATTACHMENT_METADATA_PATH, file=Path(ATTACHMENT).name,
                           label=Path(ATTACHMENT).name, source_path=wb.rel(attachment))
        records["attachments"].append(transferred)

    relocation = {"event_type": "poc_relocation", "run": wb.rel(run), "case_id": case_id,
                  "source_path": SOURCE, "attachment_path": ATTACHMENT, "sha256": source_hash,
                  "parent_reference_revision": plan["parent"]["reference_revision"],
                  "reference_revision": reference["revision"], "reason": reason,
                  "note": "仅修正 public reproduction 的文件角色；未执行 PoC。"}
    records.setdefault("poc_relocations", []).append(relocation)

    registered = [item for item in row.get("source_files", []) if item.get("path") == wb.rel(source_local)]
    if len(registered) != 1 or registered[0].get("sha256") != source_hash:
        raise ValueError("manifest.source_files 中须唯一登记并匹配 PoC")
    row["source_files"] = [item for item in row["source_files"] if item is not registered[0]]
    asset_matches = [item for item in row.get("assets", []) if item.get("path") == wb.rel(attachment)]
    if len(asset_matches) > 1:
        raise ValueError("manifest 中 PoC asset 重复")
    if asset_matches:
        asset_matches[0].update(sha256=source_hash, bytes=len(source_bytes))
    else:
        row.setdefault("assets", []).append({"path": wb.rel(attachment), "sha256": source_hash,
                                               "bytes": len(source_bytes), "role": "research-evidence"})
    if html_path.is_symlink():
        raise ValueError("HTML 不可为符号链接")
    detail = html_path.read_text(encoding="utf-8")
    detail = detail.replace("../buggy/ALP_exp.sol", "assets/ALP_exp.sol")
    # Keep the PoC's displayed code as evidence-only; it must no longer be
    # represented in the source snippets consumed by the detector UI.
    detail = _demote_poc_snippet(detail, row, wb.rel(source_local), wb.rel(attachment))
    _refresh_snippet_paths(row, wb.rel(source_local), wb.rel(attachment), keys=("reviewed_snippets",))
    if refs.START not in detail or refs.END not in detail or detail.count(refs.START) != 1 or detail.count(refs.END) != 1:
        raise ValueError("HTML evaluation-reference marker 缺失或不唯一")
    start, end = detail.index(refs.START), detail.index(refs.END) + len(refs.END)
    detail = detail[:start] + refs.render(reference) + detail[end:]

    storage_version = raw_metadata["metadata_schema_version"]
    compact, detail_files = case_metadata.split_metadata(metadata, version=storage_version)
    pending: dict[Path, bytes] = {}
    for name, content in detail_files.items():
        pending[case_dir / "description" / name] = content
    case_metadata.register_details(row, case_dir, wb.ROOT, detail_files)
    pending[metadata_path] = wb.json_bytes(compact)
    pending[html_path] = metadata_layout.render_links(detail, compact).encode("utf-8")
    row["evaluation_reference"] = refs.summary(reference)
    for key in ("case_json_sha256", "metadata_sha256"):
        if key in row:
            row[key] = _sha(pending[metadata_path])
    for key in ("description_sha256", "detail_sha256"):
        if key in row:
            row[key] = _sha(pending[html_path])

    if isinstance(manifest.get("evaluation_references"), dict):
        all_rows = rows.values()
        from collections import Counter
        review_counts = Counter()
        for target_row in all_rows:
            summary = target_row.get("evaluation_reference")
            if isinstance(summary, dict):
                review_counts.update(summary.get("review_statuses", {}))
        registration = manifest["evaluation_references"]
        registration["findings"] = sum(r.get("evaluation_reference", {}).get("finding_count", 0) for r in all_rows)
        registration["by_review_status"] = dict(sorted(review_counts.items()))
        registration.setdefault("revisions", []).append({"run": wb.rel(run), "case_id": case_id,
            "parent_revision": plan["parent"]["reference_revision"], "revision": reference["revision"],
            "integrity_sha256": _sha(seal_bytes)})
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    manifest["registry_version"] = int(manifest.get("registry_version", 1)) + 1
    manifest["updated_at"] = now[:10]
    manifest.setdefault("poc_relocation_runs", []).append({"run": wb.rel(run), "case_id": case_id,
        "source_path": SOURCE, "attachment_path": ATTACHMENT, "sha256": source_hash,
        "integrity_sha256": _sha(seal_bytes)})
    pending[manifest_path] = wb.json_bytes(manifest)

    # The transaction owns only these paths and snapshots exact parent bytes first.
    for path in set(pending) | {source_local, attachment}:
        before.setdefault(path, path.read_bytes() if path.exists() else None)
    snapshots = {}
    for path, original in before.items():
        if original is not None:
            snapshots[run / "before" / path.relative_to(wb.ROOT)] = original
    for path, data in pending.items():
        snapshots[run / "after" / path.relative_to(wb.ROOT)] = data
    journal = {"schema_version": 1, "applied_at": now, "run": wb.rel(run), "case_id": case_id,
               "reason": reason, "parent": plan["parent"], "input_integrity_sha256": _sha(seal_bytes),
               "source_sha256": source_hash, "relocated": {"from": wb.rel(source_local), "to": wb.rel(attachment)},
               "before_sha256": {wb.rel(p): _sha(b) for p, b in before.items() if b is not None},
               "after_sha256": {wb.rel(p): _sha(b) for p, b in pending.items()},
               "before_inventory": {wb.rel(p): (_sha(b) if b is not None else None)
                                    for p, b in before.items() if p in set(pending) | {source_local, attachment}},
               "after_inventory": {wb.rel(p): (_sha(pending[p]) if p in pending else
                                    (_sha(source_bytes) if p == attachment else None))
                                   for p in set(pending) | {source_local, attachment}},
               "changed_paths": sorted(wb.rel(p) for p in set(pending) | {source_local, attachment})}
    for path, data in snapshots.items():
        if path.exists():
            raise ValueError("事务快照目标已存在：" + str(path))
        wb.atomic_write(path, data)
    if (wb.sha256(run / "integrity.json") != _sha(seal_bytes)
            or wb.sha256(run / "plan.json") != sealed_files.get("plan.json")):
        raise ValueError("准备期间 sealed run 发生变化")
    for name, expected_hash in sealed_files.items():
        if wb.sha256(run / name) != expected_hash:
            raise ValueError("准备期间 sealed run 输入变化：" + name)
    if any((path.read_bytes() if path.exists() else None) != data for path, data in before.items()):
        raise ValueError("准备期间数据集发生并行修改")
    wb.atomic_write(run / "events.pending.json", wb.json_bytes(journal))
    try:
        if before[attachment] is None:
            wb.atomic_write(attachment, source_bytes)
        source_local.unlink()
        for path, data in pending.items():
            wb.atomic_write(path, data)
        errors = wb.validate_dataset()
        if errors:
            raise ValueError("迁移后校验失败：" + "; ".join(errors[:20]))
        current_metadata = case_metadata.expand_metadata(wb.read_json(metadata_path), case_dir, row)
        if current_metadata != metadata:
            raise ValueError("迁移后 metadata 展开内容不一致")
        if attachment.read_bytes() != source_bytes:
            raise ValueError("迁移后附件字节变化")
        wb.atomic_write(run / "applied.json", wb.json_bytes(dict(journal,
            manifest_sha256=wb.sha256(manifest_path), integrity_sha256=_sha(seal_bytes))))
    except BaseException as exc:
        for path in reversed(list(dict.fromkeys([source_local, attachment, *pending.keys()]))):
            original = before.get(path)
            if original is None:
                path.unlink(missing_ok=True)
            else:
                wb.atomic_write(path, original)
        wb.atomic_write(run / "failed.json", wb.json_bytes(dict(journal, error=str(exc))))
        raise
    finally:
        (run / "events.pending.json").unlink(missing_ok=True)
    return 1


def relocate(wb, run: Path, reason: str) -> int:
    try:
        return _apply(wb, Path(run), reason)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise wb.WorkbenchError(str(exc)) from exc
