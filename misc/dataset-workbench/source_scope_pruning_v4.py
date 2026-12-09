"""Remove approved test-only sections; preserve prior reviews by reversible rebinding."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import tempfile

import case_metadata
import evaluation_references as refs
import metadata_layout


POLICY = "explicit-flattened-test-sections-v4"
MARKER = re.compile(rb"^// File ([^\r\n]+)\r?\n?$")
VADER_HELPER_SOURCE = "ae457c3aca62563851f74fcbfde34b1be5e5ab512d68d8b0e5475680405db9fc"
VADER_HELPERS = {"contracts/Attack.sol", "contracts/Token1.sol", "contracts/Token2.sol"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prune(raw, selected):
    """Delete whole approved source sections; preserve every retained byte."""
    lines = raw.splitlines(keepends=True)
    markers = [(i, m.group(1).decode()) for i, line in enumerate(lines)
               if (m := MARKER.fullmatch(line))]
    names = [name for _, name in markers]
    if len(names) != len(set(names)):
        raise ValueError("Flattened source markers are not unique")
    if not selected or len(selected) != len(set(selected)) or not set(selected) <= set(names):
        raise ValueError("Selected sections must be present and unique")
    helpers = VADER_HELPERS if sha(raw) == VADER_HELPER_SOURCE else set()
    if any((not name.startswith(("contracts/mock/", "contracts/mocks/", "contracts/test/", "contracts/tests/")) and name not in helpers) or not name.endswith(".sol")
           or ".." in Path(name).parts for name in selected):
        raise ValueError("Only explicit mocks or exact-source approved Vader test helpers are eligible")
    excluded, removed = [], set()
    for index, (start, name) in enumerate(markers):
        end = markers[index + 1][0] if index + 1 < len(markers) else len(lines)
        if name in selected:
            section = b"".join(lines[start:end])
            contracts = re.findall(rb"^\s*(?:abstract\s+)?(?:contract|library|interface)\s+(\w+)", section, re.M)
            excluded.append({"original_path": name, "start_line": start + 1, "end_line": end,
                             "sha256": sha(section), "contracts": [n.decode() for n in contracts]})
            removed.update(range(start + 1, end + 1))
    mapping, kept = {}, []
    for old, line in enumerate(lines, 1):
        if old not in removed:
            kept.append(line)
            mapping[old] = len(kept)
    return b"".join(kept), mapping, excluded


def remap_span(start, end, mapping):
    if not isinstance(start, int) or not isinstance(end, int) or start > end:
        raise ValueError("Invalid source span")
    if any(line not in mapping for line in range(start, end + 1)):
        raise ValueError("A registered evidence/snippet span intersects removed mock code")
    return mapping[start], mapping[end]


def remap_snippet(snippet, mapping, new_sha):
    out = deepcopy(snippet)
    out["start"], out["end"] = remap_span(out["start"], out["end"], mapping)
    if "sha256" in out:
        out["sha256"] = new_sha
    for note in out.get("notes", []):
        for key in ("from", "to"):
            if key in note:
                note[key] = remap_span(note[key], note[key], mapping)[0]
    return out


def remap_html(detail, basename, mapping):
    # Source spans and their annotations stay verbatim; only coordinates move.
    reference_block = None
    placeholder = "<!-- source-scope-reference-placeholder -->"
    if refs.START in detail:
        if detail.count(refs.START) != 1 or detail.count(refs.END) != 1 or placeholder in detail:
            raise ValueError("Reference display markers must be unique")
        start, end = detail.index(refs.START), detail.index(refs.END) + len(refs.END)
        reference_block = detail[start:end]
        detail = detail[:start] + placeholder + detail[end:]
    pattern = re.compile(r'(<(?:article|section)\b[^>]*data-record-type="snippet"[^>]*>)(.*?)(?=<(?:article|section)\b[^>]*data-record-type="snippet"|\Z)', re.S)
    def replace(match):
        opening, body = match.groups()
        if f'data-source-file="{basename}"' not in opening:
            return match.group()
        legacy = re.search(r'data-legacy-json="([^"]+)"', opening)
        if legacy:
            value = remap_snippet(json.loads(html.unescape(legacy[1])), mapping, "unused")
            opening = opening[:legacy.start(1)] + html.escape(json.dumps(value, ensure_ascii=False, separators=(",", ":")), quote=True) + opening[legacy.end(1):]
        opening = re.sub(r'(data-(?:start|end)=")(\d+)(")',
                         lambda m: m[1] + str(mapping[int(m[2])]) + m[3], opening)
        for pattern in (r'(snippet-\d+-L)(\d+)', r'(#L)(\d+)',
                        r'(class="line-no">)(\d+)', r'(data-(?:line|from|to)=")(\d+)'):
            body = re.sub(pattern, lambda m: m[1] + str(mapping[int(m[2])]), body)
        body = re.sub(re.escape(basename) + r':(\d+)[–-](\d+)',
                      lambda m: f'{basename}:{mapping[int(m[1])]}–{mapping[int(m[2])]}', body)
        body = re.sub(r'(打开登记源码行 )(\d+)[–-](\d+)',
                      lambda m: f'{m[1]}{mapping[int(m[2])]}–{mapping[int(m[3])]}', body)
        return opening + body
    out = pattern.sub(replace, detail)
    return out.replace(placeholder, reference_block) if reference_block is not None else out


def prepare(wb, run, case_id, source_path, request, *, selected=None, scope_evidence=None):
    run = Path(run).resolve()
    run.relative_to((wb.WORKBENCH / "source-scope-pruning-runs").resolve())
    if run.exists():
        raise ValueError("A new scope-pruning run is required")
    _, _, rows = wb.load_state()
    row = rows[case_id]
    case_dir = wb.case_directory(row)
    source = case_dir / source_path
    if source.is_symlink() or source.resolve().parent != (case_dir / "buggy").resolve():
        raise ValueError("Only a registered direct buggy source is supported")
    registered = [s for s in row["source_files"] if s["path"] == wb.rel(source)]
    raw = source.read_bytes()
    if len(registered) != 1 or registered[0]["sha256"] != sha(raw):
        raise ValueError("Source identity differs")
    if selected is None:
        raise ValueError("Explicit section selection is required")
    if not scope_evidence or set(scope_evidence) != set(selected) or any(not v for v in scope_evidence.values()):
        raise ValueError("Each selected source section needs purpose/scope evidence")
    new, mapping, excluded = prune(raw, selected)
    parents = [wb.DATA / "manifest.json", wb.DATA / "ac_categories.json", source,
               case_dir / "description/case.json", case_dir / "description/index.html"]
    metadata = wb.read_json(case_dir / "description/case.json")
    parents += [case_dir / "description" / p for p in case_metadata.detail_paths(metadata).values()]
    plan = {"schema_version": 1, "policy_id": POLICY, "case_id": case_id,
            "source_path": source_path, "user_decision": request, "selected_sections": selected,
            "scope_evidence": scope_evidence,
            "old_sha256": sha(raw), "sha256": sha(new), "old_line_count": len(raw.splitlines()),
            "line_count": len(new.splitlines()), "excluded_sections": excluded,
            "parent_files_sha256": {wb.rel(p): wb.sha256(p) for p in parents},
            "known_finding_facts_change": False, "historical_runs_change": False}
    run.mkdir(parents=True)
    wb.atomic_write(run / "original.sol", raw)
    wb.atomic_write(run / "filtered.sol", new)
    wb.atomic_write(run / "line-map.json", wb.json_bytes({str(k): v for k, v in mapping.items()}))
    wb.atomic_write(run / "plan.json", wb.json_bytes(plan))
    return plan


def seal(wb, run):
    run = Path(run)
    if (run / "integrity.json").exists():
        raise ValueError("Cannot overwrite an existing seal")
    wb.atomic_write(run / "integrity.json", wb.json_bytes({
        p.relative_to(run).as_posix(): wb.sha256(p) for p in sorted(run.rglob("*")) if p.is_file()}))


def rebind_finding(finding, source_path, mapping, old_sha, new_sha, run, now):
    """Preserve a real prior decision; only source coordinates and hashes may change."""
    parent = deepcopy(finding)
    if parent["review"]["reviewed_content_sha256"] != refs.content_hash(parent):
        raise ValueError("Prior review content binding differs")
    for entry in finding["source_scope"]["files"]:
        if entry["path"] == source_path:
            if entry["sha256"] != old_sha:
                raise ValueError("Prior source binding differs")
            entry["sha256"] = new_sha
    for entry in finding["locations"] + finding["evidence"]:
        if entry.get("path") == source_path:
            entry["start_line"], entry["end_line"] = remap_span(entry["start_line"], entry["end_line"], mapping)
            if "sha256" in entry:
                if entry["sha256"] != old_sha:
                    raise ValueError("Prior evidence source binding differs")
                entry["sha256"] = new_sha
    restored = deepcopy(finding)
    inverse = {new: old for old, new in mapping.items()}
    for entry in restored["source_scope"]["files"]:
        if entry["path"] == source_path:
            entry["sha256"] = old_sha
    for entry in restored["locations"] + restored["evidence"]:
        if entry.get("path") == source_path:
            entry["start_line"] = inverse[entry["start_line"]]
            entry["end_line"] = inverse[entry["end_line"]]
            if "sha256" in entry:
                entry["sha256"] = old_sha
    if restored != parent:
        raise ValueError("Source rebinding changed facts or prior review")
    finding["review"]["reviewed_content_sha256"] = refs.content_hash(finding)
    finding["review"].setdefault("source_rebindings", []).append({
        "type": "mechanical_source_rebind", "agent": "Codex/source_scope_pruning_v4",
        "at": now, "run": run, "source_path": source_path,
        "old_source_sha256": old_sha, "source_sha256": new_sha,
        "parent_review": deepcopy(parent["review"]),
        "new_content_sha256": refs.content_hash(finding),
        "prior_decision_preserved": True, "new_human_review": False,
        "facts_quotes_and_qualifications_unchanged": True})


def validate_compilation(wb, run, compilation, old, new, excluded):
    """Replay artifact comparisons, including metadata in embedded child contracts."""
    for name, digest in compilation["artifact_sha256"].items():
        p = run / name
        if p.is_symlink() or not p.resolve().is_relative_to(run) or wb.sha256(p) != digest:
            raise ValueError("Compiler artifact binding differs")
    outputs = {}
    for mode, suffix in (("default", ""), ("metadata_hash_none", ".no-metadata-hash")):
        for kind, raw in (("original", old), ("filtered", new)):
            inp = wb.read_json(run / f"{kind}{suffix}.input.json")
            if set(inp["sources"]) != {"Input.sol"} or inp["sources"]["Input.sol"] != {"content": raw.decode()}:
                raise ValueError("Compiler input differs from approved source bytes")
            expected = {"outputSelection": {"*": {"*": ["abi", "evm.bytecode.object", "evm.deployedBytecode.object"]}}}
            if suffix:
                expected["metadata"] = {"bytecodeHash": "none"}
            if inp["settings"] != expected:
                raise ValueError("Verification compiler settings differ")
            out = wb.read_json(run / f"{kind}{suffix}.compiler-output.json")
            if any(e["severity"] == "error" for e in out.get("errors", [])):
                raise ValueError("Compilation has errors")
            outputs[mode, kind] = out["contracts"]["Input.sol"]
    removed = {n for s in excluded for n in s["contracts"]}
    for mode in ("default", "metadata_hash_none"):
        a, b = outputs[mode, "original"], outputs[mode, "filtered"]
        if set(b) - set(a) or set(a) - set(b) != removed:
            raise ValueError("Compiled contract scope differs")
        for name, contract in b.items():
            if a[name]["abi"] != contract["abi"]:
                raise ValueError("Retained ABI differs")
            if mode == "metadata_hash_none" and any(a[name]["evm"][key]["object"] != contract["evm"][key]["object"]
                    for key in ("bytecode", "deployedBytecode")):
                raise ValueError("Retained canonical executable bytecode differs")
    if compilation.get("bytecode_comparison_mode") != "same_default_settings_and_symmetric_metadata_bytecodeHash_none":
        raise ValueError("Missing explicit metadata comparison policy")


def apply(wb, run, reason):
    run = Path(run).resolve()
    run.relative_to((wb.WORKBENCH / "source-scope-pruning-runs").resolve())
    if any((run / n).exists() for n in ("applied.json", "events.pending.json", "failed.json")):
        raise ValueError("Scope-pruning run was already attempted")
    inventory = wb.read_json(run / "integrity.json")
    if set(inventory) != {p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file() and p.name != "integrity.json"}:
        raise ValueError("Scope-pruning inventory differs")
    for name, digest in inventory.items():
        path = run / name
        if path.is_symlink() or path.resolve().is_relative_to(run) is False or wb.sha256(path) != digest:
            raise ValueError("Scope-pruning seal differs")
    plan = wb.read_json(run / "plan.json")
    if plan["policy_id"] != POLICY or not plan["user_decision"] or not reason.strip():
        raise ValueError("Missing scope authorization")
    if set(plan.get("scope_evidence", {})) != set(plan["selected_sections"]) or any(
            not v for v in plan["scope_evidence"].values()):
        raise ValueError("Missing per-section scope evidence")
    old, new = (run / "original.sol").read_bytes(), (run / "filtered.sol").read_bytes()
    expected, mapping, excluded = prune(old, plan["selected_sections"])
    if (expected != new or sha(old) != plan["old_sha256"] or sha(new) != plan["sha256"]
            or excluded != plan["excluded_sections"]
            or {str(k): v for k, v in mapping.items()} != wb.read_json(run / "line-map.json")):
        raise ValueError("Pruning is not the exact approved byte deletion")
    before = {}
    for name, digest in plan["parent_files_sha256"].items():
        path = wb.ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(wb.ROOT) or wb.sha256(path) != digest:
            raise ValueError("Integration parent changed: " + name)
        before[path] = path.read_bytes()
    compilation = wb.read_json(run / "compilation.json")
    if (compilation.get("status") != "passed" or compilation.get("source_sha256") != sha(new)
            or compilation.get("old_source_sha256") != sha(old)
            or compilation.get("retained_contract_abis_identical") is not True
            or compilation.get("retained_executable_bytecode_identical") is not True):
        raise ValueError("Missing successful compilation and retained-code equivalence checks")
    validate_compilation(wb, run, compilation, old, new, excluded)
    manifest, _, rows = wb.load_state()
    row = rows[plan["case_id"]]
    case_dir = wb.case_directory(row)
    if case_dir.parent != wb.DATA / "test_cases":
        raise ValueError("Only test cases are supported")
    source = case_dir / plan["source_path"]
    if source.read_bytes() != old:
        raise ValueError("Source changed")
    meta_path, html_path = case_dir / "description/case.json", case_dir / "description/index.html"
    raw_meta = wb.read_json(meta_path)
    metadata = case_metadata.expand_metadata(raw_meta, case_dir, row)
    reference = metadata["evaluation_reference"]
    parent_reference = deepcopy(reference)
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    for finding in reference["findings"]:
        rebind_finding(finding, plan["source_path"], mapping, sha(old), sha(new), wb.rel(run), now)
    reference["revision"] += 1
    event = {"policy_id": POLICY, "run": wb.rel(run), "case_id": plan["case_id"], "reason": reason,
             "source_path": plan["source_path"], "old_sha256": sha(old), "sha256": sha(new),
             "excluded_sections": excluded, "parent_reference_revision": parent_reference["revision"],
             "reference_revision": reference["revision"],
             "old_to_new_ids": [{"old_id": f["id"], "new_ids": [f["id"]]} for f in reference["findings"]]}
    for collection, path_key in ((metadata["sources"], "../" + plan["source_path"]),
                                 (row["source_files"], wb.rel(source))):
        matches = [s for s in collection if s["path"] == path_key]
        if len(matches) != 1 or matches[0]["sha256"] != sha(old):
            raise ValueError("Source registration differs")
        record = matches[0]
        record.update(sha256=sha(new), line_count=len(new.splitlines()),
                      source_flags=sorted(set(record.get("source_flags", [])) | {"scope-pruned"}),
                      source_transform={"policy_id": POLICY, "run": wb.rel(run), "original_sha256": sha(old)})
        record["reviewed_snippets"] = [remap_snippet(s, mapping, sha(new)) for s in record.get("reviewed_snippets", [])]
    for key in ("snippets", "reviewed_snippets"):
        row[key] = [remap_snippet(s, mapping, sha(new)) if s.get("source_path") == wb.rel(source) else s
                    for s in row.get(key, [])]
    metadata["source_records"].setdefault("source_scope_prunings", []).append(event)
    with tempfile.TemporaryDirectory() as temp:
        check = Path(temp) / plan["case_id"]
        shutil.copytree(case_dir, check)
        (check / plan["source_path"]).write_bytes(new)
        source_map = {str((wb.ROOT / s["path"]).relative_to(case_dir)): s["sha256"] for s in row["source_files"]}
        errors = refs.validate_reference(check, reference, source_map)
        if errors:
            raise ValueError("Reference rebind failed: " + "; ".join(errors))
    detail = html_path.read_text()
    start, end = detail.index(refs.START), detail.index(refs.END) + len(refs.END)
    detail = detail[:start] + refs.render(reference) + detail[end:]
    detail = remap_html(detail, source.name, mapping)
    note = f'<section data-record-type="source-scope-pruning"><h2>检测源码范围清理</h2><p>{html.escape(reason)}。删除 {len(excluded)} 个明确的测试辅助或 Mock 源码段；保留源码字节、GT 身份、漏洞事实与既有人工裁决，仅更新证据行号及源码哈希。</p></section>\n'
    head, close, tail = detail.rpartition("</article>")
    detail = head + note + close + tail
    compact, details = case_metadata.split_metadata(metadata, version=raw_meta["metadata_schema_version"])
    pending = {source: new, meta_path: wb.json_bytes(compact)}
    pending.update({case_dir / "description" / name: data for name, data in details.items()})
    case_metadata.register_details(row, case_dir, wb.ROOT, details)
    pending[html_path] = metadata_layout.render_links(detail, compact).encode()
    for keys, path in ((["case_json_sha256", "metadata_sha256"], meta_path),
                       (["description_sha256", "detail_sha256"], html_path)):
        for key in keys:
            if key in row:
                row[key] = sha(pending[path])
    row["evaluation_reference"] = refs.summary(reference)
    manifest["registry_version"] += 1
    manifest["updated_at"] = now[:10]
    manifest.setdefault("source_scope_pruning_runs", []).append(event)
    manifest["evaluation_references"].setdefault("revisions", []).append({
        "run": wb.rel(run), "case_id": plan["case_id"], "parent_revision": parent_reference["revision"],
        "revision": reference["revision"], "integrity_sha256": wb.sha256(run / "integrity.json")})
    pending[wb.DATA / "manifest.json"] = wb.json_bytes(manifest)
    if not set(pending) <= set(before):
        raise ValueError("Unbound output path")
    for path, data in before.items():
        if path.read_bytes() != data:
            raise ValueError("Concurrent dataset change")
        wb.atomic_write(run / "before" / path.relative_to(wb.ROOT), data)
    for path, data in pending.items():
        wb.atomic_write(run / "after" / path.relative_to(wb.ROOT), data)
    journal = {"event": event, "user_decision": plan["user_decision"], "new_model_calls": 0,
               "before_sha256": {wb.rel(p): sha(b) for p, b in before.items()},
               "after_sha256": {wb.rel(p): sha(b) for p, b in pending.items()}}
    wb.atomic_write(run / "events.pending.json", wb.json_bytes(journal))
    try:
        for path, data in pending.items():
            wb.atomic_write(path, data)
        errors = wb.validate_dataset()
        if errors:
            raise ValueError("Dataset validation failed: " + "; ".join(errors[:20]))
        wb.atomic_write(run / "applied.json", wb.json_bytes(journal))
    except BaseException as exc:
        for path in pending:
            wb.atomic_write(path, before[path])
        wb.atomic_write(run / "failed.json", wb.json_bytes(dict(journal, error=str(exc))))
        raise
    finally:
        (run / "events.pending.json").unlink(missing_ok=True)
    return len(excluded)
