"""Three source verdicts, independent of GT attribution and human admission.

Legacy projections below are private compatibility inputs to frozen validators;
native non-AC verdicts are restored before returning or saving any result.
Importing this module never dispatches a model.
"""
from copy import deepcopy

import judge_scoped_screen_v1 as prior

legacy, binary = prior.legacy, prior.binary
PROTOCOL_ID = "actaint-scope-aware-screen-v2"
SCREEN_PROTOCOL_ID = "actaint-screen-local-read-v7"
DECISIONS = {"possible_tp", "fp", "non_ac_vulnerability"}
LABELS = {"possible_tp": "可能是权限控制TP（待人工确认）", "fp": "FP",
          "non_ac_vulnerability": "其他类型漏洞（待人工确认）"}
ASSESSMENT_FIELDS = (
    "reported_behavior_support vulnerability_scope business_intent affected_interests "
    "root_cause_and_minimal_fix scope_reason confirmed_facts open_questions non_ac_category"
)
build_scope, screen_payload = prior.build_scope, prior.screen_payload


def validate_shape(reply):
    legacy.keys(reply, binary.SCREEN_FIELDS + " target_checks assessment")
    legacy.require(reply["decision"] in DECISIONS, "Unknown three-way screen decision")
    analysis = reply["assessment"]
    legacy.keys(analysis, ASSESSMENT_FIELDS)
    legacy.require(analysis["reported_behavior_support"] in {"supported", "contradicted", "uncertain"},
                   "Invalid reported-behavior support")
    legacy.require(analysis["vulnerability_scope"] in {
        "access_control", "non_access_control", "uncertain", "no_supported_vulnerability"},
        "Invalid vulnerability scope")
    for key in ("business_intent", "affected_interests", "root_cause_and_minimal_fix", "scope_reason"):
        legacy.text(analysis[key])
    for key in ("confirmed_facts", "open_questions"):
        legacy.array(analysis[key])
        for value in analysis[key]:
            legacy.text(value)
    legacy.require(bool(analysis["confirmed_facts"]), "State the source facts supporting this verdict")
    legacy.require(isinstance(analysis["non_ac_category"], str), "Invalid other-vulnerability category")
    decision, support, scope = reply["decision"], analysis["reported_behavior_support"], analysis["vulnerability_scope"]
    if decision == "non_ac_vulnerability":
        legacy.require(support == "supported" and scope == "non_access_control",
                       "Other-vulnerability verdict requires supported behavior and a non-AC root")
        legacy.text(analysis["non_ac_category"])
        legacy.require(bool(reply["source_evidence"]), "Other-vulnerability verdict requires source evidence")
    else:
        legacy.require(analysis["non_ac_category"] == "", "Only other-vulnerability verdicts have that category")
        if decision == "possible_tp":
            legacy.require(support != "contradicted" and scope in {"access_control", "uncertain"},
                           "Candidate cannot contradict its own behavior/scope assessment")
        else:
            legacy.require(scope != "uncertain" and (support == "contradicted" or scope == "no_supported_vulnerability"),
                           "FP requires an affirmative contradiction, not unknown context or a genuine other defect")
    return reply


def compatibility_reply(reply):
    """Both exclusionary verdicts use the inherited decisive-evidence gate."""
    out = {key: deepcopy(reply[key]) for key in binary.SCREEN_FIELDS.split()}
    out["decision"] = "fp" if reply["decision"] == "non_ac_vulnerability" else reply["decision"]
    out["target_checks"] = deepcopy(reply["target_checks"])
    return out


def compatibility_base(reply):
    out = compatibility_reply(reply)
    out.pop("target_checks")
    return out


def validate_screening(reply, sources, scope):
    validate_shape(reply)
    prior.validate_screening(compatibility_reply(reply), sources, scope)
    return reply


def _attach(result, finding, payload, reply):
    validate_screening(reply, result["sources"], payload["report_scope"])
    legacy.require(not finding.get("human_review") and not finding.get("human_scope_review"),
                   "Cannot overwrite a human decision")
    finding.update(screening={key: deepcopy(reply[key]) for key in (*binary.SCREEN_FIELDS.split(), "assessment")},
        screening_status=reply["decision"], status=reply["decision"], verdict_label=LABELS[reply["decision"]],
        screen_scope=deepcopy(payload["report_scope"]), screen_target_checks=deepcopy(reply["target_checks"]),
        screen_scope_protocol_id=PROTOCOL_ID, scope_review_pending=reply["decision"] == "non_ac_vulnerability")
    if reply["decision"] == "non_ac_vulnerability":
        # This is a proposal, not the final exclusion represented by in_scope=False.
        finding["proposed_scope"] = "non_access_control"
        finding["gt_admission_state"] = "not_admitted"


def summarize(result):
    # Reuse source/attribution completeness without treating the new pending
    # scope proposal as a transport failure or an already-confirmed exclusion.
    projected = deepcopy(result)
    pending_other = 0
    for finding in projected.get("findings", []):
        if finding.get("status") == "non_ac_vulnerability":
            pending_other += 1
            finding["status"] = "possible_tp"
            finding["screening"]["decision"] = "possible_tp"
    out = prior.summarize(projected)
    out["possible_tp"] -= pending_other
    out.update(non_ac_vulnerability=pending_other, scope_review_pending=pending_other,
        human_confirmation_pending=out["possible_tp"] + pending_other,
        judge_verdict_counts={k: sum(f.get("screening", {}).get("decision") == k
            for f in result.get("findings", [])) for k in sorted(DECISIONS)},
        precision=None, precision_is_final=False,
        precision_basis="Screening does not finalize precision; use a consistent-unit stage-7 metric after GT and scope adjudication.")
    return out


class _LegacyAdapter:
    def __init__(self, ask, sources):
        self.ask, self.sources, self.checked = ask, sources, {}

    @property
    def blocked_reason(self):
        return getattr(self.ask, "blocked_reason", None)

    def __call__(self, stage, payload):
        if stage != "screen":
            return self.ask(stage, payload)
        reply = self.ask(stage, payload)
        validate_screening(reply, self.sources, payload["report_scope"])
        self.checked[payload["finding"]["id"]] = (deepcopy(payload), deepcopy(reply))
        return compatibility_reply(reply)


def _restore(result, checked):
    result["screen_scope_protocol_id"] = PROTOCOL_ID
    result["screen_protocol_id"] = SCREEN_PROTOCOL_ID
    result["verdict_labels"] = deepcopy(LABELS)
    for finding in result["findings"]:
        if finding["id"] in checked:
            payload, reply = checked[finding["id"]]
            _attach(result, finding, payload, reply)
    result["summary"] = summarize(result)
    return result


def evaluate(bundle, ask):
    adapter = _LegacyAdapter(ask, bundle["sources"])
    return _restore(prior.evaluate(bundle, adapter), adapter.checked)


def recover_findings(parent, finding_ids, ask):
    # The existing eligibility gate rejects completed, known and human-reviewed
    # findings; this function never automatically re-screens historical results.
    by_id = {finding["id"]: finding for finding in parent["findings"]}
    legacy.require(all(fid in by_id and not by_id[fid].get("human_review")
                       and not by_id[fid].get("human_scope_review") for fid in finding_ids),
                   "Cannot dispatch unknown or human-reviewed findings")
    adapter = _LegacyAdapter(ask, parent["sources"])
    return _restore(prior.recover_findings(parent, finding_ids, adapter), adapter.checked)


def queues(result):
    out = {key: [] for key in sorted(DECISIONS)}
    for finding in result.get("findings", []):
        decision = finding.get("status")
        if decision not in DECISIONS:
            continue
        human_fp = finding.get("human_review", {}).get("decision") == "fp" and decision == "fp"
        legacy.require(finding.get("screening", {}).get("decision") == decision or human_fp,
                       "Screen status differs from its native verdict")
        out[decision].append({"case_id": result["case_id"], "finding_id": finding["id"],
            "summary": finding["summary"], "root_cause": finding["root_cause"],
            **deepcopy(finding["screening"]), "decision": decision, "label": LABELS[decision],
            "judge_decision": finding["screening"]["decision"],
            **({"human_review": deepcopy(finding["human_review"])} if finding.get("human_review") else {}),
            "report_evidence": deepcopy(finding["evidence"]),
            "scope_review_pending": decision == "non_ac_vulnerability"})
    return out


def write_queues(output, result):
    out = queues(result)
    for decision, rows in out.items():
        binary.write_json(output / f"{decision}.json", {"protocol_id": PROTOCOL_ID,
            "label": LABELS[decision], "findings": rows})
    binary.write_json(output / "screen-review.json", {"protocol_id": PROTOCOL_ID,
        "possible_ac_candidates": len(out["possible_tp"]), "other_vulnerability_candidates": len(out["non_ac_vulnerability"]),
        "judge_fp": len(out["fp"]), "human_confirmation_required": [
            {"finding_id": row["finding_id"], "kind": kind}
            for kind in ("possible_tp", "non_ac_vulnerability") for row in out[kind]],
        "operational_errors": deepcopy(result.get("errors", [])),
        "known_gt_metrics_unchanged_by_screen": True, "gt_admission_automatic": False,
        "scope_exclusion_automatic": False, "precision_finalized": False})
