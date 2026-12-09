"""Stage the seven-case fixed-context addition; canonical writes remain explicit."""

from pathlib import Path
import hashlib
import json
import re
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
BASELINE = json.loads((RUN / "baseline.json").read_text())
GYM = "dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report"
SAFEMOON = "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def local_path(case, item):
    rel = item["local_path"]
    path = ROOT / rel if rel.startswith("misc/") else case / rel
    path = path.resolve()
    assert path.is_relative_to(RUN.resolve()) and path.is_file(), rel
    assert sha(path) == item["sha256"], rel
    if "line_count" in item:
        assert len(path.read_text().splitlines()) == item["line_count"], rel
    return path


def target_name(case_id, item):
    upstream = item["upstream_path"]
    repo = (item.get("repository") or "").removeprefix("https://github.com/")
    if case_id == GYM:
        return upstream
    if case_id == SAFEMOON:
        address = item["address"].lower()
        return "context/chain-56/" + address + "/" + upstream
    if case_id == "connext-h1":
        if repo == "connext/monorepo":
            return upstream.removeprefix("packages/contracts/contracts/")
        return "@openzeppelin/" + upstream
    if case_id == "rabbithole-h1":
        if item.get("role") == "locked_tooling_proxy_artifact_source":
            return "context/deployment-tooling/" + item["commit"] + "/" + upstream
        if repo == "rabbitholegg/quest-protocol":
            return upstream.removeprefix("contracts/")
        if repo.endswith("openzeppelin-contracts-upgradeable"):
            return "@openzeppelin/contracts-upgradeable/" + upstream.removeprefix("contracts/")
        if repo.endswith("openzeppelin-contracts"):
            return "@openzeppelin/contracts/" + upstream.removeprefix("contracts/")
    if case_id == "pooltogether-prize-m6":
        return item.get("source_unit_path", upstream.removeprefix("src/"))
    if case_id == "yaxis-m13":
        if repo == "code-423n4/2021-09-yaxis":
            return upstream
        if repo.endswith("openzeppelin-contracts"):
            return "@openzeppelin/" + upstream
    return upstream


def prepare():
    assert not (RUN / "applied.json").exists(), "applied run is frozen"
    notes = json.loads((RUN / "integration-notes.json").read_text())
    staged = RUN / "prepared"
    if staged.exists():
        shutil.rmtree(staged)
    manifest = json.loads((RUN / "before/datasets/manifest.json").read_text())
    rows = {x["case_id"]: x for x in manifest["cases"]}
    writes = {}
    cases = []

    def stage(target, body):
        rel = str(target.relative_to(ROOT))
        assert rel not in writes or writes[rel] == hashlib.sha256(body).hexdigest()
        out = staged / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(body)
        writes[rel] = hashlib.sha256(body).hexdigest()

    for case_id in BASELINE["case_ids"]:
        case = RUN / "cases" / case_id
        analysis = json.loads((case / "analysis.json").read_text())
        current = ROOT / rows[case_id]["directory"]
        detail = current / "description"
        metadata_path = detail / "assets/fixed-version.json"
        fixed = json.loads(metadata_path.read_text())
        assert fixed["status"] == "verified"
        original_files = list(fixed["files"])
        original_by_upstream = {x["upstream_path"]: x for x in original_files}
        context_records = []
        evidence_records = []
        excluded = []
        new_count = 0
        planned_sources = {}
        version_keys = {(str(x.get("repository") or "").removeprefix("https://github.com/"), x.get("commit"), str(x.get("address") or "").lower(), x.get("block_number")) for x in fixed["versions"]}
        for item in analysis["source_files"]:
            source = local_path(case, item)
            if case_id == GYM and str(item.get("address", "")).lower() != "0x7df0bc661b6a239ae2f41f9548f6b17f7bd8328b":
                excluded.append({"path": item["local_path"], "reason": "仅与攻击时期Bank绑定，尚未证实为fixed pool caller"})
                continue
            if source.suffix != ".sol" or item.get("role") == "locked_tooling_dependency":
                evidence_records.append((item, source))
                continue
            old = original_by_upstream.get(item["upstream_path"])
            if old:
                old_path = (detail / old["path"]).resolve()
                difference = None
                if source.read_bytes() != old_path.read_bytes():
                    # Preserve original registered bytes; only this explicitly
                    # checked historic EOF difference is admissible.
                    assert case_id in {"rabbithole-h1", "connext-h1"} and old_path.read_bytes() == source.read_bytes() + b"\n"
                    difference = "registered file has one additional trailing LF; original registered bytes preserved"
                context_records.append({**item, "dataset_path": str(old_path.relative_to(ROOT)), "already_registered": True, "registered_sha256": sha(old_path), "registered_byte_difference": difference})
                continue
            relative = target_name(case_id, item)
            target = (current / "fixed" / relative).resolve()
            assert target.is_relative_to((current / "fixed").resolve())
            if relative in planned_sources:
                assert planned_sources[relative] == item["sha256"]
                context_records.append({**item, "dataset_path": str(target.relative_to(ROOT)), "duplicate_registration": True})
                continue
            assert not target.exists(), str(target)
            planned_sources[relative] = item["sha256"]
            stage(target, source.read_bytes())
            new_file = {"path": "../fixed/" + relative, "upstream_path": item["upstream_path"], "source_url": item["source_url"], "sha256": item["sha256"], "line_count": item["line_count"], "role": "authorization_context"}
            if item.get("git_blob_sha"):
                new_file["git_blob_sha"] = item["git_blob_sha"]
            fixed["files"].append(new_file)
            context_records.append({**item, "dataset_path": str(target.relative_to(ROOT)), "already_registered": False})
            new_count += 1
            repo = str(item.get("repository") or "").removeprefix("https://github.com/")
            commit = item.get("commit")
            addr = str(item.get("address") or "").lower()
            block = item.get("block_number")
            key = (repo, commit, addr, block)
            if key not in version_keys:
                assert (isinstance(commit, str) and re.fullmatch(r"[a-fA-F0-9]{40}", commit)) or (addr and type(block) is int)
                fixed["versions"].append({"repository": "https://github.com/" + repo if repo else None, "commit": commit, "chain": item.get("chain"), "address": item.get("address"), "block_number": block, "verification": notes[case_id]["version_scope"]})
                version_keys.add(key)
        for item in analysis.get("evidence_files", []):
            evidence_records.append((item, local_path(case, item)))
        seen_evidence = set()
        evidence_index = []
        for item, source in evidence_records:
            rel = str(source.relative_to(case)) if source.is_relative_to(case) else "shared/" + str(source.relative_to(RUN))
            if rel in seen_evidence:
                continue
            seen_evidence.add(rel)
            target = detail / "assets/fixed/context-20261030" / rel
            stage(target, source.read_bytes())
            evidence_index.append({"path": str(target.relative_to(detail)), "source_url": item.get("source_url") or item.get("url"), "sha256": sha(source), "upstream_path": item.get("upstream_path"), "role": item.get("role")})
        # This index contains neutral source/provenance facts only. Review
        # conclusions remain in fixed-version.json and the frozen authoring run.
        neutral = {"schema_version": 1, "case_id": case_id, "source_files": [{k: x.get(k) for k in ("dataset_path", "upstream_path", "source_url", "sha256", "registered_sha256", "registered_byte_difference", "repository", "commit", "chain", "address", "block_number", "role", "already_registered")} for x in context_records], "evidence_files": evidence_index}
        stage(detail / "assets/fixed/context-20261030/source-context.json", encoded(neutral))
        fixed["checked_at"] = "2026-10-30"
        fixed["summary"] += " 2026-10-30 补充：" + notes[case_id]["summary"]
        fixed["verification"]["method"] += " 本次沿固定版本补充项目调用链和来源证据，区分源码权限与生产部署状态。"
        fixed["verification"]["results"] += notes[case_id]["results"] + [f"本次新增{new_count}份Solidity授权上下文，原{len(original_files)}份fixed源码字节保持不变；中性来源索引见assets/fixed/context-20261030/source-context.json。"]
        fixed["verification"]["limitations"] = notes[case_id]["limitations"]
        fixed["search_log"].append({"query": "2026-10-30 按已固定版本补充caller/callee及授权上下文", "url": notes[case_id]["primary_url"], "outcome": notes[case_id]["summary"] + " 逐案证据、父版本和变更清单保存于misc/fixed-context-supplement/2026-10-30-seven-cases。"})
        fixed["references"].append({"url": notes[case_id]["primary_url"], "title": "固定版本的授权上下文补充", "role": "source_context", "supports": notes[case_id]["summary"]})
        urls = {x.get("url") for x in [*fixed["references"], *fixed["search_log"]] if str(x.get("url", "")).startswith(("http://", "https://"))}
        urls |= {x["source_url"] for x in context_records if str(x.get("source_url", "")).startswith(("http://", "https://"))}
        urls |= {x["source_url"] for x in evidence_index if str(x.get("source_url", "")).startswith(("http://", "https://"))}
        fixed["sources_reviewed"] = len(urls)
        fixed["sources_reviewed_basis"] = "历史来源记录与本次补充源码/证据中HTTP(S) URL去重计数；只读尝试不等于内容获取成功，具体失败见封存run。"
        stage(metadata_path, encoded(fixed))
        cases.append({"case_id": case_id, "analysis_sha256": sha(case / "analysis.json"), "added_solidity_files": new_count, "original_fixed_files_preserved": len(original_files), "evidence_files": len(evidence_index), "excluded_unbound_sources": excluded, "remaining": notes[case_id]["limitations"]})
    plan = {"schema_version": 1, "parent_manifest_sha256": BASELINE["parent_manifest_sha256"], "cases": cases, "writes": [{"path": p, "sha256": h, "new": p not in BASELINE["datasets"]} for p, h in sorted(writes.items())], "source_only_addition": True, "classification_buggy_and_evaluation_reference_unchanged": True}
    (RUN / "plan.json").write_bytes(encoded(plan))
    print(json.dumps({"cases": len(cases), "added_solidity_files": sum(x["added_solidity_files"] for x in cases), "prepared_writes": len(writes)}, ensure_ascii=False))


if __name__ == "__main__":
    prepare()
