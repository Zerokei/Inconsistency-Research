"""Human-confirmed additions extend GT without rewriting existing findings."""
from copy import deepcopy
from unittest.mock import patch

import pytest
from test_source_supplements import supplement_run, reseal, wb
import evaluation_references as refs
import source_supplements as updates


@pytest.fixture
def extension_run(supplement_run):
    dataset, source_run, case_dir = supplement_run
    run = dataset.site / "evaluation-reference-extensions/test"
    run.parent.mkdir(parents=True)
    source_run.rename(run)
    plan = wb.read_json(run / "plan.json")
    metadata = wb.read_json(case_dir / "description/case.json")
    reference = deepcopy(metadata["evaluation_reference"])
    reference["revision"] += 1
    added = deepcopy(reference["findings"][0])
    added.update(id="AC-INIT-01", description="Synthetic independently accepted additional finding.")
    added["qualifications"] = []
    added["review"] = {"status": "human_reviewed", "review_type": "human", "reviewer": "test-user",
        "reviewed_at": "2026-10-31T03:00:00Z", "reviewed_content_sha256": refs.content_hash(added),
        "note": "Explicit user confirmation in this fixture."}
    reference["findings"].append(added)
    plan.pop("repository")
    plan.pop("commit")
    plan.update(sources=[], assets=[], added_finding_ids=[added["id"]],
        user_decision={"include_in_ground_truth": True, "reviewer": "test-user",
                       "request": "Include the confirmed finding in ground truth."})
    wb.write_json(run / "plan.json", plan)
    wb.write_json(run / "reference.json", reference)
    reseal(run)
    return dataset, run, case_dir


def test_confirmed_addition_updates_reference_index_html_and_manifest(extension_run):
    dataset, run, case_dir = extension_run
    metadata_before = wb.read_json(case_dir / "description/case.json")
    _, _, rows = wb.load_state()
    sources_before = deepcopy(rows["sample-1"]["source_files"])
    categories_before = (dataset.data / "ac_categories.json").read_bytes()
    assert updates.extend(wb.fixed_context(), run, "Confirmed additional GT") == 1
    assert wb.validate_dataset() == []
    manifest, _, rows = wb.load_state()
    metadata = wb.read_json(case_dir / "description/case.json")
    assert metadata["evaluation_reference"]["findings"][:-1] == metadata_before["evaluation_reference"]["findings"]
    assert rows["sample-1"]["evaluation_reference"]["finding_count"] == 2
    assert rows["sample-1"]["source_files"] == sources_before
    assert (dataset.data / "ac_categories.json").read_bytes() == categories_before
    assert metadata["source_records"]["reference_extensions"][0]["added_finding_ids"] == ["AC-INIT-01"]
    assert manifest["reference_extension_runs"][0]["case_id"] == "sample-1"
    assert 'data-record-type="evaluation-reference-extension"' in (case_dir / "description/index.html").read_text()
    assert wb.read_json(run / "applied.json")["event"]["event_type"] == "evaluation_reference_extension"
    with pytest.raises(wb.WorkbenchError, match="已应用"):
        updates.extend(wb.fixed_context(), run, "Repeat")


@pytest.mark.parametrize("mutation", ["no_decision", "not_accepted", "agent_review", "wrong_reviewer"])
def test_requires_explicit_human_confirmation(extension_run, mutation):
    _, run, _ = extension_run
    plan = wb.read_json(run / "plan.json")
    reference = wb.read_json(run / "reference.json")
    if mutation == "no_decision":
        plan.pop("user_decision")
    elif mutation == "not_accepted":
        plan["user_decision"]["include_in_ground_truth"] = False
    else:
        review = reference["findings"][-1]["review"]
        if mutation == "agent_review":
            review.update(status="source_checked", review_type="agent_source_review")
        else:
            review["reviewer"] = "someone-else"
    wb.write_json(run / "plan.json", plan)
    wb.write_json(run / "reference.json", reference)
    reseal(run)
    with pytest.raises(wb.WorkbenchError, match="用户明确|真实人工确认"):
        updates.extend(wb.fixed_context(), run, "Invalid")
    assert not (run / "applied.json").exists()


def test_cannot_rewrite_old_finding(extension_run):
    _, run, _ = extension_run
    reference = wb.read_json(run / "reference.json")
    reference["findings"][0]["description"] = "Changed old root cause"
    wb.write_json(run / "reference.json", reference)
    reseal(run)
    with pytest.raises(wb.WorkbenchError, match="不得修改"):
        updates.extend(wb.fixed_context(), run, "Invalid")


def test_addition_still_requires_exact_source_quotes(extension_run):
    _, run, _ = extension_run
    reference = wb.read_json(run / "reference.json")
    added = reference["findings"][-1]
    added["evidence"][0]["quote"] = "fabricated quotation"
    added["review"]["reviewed_content_sha256"] = refs.content_hash(added)
    wb.write_json(run / "reference.json", reference)
    reseal(run)
    with pytest.raises(wb.WorkbenchError, match="quote"):
        updates.extend(wb.fixed_context(), run, "Invalid")


def test_addition_cannot_change_detector_inputs(extension_run):
    _, run, _ = extension_run
    plan = wb.read_json(run / "plan.json")
    plan["sources"] = [{"path": "buggy/Extra.sol"}]
    wb.write_json(run / "plan.json", plan)
    reseal(run)
    with pytest.raises(wb.WorkbenchError, match="不得改变检测源码"):
        updates.extend(wb.fixed_context(), run, "Invalid")


def test_extension_rolls_back_on_validation_failure(extension_run):
    dataset, run, case_dir = extension_run
    paths = [dataset.data / "manifest.json", case_dir / "description/case.json", case_dir / "description/index.html"]
    before = {path: path.read_bytes() for path in paths}
    with patch.object(wb, "validate_dataset", return_value=["synthetic failure"]):
        with pytest.raises(wb.WorkbenchError, match="同步后校验失败"):
            updates.extend(wb.fixed_context(), run, "Rollback fixture")
    assert all(path.read_bytes() == content for path, content in before.items())
    assert not (run / "applied.json").exists()
