import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def load_module():
    spec = importlib.util.spec_from_file_location(
        "exp27_evaluate_decision_v2", TOOLS / "evaluate_decision_v2.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def synthetic_outputs(module):
    oracle = module.load_json(module.ORACLE)
    parsed = {
        project: {
            "opaque_project_id": project,
            "claims": [],
            "entry_reviews": [],
        }
        for project in module.PROJECTS
    }
    for index, finding in enumerate(oracle["findings"]):
        entry_refs = [group[0] for group in finding["entry_groups"]]
        parsed[finding["opaque_project_id"]]["claims"].append({
            "claim_id": f"claim-{index}",
            "disposition": "candidate_violation",
            "direction": "escape",
            "entrypoints": [
                {"entry_ref": entry_ref} for entry_ref in entry_refs
            ],
            "evidence_ceiling": "source_confirmable",
        })
    return parsed


def completed_adjudication(module, parsed):
    adjudication = module.build_adjudication_template(parsed)
    adjudication["status"] = "complete"
    for row in adjudication["finding_assessments"]:
        row["verdict"] = "hit"
        row["matched_claim_ids"] = [row["eligible_claim_ids"][0]]
        row["rationale"] = "synthetic strict semantic match"
    for row in adjudication["claim_assessments"]:
        row["checks"] = {key: True for key in module.READINESS_CHECKS}
        row["validation_ready"] = True
        row["rationale"] = "synthetic validation-ready claim"
    for row in adjudication["control_assessments"]:
        row["separable"] = True
        row["rationale"] = "synthetic explicit boundary"
    return adjudication


def test_v2_evaluator_requires_manual_semantic_adjudication_and_can_pass_gate():
    module = load_module()
    parsed = synthetic_outputs(module)
    pending = module.build_adjudication_template(parsed)
    try:
        module.evaluate_data(parsed, [], pending)
    except RuntimeError as exc:
        assert "not complete" in str(exc)
    else:
        raise AssertionError("pending adjudication was accepted")

    complete = completed_adjudication(module, parsed)
    result = module.evaluate_data(parsed, [], complete)
    assert result["summary"]["gt_candidate_hits"] == 10
    assert result["summary"]["semantic_anchor_hits"] == 5
    assert result["summary"]["validation_ready_ratio"] == 1.0
    assert result["checkpoint_gate"]["enter_checkpoint"] is True


def test_v2_evaluator_rejects_readiness_summary_that_disagrees_with_checks():
    module = load_module()
    parsed = synthetic_outputs(module)
    complete = completed_adjudication(module, parsed)
    complete["claim_assessments"][0]["checks"]["exact_entry"] = False
    try:
        module.evaluate_data(parsed, [], complete)
    except RuntimeError as exc:
        assert "contradicts checks" in str(exc)
    else:
        raise AssertionError("contradictory readiness summary was accepted")


def test_v2_evaluator_keeps_controls_unknown_when_project_output_is_missing():
    module = load_module()
    parsed = synthetic_outputs(module)
    missing_project = module.load_json(module.ORACLE)["legitimate_controls"][0][
        "opaque_project_id"
    ]
    parsed[missing_project] = None
    adjudication = module.build_adjudication_template(parsed)
    affected = [
        row for row in adjudication["control_assessments"]
        if row["opaque_project_id"] == missing_project
    ]
    assert affected
    assert all(row["evaluated"] is False for row in affected)
    assert all(row["separable"] is None for row in affected)


def test_v2_loader_rejects_status_ok_output_with_unknown_nested_handle():
    module = load_module()
    rabbit_output = (
        module.RAW_DIR
        / "decision-v2-project27-20d73a4477b23829c00b"
        / "parsed.json"
    )
    if not rabbit_output.is_file():
        return
    parsed, attempts = module.load_v2_outputs()
    project = "project27-20d73a4477b23829c00b"
    assert parsed[project] is None
    attempt = next(row for row in attempts if row["opaque_project_id"] == project)
    assert "lifecycle-9885a812800c9551a3e" in attempt["post_validation_error"]
