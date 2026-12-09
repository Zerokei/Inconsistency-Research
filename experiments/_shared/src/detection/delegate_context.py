"""Attach registered delegate-code context to one already selected audit task."""
from copy import deepcopy
import json

from .curated import bound_receiver
from .instance_bindings import _compile_sources, _contract, _inside, _path, _read, _source_hashes
from .task_builder import Source, _hierarchy, scope_rules


def attach_delegate_context(registry, case_id, task, *, root, snapshot_path, from_instance, max_lines=600):
    case = registry.get_case(case_id)
    directory = _path(case["directory"])
    case_root = _inside(root.resolve(), directory)
    hashes = _source_hashes(case, directory)
    if max_lines < 0:
        raise ValueError("negative context budget")
    bindings = registry.instance_bindings(case_id, root=root)
    owner = bindings["instances"].get(from_instance)
    if not bindings["instances"]:
        return deepcopy(task)
    if not owner:
        raise ValueError("unknown source instance")
    if "source_unit" not in owner:
        raise ValueError("delegate context requires a contract as its source")
    if not _path(snapshot_path).is_relative_to("description/assets/storage-snapshots"):
        raise ValueError("expected a registered storage snapshot")
    asset, = [a for a in case["assets"] if a["path"] == str(directory / snapshot_path)]
    snapshot = json.loads(_read(_inside(case_root, _path(snapshot_path)), asset["sha256"]))
    def matches_instance(key):
        return all(snapshot["instances"].get(key, {}).get(k) == v for k, v in bindings["instances"][key].items())
    if not matches_instance(from_instance):
        raise ValueError("source instance differs from the historical snapshot")
    raw = {u: _read(_inside(case_root, _path(u)), h) for u, h in hashes.items()}
    sources = {u: b.decode() for u, b in raw.items()}
    owner_unit = owner["source_unit"]
    file_id, entry_line, _ = task["observations"]["entry"]
    matches = [u for u, digest in hashes.items() if digest[:10] == file_id]
    if len(matches) != 1:
        raise ValueError("entry source is missing or ambiguous")
    unit = matches[0]
    scopes = {str(_path(r["path"]).relative_to(directory)): r.get("target_scope") for r in case["source_files"]}
    scope = scope_rules.require_scope_coverage(raw[unit], scopes[unit])
    if scope and any(s["start_line"] <= entry_line <= s["end_line"] for s in scope["dependency_only_sections"]):
        raise ValueError("entry belongs to a dependency-only section")
    ast = _compile_sources(sources, [owner_unit], task_evidence=True)[owner_unit]
    hierarchy = _hierarchy(ast, _contract(ast, owner_unit, owner["contract"]))
    field_ids = {f["id"]: (u, c["name"], f["name"]) for u, c in hierarchy for f in c["fields"]}
    source = Source(raw[unit])
    method, = [m for u, c in hierarchy if u == unit for m in c["methods"]
               if m["implemented"] and source.span(m).start == entry_line]
    result = deepcopy(task)
    docs = {d["file"]: d for d in result["documents"]}
    visible = {int(line.split(" ", 1)[0]) for line in docs[file_id]["lines"]}
    budget = max_lines
    for call in method["calls"]:
        loc = source.span(call).start
        if loc not in visible or call.get("operation") != "delegatecall" or call.get("receiver") not in field_ids:
            continue
        u, declarer, name = field_ids[call["receiver"]]
        target = bound_receiver(bindings, from_instance, u, declarer, name)
        if not target or "source_unit" not in target:
            continue
        tid = target["instance"]
        if not matches_instance(tid):
            raise ValueError("target instance differs from the historical snapshot")
        field = {"source_unit": u, "declaring_contract": declarer, "name": name}
        slots = [(int(s["word"], 16) >> (8 * f["offset_bytes"])) & ((1 << 160) - 1)
                 for s in snapshot["storage"] if s["instance"] == from_instance for f in s.get("fields", [])
                 if f["type"] == "address" and all(f.get(k) == v for k, v in field.items())]
        if slots != [int(snapshot["instances"][tid]["address"], 16)]:
            raise ValueError("historical field does not uniquely bind the target")
        target_unit = target["source_unit"]
        closure = _compile_sources(sources, [target_unit], task_evidence=True)[target_unit]
        additions = {}
        for dep in sorted(closure, key=lambda dep: (dep != target_unit, dep)):
            scope_rules.require_scope_coverage(raw[dep], scopes[dep])
            short = hashes[dep][:10]
            if sum(h.startswith(short) for h in hashes.values()) != 1:
                raise ValueError("ambiguous source identifier")
            existing = {int(line.split(" ", 1)[0]) for line in docs.get(short, {}).get("lines", [])}
            additions[short] = [f"{i} {s.strip()}" for i, s in enumerate(Source(raw[dep]).lines, 1)
                                if s.strip() and i not in existing]
        count = sum(map(len, additions.values()))
        included = count <= budget
        if included:
            for short, lines in additions.items():
                if short not in docs:
                    docs[short] = {"file": short, "lines": []}
                    result["documents"].append(docs[short])
                docs[short]["lines"].extend(lines)
                docs[short]["lines"].sort(key=lambda line: int(line.split(" ", 1)[0]))
            budget -= count
        result.setdefault("delegate_context", []).append({
            "call": [file_id, loc], "storage_field": f"{declarer}.{name}",
            "code": [hashes[target_unit][:10], target["contract"]], "at": snapshot["at"],
            "semantics": "目标提供代码，使用调用方的存储上下文并保留 msg.sender。",
            "dispatch": "未确定唯一目标函数", "implementation_scope":
                "已附目标源码及登记的编译依赖" if included else "源码超出上下文预算，未完整附入"})
    return result
