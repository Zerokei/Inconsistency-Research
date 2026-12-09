"""Reference-only edits retain detector inputs, identities and frozen history."""
from unittest.mock import patch

import pytest
from test_source_supplements import supplement_run, reseal, wb
import evaluation_references as refs
import source_supplements as updates


@pytest.fixture
def reference_run(supplement_run):
    dataset, source_run, case_dir = supplement_run
    run = dataset.site / "evaluation-reference-revisions/test"
    run.parent.mkdir(parents=True)
    source_run.rename(run)
    plan = wb.read_json(run / "plan.json")
    plan.pop("repository")
    plan.pop("commit")
    plan["sources"] = []
    plan["user_decision"] = "用户确认修订事实参考；agent 核实源码，非独立人工审核。"
    text = b"Reference review evidence.\n"
    (run / "evidence.txt").write_bytes(text)
    plan["assets"] = [{"path": "description/assets/r2/evidence.txt", "staged_path": "evidence.txt", "sha256": wb.sha256(run / "evidence.txt")}]
    reference = wb.read_json(run / "reference.json")
    finding = reference["findings"][0]
    finding["source_scope"]["files"] = finding["source_scope"]["files"][:1]
    finding["evidence"] = [e for e in finding["evidence"] if e["id"] != "E-entry"]
    finding["evidence"].append({"id": "E-review", "kind": "original_report", "path": plan["assets"][0]["path"],
        "sha256": plan["assets"][0]["sha256"], "capture_scope": "full_document", "origin_url": None,
        "start_line": 1, "end_line": 1, "quote": text.decode().rstrip("\n"), "supports": ["path"]})
    finding["review"]["reviewed_content_sha256"] = refs.content_hash(finding)
    wb.write_json(run / "plan.json", plan)
    wb.write_json(run / "reference.json", reference)
    seal(run)
    return dataset, run, case_dir


def seal(run):
    reseal(run)
    inventory = wb.read_json(run / "integrity.json")
    inventory["files_sha256"]["evidence.txt"] = wb.sha256(run / "evidence.txt")
    wb.write_json(run / "integrity.json", inventory)


def test_reference_revision_updates_only_reference_and_evidence(reference_run):
    dataset, run, case_dir = reference_run
    manifest, _, rows = wb.load_state()
    sources = rows["sample-1"]["source_files"]
    metadata_before = wb.read_json(case_dir / "description/case.json")
    categories = (dataset.data / "ac_categories.json").read_bytes()
    assert updates.revise(wb.fixed_context(), run, "用户要求修订参考") == 1
    assert wb.validate_dataset() == []
    manifest, _, rows = wb.load_state()
    metadata = wb.read_json(case_dir / "description/case.json")
    assert rows["sample-1"]["source_files"] == sources
    assert metadata["sources"] == metadata_before["sources"]
    assert metadata.get("fixed_version") == metadata_before.get("fixed_version")
    assert (dataset.data / "ac_categories.json").read_bytes() == categories
    assert metadata["evaluation_reference"]["revision"] == 2
    assert metadata["source_records"]["reference_revisions"][0]["user_decision"]
    assert not metadata["source_records"].get("source_supplements")
    assert manifest["reference_revision_runs"][0]["case_id"] == "sample-1"
    assert not manifest.get("source_supplement_runs")
    assert wb.read_json(run / "before/datasets/test_cases/sample-1/description/case.json")["evaluation_reference"]["revision"] == 1
    with pytest.raises(wb.WorkbenchError, match="已应用"):
        updates.revise(wb.fixed_context(), run, "repeat")


def test_reference_revision_preserves_unchanged_human_review_but_rechecks_changed_findings():
    human = {"id": "H-01", "description": "human fact", "review": {
        "status": "human_reviewed", "review_type": "human", "reviewer": "researcher"}}
    agent = {"id": "M-01", "description": "old fact", "review": {
        "status": "source_checked", "review_type": "agent_source_review", "reviewer": "agent"}}
    previous = {"findings": [human, agent]}
    revised = {"findings": [human.copy(), {
        **agent, "description": "new fact", "review": {
            "status": "source_checked", "review_type": "agent_source_review", "reviewer": "agent-2"}}]}

    updates._validate_revised_reviews(previous, revised)

    revised_human = {"findings": [{
        **human, "description": "changed human fact",
    }, revised["findings"][1]]}
    with pytest.raises(ValueError, match="发生变化的 finding"):
        updates._validate_revised_reviews(previous, revised_human)


def test_reference_revision_rejects_detector_source_additions(reference_run):
    _, run, case_dir = reference_run
    plan = wb.read_json(run / "plan.json")
    plan["sources"] = [{"path": "buggy/Extra.sol"}]
    wb.write_json(run / "plan.json", plan)
    seal(run)
    with pytest.raises(wb.WorkbenchError, match="不得改变检测源码"):
        updates.revise(wb.fixed_context(), run, "invalid fixture")
    assert not (case_dir / "buggy/Extra.sol").exists()


def test_explicit_split_preserves_unrelated_findings():
    old = {"findings": [{"id": "A"}, {"id": "B", "description": "original"}]}
    plan = {"old_to_new_ids": [{"old_id": "A", "new_ids": ["X", "Y"]},
                               {"old_id": "B", "new_ids": ["B"]}],
            "user_decision": {"split_finding_id": "A", "request": "split A", "reviewer": "user"}}
    review = {"review_type": "human", "status": "human_reviewed", "reviewer": "user"}
    new = {"findings": [{"id": k, "review": review} for k in ("X", "Y")] + [old["findings"][1].copy()]}
    updates._validate_split(plan, old, new, "A")
    with pytest.raises(ValueError, match="用户决定"):
        updates._validate_split(plan, old, new, "B")
    new["findings"][2]["description"] = "changed"
    with pytest.raises(ValueError, match="其他 finding"):
        updates._validate_split(plan, old, new, "A")


def test_reference_revision_cannot_rename_or_split_findings(reference_run):
    _, run, _ = reference_run
    plan = wb.read_json(run / "plan.json")
    plan["old_to_new_ids"][0]["new_ids"] = ["M-02"]
    reference = wb.read_json(run / "reference.json")
    reference["findings"][0]["id"] = "M-02"
    wb.write_json(run / "plan.json", plan)
    wb.write_json(run / "reference.json", reference)
    seal(run)
    with pytest.raises(wb.WorkbenchError, match="保持 finding 身份和数量"):
        updates.revise(wb.fixed_context(), run, "invalid fixture")


def test_reference_revision_rolls_back_on_validation_failure(reference_run):
    dataset, run, case_dir = reference_run
    paths = [dataset.data / "manifest.json", case_dir / "description/case.json", case_dir / "description/index.html"]
    before = {p: p.read_bytes() for p in paths}
    with patch.object(wb, "validate_dataset", return_value=["synthetic failure"]):
        with pytest.raises(wb.WorkbenchError, match="同步后校验失败"):
            updates.revise(wb.fixed_context(), run, "rollback fixture")
    assert all(p.read_bytes() == content for p, content in before.items())
    assert not (case_dir / "description/assets/r2/evidence.txt").exists()
    assert not (run / "applied.json").exists()


def test_reference_revision_rejects_stale_parent_and_tampered_evidence(reference_run):
    dataset, run, _ = reference_run
    (run / "evidence.txt").write_text("changed evidence")
    with pytest.raises(wb.WorkbenchError, match="冻结输入哈希"):
        updates.revise(wb.fixed_context(), run, "invalid fixture")
    (run / "evidence.txt").write_text("Reference review evidence.\n")
    manifest = wb.read_json(dataset.data / "manifest.json")
    # Always change the parent, including when the test runs on this date.
    manifest["registry_version"] += 1
    wb.write_json(dataset.data / "manifest.json", manifest)
    with pytest.raises(wb.WorkbenchError, match="父版本"):
        updates.revise(wb.fixed_context(), run, "invalid fixture")
