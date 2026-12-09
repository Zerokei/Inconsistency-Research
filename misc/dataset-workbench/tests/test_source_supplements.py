"""Source/reference updates preserve prior inputs and roll back on failure."""
import copy
import hashlib
from unittest.mock import patch

import pytest
import test_workbench as fixtures
import test_evaluation_references as authoring
import evaluation_references as refs
import source_supplements as supplements
import site_data

wb = fixtures.wb


@pytest.fixture
def supplement_run():
    dataset = fixtures.DatasetWorkbenchTests()
    dataset.setUp()
    try:
        meta = dataset.data / "test_cases/sample-1/description/case.json"
        metadata = wb.read_json(meta)
        metadata["source_records"] = {}
        wb.write_json(meta, metadata)
        manifest, _, rows = wb.load_state()
        rows["sample-1"]["metadata_sha256"] = wb.sha256(meta)
        wb.write_json(dataset.data / "manifest.json", manifest)
        first, _, _ = authoring.authoring_run(dataset)
        refs.sync(wb.fixed_context(), first, "fixture first import")
        manifest, _, rows = wb.load_state()
        detail_path = wb.case_directory(rows["sample-1"]) / "description/index.html"
        detail_path.write_text(detail_path.read_text().replace('</article>', '<article id="nested-snippet"><p>nested source</p></article>\n</article>', 1))
        rows["sample-1"]["detail_sha256"] = wb.sha256(detail_path)
        wb.write_json(dataset.data / "manifest.json", manifest)
        run = dataset.site / "source-supplement-runs/test"
        run.mkdir(parents=True)
        data = b"contract Entry { function callVault() external {} }\n"
        staged = run / "files/src/Entry.sol"
        staged.parent.mkdir(parents=True)
        staged.write_bytes(data)
        manifest, _, rows = wb.load_state()
        case_dir = wb.case_directory(rows["sample-1"])
        detail = case_dir / "description/index.html"
        reference = copy.deepcopy(wb.read_json(meta)["evaluation_reference"])
        parent_reference = copy.deepcopy(reference)
        reference["revision"] += 1
        finding = reference["findings"][0]
        digest = hashlib.sha256(data).hexdigest()
        finding["source_scope"]["files"].append({"path": "buggy/src/Entry.sol", "sha256": digest})
        finding["evidence"].append({"id": "E-entry", "kind": "source", "path": "buggy/src/Entry.sol",
            "sha256": digest, "capture_scope": "full_document", "origin_url": None,
            "start_line": 1, "end_line": 1, "quote": data.decode().rstrip("\n"), "supports": ["path"]})
        finding["qualifications"] = []
        finding["review"] = {"status": "source_checked", "review_type": "agent_source_review", "reviewer": "test-agent",
            "reviewed_at": "2026-10-29T01:00:00Z", "reviewed_content_sha256": refs.content_hash(finding), "note": "synthetic fixture"}
        plan = {"schema_version": 1, "case_id": "sample-1", "repository": "https://github.com/example/audit", "commit": "a" * 40,
            "parent": {"manifest_sha256": wb.sha256(dataset.data / "manifest.json"), "categories_sha256": wb.sha256(dataset.data / "ac_categories.json"),
                "metadata_sha256": wb.sha256(meta), "html_sha256": wb.sha256(detail),
                "reference_revision": parent_reference["revision"], "reference_sha256": refs.digest(parent_reference)},
            "old_to_new_ids": [{"old_id": "M-01", "new_ids": ["M-01"]}],
            "scope_note": "Synthetic source; no real vulnerability assertion.",
            "sources": [{"staged_path": "files/src/Entry.sol", "path": "buggy/src/Entry.sol", "upstream_path": "src/Entry.sol",
                "sha256": digest, "git_blob_sha1": hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()}], "assets": []}
        wb.write_json(run / "plan.json", plan)
        wb.write_json(run / "reference.json", reference)
        reseal(run)
        yield dataset, run, case_dir
    finally:
        dataset.tearDown()


def reseal(run):
    wb.write_json(run / "integrity.json", {"schema_version": 1, "files_sha256": {
        name: wb.sha256(run / name) for name in ("plan.json", "reference.json", "files/src/Entry.sol")}})


@pytest.fixture
def reconstruction_run(supplement_run):
    """Synthetic case with a previously registered source marked reconstructed."""
    dataset, old_run, case_dir = supplement_run
    run = dataset.site / "source-reconstruction-runs/test"
    run.parent.mkdir(parents=True)
    old_run.rename(run)
    source_path = case_dir / "buggy/Vault.sol"
    old_source = source_path.read_bytes()
    old_digest = hashlib.sha256(old_source).hexdigest()
    new_source = ("contract Vault {\n"
                  "  address owner;\n"
                  "  function withdraw() external {\n"
                  "    require(msg.sender == owner);\n"
                  "  }\n"
                  "}\n").encode()
    new_digest = hashlib.sha256(new_source).hexdigest()
    metadata_path = case_dir / "description/case.json"
    metadata = wb.read_json(metadata_path)
    metadata["sources"][0].update(sha256=old_digest, line_count=3,
        source_provenance="reconstructed", source_flags=["reconstructed"])
    wb.write_json(metadata_path, metadata)
    manifest, _, rows = wb.load_state()
    row = rows["sample-1"]
    detail_path = case_dir / "description/index.html"
    detail = detail_path.read_text()
    detail = detail.replace('<section data-record-type="snippet" data-source-file="Vault.sol" data-provenance="dataset">',
        '<section id="snippet-0" data-record-type="snippet" data-snippet-index="0" '
        'data-source-file="Vault.sol" data-start="1" data-end="3" data-provenance="dataset">')
    # Reproduce the historical malformed layout: the existing Judge block is
    # nested inside the snippet wrapper and must be hoisted, not discarded.
    if refs.START in detail and refs.END in detail:
        ref_start = detail.index(refs.START)
        ref_end = detail.index(refs.END) + len(refs.END)
        ref_block = detail[ref_start:ref_end]
        detail = detail[:ref_start] + detail[ref_end:]
        snippet_open = detail.index('id="snippet-0"')
        snippet_close = detail.index("</section>", snippet_open)
        nested_research = ('<section id="nested-research" data-record-type="detail-field">'
                           '<p>fixed-version research must survive snippet refresh</p></section>')
        detail = detail[:snippet_close] + nested_research + ref_block + detail[snippet_close:]
        assert snippet_open < detail.index(refs.START) < detail.rfind("</section>")
    detail_path.write_text(detail)
    if "detail_sha256" in row:
        row["detail_sha256"] = wb.sha256(detail_path)
    source_row = next(s for s in row["source_files"] if s["path"].endswith("/buggy/Vault.sol"))
    source_row.update(sha256=old_digest, source_provenance="reconstructed", source_flags=["reconstructed"])
    if "metadata_sha256" in row:
        row["metadata_sha256"] = wb.sha256(metadata_path)
    wb.write_json(dataset.data / "manifest.json", manifest)

    reference = copy.deepcopy(metadata["evaluation_reference"])
    old_reference = copy.deepcopy(reference)
    reference["revision"] += 1
    finding = reference["findings"][0]
    for source in finding["source_scope"]["files"]:
        if source["path"] == "buggy/Vault.sol":
            source["sha256"] = new_digest
    for location in finding["locations"]:
        if location["path"] == "buggy/Vault.sol":
            location.update(start_line=3, end_line=4)
    for evidence in finding["evidence"]:
        if evidence.get("path") == "buggy/Vault.sol":
            evidence.update(sha256=new_digest, start_line=1, end_line=6,
                            quote=new_source.decode().rstrip("\n"))
    runtime = b"runtime bytecode acquisition bound to pinned block\n"
    runtime_digest = hashlib.sha256(runtime).hexdigest()
    runtime_staged = run / "files/runtime-evidence.txt"
    runtime_staged.parent.mkdir(parents=True, exist_ok=True)
    runtime_staged.write_bytes(runtime)
    runtime_path = "description/assets/reconstruction/runtime.txt"
    finding["evidence"].append({"id": "E-runtime", "kind": "protocol_spec", "path": runtime_path,
        "sha256": runtime_digest, "capture_scope": "full_document", "origin_url": None,
        "start_line": 1, "end_line": 1, "quote": runtime.decode().rstrip("\n"),
        "supports": ["precondition"]})
    finding["review"]["reviewed_content_sha256"] = refs.content_hash(finding)
    staged_source = run / "files/reconstructed/Minter.sol"
    staged_source.parent.mkdir(parents=True, exist_ok=True)
    staged_source.write_bytes(new_source)
    plan = {"schema_version": 1, "case_id": "sample-1", "scope_note": "synthetic reconstruction fixture",
        "parent": {"manifest_sha256": wb.sha256(dataset.data / "manifest.json"),
            "categories_sha256": wb.sha256(dataset.data / "ac_categories.json"),
            "metadata_sha256": wb.sha256(metadata_path), "html_sha256": wb.sha256(detail_path),
            "reference_revision": old_reference["revision"], "reference_sha256": refs.digest(old_reference),
            "source_path": "buggy/Vault.sol", "source_sha256": old_digest},
        "old_to_new_ids": [{"old_id": finding["id"], "new_ids": [finding["id"]]}],
        "user_decision": {"allow_reconstructed_ground_truth": True,
            "request": "用户明确授权以完整重建样本作为GT。", "scope": "仅限该已登记的 reconstructed 源码"},
        "reconstructed_source": {"path": "buggy/Vault.sol", "staged_path": "files/reconstructed/Minter.sol",
            "old_sha256": old_digest, "sha256": new_digest},
        "runtime_evidence": {"path": runtime_path, "sha256": runtime_digest,
            "chain": "BSC", "address": "0x" + "1" * 40, "pinned_block": 123456},
        "sources": [], "assets": [{"path": runtime_path, "staged_path": "files/runtime-evidence.txt",
            "sha256": runtime_digest}]}
    wb.write_json(run / "plan.json", plan)
    wb.write_json(run / "reference.json", reference)
    wb.write_json(run / "integrity.json", {"schema_version": 1, "files_sha256": {
        name: wb.sha256(run / name) for name in
        ("plan.json", "reference.json", "files/reconstructed/Minter.sol", "files/runtime-evidence.txt")}})
    yield dataset, run, case_dir, old_source, new_source, old_digest, new_digest


def test_append_register_revise_archive_and_build(supplement_run):
    dataset, run, case_dir = supplement_run
    original = (case_dir / "buggy/Vault.sol").read_bytes()
    categories = (dataset.data / "ac_categories.json").read_bytes()
    assert supplements.sync(wb.fixed_context(), run, "补充调用入口") == 1
    assert wb.validate_dataset() == []
    manifest, _, rows = wb.load_state()
    assert manifest["registry_version"] == 3
    assert len(rows["sample-1"]["source_files"]) == 2
    assert rows["sample-1"]["evaluation_reference"]["revision"] == 2
    assert manifest["evaluation_references"]["by_review_status"] == {"source_checked": 1}
    assert (case_dir / "buggy/Vault.sol").read_bytes() == original
    assert (dataset.data / "ac_categories.json").read_bytes() == categories
    assert (run / "before/datasets/manifest.json").is_file()
    assert (run / "applied.json").is_file()
    detail = (case_dir / "description/index.html").read_text()
    assert detail.index('data-record-type="source-supplement"') > detail.index('id="nested-snippet"')
    out = wb.build_site()
    assert (out / "cases/sample-1/buggy/src/Entry.sol").read_bytes() == (run / "files/src/Entry.sol").read_bytes()
    with pytest.raises(wb.WorkbenchError, match="已应用"):
        supplements.sync(wb.fixed_context(), run, "repeat")


@pytest.mark.parametrize("mutation,error", [
    (lambda p: p["parent"].update(manifest_sha256="0" * 64), "父版本"),
    (lambda p: p.update(old_to_new_ids=[]), "映射"),
    (lambda p: p["old_to_new_ids"][0].update(new_ids=[]), "不得删除旧 finding"),
    (lambda p: p["sources"][0].update(path="../outside.sol"), "越界"),
    (lambda p: p["sources"][0].update(path="buggy/Vault.sol"), "覆盖"),
    (lambda p: p["sources"][0].update(git_blob_sha1="0" * 40), "Git blob"),
    (lambda p: p["sources"][0].update(repository="https://invalid.example/audit"), "GitHub"),
])
def test_reject_invalid_plan_before_writes(supplement_run, mutation, error):
    dataset, run, case_dir = supplement_run
    before = (dataset.data / "manifest.json").read_bytes()
    plan = wb.read_json(run / "plan.json")
    mutation(plan)
    wb.write_json(run / "plan.json", plan)
    reseal(run)
    with pytest.raises(wb.WorkbenchError, match=error):
        supplements.sync(wb.fixed_context(), run, "invalid fixture")
    assert (dataset.data / "manifest.json").read_bytes() == before
    assert not (case_dir / "buggy/src/Entry.sol").exists()


def test_reject_tampered_sealed_source(supplement_run):
    _, run, case_dir = supplement_run
    (run / "files/src/Entry.sol").write_text("contract Forged {}")
    with pytest.raises(wb.WorkbenchError, match="冻结输入哈希"):
        supplements.sync(wb.fixed_context(), run, "invalid fixture")
    assert not (case_dir / "buggy/src/Entry.sol").exists()


def test_reject_inexact_quote_even_with_fresh_review_hash(supplement_run):
    _, run, _ = supplement_run
    reference = wb.read_json(run / "reference.json")
    finding = reference["findings"][0]
    finding["evidence"][-1]["quote"] = "invented"
    finding["review"]["reviewed_content_sha256"] = refs.content_hash(finding)
    wb.write_json(run / "reference.json", reference)
    reseal(run)
    with pytest.raises(wb.WorkbenchError, match="逐字一致"):
        supplements.sync(wb.fixed_context(), run, "invalid fixture")


def test_validation_failure_restores_canonical_bytes(supplement_run):
    dataset, run, case_dir = supplement_run
    paths = [dataset.data / "manifest.json", case_dir / "description/case.json", case_dir / "description/index.html"]
    before = {p: p.read_bytes() for p in paths}
    with patch.object(wb, "validate_dataset", return_value=["synthetic failure"]):
        with pytest.raises(wb.WorkbenchError, match="同步后校验失败"):
            supplements.sync(wb.fixed_context(), run, "rollback fixture")
    assert all(p.read_bytes() == data for p, data in before.items())
    assert not (case_dir / "buggy/src/Entry.sol").exists()
    assert list((run / "failed-attempts").glob("*.json"))
    assert not (run / "events.pending.json").exists()
    assert not (run / "applied.json").exists()


def test_deployment_code_asset_revises_without_duplicating_solidity(supplement_run):
    dataset, run, case_dir = supplement_run
    script = b"await nft.transferOwnership(airdrop);\n"
    staged = run / "files/deploy.ts"
    staged.write_bytes(script)
    plan = wb.read_json(run / "plan.json")
    plan["sources"] = []
    plan["assets"] = [{"source_code": True, "path": "description/assets/r2/deploy.ts",
        "staged_path": "files/deploy.ts", "upstream_path": "scripts/deploy.ts",
        "sha256": hashlib.sha256(script).hexdigest(),
        "git_blob_sha1": hashlib.sha1(b"blob " + str(len(script)).encode() + b"\0" + script).hexdigest()}]
    wb.write_json(run / "plan.json", plan)
    reference = wb.read_json(run / "reference.json")
    finding = reference["findings"][0]
    finding["source_scope"]["files"] = finding["source_scope"]["files"][:1]
    finding["evidence"] = [e for e in finding["evidence"] if e["id"] != "E-entry"]
    finding["evidence"].append({"id": "E-deploy", "kind": "protocol_spec", "path": plan["assets"][0]["path"],
        "sha256": plan["assets"][0]["sha256"], "capture_scope": "full_document", "origin_url": None,
        "start_line": 1, "end_line": 1, "quote": script.decode().rstrip("\n"), "supports": ["precondition"]})
    finding["review"]["reviewed_content_sha256"] = refs.content_hash(finding)
    wb.write_json(run / "reference.json", reference)
    reseal(run)
    seal = wb.read_json(run / "integrity.json")
    seal["files_sha256"]["files/deploy.ts"] = wb.sha256(staged)
    wb.write_json(run / "integrity.json", seal)
    assert supplements.sync(wb.fixed_context(), run, "核验部署脚本") == 0
    assert wb.validate_dataset() == []
    _, _, rows = wb.load_state()
    assert len(rows["sample-1"]["source_files"]) == 1
    assert rows["sample-1"]["assets"][-1]["role"] == "deployment-code"
    assert (case_dir / plan["assets"][0]["path"]).read_bytes() == script
    assert wb.read_json(run / "applied.json")["event"]["code_assets"]


def test_dependency_source_keeps_its_own_repository_and_commit(supplement_run):
    _, run, case_dir = supplement_run
    plan = wb.read_json(run / "plan.json")
    plan["sources"][0].update(repository="example/core-dependency", commit="b" * 40)
    wb.write_json(run / "plan.json", plan)
    reseal(run)
    supplements.sync(wb.fixed_context(), run, "补齐固定版本依赖实现")
    source = wb.read_json(case_dir / "description/case.json")["sources"][-1]
    assert source["commit"] == "b" * 40
    assert source["source_origin"] == "https://github.com/example/core-dependency/blob/" + "b" * 40 + "/src/Entry.sol"


def test_reconstructed_source_revision_updates_registered_hashes_and_archives_before(reconstruction_run):
    dataset, run, case_dir, old_source, new_source, old_digest, new_digest = reconstruction_run
    assert supplements.reconstruct(wb.fixed_context(), run, "授权的源码完整重建") == 1
    assert (case_dir / "buggy/Vault.sol").read_bytes() == new_source
    assert (run / "before/datasets/test_cases/sample-1/buggy/Vault.sol").read_bytes() == old_source
    metadata = wb.read_json(case_dir / "description/case.json")
    source = metadata["sources"][0]
    assert source["sha256"] == new_digest and source["source_provenance"] == "reconstructed"
    manifest, _, rows = wb.load_state()
    record = next(s for s in rows["sample-1"]["source_files"] if s["path"].endswith("/buggy/Vault.sol"))
    assert record["sha256"] == new_digest and record["line_count"] == 6
    assert record["reviewed_snippets"][0]["sha256"] == new_digest
    assert manifest["source_reconstruction_runs"][0]["old_sha256"] == old_digest
    assert metadata["source_records"]["source_reconstructions"][0]["runtime_evidence"]["pinned_block"] == 123456
    parser = site_data._attr_fragments((case_dir / "description/index.html").read_text())
    final_detail = (case_dir / "description/index.html").read_text()
    assert final_detail.count(refs.START) == final_detail.count(refs.END) == 1
    assert '<section id="evaluation-reference" data-record-type="evaluation-reference">' in final_detail
    snippet_close = final_detail.index("</section>", final_detail.index('id="snippet-0"'))
    assert final_detail.index(refs.START) > snippet_close
    assert 'id="nested-research" data-record-type="detail-field"' in final_detail
    assert "fixed-version research must survive snippet refresh" in final_detail
    snippet = next(item for item in parser.snippets if item["file"] == "Vault.sol")
    assert (snippet["start"], snippet["end"], snippet["_lines"]) == (1, 6, new_source.decode().splitlines())
    assert rows["sample-1"]["snippets"][0]["start"] == 1
    assert rows["sample-1"]["snippets"][0]["end"] == 6
    wb.build_site()
    assert wb.validate_dataset() == []


@pytest.mark.parametrize("mutation,error", [
    ("original", "只允许替换 metadata 与 manifest 均标记 reconstructed"),
    ("stale_parent", "重建源码父版本哈希不符"),
])
def test_reconstructed_source_rejects_original_or_stale_parent(reconstruction_run, mutation, error):
    dataset, run, case_dir, old_source, _, _, _ = reconstruction_run
    if mutation == "original":
        metadata_path = case_dir / "description/case.json"
        metadata = wb.read_json(metadata_path)
        metadata["sources"][0].pop("source_provenance")
        metadata["sources"][0].pop("source_flags")
        wb.write_json(metadata_path, metadata)
        manifest, _, rows = wb.load_state()
        row = rows["sample-1"]
        source = next(s for s in row["source_files"] if s["path"].endswith("/buggy/Vault.sol"))
        source.pop("source_provenance")
        source.pop("source_flags")
        row["metadata_sha256"] = wb.sha256(metadata_path)
        wb.write_json(dataset.data / "manifest.json", manifest)
        plan = wb.read_json(run / "plan.json")
        plan["parent"]["manifest_sha256"] = wb.sha256(dataset.data / "manifest.json")
        plan["parent"]["metadata_sha256"] = wb.sha256(metadata_path)
    else:
        plan = wb.read_json(run / "plan.json")
        plan["parent"]["source_sha256"] = "0" * 64
    wb.write_json(run / "plan.json", plan)
    seal = wb.read_json(run / "integrity.json")
    seal["files_sha256"]["plan.json"] = wb.sha256(run / "plan.json")
    wb.write_json(run / "integrity.json", seal)
    before_manifest = (dataset.data / "manifest.json").read_bytes()
    with pytest.raises(wb.WorkbenchError, match=error):
        supplements.reconstruct(wb.fixed_context(), run, "invalid reconstruction fixture")
    assert (case_dir / "buggy/Vault.sol").read_bytes() == old_source
    assert (dataset.data / "manifest.json").read_bytes() == before_manifest
