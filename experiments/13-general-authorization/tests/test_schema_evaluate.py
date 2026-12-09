from __future__ import annotations

from copy import deepcopy
import hashlib
import importlib.util
from pathlib import Path

import pytest


TOOLS = Path(__file__).resolve().parents[1] / "tools"


def load(name):
    spec = importlib.util.spec_from_file_location("ac13_test_" + name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


schema = load("schema")
evaluator = load("evaluate")
SOURCE = "function act(address owner) external {\n    require(owner != address(0));\n    balances[owner] -= 1;\n}\n"
REF = {"source_id": "source-1", "start_line": 3, "end_line": 3, "quote": "    balances[owner] -= 1;"}
FACTS = {"operations": [{"operation_id": "op-1", "scope_role": "target"}],
         "effects": [{"effect_id": "effect-1", "scope_role": "target"}],
         "parser_facts": [{"fact_id": "fact-1"}]}
SPEC = {"schema_version": 1, "counting_unit": "canonical_ground_truth", "groups": [
    {"sample_id": "sample-01", "ground_truth": [{"gt_id": "canonical/one"}],
     "negative_controls": [{"control_id": "sample-01/NC-001", "claim": "Caller-funded use is normal."}]}
]}


def policy():
    return {
        "status": "completed",
        "operation_coverage": [{"operation_id": "op-1", "disposition": "reconstructed", "rationale": "Operation inspected."}],
        "effect_coverage": [{"effect_id": "effect-1", "disposition": "reconstructed", "rationale": "Effect inspected."}],
        "operations": [{"operation_id": "op-1", "principals": ["caller", "owner"], "resources": ["balance"],
                        "guards": ["owner is nonzero"], "bindings": [], "paths": ["act to balance write"],
                        "legitimate_exceptions": [], "parser_fact_ids": ["fact-1"], "source_refs": [REF], "uncertainties": []}],
        "relations": [{"relation_id": "relation-1", "statement": "The operation decreases the selected owner's balance.",
                       "evidence_kind": "source_fact", "operation_ids": ["op-1"], "effect_ids": ["effect-1"],
                       "parser_fact_ids": ["fact-1"], "source_refs": [REF], "confidence": "high", "assumptions": []}],
        "policy_evidence": [{"policy_id": "policy-1", "statement": "Resource authority must hold for the selected subject.",
                             "scope": "op-1", "evidence_kind": "inference", "operation_ids": ["op-1"], "effect_ids": ["effect-1"],
                             "parser_fact_ids": ["fact-1"], "source_refs": [REF], "confidence": "medium", "assumptions": ["Fixture policy only."]}],
        "additional_items": [], "coverage_summary": "All inventory identities reviewed.", "uncertainties": [],
    }


def policy_v3(*, unresolved=False, aggregate=False):
    facts = deepcopy(FACTS)
    if aggregate:
        facts["operations"].append({"operation_id": "op-2", "scope_role": "target"})
        facts["effects"].append({"effect_id": "effect-2", "operation_id": "op-2", "scope_role": "target"})
        facts["parser_facts"].append({"fact_id": "fact-2", "operation_id": "op-2", "source_id": "source-1"})
    operation_cov = [{"operation_id": "op-1", "disposition": "unresolved" if unresolved else "relation_present",
                      "rationale": "Caller and resource relation needs semantic review."}]
    effect_cov = [{"effect_id": "effect-1", "disposition": "unresolved" if unresolved else "relation_present",
                   "rationale": "Effect participates in the caller-resource relation."}]
    if aggregate:
        operation_cov.append({"operation_id": "op-2", "disposition": "relation_present",
                              "rationale": "Second path shares the same resource relation."})
        effect_cov.append({"effect_id": "effect-2", "disposition": "relation_present",
                           "rationale": "Second effect shares the same resource relation."})
    relation = {"relation_id": "relation-1", "statement": "The selected principal can affect the protected balance.",
                "evidence_kind": "source_fact", "operation_ids": ["op-1"], "effect_ids": ["effect-1"],
                "parser_fact_ids": [], "principals": ["caller", "owner"], "resources": ["balance"],
                "authorization_constraints": ["owner is nonzero"], "bindings": ["caller selects owner"],
                "paths": ["act to balance write"], "source_refs": [REF], "confidence": "high", "assumptions": []}
    relations = [relation]
    operations = []
    if unresolved:
        operation_cov[0]["disposition"] = "unresolved"
        effect_cov[0]["disposition"] = "unresolved"
        relations = []
    if aggregate:
        relations[0]["operation_ids"].append("op-2")
        relations[0]["effect_ids"].append("effect-2")
        relations[0]["paths"].append("second route to the same balance")
        # A grouped relation remains the only semantic model; no per-operation duplicate objects.
    return ({"status": "completed", "operation_coverage": operation_cov, "effect_coverage": effect_cov,
             "operations": operations, "relations": relations,
             "policy_evidence": policy()["policy_evidence"] if not unresolved else [],
             "additional_items": [], "coverage_summary": "Every inventory item was reviewed.", "uncertainties": []}, facts)


def hypotheses(ids=("hyp-1",)):
    return {
        "status": "completed",
        "operation_reviews": [{"operation_id": "op-1", "disposition": "hypotheses_generated", "rationale": "Falsifiable claim.", "hypothesis_ids": list(ids)}],
        "effect_reviews": [{"effect_id": "effect-1", "disposition": "hypotheses_generated", "rationale": "Falsifiable claim.", "hypothesis_ids": list(ids)}],
        "hypotheses": [{"hypothesis_id": identity, "claim": "The subject binding may be absent.",
                        "expected_relation": "authorized(caller, owner)", "observed_relation": "nonzero(owner)",
                        "operation_ids": ["op-1"], "effect_ids": ["effect-1"], "resource": "balance", "principals": ["caller", "owner"],
                        "path": ["act to balance write"], "policy_evidence_ids": ["policy-1"], "relation_ids": ["relation-1"], "parser_fact_ids": ["fact-1"],
                        "attacker_control": "The caller chooses owner.", "preconditions": ["A valid resource exists."],
                        "benign_alternative": "A valid delegation may explain the operation.", "falsification_conditions": ["A required delegation is established."],
                        "proof_obligations": {key: "Establish " + key for key in schema.PROOF_OBLIGATIONS},
                        "source_refs": [REF], "uncertainties": [], "assumptions": []} for identity in ids],
        "coverage_summary": "All effects reviewed.", "uncertainties": [],
    }


def validation(ids=("hyp-1",)):
    return {
        "status": "completed",
        "hypothesis_reviews": [{
            "hypothesis_id": identity, "disposition": "supported",
            "obligations": [{"obligation": key, "status": "proved", "rationale": "Fixture evidence for " + key,
                             "source_refs": [REF], "tool_evidence_ids": []} for key in schema.PROOF_OBLIGATIONS],
            "witness": {"principals": ["caller", "owner"], "preconditions": ["Resource exists."], "controlled_inputs": ["owner"],
                        "actions": ["Call act with the selected owner."], "call_frames": ["act sees caller as msg.sender."],
                        "guards": ["owner is checked as nonzero."], "effect": "balance decreases", "resulting_state": "owner balance changed", "source_refs": [REF]},
            "normal_control": "The authorized owner call remains valid.", "counterevidence": ["Delegation explanation checked."],
            "impact": "A different subject's resource changes.", "source_refs": [REF], "rationale": "Fixture's proof contract met.", "missing_evidence": [], "limitations": [],
        } for identity in ids],
        "coverage_summary": "All hypotheses reviewed.", "uncertainties": [],
    }


def adjudication(ids=("hyp-1",)):
    return {
        "schema_version": 1, "sample_id": "sample-01", "reviewer": "codex-source-review", "reviewer_kind": "agent",
        "gt_decisions": [{"gt_id": "canonical/one", "decision": "hit", "finding_ids": list(ids), "basis": "agent_source_review", "rationale": "Explicit root relation match."}],
        "finding_dispositions": [{"finding_id": identity, "disposition": "matched_gt", "gt_id": "canonical/one", "basis": "agent_source_review", "rationale": "Explicit same root."} for identity in ids],
    }


def score(doc=None, adj=None, **kwargs):
    return evaluator.evaluate("sample-01", validation() if doc is None else doc, adj,
                              spec=SPEC, hypotheses=kwargs.pop("hypotheses", hypotheses()),
                              facts=FACTS, sources={"source-1": SOURCE}, **kwargs)


def test_all_three_stages_accept_consistent_frozen_identities():
    schema.validate_stage_output("policy", policy(), FACTS, sources={"source-1": SOURCE})
    schema.validate_stage_output("hypothesis", hypotheses(), FACTS, policy=policy(), sources={"source-1": SOURCE})
    schema.validate_stage_output("validation", validation(), FACTS, hypotheses=hypotheses(), sources={"source-1": SOURCE})


def test_unknown_fields_and_empty_rationale_are_rejected():
    doc = policy()
    doc["finding"] = "A forbidden verdict field."
    with pytest.raises(schema.SchemaError):
        schema.validate(doc, schema.policy_schema())
    doc = hypotheses()
    doc["effect_reviews"][0]["rationale"] = " "
    with pytest.raises(schema.SchemaError):
        schema.validate(doc, schema.hypothesis_schema())


@pytest.mark.parametrize("change", ["missing", "duplicate", "invented"])
def test_policy_effect_coverage_is_exact(change):
    doc = policy()
    if change == "missing":
        doc["effect_coverage"] = []
    elif change == "duplicate":
        doc["effect_coverage"] *= 2
    else:
        doc["effect_coverage"][0]["effect_id"] = "invented"
    with pytest.raises(schema.SchemaError, match="coverage|duplicate"):
        schema.validate_stage_output("policy", doc, FACTS)


def test_plain_reconstructed_effect_needs_no_duplicate_semantic_relation():
    """Coverage and its reason record review; an ordinary write adds no relation."""
    doc = policy()
    doc["relations"] = []
    doc["policy_evidence"] = []
    schema.validate_stage_output("policy", doc, FACTS, sources={"source-1": SOURCE})


def test_relations_may_describe_only_nontrivial_subset_of_reviewed_effects():
    facts = deepcopy(FACTS)
    facts["effects"].append({"effect_id": "effect-2", "scope_role": "target"})
    doc = policy()
    doc["effect_coverage"].append({
        "effect_id": "effect-2", "disposition": "reconstructed",
        "rationale": "Ordinary operation effect, with no additional semantic relation.",
    })
    # The existing semantic relation concerns effect-1; effect-2 is still reviewed.
    schema.validate_stage_output("policy", doc, facts, sources={"source-1": SOURCE})


@pytest.mark.parametrize("change", ["missing", "duplicate", "invented", "empty_rationale"])
def test_absent_relations_do_not_waive_exact_effect_review(change):
    doc = policy()
    doc["relations"] = []
    if change == "missing":
        doc["effect_coverage"] = []
    elif change == "duplicate":
        doc["effect_coverage"] *= 2
    elif change == "invented":
        doc["effect_coverage"][0]["effect_id"] = "invented-effect"
    else:
        doc["effect_coverage"][0]["rationale"] = " "
    with pytest.raises(schema.SchemaError):
        schema.validate_stage_output("policy", doc, FACTS)


def test_optional_semantic_relations_still_require_valid_effect_references():
    doc = policy()
    doc["relations"][0]["effect_ids"] = ["invented-effect"]
    with pytest.raises(schema.SchemaError, match="unknown references"):
        schema.validate_stage_output("policy", doc, FACTS)


def test_absent_relations_do_not_disable_operation_source_evidence_checks():
    doc = policy()
    doc["relations"] = []
    doc["operations"][0]["source_refs"] = [{**REF, "quote": "fabricated operation evidence"}]
    with pytest.raises(schema.SchemaError, match="quote mismatch"):
        schema.validate_stage_output("policy", doc, FACTS, sources={"source-1": SOURCE})


def test_input_duplicates_and_unknown_fact_references_are_rejected():
    facts = deepcopy(FACTS)
    facts["effects"] *= 2
    with pytest.raises(schema.SchemaError, match="duplicate"):
        schema.validate_stage_output("policy", policy(), facts)
    doc = hypotheses()
    doc["hypotheses"][0]["parser_fact_ids"] = ["invented"]
    with pytest.raises(schema.SchemaError, match="unknown references"):
        schema.validate_stage_output("hypothesis", doc, FACTS, policy=policy())


def test_registered_target_cannot_be_relabelled_out_of_scope():
    doc = hypotheses()
    doc["effect_reviews"][0].update(disposition="out_of_scope", hypothesis_ids=[])
    with pytest.raises(schema.SchemaError, match="registered target"):
        schema.validate_stage_output("hypothesis", doc, FACTS, policy=policy())


def test_policy_v3_accepts_complete_coverage_with_zero_detail_for_no_relation_items():
    doc, facts = policy_v3(unresolved=True)
    doc["operation_coverage"][0]["disposition"] = "no_relation"
    doc["effect_coverage"][0]["disposition"] = "no_relation"
    schema.validate_stage_output("policy", doc, facts, wire_version="relational-policy-coverage-v3",
                                 sources={"source-1": SOURCE})
    assert doc["operations"] == [] and doc["relations"] == []


def test_policy_v3_accepts_one_relation_aggregating_multiple_operations_and_effects():
    doc, facts = policy_v3(aggregate=True)
    schema.validate_stage_output("policy", doc, facts, wire_version="relational-policy-coverage-v3",
                                 sources={"source-1": SOURCE})
    assert doc["operations"] == []
    assert doc["relations"][0]["operation_ids"] == ["op-1", "op-2"]


def test_policy_v3_unresolved_coverage_does_not_block_hypothesis_stage():
    doc, facts = policy_v3(unresolved=True)
    schema.validate_stage_output("policy", doc, facts, wire_version="relational-policy-coverage-v3",
                                 sources={"source-1": SOURCE})
    hypothesis_doc = hypotheses(ids=())
    hypothesis_doc["operation_reviews"][0].update(disposition="no_hypothesis", hypothesis_ids=[])
    hypothesis_doc["effect_reviews"][0].update(disposition="no_hypothesis", hypothesis_ids=[])
    hypothesis_doc["hypotheses"] = []
    schema.validate_stage_output("hypothesis", hypothesis_doc, facts, policy=doc,
                                 wire_version="relational-policy-coverage-v3",
                                 sources={"source-1": SOURCE})


def test_policy_v3_rejects_parser_fact_bound_to_unreferenced_operation():
    doc, facts = policy_v3(aggregate=True)
    doc["relations"][0]["operation_ids"] = ["op-1"]
    doc["relations"][0]["effect_ids"] = ["effect-1"]
    doc["relations"][0]["parser_fact_ids"] = ["fact-2"]
    doc["operation_coverage"][1]["disposition"] = "no_relation"
    doc["effect_coverage"][1]["disposition"] = "no_relation"
    with pytest.raises(schema.SchemaError, match="belongs to an operation outside"):
        schema.validate_stage_output("policy", doc, facts, wire_version="relational-policy-coverage-v3",
                                     sources={"source-1": SOURCE})


def test_parser_audit_target_scope_propagates_to_its_effects():
    facts = deepcopy(FACTS)
    facts["operations"][0]["scope_role"] = "audit_target_with_dependency_only_sections"
    facts["effects"][0] = {"effect_id": "effect-1", "operation_id": "op-1"}
    doc = hypotheses()
    doc["effect_reviews"][0].update(disposition="dependency_context_only", hypothesis_ids=[])
    with pytest.raises(schema.SchemaError, match="registered target"):
        schema.validate_stage_output("hypothesis", doc, facts, policy=policy())


def test_evaluation_source_identity_matches_facts_v1(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluator, "ROOT", tmp_path)
    source_path = tmp_path / "source.sol"
    source_path.write_text(SOURCE)
    digest = hashlib.sha256(source_path.read_bytes()).hexdigest()
    expected_id = "source-" + hashlib.sha256(("display.sol" + chr(0) + digest).encode()).hexdigest()[:16]
    index = {"groups": [{"sample_id": "sample-01", "sources": [
        {"display_name": "display.sol", "registered_path": "source.sol", "sha256": digest, "line_count": 4}
    ]}]}
    result = evaluator._sources(index, "sample-01", {"sources": [
        {"file": "display.sol", "source_sha256": digest, "source_id": expected_id}
    ]})
    assert result == {expected_id: SOURCE}


def test_hypothesis_must_have_reverse_coverage_and_real_policy_basis():
    doc = hypotheses()
    doc["effect_reviews"][0].update(disposition="no_hypothesis", hypothesis_ids=[])
    with pytest.raises(schema.SchemaError, match="reverse"):
        schema.validate_stage_output("hypothesis", doc, FACTS, policy=policy())
    doc = hypotheses()
    doc["hypotheses"][0]["policy_evidence_ids"] = ["invented"]
    with pytest.raises(schema.SchemaError, match="unknown references"):
        schema.validate_stage_output("hypothesis", doc, FACTS, policy=policy())


@pytest.mark.parametrize("change", ["missing_review", "duplicate_review", "missing_obligation", "duplicate_obligation", "unknown_obligation", "no_evidence"])
def test_validation_requires_complete_once_only_proofs(change):
    doc = validation()
    review = doc["hypothesis_reviews"][0]
    if change == "missing_review":
        doc["hypothesis_reviews"] = []
    elif change == "duplicate_review":
        doc["hypothesis_reviews"] *= 2
    elif change == "missing_obligation":
        review["obligations"].pop()
    elif change == "duplicate_obligation":
        review["obligations"][-1] = deepcopy(review["obligations"][0])
    elif change == "unknown_obligation":
        review["obligations"][0]["status"] = "unknown"
    else:
        review["obligations"][0]["source_refs"] = []
    with pytest.raises(schema.SchemaError):
        schema.validate_stage_output("validation", doc, FACTS, hypotheses=hypotheses())


def test_missing_evidence_is_not_a_rejection_and_fabricated_tools_are_not_proof():
    doc = validation()
    doc["hypothesis_reviews"][0]["disposition"] = "rejected"
    with pytest.raises(schema.SchemaError, match="disproved"):
        schema.validate_stage_output("validation", doc, FACTS, hypotheses=hypotheses())
    doc = validation()
    doc["hypothesis_reviews"][0]["obligations"][0]["tool_evidence_ids"] = ["a tool did not run"]
    with pytest.raises(schema.SchemaError, match="unknown references"):
        schema.validate_stage_output("validation", doc, FACTS, hypotheses=hypotheses())


def test_all_nested_quotes_are_checked():
    doc = validation()
    doc["hypothesis_reviews"][0]["witness"]["source_refs"] = [{**REF, "quote": "a fabricated quote"}]
    with pytest.raises(schema.SchemaError, match="quote mismatch"):
        schema.validate_stage_output("validation", doc, FACTS, hypotheses=hypotheses(), sources={"source-1": SOURCE})


def test_multiple_reports_for_same_gt_count_as_one_tp():
    ids = ("hyp-1", "hyp-2")
    result = score(validation(ids), adjudication(ids), hypotheses=hypotheses(ids))
    assert result["canonical_gt"]["tp"] == 1
    assert result["canonical_gt"]["fn"] == result["canonical_gt"]["unknown"] == 0
    assert result["findings"]["reported"] == 2
    assert result["findings"]["redundant_gt_reports"] == 1


def test_omitted_gt_is_unknown_and_extra_is_not_automatically_fp():
    result = score()
    assert result["canonical_gt"]["unknown"] == 1
    assert result["findings"]["unresolved_extra"] == 1
    assert result["findings"]["false_positives"] == 0
    assert result["negative_control_reviews"][0]["decision"] == "unknown"


def test_agent_disposition_is_never_presented_as_human_confirmation():
    adj = adjudication()
    adj["gt_decisions"] = []
    adj["finding_dispositions"][0].update(disposition="confirmed_fp")
    adj["finding_dispositions"][0].pop("gt_id")
    with pytest.raises(evaluator.EvaluationError, match="human"):
        score(adj=adj)
    adj["finding_dispositions"][0].update(basis="human_review")
    with pytest.raises(evaluator.EvaluationError, match="human"):
        score(adj=adj)


def test_explicit_human_fp_requires_human_decision_reference():
    adj = {"schema_version": 1, "sample_id": "sample-01", "reviewer": "human-reviewer", "reviewer_kind": "human",
           "human_decision_reference": "explicit-user-decision-record-001",
           "finding_dispositions": [{"finding_id": "hyp-1", "disposition": "confirmed_fp", "basis": "human_review", "rationale": "Explicit user finding decision."}]}
    assert score(adj=adj)["findings"]["false_positives"] == 1
    adj.pop("human_decision_reference")
    with pytest.raises(evaluator.EvaluationError, match="human decision reference"):
        score(adj=adj)


@pytest.mark.parametrize("status", ["failed", "running", "starting", "refused", "insufficient_input"])
def test_failed_or_incomplete_execution_cannot_be_scored_as_fn(status):
    adj = adjudication()
    adj["gt_decisions"][0].update(decision="miss", finding_ids=[])
    result = score(adj=adj, execution={"status": status})
    assert result["pipeline_status"] == "unknown"
    assert result["canonical_gt"]["unknown"] == 1
    assert result["canonical_gt"]["tp"] == result["canonical_gt"]["fn"] == 0
    assert result["findings"]["reported"] == 0
    assert result["diagnostics"]["unscored_hypotheses"] == ["hyp-1"]


def test_refused_model_status_is_unknown_even_if_execution_says_ok():
    doc = validation()
    doc["status"] = "refused"
    result = score(doc, adjudication(), execution={"status": "ok"})
    assert result["canonical_gt"]["unknown"] == 1
    assert result["findings"]["reported"] == 0


def test_invalid_completed_proof_contract_becomes_unknown_not_zero_findings_or_fn():
    doc = validation()
    doc["hypothesis_reviews"][0]["obligations"][0]["status"] = "unknown"
    result = score(doc, adjudication())
    assert result["pipeline_status"] == "unknown"
    assert result["canonical_gt"]["unknown"] == 1
    assert result["diagnostics"]["validation_contract_errors"]


def test_adjudication_must_bind_exact_validation_bytes_when_digest_supplied():
    adj = adjudication()
    adj["validation_sha256"] = "old-version"
    with pytest.raises(evaluator.EvaluationError, match="exact validation bytes"):
        score(adj=adj, validation_sha256="new-version")


def test_negative_controls_require_registered_identity_and_explicit_review():
    adj = adjudication()
    adj["negative_control_reviews"] = [{"control_id": "sample-01/NC-invented", "decision": "held", "basis": "agent_source_review", "rationale": "Invented control."}]
    with pytest.raises(evaluator.EvaluationError, match="unregistered control"):
        score(adj=adj)
    adj["negative_control_reviews"][0]["control_id"] = "sample-01/NC-001"
    assert score(adj=adj)["negative_control_reviews"][0]["decision"] == "held"


def test_duplicate_report_chains_cannot_cycle():
    ids = ("hyp-1", "hyp-2")
    adj = adjudication(ids)
    adj["gt_decisions"] = []
    adj["finding_dispositions"] = [
        {"finding_id": ids[i], "disposition": "duplicate_of", "duplicate_finding_id": ids[1-i],
         "basis": "agent_source_review", "rationale": "Duplicate claim."} for i in range(2)
    ]
    with pytest.raises(evaluator.EvaluationError, match="cycle"):
        score(validation(ids), adj, hypotheses=hypotheses(ids))
