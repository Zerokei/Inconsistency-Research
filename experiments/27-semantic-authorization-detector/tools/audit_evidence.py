#!/usr/bin/env python3
"""Audit whether the first decision packets expose the facts needed by the GT.

This is a private, post-run development audit.  It may read the GT oracle and
therefore must never be used to construct model-visible packets.
"""

from __future__ import annotations

import json
from typing import Any

from evaluate_decision import CANONICAL_DECISION_ATTEMPTS
from exp27_support import EXP_DIR, load_json, rel, sha256_file, write_json


PACK_DIR = EXP_DIR / "inputs/decision-v1.3"
TRIAGE_DIR = EXP_DIR / "inputs/triage-v1"
RAW_DIR = EXP_DIR / "results/raw"
ORACLE = EXP_DIR / "evaluation/gt-entry-oracle-v1.json"
TRIAGE_EVALUATION = EXP_DIR / "evaluation/triage-evaluation-v1.json"
OUTPUT = EXP_DIR / "evaluation/evidence-sufficiency-audit-v1.json"


TARGET_CLOSURE_CHECKS = [
    {
        "case_id": "basin-h1",
        "finding_id": "H-01",
        "opaque_project_id": "project27-7504caac2fcdba6cb68c",
        "target_signature": "_authorizeUpgrade(address)",
    },
    {
        "case_id": "rabbithole-h1",
        "finding_id": "H-01",
        "opaque_project_id": "project27-20d73a4477b23829c00b",
        "target_signature": "onlyMinter()",
    },
    {
        "case_id": "benddao-h7",
        "finding_id": "H-07",
        "opaque_project_id": "project27-6c13bccea28b0ae7796f",
        "target_signature": "executeIsolateLiquidate(InputTypes.ExecuteIsolateLiquidateParams)",
    },
]


def _contains_literal(value: Any, literal: str) -> bool:
    if isinstance(value, str):
        return literal in value
    if isinstance(value, list):
        return any(_contains_literal(item, literal) for item in value)
    if isinstance(value, dict):
        return any(_contains_literal(item, literal) for item in value.values())
    return False


def _load_decision_outputs() -> dict[str, dict[str, Any]]:
    return {
        project: load_json(RAW_DIR / request_id / "parsed.json")
        for project, request_id in CANONICAL_DECISION_ATTEMPTS.items()
    }


def audit() -> dict[str, Any]:
    oracle = load_json(ORACLE)
    triage_evaluation = load_json(TRIAGE_EVALUATION)
    decision_outputs = _load_decision_outputs()
    packs = {
        project: load_json(PACK_DIR / f"{project}.json")
        for project in CANONICAL_DECISION_ATTEMPTS
    }

    closure_checks = []
    for spec in TARGET_CLOSURE_CHECKS:
        pack = packs[spec["opaque_project_id"]]
        calls = [
            call
            for call in pack["fact_catalogs"]["calls"]
            if call.get("target_signature") == spec["target_signature"]
        ]
        target_refs = sorted(
            {
                call["target_function_ref"]
                for call in calls
                if call.get("target_function_ref")
            }
        )
        catalog_refs = {
            function["function_ref"]
            for function in pack["fact_catalogs"]["functions"]
        }
        present = sorted(set(target_refs) & catalog_refs)
        absent = sorted(set(target_refs) - catalog_refs)
        closure_checks.append({
            **spec,
            "matching_call_facts": len(calls),
            "target_function_refs": target_refs,
            "target_definitions_present": present,
            "target_definitions_absent": absent,
            "authorization_target_closed": bool(target_refs) and not absent,
        })

    malt_project = "project27-88ab0fa957bf5837721b"
    malt_entries = {"entry-d0c1305762a6c838d391", "entry-8999cdaf87c5fe7ba3b9"}
    malt_pack = packs[malt_project]
    malt_present = sorted(
        malt_entries & {entry["entry_ref"] for entry in malt_pack["entries"]}
    )
    pool_project = "project27-fce3e78c2fdb9f0b63f4"
    pool_triage = load_json(TRIAGE_DIR / f"{pool_project}.json")
    relation_checks = [
        {
            "case_id": "malt-m5",
            "finding_id": "M-05",
            "required_entry_refs": sorted(malt_entries),
            "entry_refs_present": malt_present,
            "joint_relation_packet_present": "relation_packets" in malt_pack,
            "observation": "Both endpoints are present, but the packet has no object that joins their same-block state relation across entries/transactions.",
        },
        {
            "case_id": "pooltogether-draw-h2",
            "finding_id": "H-02",
            "required_relation_literal": "rngAuctionRelayer",
            "present_in_triage_input": _contains_literal(pool_triage, "rngAuctionRelayer"),
            "present_in_decision_packet": _contains_literal(
                packs[pool_project], "rngAuctionRelayer"
            ),
            "observation": "The configured relayer identity survives the broad triage input but is absent from the effect-centered decision projection.",
        },
    ]

    conditional_findings = [
        finding
        for finding in oracle["findings"]
        if finding["finding_id"].startswith("AC-INIT-") or finding["finding_id"] == "AC-INIT-01"
    ]
    conditional_reviews = []
    for finding in conditional_findings:
        project = finding["opaque_project_id"]
        expected_refs = {ref for group in finding["entry_groups"] for ref in group}
        reviews = [
            review
            for review in decision_outputs[project]["entry_reviews"]
            if review["entry_ref"] in expected_refs
        ]
        conditional_reviews.append({
            "case_id": finding["case_id"],
            "finding_id": finding["finding_id"],
            "reviewed_entry_refs": sorted(review["entry_ref"] for review in reviews),
            "dispositions": sorted({review["disposition"] for review in reviews}),
            "candidate_claim_ids": sorted(
                {
                    claim_id
                    for review in reviews
                    for claim_id in review.get("claim_ids", [])
                }
            ),
            "deployment_or_lifecycle_uncertainty_observed": any(
                any(
                    token in (review.get("rationale", "") + " " + " ".join(review.get("unresolved_facts", []))).lower()
                    for token in ("deploy", "proxy", "initializ", "部署", "初始化")
                )
                for review in reviews
            ),
        })

    lost_at_triage = [
        {
            "case_id": item["case_id"],
            "finding_id": item["finding_id"],
            "opaque_project_id": item["opaque_project_id"],
            "loss_stage": item["loss_stage"],
        }
        for item in triage_evaluation["finding_matrix"]
        if not item["retained_for_decision"]
    ]

    failure_modes = [
        {
            "id": "authorization_target_closure",
            "affected_findings": ["basin-h1/H-01", "rabbithole-h1/H-01", "benddao-h7/H-07"],
            "diagnosis": "The packet records calls to authorization hooks or downstream operations but omits the referenced target definitions from the function/guard catalogs.",
            "general_fix": "Expand modifier bodies, authorization-hook targets, caller-identity parsers and the first authorization-relevant downstream frame before effect-path ranking.",
        },
        {
            "id": "multi_entry_relation_assembly",
            "affected_findings": ["malt-m5/M-05", "pooltogether-draw-h2/H-02"],
            "diagnosis": "Independent per-entry effect traces do not assemble the state-coupled or configured-counterparty relation needed to state the authorization mismatch.",
            "general_fix": "Create compact relation packets keyed by shared state, address-valued configuration, caller/subject bindings and cross-transaction guards; keep both endpoints in one decision unit.",
        },
        {
            "id": "candidate_threshold_equals_validation_threshold",
            "affected_findings": [
                "holograph-m1/AC-INIT-HOLOGRAPH-01",
                "malt-m5/AC-INIT-MALT-01",
                "pooltogether-draw-h2/AC-INIT-01",
                "rabbithole-h1/AC-INIT-RABBITHOLE-01",
            ],
            "diagnosis": "All four conditional trust-root findings were reviewed as insufficient and produced no claim. Three reviews explicitly cited deployment/lifecycle uncertainty; the draw-manager review cited the missing authority policy. In each case, an unresolved validation fact became a reason to suppress the detector candidate.",
            "general_fix": "Separate candidate generation from final validation: emit a bounded conditional claim when source facts show the control escape, and defer deployment-window confirmation to the validator.",
        },
        {
            "id": "semantic_triage_recall",
            "affected_findings": ["holograph-m1/M-01"],
            "diagnosis": "The direct source-hook entry was not selected, so the decision stage never received the sender-append mismatch.",
            "general_fix": "Reserve triage capacity for caller-context transformations, raw calldata parsing and trusted-forwarder/source-hook pairs independent of effect salience.",
        },
    ]

    output = {
        "schema_version": "semantic-evidence-sufficiency-audit-v1",
        "status": "complete_post_run_private_audit",
        "model_visible": False,
        "oracle": {"path": rel(ORACLE), "sha256": sha256_file(ORACLE)},
        "decision_pack_version": "decision-v1.3-compatible-projection",
        "authorization_target_closure_checks": closure_checks,
        "relation_assembly_checks": relation_checks,
        "conditional_candidate_checks": conditional_reviews,
        "triage_losses": lost_at_triage,
        "failure_modes": failure_modes,
        "summary": {
            "authorization_target_checks": len(closure_checks),
            "authorization_targets_fully_closed": sum(
                item["authorization_target_closed"] for item in closure_checks
            ),
            "relation_checks": len(relation_checks),
            "conditional_findings_reviewed": len(conditional_reviews),
            "conditional_findings_with_claims": sum(
                bool(item["candidate_claim_ids"]) for item in conditional_reviews
            ),
            "conditional_findings_with_deployment_or_lifecycle_uncertainty": sum(
                item["deployment_or_lifecycle_uncertainty_observed"]
                for item in conditional_reviews
            ),
            "findings_lost_at_triage": len(lost_at_triage),
            "general_failure_modes": len(failure_modes),
        },
    }
    write_json(OUTPUT, output, replace=True)
    return output


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
