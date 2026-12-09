"""Source-bound evaluation references, imported through the workbench.

These deterministic checks establish identity and integrity, not semantic truth.
Authoring decisions, their provenance, and their review status remain explicit.
"""
from __future__ import annotations

import copy
import hashlib
import html
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

START = "<!-- evaluation-reference:start -->"
END = "<!-- evaluation-reference:end -->"
CONTENT_KEYS = ("id", "description", "source_scope", "locations", "evidence", "qualifications")
STATUSES = {"draft", "source_checked", "human_reviewed", "disputed", "insufficient_evidence"}
READY = {"source_checked", "human_reviewed"}
ROLES = {"direct", "proxy", "implementation", "library", "mixed", "unknown"}
SUPPORTS = {"authorization_boundary", "root_cause", "path", "precondition", "impact"}


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def content_hash(finding: dict) -> str:
    return digest({key: finding[key] for key in CONTENT_KEYS})


def local_file(case_dir: Path, value: Any) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("路径必须是非空 POSIX 相对路径")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value:
        raise ValueError("路径不可绝对定位、越界或使用非规范拼写")
    resolved = (case_dir / value).resolve()
    resolved.relative_to(case_dir.resolve())
    if not resolved.is_file():
        raise ValueError("引用文件不存在：" + value)
    return resolved


def _integer(value: Any, minimum: int = 1) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def _range(case_dir: Path, item: dict) -> tuple[Path, str]:
    path = local_file(case_dir, item["path"])
    lines = path.read_text(encoding="utf-8").splitlines()
    start, end = item["start_line"], item["end_line"]
    if not _integer(start) or not _integer(end) or not 1 <= start <= end <= len(lines):
        raise ValueError("行范围无效：" + item["path"])
    return path, "\n".join(lines[start - 1:end])


def _validate_entrypoint_groups(reference: dict) -> list[str]:
    groups = reference.get("entrypoint_groups", [])
    if not isinstance(groups, list):
        return ["entrypoint_groups 必须是列表"]
    errors = []
    seen = set()
    locations = {f["id"]: f["locations"] for f in reference["findings"]}
    for i, group in enumerate(groups):
        try:
            name = group["function"]
            anchor = (group["path"], group["contract"], name, group["start_line"])
            if not all(isinstance(v, str) and v for v in anchor[:3]) or not _integer(anchor[3]):
                raise ValueError("入口须有源码、合约、函数名和声明行")
            if anchor in seen:
                raise ValueError("入口重复")
            seen.add(anchor)
            ids = group["any_of"]
            if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids):
                raise ValueError("any_of 须含不同的 finding ID")
            for fid in ids:
                if not any((loc["path"], loc["contract"], (loc["function"] or "").split("(")[0].split(".")[-1],
                            loc["start_line"]) == anchor for loc in locations[fid]
                           if loc["role"] in {"entry_point", "root_cause"}):
                    raise ValueError(f"{fid} 缺少对应入口的位置")
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"entrypoint_groups[{i}]: {exc}")
    return errors


def validate_reference(case_dir: Path, reference: Any, registered_sources: dict[str, str]) -> list[str]:
    errors: list[str] = []
    if not isinstance(reference, dict):
        return ["evaluation_reference 必须是对象"]
    if not _integer(reference.get("schema_version")) or reference["schema_version"] != 1:
        errors.append("evaluation_reference schema_version 必须为 1")
    if not _integer(reference.get("revision")):
        errors.append("revision 必须为正整数")
    findings = reference.get("findings")
    if not isinstance(findings, list) or not findings:
        return errors + ["findings 必须是非空列表"]
    seen: set[str] = set()
    for index, finding in enumerate(findings):
        prefix = f"finding[{index}]: "
        def fail(message: str) -> None:
            errors.append(prefix + message)
        if not isinstance(finding, dict):
            fail("必须是对象")
            continue
        identity = finding.get("id")
        if not isinstance(identity, str) or not identity.strip() or identity in seen:
            fail("id 必须非空且案内唯一")
        else:
            seen.add(identity)
        if not isinstance(finding.get("description"), str) or not finding["description"].strip():
            fail("description 必须非空")
        scope = finding.get("source_scope")
        files = scope.get("files") if isinstance(scope, dict) else None
        sources: dict[str, str] = {}
        report_only = isinstance(scope, dict) and scope.get("availability") == "report_only"
        if report_only:
            review = finding.get("review")
            if (files != [] or registered_sources or finding.get("locations") != []
                    or not isinstance(review, dict) or review.get("status") != "insufficient_evidence"):
                fail("仅有报告的参考须保留空的源码和位置，且标记 insufficient_evidence")
        if not isinstance(files, list) or (not files and not report_only):
            fail("source_scope.files 必须是非空列表")
        else:
            for source in files:
                try:
                    name = source["path"]
                    path = local_file(case_dir, name)
                    if not name.startswith("buggy/") or name not in registered_sources:
                        raise ValueError("源码不在 manifest 注册的 buggy 输入中：" + name)
                    actual = hashlib.sha256(path.read_bytes()).hexdigest()
                    if source["sha256"] != actual or registered_sources[name] != actual:
                        raise ValueError("源码哈希不符：" + name)
                    if name in sources:
                        raise ValueError("源码重复：" + name)
                    sources[name] = actual
                except (KeyError, TypeError, ValueError, OSError) as exc:
                    fail(str(exc))
        deployment = scope.get("deployment") if isinstance(scope, dict) else None
        if not isinstance(deployment, dict) or deployment.get("contract_role") not in ROLES:
            fail("deployment 必须登记 contract_role")
        else:
            for field in ("chain", "address"):
                if field not in deployment or (deployment[field] is not None and not isinstance(deployment[field], str)):
                    fail("deployment." + field + " 必须为字符串或 null")
            if "block_number" not in deployment or (deployment["block_number"] is not None and not _integer(deployment["block_number"], 0)):
                fail("block_number 必须为非负整数或 null")
        locations = finding.get("locations")
        if not isinstance(locations, list) or (not locations and not report_only):
            fail("locations 必须非空")
            locations = []
        for loc in locations:
            try:
                if loc["path"] not in sources:
                    raise ValueError("location 不在 source_scope")
                if loc["role"] not in {"root_cause", "entry_point", "affected_operation", "context"}:
                    raise ValueError("location role 无效")
                _range(case_dir, loc)
                for field in ("contract", "function"):
                    if field not in loc or (loc[field] is not None and not isinstance(loc[field], str)):
                        raise ValueError("location 缺少 contract/function 或类型不符")
            except (KeyError, TypeError, ValueError, OSError) as exc:
                fail(str(exc))
        evidence = finding.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            fail("evidence 必须非空")
            evidence = []
        if report_only and not any(isinstance(e, dict) and e.get("kind") == "original_report"
                                   and e.get("origin_url") for e in evidence):
            fail("仅有报告的参考须登记带有原文链接的审计报告证据")
        evidence_ids: set[str] = set()
        for item in evidence:
            try:
                eid = item["id"]
                if not isinstance(eid, str) or not eid or eid in evidence_ids:
                    raise ValueError("evidence id 重复或为空")
                evidence_ids.add(eid)
                if item["kind"] not in {"source", "original_report", "protocol_spec", "transaction", "maintainer_confirmation", "secondary"}:
                    raise ValueError("evidence kind 无效")
                path, quote = _range(case_dir, item)
                if not (item["path"] in sources or item["path"].startswith("description/assets/")):
                    raise ValueError("证据必须属于 source_scope 或 description/assets")
                if item["kind"] == "source" and item["path"] not in sources:
                    raise ValueError("source 证据不在 source_scope")
                if item["sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
                    raise ValueError("evidence 文件哈希不符")
                if not isinstance(item["quote"], str) or not item["quote"].strip() or item["quote"] != quote:
                    raise ValueError("quote 与冻结文档行范围不逐字一致")
                if item["capture_scope"] not in {"full_document", "excerpt"}:
                    raise ValueError("capture_scope 无效")
                if "origin_url" not in item or (item["origin_url"] is not None and not isinstance(item["origin_url"], str)):
                    raise ValueError("origin_url 类型不符")
                if not isinstance(item["supports"], list) or not item["supports"] or not set(item["supports"]) <= SUPPORTS:
                    raise ValueError("supports 无效")
            except (KeyError, TypeError, ValueError, OSError) as exc:
                fail(str(exc))
        qualifications = finding.get("qualifications")
        if not isinstance(qualifications, list):
            fail("qualifications 必须是列表")
            qualifications = []
        for qual in qualifications:
            if not isinstance(qual, dict) or qual.get("kind") not in {"inference", "unknown", "disputed"} or qual.get("affects") not in {"validity", "exploitability", "impact", "localization"} or not isinstance(qual.get("statement"), str) or not qual["statement"].strip():
                fail("qualification 字段不完整")
                continue
            if not isinstance(qual.get("evidence_ids"), list) or not set(qual["evidence_ids"]) <= evidence_ids:
                fail("qualification 引用了未知证据")
        bindings = scope.get("bindings", []) if isinstance(scope, dict) else []
        if not isinstance(bindings, list):
            fail("bindings 必须为列表")
        else:
            for binding in bindings:
                if not isinstance(binding, dict) or binding.get("path") not in sources or binding.get("role") not in ROLES or not set(binding.get("evidence_ids", [])) <= evidence_ids:
                    fail("binding 的源码、角色或证据引用无效")
        review = finding.get("review")
        required = {"status", "review_type", "reviewer", "reviewed_at", "reviewed_content_sha256", "note"}
        if not isinstance(review, dict) or not required <= review.keys():
            fail("review 缺少必要字段")
            continue
        if review["status"] not in STATUSES or review["review_type"] not in {None, "agent_source_review", "human"}:
            fail("review status/type 无效")
        if review["status"] == "human_reviewed" and review["review_type"] != "human":
            fail("human_reviewed 必须有真实 human 审核")
        if review["status"] in READY and any(
            q.get("kind") in {"unknown", "disputed"} and q.get("affects") == "validity"
            for q in qualifications if isinstance(q, dict)
        ):
            fail("漏洞成立仍有关键未知或争议，不可标为就绪参考")
        if review["status"] in READY and not any(e.get("kind") == "source" for e in evidence if isinstance(e, dict)):
            fail("就绪参考须有核对过的源码证据")
        if review["status"] in READY or review["reviewed_content_sha256"] is not None:
            if not review["reviewer"] or not review["review_type"] or not review["reviewed_at"]:
                fail("审核记录缺少身份、类型或时间")
            try:
                parsed = datetime.fromisoformat(review["reviewed_at"].replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    raise ValueError("审核时间须带时区")
                if review["reviewed_content_sha256"] != content_hash(finding):
                    raise ValueError("审核内容哈希过期")
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                fail(str(exc))
    if not errors and "entrypoint_groups" in reference:
        errors.extend(_validate_entrypoint_groups(reference))
    return errors


def summary(reference: dict) -> dict:
    return {"schema_version": reference["schema_version"], "revision": reference["revision"],
            "sha256": digest(reference), "finding_count": len(reference["findings"]),
            "review_statuses": dict(sorted(Counter(f["review"]["status"] for f in reference["findings"]).items()))}


def validate(wb: Any, row: dict, metadata: dict) -> list[str]:
    reference = metadata.get("evaluation_reference")
    if reference is None:
        return ["manifest 登记了不存在的 evaluation_reference"] if "evaluation_reference" in row else []
    case_dir = wb.case_directory(row)
    sources = {str((wb.ROOT / s["path"]).relative_to(case_dir)): s["sha256"] for s in row.get("source_files", [])}
    errors = validate_reference(case_dir, reference, sources)
    if not errors:
        if row.get("evaluation_reference") != summary(reference):
            errors.append("evaluation_reference manifest 摘要未同步")
        if render(reference) not in (case_dir / "description/index.html").read_text(encoding="utf-8"):
            errors.append("evaluation_reference HTML 展示未同步")
    return errors


def validate_manifest(wb: Any, manifest: dict, rows: dict) -> list[str]:
    registration = manifest.get("evaluation_references")
    if registration is None:
        return []
    targets = [r for r in rows.values() if wb.case_directory(r).parent == wb.DATA / "test_cases"]
    if any("evaluation_reference" not in r for r in targets):
        return ["evaluation_references 已登记但仍有 test_cases 缺少参考"]
    counts = Counter()
    for row in targets:
        counts.update(row["evaluation_reference"]["review_statuses"])
    expected = {"schema_version": 1, "cases": len(targets),
                "findings": sum(r["evaluation_reference"]["finding_count"] for r in targets),
                "by_review_status": dict(sorted(counts.items())),
                "historical_denominators_changed": False}
    return [f"evaluation_references 汇总 {key} 不符" for key, value in expected.items() if registration.get(key) != value]


def render(reference: dict) -> str:
    esc = html.escape
    parts = [START, '<section id="evaluation-reference" data-record-type="evaluation-reference"><h2>Judge 漏洞参考</h2>',
             f'<p>格式 v{reference["schema_version"]} · 内容修订 {reference["revision"]}；agent 核验与人工复核分别记录。</p>']
    for group in reference.get("entrypoint_groups", []):
        name = esc(f'{group["contract"]}.{group["function"]}')
        ids = esc("、".join(group["any_of"]))
        parts.append(f'<p>入口级 GT：<code>{name}</code>。正确识别 {ids} 中任一项，此入口计一次命中。</p>')
    for finding in reference["findings"]:
        review = finding["review"]
        parts.extend([f'<h3>{esc(finding["id"])}</h3>', f'<p>{esc(finding["description"])}</p>',
                      f'<p>核验状态：{esc(review["status"])}；核验者：{esc(review["reviewer"] or "尚无")}。</p>'])
        for qual in finding["qualifications"]:
            parts.append(f'<p>{esc(qual["kind"])} / {esc(qual["affects"])}：{esc(qual["statement"])}</p>')
        parts.append('<details><summary>位置与证据</summary>')
        for loc in finding["locations"]:
            url = "../" + loc["path"] + "#L" + str(loc["start_line"])
            parts.append(f'<p>{esc(loc["role"])}：<a href="{esc(url, quote=True)}">{esc(loc["path"])}:{loc["start_line"]}–{loc["end_line"]}</a> {esc(loc["function"] or "")}</p>')
        for evidence in finding["evidence"]:
            url = "../" + evidence["path"]
            parts.append(f'<p>{esc(evidence["id"])} · {esc(evidence["kind"])}：<a href="{esc(url, quote=True)}">冻结材料 {evidence["start_line"]}–{evidence["end_line"]}</a></p><pre><code>{esc(evidence["quote"])}</code></pre>')
        parts.append('</details>')
    return "\n".join(parts + ["</section>", END])


def judge_projection(finding: dict) -> dict:
    """Facts only. Review, hashes, labels and evaluation settings stay outside."""
    def project(value: dict, keys: tuple[str, ...]) -> dict:
        return {key: copy.deepcopy(value[key]) for key in keys if key in value}
    context = {"deployment": project(finding["source_scope"]["deployment"], ("chain", "address", "block_number", "contract_role")),
               "locations": [project(loc, ("path", "contract", "function", "start_line", "end_line", "role")) for loc in finding["locations"]],
               "evidence": [{key: e[key] for key in ("id", "kind", "path", "start_line", "end_line", "quote", "supports")} for e in finding["evidence"]],
               "qualifications": [project(q, ("kind", "statement", "affects", "evidence_ids")) for q in finding["qualifications"]]}
    if finding["source_scope"].get("bindings"):
        context["bindings"] = [project(b, ("path", "contract", "role", "chain", "address", "block_number", "execution_context", "storage_context", "context", "evidence_ids"))
                               for b in finding["source_scope"]["bindings"]]
    return {"id": finding["id"], "description": finding["description"], "structured_context": context}


def _hydrate(wb: Any, run: Path, row: dict, decision: dict, batch: int, timestamp: str) -> tuple[dict, dict[Path, bytes]]:
    """Add mechanical fields to the author's explicit semantic decisions."""
    case_dir = wb.case_directory(row)
    packet = wb.read_json(run / "packets" / (row["case_id"] + ".json"))
    if decision.get("case_id") != row["case_id"]:
        raise wb.WorkbenchError("authoring case_id 不符")
    reference = {"schema_version": 1, "revision": 1, "findings": []}
    assets: dict[Path, bytes] = {}
    for number, authored in enumerate(decision["findings"], 1):
        finding = {key: copy.deepcopy(authored[key]) for key in ("id", "description", "qualifications")}
        finding["locations"] = [{key: loc[key] for key in ("path", "contract", "function", "start_line", "end_line", "role")} for loc in authored["locations"]]
        finding["source_scope"] = {"files": [{"path": str((wb.ROOT / s["path"]).relative_to(case_dir)), "sha256": s["sha256"]} for s in row["source_files"]],
                                   "deployment": copy.deepcopy(authored["deployment"])}
        if authored.get("bindings"):
            finding["source_scope"]["bindings"] = copy.deepcopy(authored["bindings"])
        finding["evidence"] = []
        for index, entry in enumerate(authored["evidence"], 1):
            path, quote = _range(case_dir, entry)
            finding["evidence"].append({"id": f"E-code-{index}", "kind": "source", "path": entry["path"],
                "sha256": wb.sha256(path), "capture_scope": "full_document", "origin_url": None,
                "start_line": entry["start_line"], "end_line": entry["end_line"], "quote": quote, "supports": entry["supports"]})
        quote = authored.get("analysis_quote")
        if quote:
            def strings(value: Any):
                if isinstance(value, str):
                    yield value
                elif isinstance(value, dict):
                    for child in value.values():
                        yield from strings(child)
                elif isinstance(value, list):
                    for child in value:
                        yield from strings(child)
            if not any(quote in value for value in strings(packet["detail"])):
                raise wb.WorkbenchError(row["case_id"] + ": analysis_quote 不在冻结 detail 原文中")
            name = f"description/assets/evaluation-reference/r1/analysis-{number}.txt"
            original_html_hash = packet.get("manifest_row", {}).get("description_sha256") or packet.get("manifest_row", {}).get("detail_sha256")
            if original_html_hash is None:
                original_html_hash = wb.sha256(case_dir / "description/index.html")
            header = "本地案例分析摘录；非原始报告全文。\n转换：从原 index.html 的 data-legacy-json 语义字段逐字摘取。\n来源 HTML SHA-256: " + original_html_hash + "\n\n"
            frozen = (header + quote + "\n").encode("utf-8")
            assets[case_dir / name] = frozen
            finding["evidence"].append({"id": "E-analysis", "kind": "secondary", "path": name,
                "sha256": hashlib.sha256(frozen).hexdigest(), "capture_scope": "excerpt", "origin_url": None,
                "start_line": 5, "end_line": 4 + len(quote.splitlines()), "quote": quote,
                "supports": authored.get("analysis_supports", ["authorization_boundary", "precondition"])})
        status = authored["status"]
        if status == "human_reviewed":
            raise wb.WorkbenchError("agent authoring 不得生成 human_reviewed")
        finding["review"] = {"status": status, "review_type": "agent_source_review", "reviewer": f"Codex/reference_batch_{batch}",
            "reviewed_at": authored.get("reviewed_at", timestamp), "reviewed_content_sha256": content_hash(finding), "note": authored["review_note"]}
        reference["findings"].append(finding)
    return reference, assets


def _compatible_fixed_updates(wb: Any, run: Path, manifest: dict, rows: dict, baseline: dict) -> list[dict]:
    """Allow concurrent fixed-version research only after checking unchanged GT.

    Original authoring inputs remain frozen. New fixed provenance is preserved,
    never substituted for buggy evidence or used to reinterpret the finding.
    """
    import site_data
    before = wb.read_json(run / "manifest.before.json")
    ignored_global = {"cases", "registry_version", "updated_at", "fixed_versions"}
    if {k: v for k, v in before.items() if k not in ignored_global} != {k: v for k, v in manifest.items() if k not in ignored_global}:
        raise wb.WorkbenchError("manifest 非 fixed 语义发生变化，须重新制定 authoring baseline")
    old_rows = wb.case_manifest(before)
    if old_rows.keys() != rows.keys():
        raise wb.WorkbenchError("案例全集发生变化")
    ignored_row = {"case_json_sha256", "metadata_sha256", "description_sha256", "detail_sha256", "fixed_version_status", "fixed_source_files", "assets"}
    def stable_row(row: dict) -> dict:
        stable = {k: v for k, v in row.items() if k not in ignored_row}
        stable["assets"] = [a for a in row.get("assets", []) if "/description/assets/fixed/" not in a["path"]]
        return stable
    for cid, row in rows.items():
        if stable_row(row) != stable_row(old_rows[cid]):
            raise wb.WorkbenchError(cid + ": 授权事实、分类、源码或非 fixed 来源已变化")
    changes = []
    for base in baseline["cases"]:
        cid = base["case_id"]
        row = rows[cid]
        case_dir = wb.case_directory(row)
        meta = wb.read_json(case_dir / "description/case.json")
        packet = wb.read_json(run / "packets" / (cid + ".json"))
        if {k: v for k, v in meta.items() if k != "fixed_version"} != {k: v for k, v in packet["metadata"].items() if k != "fixed_version"}:
            raise wb.WorkbenchError(cid + ": 除 fixed_version 外元数据已变化")
        parsed = site_data._attr_fragments((case_dir / "description/index.html").read_text(encoding="utf-8"))
        if (parsed.detail, parsed.short_description, parsed.primary_sources, parsed.snippets) != (packet["detail"], packet["short_description"], packet["primary_sources"], packet["snippets"]):
            raise wb.WorkbenchError(cid + ": 冻结分析或源码注释已变化")
        current_meta, current_html = wb.sha256(case_dir / "description/case.json"), wb.sha256(case_dir / "description/index.html")
        if (current_meta, current_html) != (base["metadata_sha256"], base["html_sha256"]):
            changes.append({"case_id": cid, "reason": "仅并行 fixed_version 资料/展示更新；授权事实、分类与 buggy 源码未变",
                            "authoring_metadata_sha256": base["metadata_sha256"], "integration_metadata_sha256": current_meta,
                            "authoring_html_sha256": base["html_sha256"], "integration_html_sha256": current_html})
    return changes


def verify_run_integrity(wb: Any, run: Path, baseline: dict) -> None:
    seal = wb.read_json(run / "integrity.json")
    expected_ids = {b["case_id"] for b in baseline["cases"]}
    if seal.get("schema_version") != 1 or seal.get("baseline_sha256") != wb.sha256(run / "baseline.json") or seal.get("manifest_before_sha256") != wb.sha256(run / "manifest.before.json"):
        raise wb.WorkbenchError("authoring run 的冻结基线或封存记录不符")
    if seal.get("independent_review_sha256") and seal["independent_review_sha256"] != wb.sha256(run / "independent-review.json"):
        raise wb.WorkbenchError("独立复核记录的封存哈希不符")
    for kind in ("packets", "drafts"):
        if set(seal.get(kind, {})) != expected_ids:
            raise wb.WorkbenchError("authoring run 封存的 " + kind + " 全集不符")
        for cid, expected in seal[kind].items():
            if wb.sha256(run / kind / (cid + ".json")) != expected:
                raise wb.WorkbenchError(cid + ": 已封存的 " + kind + " 哈希不符")


def sync(wb: Any, run: Path, reason: str) -> int:
    """Import the complete frozen test-case run; append provenance and backups."""
    import tempfile
    import shutil
    run = run.resolve()
    if (run / "applied.json").exists():
        raise wb.WorkbenchError("authoring run 已应用；不得覆盖事件记录")
    manifest, categories, rows = wb.load_state()
    baseline = wb.read_json(run / "baseline.json")
    verify_run_integrity(wb, run, baseline)
    targets = {cid: row for cid, row in rows.items() if wb.case_directory(row).parent == wb.DATA / "test_cases"}
    baselines = {item["case_id"]: item for item in baseline["cases"]}
    if set(targets) != set(baselines):
        raise wb.WorkbenchError("test_cases 全集与冻结 authoring baseline 不符")
    original = (wb.DATA / "manifest.json").read_bytes()
    if wb.sha256(wb.DATA / "ac_categories.json") != baseline["categories_sha256"]:
        raise wb.WorkbenchError("分类库已变化；拒绝覆盖")
    changed = hashlib.sha256(original).hexdigest() != baseline["manifest_sha256"] or any(
        wb.sha256(wb.case_directory(rows[b["case_id"]]) / "description/case.json") != b["metadata_sha256"] or
        wb.sha256(wb.case_directory(rows[b["case_id"]]) / "description/index.html") != b["html_sha256"] for b in baseline["cases"]
    )
    concurrent = _compatible_fixed_updates(wb, run, manifest, rows, baseline) if changed else []
    pending: dict[Path, bytes] = {}
    expected: dict[Path, bytes | None] = {wb.DATA / "manifest.json": original}
    events = []
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    for cid, row in sorted(targets.items()):
        case_dir = wb.case_directory(row)
        meta_path, detail_path = case_dir / "description/case.json", case_dir / "description/index.html"
        base = baselines[cid]
        expected[meta_path], expected[detail_path] = meta_path.read_bytes(), detail_path.read_bytes()
        for source in base["source_files"]:
            if wb.sha256(wb.ROOT / source["path"]) != source["sha256"]:
                raise wb.WorkbenchError(cid + ": 源码不符")
        decision = wb.read_json(run / "drafts" / (cid + ".json"))
        reference, assets = _hydrate(wb, run, row, decision, base["batch"], now)
        metadata = wb.read_json(meta_path)
        if metadata.get("evaluation_reference") is not None:
            raise wb.WorkbenchError(cid + ": 已有参考；新修订须显式登记父版本和 ID 映射")
        metadata["evaluation_reference"] = reference
        # Validate a temporary view before touching canonical files.
        with tempfile.TemporaryDirectory() as temp:
            check_dir = Path(temp) / cid
            shutil.copytree(case_dir / "buggy", check_dir / "buggy")
            for path, data in assets.items():
                target = check_dir / path.relative_to(case_dir)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            source_map = {f["path"]: f["sha256"] for f in reference["findings"][0]["source_scope"]["files"]}
            errors = validate_reference(check_dir, reference, source_map)
        if errors:
            raise wb.WorkbenchError(cid + ": " + "; ".join(errors))
        content = detail_path.read_text(encoding="utf-8")
        if START in content or "</article>" not in content:
            raise wb.WorkbenchError(cid + ": HTML marker/结构异常")
        encoded = content.replace("</article>", render(reference) + "\n</article>", 1).encode("utf-8")
        meta_bytes = wb.json_bytes(metadata)
        pending.update(assets)
        for path in assets:
            if path.exists():
                raise wb.WorkbenchError(cid + ": 冻结证据路径已存在，拒绝覆盖")
            expected[path] = None
        pending[meta_path], pending[detail_path] = meta_bytes, encoded
        for key in ("case_json_sha256", "metadata_sha256"):
            if key in row:
                row[key] = hashlib.sha256(meta_bytes).hexdigest()
        for key in ("description_sha256", "detail_sha256"):
            if key in row:
                row[key] = hashlib.sha256(encoded).hexdigest()
        row["evaluation_reference"] = summary(reference)
        for path, data in assets.items():
            row.setdefault("assets", []).append({"path": wb.rel(path), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        events.append({"case_id": cid, "parent_revision": None, "revision": 1, "reason": reason,
                       "old_to_new_ids": [{"legacy_case_id": cid, "finding_ids": [f["id"] for f in reference["findings"]]}],
                       "reference_sha256": digest(reference), "reviews": [dict(f["review"], finding_id=f["id"]) for f in reference["findings"]]})
    manifest["registry_version"] = int(manifest.get("registry_version", 1)) + 1
    manifest["updated_at"] = now[:10]
    counts = Counter()
    for row in targets.values():
        counts.update(row["evaluation_reference"]["review_statuses"])
    manifest["evaluation_references"] = {"schema_version": 1, "cases": len(targets),
        "findings": sum(r["evaluation_reference"]["finding_count"] for r in targets.values()),
        "by_review_status": dict(sorted(counts.items())), "authoring_run": wb.rel(run),
        "authoring_run_integrity_sha256": wb.sha256(run / "integrity.json"),
        "baseline_manifest_sha256": baseline["manifest_sha256"], "historical_denominators_changed": False}
    pending[wb.DATA / "manifest.json"] = wb.json_bytes(manifest)
    event_path = run / "applied.json"
    if event_path.exists():
        raise wb.WorkbenchError("authoring run 已应用；不得覆盖事件记录")
    old = {path: path.read_bytes() if path.exists() else None for path in pending}
    verify_run_integrity(wb, run, baseline)
    if old != expected or wb.sha256(wb.DATA / "ac_categories.json") != baseline["categories_sha256"]:
        raise wb.WorkbenchError("准备期间出现并行更新，未写入；请在更新完成后重试")
    backup_root = run / "before" if not (run / "before").exists() else run / "attempt-backups" / now.replace(":", "-")
    for path, data in old.items():
        if data is not None:
            wb.atomic_write(backup_root / path.relative_to(wb.ROOT), data)
    journal = {"applied_at": now, "authoring_manifest_sha256": baseline["manifest_sha256"],
               "authoring_run_integrity_sha256": wb.sha256(run / "integrity.json"),
               "integration_parent_manifest_sha256": hashlib.sha256(original).hexdigest(),
               "backup_directory": str(backup_root.relative_to(run)), "concurrent_fixed_updates": concurrent, "events": events}
    wb.atomic_write(run / "events.pending.json", wb.json_bytes(journal))
    try:
        for path, data in pending.items():
            wb.atomic_write(path, data)
        errors = wb.validate_dataset()
        if errors:
            raise wb.WorkbenchError("同步后校验失败：" + "; ".join(errors[:20]))
        wb.atomic_write(event_path, wb.json_bytes(dict(journal, manifest_sha256=wb.sha256(wb.DATA / "manifest.json"))))
    except BaseException as exc:
        for path, data in reversed(list(old.items())):
            if data is None:
                path.unlink(missing_ok=True)
            else:
                wb.atomic_write(path, data)
        wb.atomic_write(run / "failed-attempts" / (now.replace(":", "-") + ".json"), wb.json_bytes(dict(journal, error=str(exc))))
        raise
    (run / "events.pending.json").unlink()
    return len(targets)
