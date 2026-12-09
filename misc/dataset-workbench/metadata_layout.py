"""Versioned, reversible storage migration; never revises research facts."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from pathlib import Path

import case_metadata
import evaluation_references as refs


START = "<!-- metadata-details:start -->"
END = "<!-- metadata-details:end -->"


def detail_links(metadata: dict) -> str:
    labels = {"source_records": "来源与导入记录", "fixed_version": "修复版本调研详情", "evaluation_reference": "Judge 证据与审核详情"}
    links = "".join(f'<li><a href="{name}">{labels[field]}</a></li>'
                    for field, name in case_metadata.detail_paths(metadata).items())
    return START + '\n<section id="metadata-details" data-record-type="metadata-details"><h2>结构化详情附件</h2><ul>' + links + "</ul></section>\n" + END


def render_links(content: str, metadata: dict) -> str:
    section = detail_links(metadata)
    if START in content or END in content:
        if content.count(START) != 1 or content.count(END) != 1:
            raise ValueError("metadata details HTML marker 异常")
        start, end = content.index(START), content.index(END) + len(END)
        return content[:start] + section + content[end:]
    prefix, closing, suffix = content.rpartition("</article>")
    if not closing:
        raise ValueError("HTML 缺少 article 结束标签")
    return prefix + section + "\n" + closing + suffix


def migrate(wb, run: Path, reason: str) -> int:
    try:
        return _migrate(wb, run, reason)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise wb.WorkbenchError(str(exc)) from exc


def _migrate(wb, run: Path, reason: str) -> int:
    run = run.resolve()
    run.relative_to((wb.WORKBENCH / "metadata-layout-runs").resolve())
    if run.exists():
        raise ValueError("拒绝覆盖已有 metadata layout run")
    if not reason.strip():
        raise ValueError("必须说明元数据布局迁移原因")
    errors = wb.validate_dataset()
    if errors:
        raise ValueError("迁移前校验失败：" + "; ".join(errors[:20]))
    manifest, _, rows = wb.load_state()
    manifest_path, categories_path = wb.DATA / "manifest.json", wb.DATA / "ac_categories.json"
    before = {manifest_path: manifest_path.read_bytes(), categories_path: categories_path.read_bytes()}
    pending, cases = {}, []
    semantic_parents = {}
    old_size = new_size = 0
    for cid, row in rows.items():
        case_dir = wb.case_directory(row)
        metadata_path = case_dir / "description/case.json"
        original = metadata_path.read_bytes()
        raw = wb.read_json(metadata_path)
        if raw.get("metadata_schema_version") == case_metadata.STORAGE_VERSION:
            continue
        expanded = case_metadata.expand_metadata(raw, case_dir, row)
        semantic_parents[cid] = deepcopy(expanded)
        compact, files = case_metadata.split_metadata(expanded)
        detail_path = case_dir / "description/index.html"
        for path in (metadata_path, detail_path):
            before[path] = path.read_bytes()
        previous_details = set(case_metadata.detail_paths(raw).values())
        for name in previous_details:
            path = case_dir / "description" / name
            before[path] = path.read_bytes()
        for name, data in files.items():
            path = case_dir / "description" / name
            if path.exists() and name not in previous_details:
                raise ValueError("详情目标已存在，拒绝覆盖：" + wb.rel(path))
            pending[path] = data
        pending[metadata_path] = wb.json_bytes(compact)
        pending[detail_path] = render_links(before[detail_path].decode("utf-8"), compact).encode("utf-8")
        for key in ("case_json_sha256", "metadata_sha256"):
            if key in row:
                row[key] = hashlib.sha256(pending[metadata_path]).hexdigest()
        for key in ("description_sha256", "detail_sha256"):
            if key in row:
                row[key] = hashlib.sha256(pending[detail_path]).hexdigest()
        case_metadata.register_details(row, case_dir, wb.ROOT, files)
        old_size += len(original)
        new_size += len(pending[metadata_path])
        cases.append({"case_id": cid, "metadata_path": wb.rel(metadata_path),
                      "parent_metadata_sha256": hashlib.sha256(original).hexdigest(),
                      "metadata_sha256": row.get("case_json_sha256", row.get("metadata_sha256")),
                      "detail_paths": case_metadata.detail_paths(compact),
                      "reference": deepcopy(row.get("evaluation_reference"))})
    if not cases:
        return 0
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    manifest["registry_version"] = int(manifest.get("registry_version", 1)) + 1
    manifest["updated_at"] = now[:10]
    manifest["metadata_layout"] = {"schema_version": case_metadata.STORAGE_VERSION, "detail_paths": case_metadata.DETAIL_PATHS,
                                  "run": wb.rel(run), "cases": len(rows)}
    pending[manifest_path] = wb.json_bytes(manifest)
    plan = {"schema_version": 1, "reason": reason, "created_at": now,
            "parent_manifest_sha256": hashlib.sha256(before[manifest_path]).hexdigest(),
            "categories_sha256": hashlib.sha256(before[categories_path]).hexdigest(),
            "cases": cases, "case_json_bytes_before": old_size, "case_json_bytes_after": new_size,
            "reference_content_changed": False, "source_scope_changed": False}
    # Seal both exact parent bytes and proposed writes before touching datasets.
    for path, data in before.items():
        wb.atomic_write(run / "before" / path.relative_to(wb.ROOT), data)
    for path, data in pending.items():
        wb.atomic_write(run / "after" / path.relative_to(wb.ROOT), data)
    wb.atomic_write(run / "plan.json", wb.json_bytes(plan))
    seal = {"schema_version": 1, "files_sha256": {
        p.relative_to(run).as_posix(): wb.sha256(p) for p in sorted(run.rglob("*")) if p.is_file()}}
    wb.atomic_write(run / "integrity.json", wb.json_bytes(seal))
    # Recheck the integration parent and newly reserved paths after staging.
    if any(p.read_bytes() != data for p, data in before.items()) or any(p.exists() for p in pending if p not in before):
        raise ValueError("迁移准备期间发生并行修改；未写入数据集")
    journal = {"schema_version": 1, "applied_at": now, "run": wb.rel(run),
               "parent_manifest_sha256": plan["parent_manifest_sha256"],
               "integrity_sha256": wb.sha256(run / "integrity.json"),
               "cases": len(cases), "case_json_bytes_before": old_size, "case_json_bytes_after": new_size,
               "model_calls": 0, "reference_content_changed": False, "source_scope_changed": False}
    wb.atomic_write(run / "events.pending.json", wb.json_bytes(journal))
    try:
        for path, data in pending.items():
            wb.atomic_write(path, data)
        errors = wb.validate_dataset()
        if errors:
            raise ValueError("迁移后校验失败：" + "; ".join(errors[:20]))
        # Lossless expansion is stronger than merely preserving a fact count.
        for case in cases:
            path = wb.ROOT / case["metadata_path"]
            row = rows[case["case_id"]]
            hydrated = case_metadata.expand_metadata(wb.read_json(path), wb.case_directory(row), row)
            if hydrated != semantic_parents[case["case_id"]]:
                raise ValueError("元数据展开结果不等于原内容：" + case["case_id"])
            if "evaluation_reference" in hydrated and refs.summary(hydrated["evaluation_reference"]) != case["reference"]:
                raise ValueError("reference 内容或审核发生变化")
        wb.atomic_write(run / "applied.json", wb.json_bytes(dict(journal, manifest_sha256=wb.sha256(manifest_path))))
    except BaseException as exc:
        for path in reversed(list(pending)):
            if path in before:
                wb.atomic_write(path, before[path])
            else:
                path.unlink(missing_ok=True)
        wb.atomic_write(run / "failed.json", wb.json_bytes(dict(journal, error=str(exc))))
        raise
    finally:
        (run / "events.pending.json").unlink(missing_ok=True)
    return len(cases)


def restore_entry(wb, run: Path, case_id: str) -> bool:
    """Recover an exact legacy-file reversion, never discard semantic edits.

    Later registry updates are allowed when this case's manifest row still
    exactly matches the committed layout transaction. A separate repair
    journal preserves the reverted file.
    """
    try:
        run = run.resolve()
        run.relative_to((wb.WORKBENCH / "metadata-layout-runs").resolve())
        applied = wb.read_json(run / "applied.json")
        manifest_path = wb.DATA / "manifest.json"
        integrity_path = run / "integrity.json"
        if wb.sha256(integrity_path) != applied.get("integrity_sha256"):
            raise ValueError("布局迁移完整封存索引已变化")
        seal = wb.read_json(integrity_path)["files_sha256"]
        actual_files = {p.relative_to(run).as_posix() for p in run.rglob("*")
                        if p.is_file() and p not in {integrity_path, run / "applied.json"}}
        post_validation_outputs = {"checks.json", "reader-checks.json"}
        if (not set(seal) <= actual_files
                or actual_files - set(seal) - {"integrity.json"} - post_validation_outputs):
            raise ValueError("布局迁移封存文件集合已变化")
        required_sealed = {"plan.json", "before/datasets/manifest.json", "after/datasets/manifest.json"}
        if not required_sealed <= set(seal):
            raise ValueError("布局迁移封存缺少关键计划或 manifest")
        for name, digest in seal.items():
            path = (run / name).resolve()
            path.relative_to(run)
            if wb.sha256(path) != digest:
                raise ValueError("布局迁移封存文件已变化")
        plan = wb.read_json(run / "plan.json")
        before_manifest_path = run / "before/datasets/manifest.json"
        after_manifest_path = run / "after/datasets/manifest.json"
        if wb.sha256(before_manifest_path) != plan.get("parent_manifest_sha256"):
            raise ValueError("布局迁移父 manifest 与计划不一致")
        if wb.sha256(after_manifest_path) != applied.get("manifest_sha256"):
            raise ValueError("布局迁移输出 manifest 与 applied 记录不一致")
        current_manifest_hash = wb.sha256(manifest_path)
        _, _, rows = wb.load_state()
        row = rows[case_id]
        after_rows = wb.case_manifest(wb.read_json(after_manifest_path))
        if case_id not in after_rows or row != after_rows[case_id]:
            raise ValueError("当前目标案例 manifest 记录已变化，拒绝覆盖")
        case_dir = wb.case_directory(row)
        metadata_path = case_dir / "description/case.json"
        relative = wb.rel(metadata_path)
        plan_cases = [item for item in plan.get("cases", [])
                      if isinstance(item, dict) and item.get("case_id") == case_id]
        if len(plan_cases) != 1 or plan_cases[0].get("metadata_path") != relative:
            raise ValueError("布局迁移计划未唯一封存目标案例入口")
        if {f"before/{relative}", f"after/{relative}"} - set(seal):
            raise ValueError("布局迁移封存缺少目标案例入口")
        proposed = (run / "after" / relative).read_bytes()
        previous = metadata_path.read_bytes()
        if previous == proposed:
            return False
        if hashlib.sha256(proposed).hexdigest() != row.get("case_json_sha256", row.get("metadata_sha256")):
            raise ValueError("封存入口与当前 manifest 不一致")
        legacy = wb.read_json(metadata_path)
        before_bytes = (run / "before" / relative).read_bytes()
        before_legacy = wb.read_json(run / "before" / relative)
        if previous != before_bytes or legacy != before_legacy:
            raise ValueError("当前入口含有事实或元数据改动，拒绝覆盖")
        compact = wb.read_json(run / "after" / relative)
        old_rows = wb.case_manifest(wb.read_json(before_manifest_path))
        old_semantics = case_metadata.expand_metadata(before_legacy, run / "before" / wb.rel(case_dir), old_rows[case_id])
        if case_metadata.expand_metadata(compact, case_dir, row) != old_semantics:
            raise ValueError("详情与当前入口内容不同，拒绝覆盖")
        now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        repair = wb.WORKBENCH / "metadata-layout-repairs" / (now + "-" + case_id)
        if repair.exists():
            raise ValueError("恢复记录已存在")
        wb.atomic_write(repair / "before.json", previous)
        event = {"schema_version": 1, "case_id": case_id, "source_run": wb.rel(run),
                 "manifest_sha256": current_manifest_hash,
                 "layout_applied_manifest_sha256": applied["manifest_sha256"],
                 "before_sha256": hashlib.sha256(previous).hexdigest(),
                 "restored_sha256": hashlib.sha256(proposed).hexdigest(),
                 "semantic_content_changed": False}
        if metadata_path.read_bytes() != previous or wb.sha256(manifest_path) != current_manifest_hash:
            raise ValueError("恢复准备期间发生并行修改")
        try:
            wb.atomic_write(metadata_path, proposed)
            errors = wb.validate_dataset()
            if errors:
                raise ValueError("恢复后校验失败：" + "; ".join(errors[:20]))
            wb.atomic_write(repair / "applied.json", wb.json_bytes(event))
        except BaseException:
            wb.atomic_write(metadata_path, previous)
            raise
        return True
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise wb.WorkbenchError(str(exc)) from exc
