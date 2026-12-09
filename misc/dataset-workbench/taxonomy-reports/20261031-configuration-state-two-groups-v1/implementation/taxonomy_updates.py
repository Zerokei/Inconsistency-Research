"""Apply an explicitly requested taxonomy regrouping as one sealed transaction."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import hashlib
import re


def _check_parents(wb, parents: dict) -> None:
    for relative, expected in parents.items():
        name = PurePosixPath(relative)
        if name.is_absolute() or ".." in name.parts or name.as_posix() != relative:
            raise ValueError("父文件路径必须是仓库内规范相对路径")
        path = (wb.ROOT / relative).resolve()
        path.relative_to(wb.ROOT.resolve())
        if wb.sha256(path) != expected:
            raise ValueError("分类重组父版本已变化：" + relative)


def _with_reason_field(wb, source: str) -> str:
    """Some valid older case pages store only a summary and per-label reasons."""
    match, section = wb.classification_section(source)
    if re.search(r'<(?:div|p)\b[^>]*data-field=[\"\']reason[\"\']', section, re.I):
        return source
    section = section.replace("</section>", '<p data-field="reason"></p></section>', 1)
    return source[:match.start()] + section + source[match.end():]


def _apply(wb, run: Path, reason: str) -> int:
    run = run.resolve()
    run.relative_to((wb.WORKBENCH / "taxonomy-runs").resolve())
    if (run / "applied.json").exists() or (run / "events.pending.json").exists():
        raise ValueError("分类重组 run 已应用或存在未完成事务")
    if not reason.strip():
        raise ValueError("必须记录分类重组原因")
    seal = wb.read_json(run / "integrity.json")
    inventory = seal.get("files_sha256", {})
    if seal.get("schema_version") != 1 or "plan.json" not in inventory:
        raise ValueError("分类重组封存不完整")
    for relative, expected in inventory.items():
        name = PurePosixPath(relative)
        if name.is_absolute() or ".." in name.parts or name.as_posix() != relative:
            raise ValueError("封存路径不可越界")
        path = (run / relative).resolve()
        path.relative_to(run)
        if wb.sha256(path) != expected:
            raise ValueError("分类重组封存输入已变化：" + relative)
    plan_bytes = (run / "plan.json").read_bytes()
    seal_bytes = (run / "integrity.json").read_bytes()
    plan = wb.read_json(run / "plan.json")
    if plan.get("schema_version") != 1 or not isinstance(plan.get("user_decision"), str) or not plan["user_decision"].strip():
        raise ValueError("分类重组必须记录用户明确决定")
    parents = plan["parent_files_sha256"]
    for required in ("datasets/manifest.json", "datasets/ac_categories.json"):
        if required not in parents:
            raise ValueError("分类重组缺少 manifest 或分类父哈希")
    _check_parents(wb, parents)
    errors = wb.validate_dataset()
    if errors:
        raise ValueError("分类重组前校验失败：" + "; ".join(errors[:10]))
    manifest, categories, rows = wb.load_state()
    original_manifest = deepcopy(manifest)
    for change in plan["category_definitions"]:
        name = change["name"]
        previous_name = change.get("previous_name", name)
        definition = {key: deepcopy(value) for key, value in change.items() if key not in {"name", "previous_name"}}
        if (name == "_retired" or "cases" in definition
                or not all(isinstance(definition.get(key), str) and definition[key].strip()
                           for key in ("id", "label", "definition", "description"))):
            raise ValueError("分类定义必须完整，案例归属只能通过 case_changes 调整")
        if previous_name != name:
            if name in categories or previous_name not in categories or previous_name == "_retired":
                raise ValueError("分类显示名称迁移的父名称或目标名称无效")
            categories[name] = categories.pop(previous_name)
        if name in categories:
            if categories[name]["id"] != definition["id"]:
                raise ValueError("分类重组不得重命名既有稳定 ID")
            categories[name].update(definition)
        else:
            categories[name] = dict(definition, cases={})
    by_id = wb.categories_map(categories)
    numbers = [c["number"] for c in by_id.values() if "number" in c]
    if len(numbers) != len(set(numbers)):
        raise ValueError("分类编号重复")
    changes = plan["case_changes"]
    if not isinstance(changes, list) or not changes or len({c["case_id"] for c in changes}) != len(changes):
        raise ValueError("case_changes 必须非空且案内唯一")
    pending = {}
    events = []
    for change in changes:
        cid = change["case_id"]
        row = rows[cid]
        if row["status"] != "classified":
            raise ValueError("分类重组仅调整已纳入案例，不改变归属")
        detail_path = wb.case_directory(row) / "description/index.html"
        if wb.rel(detail_path) not in parents:
            raise ValueError("缺少案例 HTML 父哈希：" + cid)
        current, _ = wb.current_classification(detail_path)
        additions, removals = change["add"], change["remove"]
        if (not isinstance(additions, dict) or not isinstance(removals, list)
                or any(pid not in current["pattern_ids"] for pid in removals)
                or any(pid not in by_id for pid in additions)
                or set(additions).intersection(removals)
                or any(not isinstance(text, str) or not text.strip() for text in additions.values())):
            raise ValueError("新增/移除分类或分类摘要无效：" + cid)
        desired = list(dict.fromkeys([pid for pid in current["pattern_ids"] if pid not in removals] + list(additions)))
        if not desired:
            raise ValueError("不得使已纳入案例失去全部分类")
        summaries = {}
        for pid in desired:
            previous = by_id[pid]["cases"].get(cid, {})
            text = additions.get(pid, current["pattern_summaries"].get(pid, previous.get("summary", current["summary"])))
            summaries[pid] = (by_id[pid]["label"], text)
        summary = change.get("summary", current["summary"])
        updated_reason = current["reason"] + "\n\n" + change["reason"]
        detail = wb.set_classification_html(_with_reason_field(wb, detail_path.read_text()), "classified", desired, summary,
            updated_reason, plan["user_decision"] + "\n" + change["reason"], summaries, set(additions))
        pending[detail_path] = detail.encode("utf-8")
        for group in categories.values():
            if isinstance(group, dict):
                group["cases"].pop(cid, None)
        for pid in desired:
            by_id[pid]["cases"][cid] = {"summary": summaries[pid][1]}
        row["pattern_ids"] = desired
        if isinstance(row.get("ground_truth"), dict):
            row["ground_truth"].update(summary=summary, reason=updated_reason)
        for key in ("description_sha256", "detail_sha256"):
            if key in row:
                row[key] = hashlib.sha256(pending[detail_path]).hexdigest()
        events.append({"case_id": cid, "before": current["pattern_ids"], "after": desired,
                       "finding_ids": change.get("finding_ids", []), "reason": change["reason"]})
    now = datetime.now(timezone.utc).isoformat()
    retirements = []
    retiring = plan.get("retire_categories", [])
    if not isinstance(retiring, list) or len({c["id"] for c in retiring}) != len(retiring):
        raise ValueError("停用分类必须逐项唯一登记")
    retiring_ids = {c["id"] for c in retiring}
    for retirement in retiring:
        pid = retirement["id"]
        category = by_id[pid]
        if category["cases"] or any(pid in row.get("pattern_ids", []) for row in rows.values()):
            raise ValueError("分类仍有关联案例，不能停用：" + pid)
        replacements = retirement.get("replacement_pattern_ids")
        if (not isinstance(replacements, list) or not replacements or len(replacements) != len(set(replacements))
                or any(target not in by_id or target in retiring_ids for target in replacements)
                or not isinstance(retirement.get("reason"), str) or not retirement["reason"].strip()):
            raise ValueError("停用分类必须指定有效替代类别及原因")
        if any(c["id"] == pid for c in categories.get("_retired", [])):
            raise ValueError("停用分类 ID 已存在于历史记录")
        record = {key: category[key] for key in ("id", "name", "label", "number") if key in category}
        record.update(retiredAt=now[:10], reason=retirement["reason"], replacementPatternIds=replacements)
        categories.setdefault("_retired", []).append(record)
        categories.pop(category["name"])
        retirements.append(record)
    manifest["registry_version"] = int(manifest.get("registry_version", 1)) + 1
    manifest["updated_at"] = now[:10]
    manifest.setdefault("taxonomy_runs", []).append({"run": wb.rel(run), "reason": reason,
        "case_ids": [e["case_id"] for e in events], "retired_pattern_ids": [c["id"] for c in retiring],
        "integrity_sha256": hashlib.sha256(seal_bytes).hexdigest()})
    wb.refresh_counts(manifest)
    for cid, old_row in wb.case_manifest(original_manifest).items():
        new_row = rows[cid]
        for key in ("status", "directory", "source_files", "assets", "evaluation_reference", "case_json_sha256", "metadata_sha256"):
            if new_row.get(key) != old_row.get(key):
                raise ValueError("分类重组意外改变源码、GT 或案例身份：" + cid)
    pending[wb.DATA / "ac_categories.json"] = wb.json_bytes(categories)
    pending[wb.DATA / "manifest.json"] = wb.json_bytes(manifest)
    _check_parents(wb, parents)
    if (run / "plan.json").read_bytes() != plan_bytes or (run / "integrity.json").read_bytes() != seal_bytes:
        raise ValueError("准备期间分类计划已变化")
    before = {path: path.read_bytes() for path in pending}
    for path, content in before.items():
        wb.atomic_write(run / "before" / path.relative_to(wb.ROOT), content)
    event = {"schema_version": 1, "applied_at": now, "reason": reason, "user_decision": plan["user_decision"],
        "parent_files_sha256": parents, "input_integrity_sha256": hashlib.sha256(seal_bytes).hexdigest(),
        "case_changes": events, "retired_categories": retirements}
    wb.atomic_write(run / "events.pending.json", wb.json_bytes(event))
    try:
        for path, content in pending.items():
            wb.atomic_write(path, content)
        errors = wb.validate_dataset()
        if errors:
            raise ValueError("分类重组后校验失败：" + "; ".join(errors[:10]))
        wb.atomic_write(run / "applied.json", wb.json_bytes({**event,
            "manifest_sha256": wb.sha256(wb.DATA / "manifest.json"),
            "categories_sha256": wb.sha256(wb.DATA / "ac_categories.json"),
            "output_sha256": {wb.rel(path): wb.sha256(path) for path in pending}}))
    except BaseException:
        for path, content in before.items():
            wb.atomic_write(path, content)
        raise
    finally:
        (run / "events.pending.json").unlink(missing_ok=True)
    return len(events)


def apply(wb, run: Path, reason: str) -> int:
    try:
        return _apply(wb, run, reason)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise wb.WorkbenchError(str(exc)) from exc
