"""Taxonomy regroupings preserve source/GT identity and remain reversible."""
from pathlib import Path
from unittest.mock import patch

import pytest
import test_workbench as fixtures
import taxonomy_updates

wb = fixtures.wb


@pytest.fixture
def taxonomy_run():
    dataset = fixtures.DatasetWorkbenchTests()
    dataset.setUp()
    try:
        run = dataset.site / "taxonomy-runs/test"
        run.mkdir(parents=True)
        case = dataset.data / "test_cases/sample-1"
        plan = {"schema_version": 1, "user_decision": "Split first-call initialization from repeatable initialization.",
            "parent_files_sha256": {str(path.relative_to(dataset.root)): wb.sha256(path) for path in (
                dataset.data / "manifest.json", dataset.data / "ac_categories.json",
                case / "description/index.html", case / "description/case.json", case / "buggy/Vault.sol")},
            "category_definitions": [{"name": "First-Call Initialization Hijacking", "id": "first-call-initialization-hijacking",
                "number": 18, "label": "首次初始化抢占", "definition": "Synthetic first-call category.",
                "description": "Synthetic first-call category.", "aliases": []}],
            "case_changes": [{"case_id": "sample-1", "remove": ["authorization-enforcement-gap"],
                "add": {"first-call-initialization-hijacking": "Synthetic new category summary."},
                "reason": "Synthetic regrouping, no new semantic judgment.", "finding_ids": ["V-1"]}]}
        wb.write_json(run / "plan.json", plan)
        reseal(run)
        yield dataset, run, case
    finally:
        dataset.tearDown()


def reseal(run: Path):
    wb.write_json(run / "integrity.json", {"schema_version": 1, "files_sha256": {"plan.json": wb.sha256(run / "plan.json")}})


@pytest.mark.parametrize("keep_original", [True, False])
def test_regrouping_preserves_sources_metadata_and_other_labels(taxonomy_run, keep_original):
    dataset, run, case = taxonomy_run
    source = (case / "buggy/Vault.sol").read_bytes()
    metadata = (case / "description/case.json").read_bytes()
    old_manifest = wb.read_json(dataset.data / "manifest.json")
    if keep_original:
        plan = wb.read_json(run / "plan.json")
        plan["case_changes"][0]["remove"] = []
        wb.write_json(run / "plan.json", plan)
        reseal(run)
    assert taxonomy_updates.apply(wb.fixed_context(), run, "User requested split") == 1
    assert wb.validate_dataset() == []
    manifest, categories, rows = wb.load_state()
    expected = (["authorization-enforcement-gap"] if keep_original else []) + ["first-call-initialization-hijacking"]
    assert rows["sample-1"]["pattern_ids"] == expected
    assert rows["sample-1"]["source_files"] == old_manifest["cases"][0]["source_files"]
    assert (case / "buggy/Vault.sol").read_bytes() == source
    assert (case / "description/case.json").read_bytes() == metadata
    assert categories["First-Call Initialization Hijacking"]["cases"]["sample-1"]["summary"] == "Synthetic new category summary."
    if keep_original:
        assert categories["Authorization Enforcement Gap"]["cases"]["sample-1"]["summary"] == "案例摘要。"
    assert manifest["taxonomy_runs"][0]["case_ids"] == ["sample-1"]
    assert wb.read_json(run / "before/datasets/manifest.json") == old_manifest
    with pytest.raises(wb.WorkbenchError, match="已应用"):
        taxonomy_updates.apply(wb.fixed_context(), run, "Repeat")


def test_stale_parent_is_rejected_before_writes(taxonomy_run):
    _, run, case = taxonomy_run
    (case / "buggy/Vault.sol").write_text("Changed source\n")
    with pytest.raises(wb.WorkbenchError, match="父版本已变化"):
        taxonomy_updates.apply(wb.fixed_context(), run, "Invalid")
    assert not (run / "applied.json").exists()


def test_valid_legacy_page_without_separate_reason_field(taxonomy_run):
    dataset, run, case = taxonomy_run
    path = case / "description/index.html"
    path.write_text(path.read_text().replace('<p data-field="reason">Reason</p>', ''))
    manifest, _, rows = wb.load_state()
    for key in ("description_sha256", "detail_sha256"):
        if key in rows["sample-1"]:
            rows["sample-1"][key] = wb.sha256(path)
    wb.write_json(dataset.data / "manifest.json", manifest)
    plan = wb.read_json(run / "plan.json")
    for relative in plan["parent_files_sha256"]:
        plan["parent_files_sha256"][relative] = wb.sha256(dataset.root / relative)
    wb.write_json(run / "plan.json", plan)
    reseal(run)
    assert taxonomy_updates.apply(wb.fixed_context(), run, "Legacy page") == 1
    assert wb.validate_dataset() == []
    assert 'data-field="reason"' in path.read_text()
    assert 'data-source-file="Vault.sol"' in path.read_text()


def test_tampered_plan_is_rejected(taxonomy_run):
    _, run, _ = taxonomy_run
    plan = wb.read_json(run / "plan.json")
    plan["user_decision"] = "Changed without resealing"
    wb.write_json(run / "plan.json", plan)
    with pytest.raises(wb.WorkbenchError, match="封存输入已变化"):
        taxonomy_updates.apply(wb.fixed_context(), run, "Invalid")


def test_unknown_category_cannot_replace_existing_labels(taxonomy_run):
    _, run, _ = taxonomy_run
    plan = wb.read_json(run / "plan.json")
    plan["case_changes"][0]["add"] = {"missing-category": "Missing"}
    wb.write_json(run / "plan.json", plan)
    reseal(run)
    with pytest.raises(wb.WorkbenchError, match="新增/移除分类"):
        taxonomy_updates.apply(wb.fixed_context(), run, "Invalid")


def test_rename_preserves_stable_id_and_retires_merged_category(taxonomy_run):
    dataset, run, _ = taxonomy_run
    plan = wb.read_json(run / "plan.json")
    new_definition = plan["category_definitions"][0]
    new_definition.update(name="Initial Configuration Hijacking")
    plan["category_definitions"].append({"name": "Authorization Enforcement Gap (renamed)",
        "previous_name": "Authorization Enforcement Gap", "id": "authorization-enforcement-gap",
        "label": "Retired test source", "definition": "Old test definition", "description": "Old test definition"})
    plan["retire_categories"] = [{"id": "authorization-enforcement-gap",
        "replacement_pattern_ids": [new_definition["id"]], "reason": "Synthetic approved merge"}]
    wb.write_json(run / "plan.json", plan)
    reseal(run)
    assert taxonomy_updates.apply(wb.fixed_context(), run, "Merge") == 1
    _, categories, _ = wb.load_state()
    assert "Authorization Enforcement Gap" not in categories
    assert "Authorization Enforcement Gap (renamed)" not in categories
    assert categories["Initial Configuration Hijacking"]["id"] == "first-call-initialization-hijacking"
    assert categories["_retired"][0]["id"] == "authorization-enforcement-gap"
    assert categories["_retired"][0]["replacementPatternIds"] == [new_definition["id"]]
    assert wb.validate_dataset() == []


def test_cannot_retire_category_with_remaining_members(taxonomy_run):
    dataset, run, _ = taxonomy_run
    before = (dataset.data / "ac_categories.json").read_bytes()
    plan = wb.read_json(run / "plan.json")
    plan["case_changes"][0]["remove"] = []
    plan["retire_categories"] = [{"id": "authorization-enforcement-gap",
        "replacement_pattern_ids": ["first-call-initialization-hijacking"], "reason": "Invalid merge"}]
    wb.write_json(run / "plan.json", plan)
    reseal(run)
    with pytest.raises(wb.WorkbenchError, match="仍有关联案例"):
        taxonomy_updates.apply(wb.fixed_context(), run, "Invalid")
    assert (dataset.data / "ac_categories.json").read_bytes() == before


def test_failed_validation_restores_all_current_data(taxonomy_run):
    dataset, run, case = taxonomy_run
    paths = [dataset.data / "manifest.json", dataset.data / "ac_categories.json", case / "description/index.html"]
    before = {path: path.read_bytes() for path in paths}
    with patch.object(wb, "validate_dataset", side_effect=[[], ["synthetic failure"]]):
        with pytest.raises(wb.WorkbenchError, match="分类重组后校验失败"):
            taxonomy_updates.apply(wb.fixed_context(), run, "Rollback fixture")
    assert all(path.read_bytes() == content for path, content in before.items())
    assert not (run / "applied.json").exists()
    assert not (run / "events.pending.json").exists()
