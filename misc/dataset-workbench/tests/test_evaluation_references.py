"""Integrity, transaction and input-boundary checks for evaluation references."""
import copy
import json
from unittest.mock import patch

import pytest
import test_workbench as fixtures
wb = fixtures.wb
import evaluation_references as refs
import site_data


@pytest.fixture
def dataset():
    fixture = fixtures.DatasetWorkbenchTests()
    fixture.setUp()
    try:
        yield fixture
    finally:
        fixture.tearDown()


def authoring_run(dataset):
    run = dataset.site / "evaluation-reference-runs/test"
    (run / "drafts").mkdir(parents=True)
    (run / "packets").mkdir()
    manifest, _, rows = wb.load_state()
    row = rows["sample-1"]
    case_dir = wb.case_directory(row)
    # Fixture rows omit directory; the workbench resolves metadata_path.
    baseline = {
        "manifest_sha256": wb.sha256(wb.DATA / "manifest.json"),
        "categories_sha256": wb.sha256(wb.DATA / "ac_categories.json"),
        "cases": [{
            "case_id": "sample-1", "batch": 1,
            "metadata_sha256": wb.sha256(case_dir / "description/case.json"),
            "html_sha256": wb.sha256(case_dir / "description/index.html"),
            "source_files": row["source_files"],
        }],
    }
    wb.write_json(run / "baseline.json", baseline)
    wb.write_json(run / "manifest.before.json", manifest)
    quote = "资金操作应验证调用者对资产的权限。"
    parser = site_data._attr_fragments((case_dir / "description/index.html").read_text())
    # Authoring example needs a frozen semantic field for the quote.
    frozen_detail = dict(parser.detail, background=[quote])
    wb.write_json(run / "packets/sample-1.json", {"detail": frozen_detail,
        "metadata": wb.read_json(case_dir / "description/case.json"),
        "manifest_row": row, "short_description": parser.short_description,
        "primary_sources": parser.primary_sources, "snippets": parser.snippets})
    authored = {"case_id": "sample-1", "findings": [{
        "id": "M-01", "description": "withdraw 入口未执行调用者权限校验。",
        "locations": [{"path": "buggy/Vault.sol", "contract": "Vault", "function": "withdraw()",
                       "start_line": 2, "end_line": 2, "role": "root_cause"}],
        "evidence": [{"path": "buggy/Vault.sol", "start_line": 1, "end_line": 3,
                      "supports": ["root_cause"]}],
        "analysis_quote": quote,
        "qualifications": [{"kind": "unknown", "statement": "测试 fixture 不证明真实漏洞。",
                            "affects": "validity", "evidence_ids": ["E-analysis"]}],
        "status": "insufficient_evidence", "review_note": "fixture 中的合成示例。",
        "deployment": {"chain": None, "address": None, "block_number": None, "contract_role": "unknown"},
    }]}
    wb.write_json(run / "drafts/sample-1.json", authored)
    wb.write_json(run / "integrity.json", {
        "schema_version": 1, "baseline_sha256": wb.sha256(run / "baseline.json"),
        "manifest_before_sha256": wb.sha256(run / "manifest.before.json"),
        "packets": {"sample-1": wb.sha256(run / "packets/sample-1.json")},
        "drafts": {"sample-1": wb.sha256(run / "drafts/sample-1.json")},
    })
    return run, row, authored


def hydrated(dataset):
    run, row, authored = authoring_run(dataset)
    reference, assets = refs._hydrate(wb.fixed_context(), run, row, authored, 1, "2026-10-29T01:00:00Z")
    for path, data in assets.items():
        wb.atomic_write(path, data)
    case_dir = wb.case_directory(row)
    source_map = {"buggy/Vault.sol": wb.sha256(case_dir / "buggy/Vault.sol")}
    return case_dir, source_map, reference


def test_reference_hash_quotes_and_multiple_independent_findings(dataset):
    case_dir, sources, reference = hydrated(dataset)
    assert refs.validate_reference(case_dir, reference, sources) == []
    another = copy.deepcopy(reference["findings"][0])
    another["id"] = "M-02"
    another["review"]["reviewed_content_sha256"] = refs.content_hash(another)
    reference["findings"].append(another)
    assert refs.validate_reference(case_dir, reference, sources) == []
    reference["findings"][1]["id"] = "M-01"
    assert any("唯一" in e for e in refs.validate_reference(case_dir, reference, sources))


def test_report_only_reference_requires_original_report_and_blocks_source_ready_status(dataset):
    case_dir, _, reference = hydrated(dataset)
    finding = reference["findings"][0]
    finding["source_scope"].update(availability="report_only", files=[])
    finding["locations"] = []
    report = next(item for item in finding["evidence"] if item["id"] == "E-analysis")
    report.update(kind="original_report", origin_url="https://example.org/audit")
    finding["evidence"] = [report]
    finding["review"]["reviewed_content_sha256"] = None
    assert refs.validate_reference(case_dir, reference, {}) == []
    finding["review"]["status"] = "source_checked"
    assert refs.validate_reference(case_dir, reference, {})
    finding["review"]["status"] = "insufficient_evidence"
    finding["evidence"][0]["kind"] = "secondary"
    assert any("原文链接" in error for error in refs.validate_reference(case_dir, reference, {}))


def test_entrypoint_group_matches_any_registered_finding_on_that_entry(dataset):
    case_dir, sources, reference = hydrated(dataset)
    second = copy.deepcopy(reference["findings"][0])
    second["id"] = "M-02"
    second["review"]["reviewed_content_sha256"] = refs.content_hash(second)
    reference["findings"].append(second)
    group = {"path": "buggy/Vault.sol", "contract": "Vault", "function": "withdraw",
             "start_line": 2, "any_of": ["M-01", "M-02"]}
    reference["entrypoint_groups"] = [group]
    assert refs.validate_reference(case_dir, reference, sources) == []
    assert "M-01、M-02 中任一项" in refs.render(reference)
    for change in ({"any_of": ["M-01", "absent"]}, {"any_of": ["M-02", "M-02"]},
                   {"start_line": 3}, {"contract": "OtherVault"}):
        reference["entrypoint_groups"] = [dict(group, **change)]
        assert refs.validate_reference(case_dir, reference, sources)


@pytest.mark.parametrize("mutation,expected", [
    (lambda f: f["evidence"][0].update(quote="fabricated"), "逐字一致"),
    (lambda f: f["locations"][0].update(start_line=0), "行范围"),
    (lambda f: f["evidence"][0].update(path="../outside.txt"), "越界"),
    (lambda f: f.update(description="改过的结论"), "哈希过期"),
    (lambda f: f["qualifications"][0].update(evidence_ids=["E-missing"]), "未知证据"),
    (lambda f: f["review"].update(status="human_reviewed"), "真实 human"),
    (lambda f: f["review"].update(reviewed_at="2026-10-29T01:00:00"), "时区"),
])
def test_reject_stale_or_invalid_evidence(dataset, mutation, expected):
    case_dir, sources, reference = hydrated(dataset)
    mutation(reference["findings"][0])
    assert any(expected in e for e in refs.validate_reference(case_dir, reference, sources))


def test_reject_changed_source_even_if_reference_bytes_unchanged(dataset):
    case_dir, sources, reference = hydrated(dataset)
    (case_dir / "buggy/Vault.sol").write_text("contract Different {}\n")
    assert any("源码哈希" in e for e in refs.validate_reference(case_dir, reference, sources))


def test_projection_keeps_facts_and_excludes_program_metadata(dataset):
    _, _, reference = hydrated(dataset)
    finding = reference["findings"][0]
    finding["classification"] = "secret"
    finding["source_scope"]["deployment"]["reviewer"] = "secret"
    finding["source_scope"]["bindings"] = [{"path": "buggy/Vault.sol", "role": "implementation", "reviewer": "secret", "sha256": "secret", "context": "uses proxy storage"}]
    finding["locations"][0]["classification"] = "secret"
    finding["qualifications"][0]["reviewed_at"] = "secret"
    projected = refs.judge_projection(finding)
    encoded = json.dumps(projected)
    assert "quote" in encoded and "qualifications" in encoded
    assert all(key not in encoded for key in ["reviewer", "reviewed_at", "sha256", "classification", "review_type"])
    projected["structured_context"]["locations"][0]["path"] = "mutated"
    assert finding["locations"][0]["path"] == "buggy/Vault.sol"


def test_sync_preserves_classification_other_metadata_and_source(dataset):
    run, row, _ = authoring_run(dataset)
    case_dir = wb.case_directory(row)
    old_meta = wb.read_json(case_dir / "description/case.json")
    old_categories = (wb.DATA / "ac_categories.json").read_bytes()
    old_source = (case_dir / "buggy/Vault.sol").read_bytes()
    assert refs.sync(wb.fixed_context(), run, "测试导入") == 1
    metadata = wb.read_json(case_dir / "description/case.json")
    assert {k: v for k, v in metadata.items() if k != "evaluation_reference"} == old_meta
    assert (wb.DATA / "ac_categories.json").read_bytes() == old_categories
    assert (case_dir / "buggy/Vault.sol").read_bytes() == old_source
    assert wb.validate_dataset() == []
    assert (run / "applied.json").is_file()
    assert (run / "before/datasets/test_cases/sample-1/description/case.json").read_bytes()
    with pytest.raises(wb.WorkbenchError, match="run 已应用"):
        refs.sync(wb.fixed_context(), run, "不得重复")


def test_failed_validation_rolls_back_all_canonical_writes(dataset):
    run, row, _ = authoring_run(dataset)
    case_dir = wb.case_directory(row)
    paths = [case_dir / "description/case.json", case_dir / "description/index.html", wb.DATA / "manifest.json"]
    before = {path: path.read_bytes() for path in paths}
    with patch.object(wb, "validate_dataset", return_value=["forced failure"]):
        with pytest.raises(wb.WorkbenchError, match="同步后校验失败"):
            refs.sync(wb.fixed_context(), run, "rollback")
    assert {path: path.read_bytes() for path in paths} == before
    assert not (case_dir / "description/assets/evaluation-reference/r1/analysis-1.txt").exists()
    assert not (run / "applied.json").exists()


def test_sync_rejects_changed_analysis_and_agent_claiming_human(dataset):
    run, row, authored = authoring_run(dataset)
    authored["findings"][0]["analysis_quote"] = "not in frozen packet"
    with pytest.raises(wb.WorkbenchError, match="冻结 detail"):
        refs._hydrate(wb.fixed_context(), run, row, authored, 1, "2026-10-29T01:00:00Z")
    authored["findings"][0]["analysis_quote"] = None
    authored["findings"][0]["status"] = "human_reviewed"
    with pytest.raises(wb.WorkbenchError, match="不得生成 human"):
        refs._hydrate(wb.fixed_context(), run, row, authored, 1, "2026-10-29T01:00:00Z")


def test_fixed_research_can_be_preserved_but_semantic_metadata_cannot_rebase(dataset):
    run, row, _ = authoring_run(dataset)
    case_dir = wb.case_directory(row)
    packet_path = run / "packets/sample-1.json"
    packet = wb.read_json(packet_path)
    packet["detail"] = site_data._attr_fragments((case_dir / "description/index.html").read_text()).detail
    wb.write_json(packet_path, packet)
    metadata_path = case_dir / "description/case.json"
    metadata = wb.read_json(metadata_path)
    metadata["fixed_version"] = {"note": "concurrent research"}
    wb.write_json(metadata_path, metadata)
    manifest, _, rows = wb.load_state()
    baseline = wb.read_json(run / "baseline.json")
    changes = refs._compatible_fixed_updates(wb.fixed_context(), run, manifest, rows, baseline)
    assert [c["case_id"] for c in changes] == ["sample-1"]
    metadata["title"] = "different vulnerability"
    wb.write_json(metadata_path, metadata)
    with pytest.raises(wb.WorkbenchError, match="元数据已变化"):
        refs._compatible_fixed_updates(wb.fixed_context(), run, manifest, rows, baseline)


def test_tampered_packet_and_matching_new_draft_are_rejected(dataset):
    run, row, authored = authoring_run(dataset)
    case_dir = wb.case_directory(row)
    before = (case_dir / "description/case.json").read_bytes()
    packet = wb.read_json(run / "packets/sample-1.json")
    packet["detail"]["background"] = ["fabricated analysis"]
    wb.write_json(run / "packets/sample-1.json", packet)
    authored["findings"][0]["analysis_quote"] = "fabricated analysis"
    wb.write_json(run / "drafts/sample-1.json", authored)
    with pytest.raises(wb.WorkbenchError, match="packets 哈希不符"):
        refs.sync(wb.fixed_context(), run, "tampered")
    assert (case_dir / "description/case.json").read_bytes() == before
