"""Lossless migration, pointer integrity, and edits after migration."""
from copy import deepcopy
import json
from unittest.mock import patch

import pytest
from test_source_supplements import supplement_run, reseal, wb
from test_reference_revisions import reference_run, seal
from test_metadata_v3_consumers import _externalize
import case_metadata as storage
import metadata_layout as layout
import source_supplements as updates


def _write_compact(tmp_path, *, version=3):
    case_dir = tmp_path / "sample"
    reference = {"schema_version": 1, "revision": 3, "findings": [{
        "id": "V-1", "description": "A bounded source claim.", "locations": [],
        "qualifications": [{"kind": "unknown", "affects": "exploitability", "statement": "Not executed.", "evidence_ids": ["E-1"]}],
        "evidence": [{"id": "E-1", "quote": "long evidence"}], "review": {"status": "source_checked"}}]}
    original = {"case_id": "sample", "sources": [], "source_records": {"original": "provenance"},
                "fixed_version": {"status": "not_found", "search_log": ["long search"]},
                "evaluation_reference": reference}
    compact, files = storage.split_metadata(original, version=version)
    for name, content in files.items():
        p = case_dir / "description" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)
    row = {"directory": "sample", "assets": []}
    storage.register_details(row, case_dir, tmp_path, files)
    return case_dir, original, compact, row


@pytest.mark.parametrize("version", [2, 3])
def test_compact_metadata_retains_facts_and_expands_losslessly(tmp_path, version):
    case_dir, original, compact, row = _write_compact(tmp_path, version=version)
    assert compact["source_records"] == "assets/source-records.json"
    assert compact["fixed_version"] == "assets/fixed-version.json"
    judge = compact["evaluation_reference"]["judge"][0]
    if version == 2:
        assert judge["qualifications"][0]["statement"] == "Not executed."
        assert set(judge) == {"id", "description", "locations", "qualifications"}
    else:
        assert set(judge) == {"id", "description"}
    assert "evidence" not in judge and "review" not in judge
    assert storage.expand_metadata(compact, case_dir, row) == original
    assert storage.expand_metadata(original, case_dir) == original


@pytest.mark.parametrize("value", ["../outside.json", "/tmp/detail.json", "assets/other.json", "assets/../source-records.json"])
def test_detail_path_must_use_uniform_safe_name(tmp_path, value):
    case_dir, _, compact, row = _write_compact(tmp_path)
    compact["source_records"] = value
    with pytest.raises(ValueError, match="统一详情路径"):
        storage.expand_metadata(compact, case_dir, row)


def test_missing_unregistered_tampered_and_aliased_details_are_rejected(tmp_path):
    case_dir, _, compact, row = _write_compact(tmp_path)
    path = case_dir / "description/assets/source-records.json"
    original = path.read_bytes()
    row_without_asset = deepcopy(row)
    row_without_asset["assets"] = row_without_asset["assets"][1:]
    with pytest.raises(ValueError, match="唯一登记"):
        storage.expand_metadata(compact, case_dir, row_without_asset)
    path.write_bytes(b'{}\n')
    with pytest.raises(ValueError, match="SHA-256/bytes"):
        storage.expand_metadata(compact, case_dir, row)
    path.unlink()
    with pytest.raises(FileNotFoundError):
        storage.expand_metadata(compact, case_dir, row)
    outside = tmp_path / "outside.json"
    outside.write_bytes(original)
    path.symlink_to(outside)
    with pytest.raises(ValueError, match="符号链接"):
        storage.expand_metadata(compact, case_dir, row)


def test_inline_judge_cannot_disagree_even_if_detail_hash_is_fresh(tmp_path):
    case_dir, _, compact, row = _write_compact(tmp_path)
    compact["evaluation_reference"]["judge"][0]["description"] = "Different claim"
    with pytest.raises(ValueError, match="Judge 事实"):
        storage.expand_metadata(compact, case_dir, row)


def _migrate(dataset):
    run = dataset.site / "metadata-layout-runs/fixture-v2"
    assert layout.migrate(wb.fixed_context(), run, "user requests compact metadata") == 1
    return run


def _refresh_parent(dataset, run, case_dir):
    manifest, _, rows = wb.load_state()
    plan = wb.read_json(run / "plan.json")
    plan["parent"].update(manifest_sha256=wb.sha256(dataset.data / "manifest.json"),
                          metadata_sha256=wb.sha256(case_dir / "description/case.json"),
                          html_sha256=wb.sha256(case_dir / "description/index.html"))
    wb.write_json(run / "plan.json", plan)
    reseal(run)
    return rows["sample-1"]


def test_migration_preserves_reference_hashes_sources_and_historical_parent(supplement_run):
    dataset, _, case_dir = supplement_run
    original = (case_dir / "description/case.json").read_bytes()
    parent = wb.read_json(dataset.data / "manifest.json")
    categories = (dataset.data / "ac_categories.json").read_bytes()
    source = (case_dir / "buggy/Vault.sol").read_bytes()
    run = _migrate(dataset)
    current, _, rows = wb.load_state()
    raw = wb.read_json(case_dir / "description/case.json")
    assert raw["metadata_schema_version"] == 3
    assert storage.expand_metadata(raw, case_dir, rows["sample-1"]) == json.loads(original)
    assert rows["sample-1"]["evaluation_reference"] == parent["cases"][0]["evaluation_reference"]
    assert (case_dir / "buggy/Vault.sol").read_bytes() == source
    assert (dataset.data / "ac_categories.json").read_bytes() == categories
    assert (run / "before/datasets/test_cases/sample-1/description/case.json").read_bytes() == original
    assert current["registry_version"] == parent["registry_version"] + 1
    assert wb.validate_dataset() == []
    assert layout.migrate(wb.fixed_context(), dataset.site / "metadata-layout-runs/already-v2", "idempotent") == 0
    assert not (dataset.site / "metadata-layout-runs/already-v2").exists()
    for name, sha in wb.read_json(run / "integrity.json")["files_sha256"].items():
        assert wb.sha256(run / name) == sha
    with pytest.raises(wb.WorkbenchError, match="拒绝覆盖"):
        layout.migrate(wb.fixed_context(), run, "repeat")
    out = wb.build_site()
    assert (out / "cases/sample-1/description/assets/evaluation-reference.json").is_file()


def test_failed_migration_rolls_back_all_canonical_files(supplement_run):
    dataset, _, case_dir = supplement_run
    before = {p: p.read_bytes() for p in dataset.data.rglob("*") if p.is_file()}
    real_validate = wb.validate_dataset
    calls = 0
    def fail_after_write():
        nonlocal calls
        calls += 1
        return real_validate() if calls == 1 else ["injected failure"]
    run = dataset.site / "metadata-layout-runs/rollback-v2"
    with patch.object(wb, "validate_dataset", side_effect=fail_after_write):
        with pytest.raises(wb.WorkbenchError, match="迁移后校验失败"):
            layout.migrate(wb.fixed_context(), run, "rollback fixture")
    assert {p: p.read_bytes() for p in dataset.data.rglob("*") if p.is_file()} == before
    assert not (run / "applied.json").exists()
    assert (run / "failed.json").is_file()


def test_source_supplement_updates_compact_details_and_keeps_index_small(supplement_run):
    dataset, run, case_dir = supplement_run
    _migrate(dataset)
    _refresh_parent(dataset, run, case_dir)
    assert updates.sync(wb.fixed_context(), run, "fixture source supplement") == 1
    raw = wb.read_json(case_dir / "description/case.json")
    _, _, rows = wb.load_state()
    hydrated = storage.expand_metadata(raw, case_dir, rows["sample-1"])
    assert raw["source_records"] == "assets/source-records.json"
    assert set(raw["evaluation_reference"]) == {"judge", "details"}
    assert hydrated["evaluation_reference"]["revision"] == 2
    assert hydrated["source_records"]["source_supplements"]
    assert (run / "before/datasets/test_cases/sample-1/description/assets/evaluation-reference.json").is_file()
    assert wb.validate_dataset() == []


def test_compact_supplement_rollback_restores_detail_bytes(supplement_run):
    dataset, run, case_dir = supplement_run
    _migrate(dataset)
    _refresh_parent(dataset, run, case_dir)
    before = {p: p.read_bytes() for p in dataset.data.rglob("*") if p.is_file()}
    with patch.object(wb, "validate_dataset", return_value=["injected failure"]):
        with pytest.raises(wb.WorkbenchError, match="同步后校验失败"):
            updates.sync(wb.fixed_context(), run, "rollback fixture")
    assert {p: p.read_bytes() for p in dataset.data.rglob("*") if p.is_file()} == before


def test_reference_revision_updates_only_compact_facts_and_provenance(reference_run):
    dataset, run, case_dir = reference_run
    _migrate(dataset)
    row = _refresh_parent(dataset, run, case_dir)
    seal(run)
    sources = deepcopy(row["source_files"])
    assert updates.revise(wb.fixed_context(), run, "fixture fact revision") == 1
    _, _, rows = wb.load_state()
    raw = wb.read_json(case_dir / "description/case.json")
    hydrated = storage.expand_metadata(raw, case_dir, rows["sample-1"])
    assert raw["source_records"] == "assets/source-records.json"
    assert rows["sample-1"]["source_files"] == sources
    assert hydrated["evaluation_reference"]["revision"] == 2
    assert hydrated["source_records"]["reference_revisions"]
    assert wb.validate_dataset() == []


def test_only_exact_legacy_reversions_can_be_restored_from_sealed_layout(supplement_run):
    dataset, _, case_dir = supplement_run
    run = _migrate(dataset)
    # Post-validation reports are legitimate run outputs and are not sealed
    # inputs to the metadata migration.
    (run / "checks.json").write_text('{"checks": []}\n')
    (run / "reader-checks.json").write_text('{"checks": []}\n')
    path = case_dir / "description/case.json"
    compact = path.read_bytes()
    legacy = run / "before/datasets/test_cases/sample-1/description/case.json"
    path.write_bytes(legacy.read_bytes())
    assert wb.validate_dataset()
    # A later registry transaction may update unrelated manifest fields while
    # leaving this case's committed layout row unchanged.
    manifest_path = dataset.data / "manifest.json"
    manifest = wb.read_json(manifest_path)
    applied_row = deepcopy(manifest["cases"][0])
    manifest["registry_version"] += 1
    wb.write_json(manifest_path, manifest)
    current_manifest_sha256 = wb.sha256(manifest_path)
    assert layout.restore_entry(wb.fixed_context(), run, "sample-1")
    assert path.read_bytes() == compact
    assert wb.validate_dataset() == []
    assert not layout.restore_entry(wb.fixed_context(), run, "sample-1")
    applied = wb.read_json(next((dataset.site / "metadata-layout-repairs").glob("*/applied.json")))
    assert applied["manifest_sha256"] == current_manifest_sha256
    assert applied["layout_applied_manifest_sha256"] == wb.sha256(run / "after/datasets/manifest.json")
    assert applied_row == wb.load_state()[2]["sample-1"]
    modified = wb.read_json(legacy)
    modified["title"] = "A new user edit must survive"
    wb.write_json(path, modified)
    with pytest.raises(wb.WorkbenchError, match="拒绝覆盖"):
        layout.restore_entry(wb.fixed_context(), run, "sample-1")
    assert wb.read_json(path)["title"] == modified["title"]


def test_restore_rejects_changed_target_manifest_row(supplement_run):
    dataset, _, case_dir = supplement_run
    run = _migrate(dataset)
    path = case_dir / "description/case.json"
    legacy = run / "before/datasets/test_cases/sample-1/description/case.json"
    path.write_bytes(legacy.read_bytes())
    before = path.read_bytes()

    manifest_path = dataset.data / "manifest.json"
    manifest = wb.read_json(manifest_path)
    manifest["cases"][0]["case_json_sha256"] = "f" * 64
    wb.write_json(manifest_path, manifest)

    with pytest.raises(wb.WorkbenchError, match="目标案例 manifest 记录已变化"):
        layout.restore_entry(wb.fixed_context(), run, "sample-1")
    assert path.read_bytes() == before


def test_v2_to_v3_migration_preserves_full_source_and_reference_metadata(supplement_run):
    dataset, _, case_dir = supplement_run
    original = _externalize(dataset, case_dir, 2)
    old_files = {p: p.read_bytes() for p in dataset.data.rglob("*") if p.is_file()}
    run = _migrate(dataset)
    _, _, rows = wb.load_state()
    raw = wb.read_json(case_dir / "description/case.json")
    assert raw["metadata_schema_version"] == 3
    assert all(set(s) <= {"path", "sha256", "line_count"} for s in raw["sources"])
    assert all(set(f) == {"id", "description"} for f in raw["evaluation_reference"]["judge"])
    assert storage.expand_metadata(raw, case_dir, rows["sample-1"]) == original
    archived_case = run / "before/datasets/test_cases/sample-1"
    parent_row = wb.case_manifest(wb.read_json(run / "before/datasets/manifest.json"))["sample-1"]
    archived = storage.expand_metadata(wb.read_json(archived_case / "description/case.json"), archived_case, parent_row)
    assert archived == original
    for path, data in old_files.items():
        if path.name == "case.json" or path.parent == case_dir / "description/assets":
            archived = run / "before" / path.relative_to(dataset.root)
            if archived.exists():
                assert archived.read_bytes() == data
    # Recovery also supports a v2 entry written back after a v3 migration.
    path = case_dir / "description/case.json"
    expected = path.read_bytes()
    path.write_bytes((archived_case / "description/case.json").read_bytes())
    assert any("布局" in e for e in wb.validate_dataset())
    assert layout.restore_entry(wb.fixed_context(), run, "sample-1")
    assert path.read_bytes() == expected
    assert wb.validate_dataset() == []


def test_failed_v3_upgrade_restores_existing_v2_details(supplement_run):
    dataset, _, case_dir = supplement_run
    _externalize(dataset, case_dir, 2)
    before = {p: p.read_bytes() for p in dataset.data.rglob("*") if p.is_file()}
    real_validate = wb.validate_dataset
    calls = 0
    def fail_after_write():
        nonlocal calls
        calls += 1
        return real_validate() if calls == 1 else ["injected v3 failure"]
    with patch.object(wb, "validate_dataset", side_effect=fail_after_write):
        with pytest.raises(wb.WorkbenchError, match="迁移后校验失败"):
            layout.migrate(wb.fixed_context(), dataset.site / "metadata-layout-runs/v3-rollback", "upgrade fixture")
    assert {p: p.read_bytes() for p in dataset.data.rglob("*") if p.is_file()} == before


def test_inline_source_index_cannot_disagree_with_full_records(tmp_path):
    case_dir, _, compact, row = _write_compact(tmp_path)
    compact["sources"] = [{"path": "../buggy/Unregistered.sol", "sha256": "0" * 64}]
    with pytest.raises(ValueError, match="inline sources 索引"):
        storage.expand_metadata(compact, case_dir, row)
