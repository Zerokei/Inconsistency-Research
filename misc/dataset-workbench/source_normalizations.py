"""User-authorized, semantics-preserving Solidity source normalization.

Version 1 deliberately requires line-count preservation.  It is intended for
small syntax/compiler-compatibility rewrites whose exact replacements and
compiler evidence are sealed before the dataset transaction begins.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import html
from pathlib import Path
import shutil
import tempfile
from typing import Any

import case_metadata
import evaluation_references as refs
import metadata_layout


POLICY = "solidity-source-syntax-normalization-v1"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_abi(value: Any) -> Any:
    """Remove compiler-added presentation fields, retaining callable shape."""
    if isinstance(value, list):
        return [normalize_abi(item) for item in value]
    if isinstance(value, dict):
        return {
            key: normalize_abi(item)
            for key, item in value.items()
            if key != "stateMutability"
        }
    return value


def transform(raw: bytes, transformations: list[dict]) -> bytes:
    """Apply an ordered list of exact, count-bound UTF-8 replacements."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Normalization only supports UTF-8 Solidity sources") from exc
    if not isinstance(transformations, list) or not transformations:
        raise ValueError("At least one explicit transformation is required")
    seen: set[str] = set()
    for index, change in enumerate(transformations):
        if not isinstance(change, dict):
            raise ValueError(f"Transformation {index} must be an object")
        identity = change.get("id")
        old, new = change.get("old"), change.get("new")
        count = change.get("expected_count")
        reason = change.get("semantic_reason")
        if not isinstance(identity, str) or not identity or identity in seen:
            raise ValueError("Transformation ids must be non-empty and unique")
        seen.add(identity)
        if not isinstance(old, str) or not old or not isinstance(new, str) or old == new:
            raise ValueError(identity + ": old/new must be distinct non-empty strings")
        if type(count) is not int or count < 1:
            raise ValueError(identity + ": expected_count must be a positive integer")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(identity + ": semantic_reason is required")
        actual = text.count(old)
        if actual != count:
            raise ValueError(f"{identity}: expected {count} exact matches, found {actual}")
        text = text.replace(old, new, count)
    return text.encode("utf-8")


def _assert_invariants(old: bytes, new: bytes, invariants: list[dict]) -> None:
    if not isinstance(invariants, list) or not invariants:
        raise ValueError("Semantic invariants are required")
    for item in invariants:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError("Each semantic invariant needs an id")
        needles = item.get("required_in_old_and_new")
        explanation = item.get("explanation")
        if (not isinstance(needles, list) or not needles
                or any(not isinstance(value, str) or not value for value in needles)
                or not isinstance(explanation, str) or not explanation.strip()):
            raise ValueError(item["id"] + ": incomplete semantic invariant")
        for needle in needles:
            encoded = needle.encode("utf-8")
            if encoded not in old or encoded not in new:
                raise ValueError(item["id"] + ": invariant text is not preserved")


def prepare(
    wb: Any,
    run: Path,
    case_id: str,
    source_path: str,
    user_decision: str,
    transformations: list[dict],
    semantic_invariants: list[dict],
) -> dict:
    """Prepare an unsealed normalization run against the current registry."""
    run = Path(run).resolve()
    run.relative_to((wb.WORKBENCH / "source-normalization-runs").resolve())
    allowed_bootstrap = {"prepare.py", "compile-proof.cjs"}
    if run.exists() and any(
        path.name not in allowed_bootstrap or not path.is_file()
        for path in run.iterdir()
    ):
        raise ValueError("A new source-normalization run is required")
    if not isinstance(user_decision, str) or not user_decision.strip():
        raise ValueError("The explicit user decision is required")
    errors = wb.validate_dataset()
    if errors:
        raise ValueError("Dataset is invalid before normalization: " + "; ".join(errors[:20]))
    _, _, rows = wb.load_state()
    if case_id not in rows:
        raise ValueError("Unknown case: " + case_id)
    row = rows[case_id]
    case_dir = wb.case_directory(row)
    if case_dir.parent != wb.DATA / "test_cases":
        raise ValueError("Only registered test cases may be normalized")
    source = case_dir / source_path
    if source.is_symlink() or source.resolve().parent != (case_dir / "buggy").resolve():
        raise ValueError("Only a direct registered buggy source is supported")
    registered = [item for item in row.get("source_files", []) if item.get("path") == wb.rel(source)]
    raw = source.read_bytes()
    if len(registered) != 1 or registered[0].get("sha256") != sha(raw):
        raise ValueError("Source identity differs from the active manifest")
    normalized = transform(raw, transformations)
    _assert_invariants(raw, normalized, semantic_invariants)
    if normalized == raw:
        raise ValueError("Normalization must change the source")
    old_lines, new_lines = len(raw.splitlines()), len(normalized.splitlines())
    if old_lines != new_lines:
        raise ValueError("Policy v1 requires line-count preservation")

    meta_path = case_dir / "description/case.json"
    html_path = case_dir / "description/index.html"
    raw_meta = wb.read_json(meta_path)
    parents = [wb.DATA / "manifest.json", source, meta_path, html_path]
    parents += [case_dir / "description" / path for path in case_metadata.detail_paths(raw_meta).values()]
    plan = {
        "schema_version": 1,
        "policy_id": POLICY,
        "case_id": case_id,
        "source_path": source_path,
        "user_decision": user_decision.strip(),
        "transformations": transformations,
        "semantic_invariants": semantic_invariants,
        "old_sha256": sha(raw),
        "sha256": sha(normalized),
        "old_line_count": old_lines,
        "line_count": new_lines,
        "parent_files_sha256": {wb.rel(path): wb.sha256(path) for path in parents},
        "compiler_proof": "compiler-proof.json",
        "known_finding_facts_change": False,
        "historical_runs_change": False,
    }
    run.mkdir(parents=True, exist_ok=True)
    wb.atomic_write(run / "original.sol", raw)
    wb.atomic_write(run / "normalized.sol", normalized)
    wb.atomic_write(run / "plan.json", wb.json_bytes(plan))
    return plan


def seal(wb: Any, run: Path) -> None:
    run = Path(run).resolve()
    run.relative_to((wb.WORKBENCH / "source-normalization-runs").resolve())
    if (run / "integrity.json").exists():
        raise ValueError("Cannot overwrite an existing seal")
    required = {"original.sol", "normalized.sol", "plan.json", "compiler-proof.json",
                "old-compiler-output.json", "new-compiler-output.json", "compile-proof.cjs"}
    present = {path.name for path in run.iterdir() if path.is_file()}
    if not required <= present:
        raise ValueError("Normalization run is missing compiler evidence")
    wb.atomic_write(run / "integrity.json", wb.json_bytes({
        path.relative_to(run).as_posix(): wb.sha256(path)
        for path in sorted(run.rglob("*")) if path.is_file()
    }))


def _compiler_contracts(output: dict) -> dict[str, Any]:
    errors = output.get("errors", [])
    if not isinstance(errors, list):
        raise ValueError("Compiler errors field must be a list")
    fatal = [entry for entry in errors if (
        isinstance(entry, dict) and entry.get("severity") == "error"
    ) or (isinstance(entry, str) and "Error:" in entry)]
    if fatal:
        raise ValueError("Compiler output contains errors")
    contracts = output.get("contracts")
    if not isinstance(contracts, dict) or not contracts:
        raise ValueError("Compiler output contains no contracts")
    result = {}
    import json
    if all(isinstance(contract, dict) and isinstance(contract.get("interface"), str)
           for contract in contracts.values()):
        for name, contract in contracts.items():
            contract_name = name.rsplit(":", 1)[-1]
            if contract_name in result:
                raise ValueError("Duplicate legacy compiler contract name")
            result[contract_name] = normalize_abi(json.loads(contract["interface"]))
    else:
        for source_contracts in contracts.values():
            if not isinstance(source_contracts, dict):
                raise ValueError("Invalid standard compiler source artifact")
            for name, contract in source_contracts.items():
                if name in result or not isinstance(contract, dict) or not isinstance(contract.get("abi"), list):
                    raise ValueError("Invalid or duplicate standard compiler contract artifact")
                result[name] = normalize_abi(contract["abi"])
    return result


def _validate_compiler_proof(wb: Any, run: Path, plan: dict, old: bytes, new: bytes) -> dict:
    proof = wb.read_json(run / plan["compiler_proof"])
    if proof.get("schema_version") != 1 or proof.get("status") != "passed":
        raise ValueError("Compiler proof is not passed v1 evidence")
    if proof.get("old_source_sha256") != sha(old) or proof.get("source_sha256") != sha(new):
        raise ValueError("Compiler proof source binding differs")
    expected_versions = {
        "old": "0.4.10+commit.f0d539ae.Emscripten.clang",
        "new": "0.4.17+commit.bdeb9e52.Emscripten.clang",
    }
    for side, expected in expected_versions.items():
        compiler = proof.get(side + "_compiler")
        if not isinstance(compiler, dict) or compiler.get("version") != expected:
            raise ValueError(side + " compiler identity differs")
        module = wb.ROOT / compiler.get("module", "")
        if (not module.is_file() or module.is_symlink()
                or not module.resolve().is_relative_to(wb.ROOT)
                or wb.sha256(module) != compiler.get("module_sha256")):
            raise ValueError(side + " compiler module binding differs")
    artifacts = proof.get("artifacts")
    expected_artifacts = {
        "old-compiler-output.json": run / "old-compiler-output.json",
        "new-compiler-output.json": run / "new-compiler-output.json",
    }
    if not isinstance(artifacts, dict) or set(artifacts) != set(expected_artifacts):
        raise ValueError("Compiler artifact inventory differs")
    for name, path in expected_artifacts.items():
        if path.is_symlink() or wb.sha256(path) != artifacts[name]:
            raise ValueError("Compiler artifact hash differs: " + name)
    old_contracts = _compiler_contracts(wb.read_json(expected_artifacts["old-compiler-output.json"]))
    new_contracts = _compiler_contracts(wb.read_json(expected_artifacts["new-compiler-output.json"]))
    if old_contracts != new_contracts:
        raise ValueError("Normalized source changes the semantic ABI")
    if sorted(old_contracts) != proof.get("contracts") or proof.get("semantic_abi_identical") is not True:
        raise ValueError("Compiler proof contract summary differs")
    return proof


def _stable_finding(finding: dict) -> dict:
    """Projection that must not change during source-only normalization."""
    return {
        "id": finding["id"],
        "description": finding["description"],
        "deployment": deepcopy(finding["source_scope"]["deployment"]),
        "bindings": deepcopy(finding["source_scope"].get("bindings", [])),
        "source_paths": [item["path"] for item in finding["source_scope"]["files"]],
        "locations": deepcopy(finding["locations"]),
        "evidence": [{key: deepcopy(item[key]) for key in (
            "id", "kind", "path", "capture_scope", "origin_url", "start_line", "end_line", "supports"
        )} for item in finding["evidence"]],
        "qualifications": deepcopy(finding["qualifications"]),
    }


def _rebind_reference(
    reference: dict,
    source_path: str,
    old_sha: str,
    new_sha: str,
    normalized: bytes,
    run: str,
    now: str,
) -> dict:
    parent = deepcopy(reference)
    lines = normalized.decode("utf-8").splitlines()
    for index, finding in enumerate(reference["findings"]):
        before = _stable_finding(finding)
        for source in finding["source_scope"]["files"]:
            if source["path"] == source_path:
                if source["sha256"] != old_sha:
                    raise ValueError("Prior reference source binding differs")
                source["sha256"] = new_sha
        for evidence in finding["evidence"]:
            if evidence.get("path") != source_path:
                continue
            if evidence.get("sha256") != old_sha:
                raise ValueError("Prior evidence source binding differs")
            evidence["sha256"] = new_sha
            evidence["quote"] = "\n".join(lines[evidence["start_line"] - 1:evidence["end_line"]])
        if _stable_finding(finding) != before:
            raise ValueError("Normalization changed finding facts or coordinates")
        prior_review = deepcopy(finding["review"])
        if prior_review.get("reviewed_content_sha256") != refs.content_hash(parent["findings"][index]):
            raise ValueError("Prior review content binding differs")
        finding["review"] = {
            "status": "source_checked",
            "review_type": "agent_source_review",
            "reviewer": "Codex/source_normalization_v1",
            "reviewed_at": now,
            "reviewed_content_sha256": None,
            "note": (
                "已按封存替换与编译证明复核语法规范化后的登记源码；入口、调用者绑定、"
                "owner 写入、kill/suicide 路径、证据坐标和漏洞限定均保持，变化仅限编译兼容语法。"
            ),
            "source_normalizations": [{
                "policy_id": POLICY,
                "run": run,
                "old_source_sha256": old_sha,
                "source_sha256": new_sha,
                "parent_review": prior_review,
                "facts_and_coordinates_unchanged": True,
                "new_agent_source_review": True,
            }],
        }
        finding["review"]["reviewed_content_sha256"] = refs.content_hash(finding)
    reference["revision"] += 1
    return parent


def _update_snippet(snippet: dict, old_sha: str, new_sha: str, source: str, provenance: str) -> dict:
    out = deepcopy(snippet)
    if out.get("source_path") == source or out.get("sha256") == old_sha:
        if out.get("sha256") == old_sha:
            out["sha256"] = new_sha
        if "provenance" in out:
            out["provenance"] = provenance
    return out


def _normalization_html(reason: str, plan: dict, proof: dict, run: str) -> str:
    items = "".join(
        f"<li><code>{html.escape(item['id'])}</code>：{html.escape(item['semantic_reason'])}</li>"
        for item in plan["transformations"]
    )
    return (
        '<section data-record-type="source-normalization"><h2>源码语法规范化</h2>'
        f'<p>{html.escape(reason)}。当前登记源码由原始数据集副本派生，原文已封存在 '
        f'<code>{html.escape(run)}</code>；它不是历史源码的逐字副本。</p>'
        f'<p>编译目标为 <code>{html.escape(proof["new_compiler"]["version"])}</code>。'
        '新旧源码均编译通过，去除编译器新增的 ABI 展示字段后，四个合约的外部接口一致；'
        '不主张跨编译器字节码相同。</p>'
        f'<ul>{items}</ul>'
        '<p><code>initWallet</code>、<code>msg.sender</code> 写入 owner、'
        '<code>kill</code>/<code>suicide</code> 与钱包 <code>delegatecall</code> 路径保持不变；'
        '历史 selfdestruct 影响仍以案例原有条件为准。</p></section>\n'
    )


def apply(wb: Any, run: Path, reason: str) -> int:
    """Atomically replace one source and refresh every active binding."""
    run = Path(run).resolve()
    run.relative_to((wb.WORKBENCH / "source-normalization-runs").resolve())
    if any((run / name).exists() for name in ("applied.json", "events.pending.json", "failed.json")):
        raise ValueError("Source-normalization run was already attempted")
    if not reason.strip():
        raise ValueError("A transaction reason is required")
    inventory = wb.read_json(run / "integrity.json")
    actual = {path.relative_to(run).as_posix() for path in run.rglob("*")
              if path.is_file() and path.name != "integrity.json"}
    if set(inventory) != actual:
        raise ValueError("Source-normalization inventory differs")
    for name, digest in inventory.items():
        path = run / name
        if path.is_symlink() or not path.resolve().is_relative_to(run) or wb.sha256(path) != digest:
            raise ValueError("Source-normalization seal differs")
    plan = wb.read_json(run / "plan.json")
    if (plan.get("policy_id") != POLICY or not plan.get("user_decision")
            or plan.get("known_finding_facts_change") is not False
            or plan.get("historical_runs_change") is not False):
        raise ValueError("Normalization authorization or scope differs")
    old, new = (run / "original.sol").read_bytes(), (run / "normalized.sol").read_bytes()
    if (transform(old, plan["transformations"]) != new
            or sha(old) != plan["old_sha256"] or sha(new) != plan["sha256"]
            or len(old.splitlines()) != plan["old_line_count"]
            or len(new.splitlines()) != plan["line_count"]
            or plan["old_line_count"] != plan["line_count"]):
        raise ValueError("Normalized source is not the exact approved transformation")
    _assert_invariants(old, new, plan["semantic_invariants"])
    proof = _validate_compiler_proof(wb, run, plan, old, new)

    before: dict[Path, bytes] = {}
    for name, digest in plan["parent_files_sha256"].items():
        path = wb.ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(wb.ROOT) or wb.sha256(path) != digest:
            raise ValueError("Integration parent changed: " + name)
        before[path] = path.read_bytes()

    manifest, _, rows = wb.load_state()
    row = rows[plan["case_id"]]
    case_dir = wb.case_directory(row)
    source = case_dir / plan["source_path"]
    if source.read_bytes() != old:
        raise ValueError("Active source changed after run preparation")
    meta_path = case_dir / "description/case.json"
    html_path = case_dir / "description/index.html"
    raw_meta = wb.read_json(meta_path)
    metadata = case_metadata.expand_metadata(raw_meta, case_dir, row)
    reference = metadata["evaluation_reference"]
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    run_name = wb.rel(run)
    parent_reference = _rebind_reference(
        reference, plan["source_path"], sha(old), sha(new), new, run_name, now
    )

    provenance = "syntax-normalized"
    metadata_source_path = "../" + plan["source_path"]
    manifest_source_path = wb.rel(source)
    for collection, path_value in ((metadata["sources"], metadata_source_path),
                                   (row["source_files"], manifest_source_path)):
        matches = [item for item in collection if item.get("path") == path_value]
        if len(matches) != 1 or matches[0].get("sha256") != sha(old):
            raise ValueError("Active source registration differs")
        record = matches[0]
        prior_transform = deepcopy(record.get("source_transform"))
        record.update(
            sha256=sha(new),
            line_count=len(new.splitlines()),
            source_provenance=provenance,
            source_flags=sorted(set(record.get("source_flags", [])) | {"syntax-normalized"}),
            source_transform={
                "policy_id": POLICY,
                "run": run_name,
                "original_sha256": sha(old),
                "original_source_provenance": record.get("source_provenance", "dataset"),
                "parent_transform": prior_transform,
                "compiler_version": proof["new_compiler"]["version"],
            },
        )
        record["reviewed_snippets"] = [
            _update_snippet(item, sha(old), sha(new), manifest_source_path, provenance)
            for item in record.get("reviewed_snippets", [])
        ]
    for key in ("snippets", "reviewed_snippets"):
        row[key] = [
            _update_snippet(item, sha(old), sha(new), manifest_source_path, provenance)
            for item in row.get(key, [])
        ]

    event = {
        "policy_id": POLICY,
        "run": run_name,
        "case_id": plan["case_id"],
        "reason": reason.strip(),
        "source_path": plan["source_path"],
        "old_sha256": sha(old),
        "sha256": sha(new),
        "line_count": len(new.splitlines()),
        "compiler_version": proof["new_compiler"]["version"],
        "parent_reference_revision": parent_reference["revision"],
        "reference_revision": reference["revision"],
        "known_finding_facts_change": False,
        "historical_runs_change": False,
    }
    metadata["source_records"].setdefault("source_normalizations", []).append(event)

    with tempfile.TemporaryDirectory() as temp:
        check = Path(temp) / plan["case_id"]
        shutil.copytree(case_dir, check)
        (check / plan["source_path"]).write_bytes(new)
        source_map = {
            str((wb.ROOT / item["path"]).relative_to(case_dir)): item["sha256"]
            for item in row["source_files"]
        }
        errors = refs.validate_reference(check, reference, source_map)
        if errors:
            raise ValueError("Reference normalization failed: " + "; ".join(errors))

    detail = html_path.read_text(encoding="utf-8")
    start, end = detail.index(refs.START), detail.index(refs.END) + len(refs.END)
    detail = detail[:start] + refs.render(reference) + detail[end:]
    note = _normalization_html(reason.strip(), plan, proof, run_name)
    head, close, tail = detail.rpartition("</article>")
    if not close:
        raise ValueError("Case detail has no article boundary")
    detail = head + note + close + tail

    compact, details = case_metadata.split_metadata(
        metadata, version=raw_meta["metadata_schema_version"]
    )
    pending: dict[Path, bytes] = {source: new, meta_path: wb.json_bytes(compact)}
    pending.update({case_dir / "description" / name: data for name, data in details.items()})
    case_metadata.register_details(row, case_dir, wb.ROOT, details)
    pending[html_path] = metadata_layout.render_links(detail, compact).encode("utf-8")
    for keys, path in ((["case_json_sha256", "metadata_sha256"], meta_path),
                       (["description_sha256", "detail_sha256"], html_path)):
        for key in keys:
            if key in row:
                row[key] = sha(pending[path])
    row["evaluation_reference"] = refs.summary(reference)
    manifest["registry_version"] += 1
    manifest["updated_at"] = now[:10]
    manifest.setdefault("source_normalization_runs", []).append(event)
    manifest["evaluation_references"].setdefault("revisions", []).append({
        "run": run_name,
        "case_id": plan["case_id"],
        "parent_revision": parent_reference["revision"],
        "revision": reference["revision"],
        "integrity_sha256": wb.sha256(run / "integrity.json"),
    })
    pending[wb.DATA / "manifest.json"] = wb.json_bytes(manifest)
    if not set(pending) <= set(before):
        missing = sorted(wb.rel(path) for path in set(pending) - set(before))
        raise ValueError("Unbound output path: " + ", ".join(missing))

    for path, data in before.items():
        if path.read_bytes() != data:
            raise ValueError("Concurrent dataset change")
        wb.atomic_write(run / "before" / path.relative_to(wb.ROOT), data)
    for path, data in pending.items():
        wb.atomic_write(run / "after" / path.relative_to(wb.ROOT), data)
    journal = {
        "event": event,
        "user_decision": plan["user_decision"],
        "new_model_calls": 0,
        "before_sha256": {wb.rel(path): sha(data) for path, data in before.items()},
        "after_sha256": {wb.rel(path): sha(data) for path, data in pending.items()},
    }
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
        wb.atomic_write(run / "failed.json", wb.json_bytes({**journal, "error": str(exc)}))
        raise
    finally:
        (run / "events.pending.json").unlink(missing_ok=True)
    return 1
