#!/usr/bin/env python3
"""Build source-only ABR-2 Claim/Task inputs for every frozen candidate."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

from common58 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, relative, sha256_file, write_json


EXP53_TOOLS = REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools"
EXP54_TOOLS = REPO_ROOT / "experiments/54-binding-replacement-detector/tools"
EXP55_TOOLS = REPO_ROOT / "experiments/55-binding-replacement-taint-gate/tools"
EXP56_TOOLS = REPO_ROOT / "experiments/56-role-capability-effect-alignment/tools"
for value in (EXP53_TOOLS, EXP54_TOOLS, EXP55_TOOLS, EXP56_TOOLS):
    sys.path.insert(0, str(value))

from ir_semantics import IRGraph  # noqa: E402
import build_relation_index as relation54  # noqa: E402
import detect_replacements as detect54  # noqa: E402
from common55 import (  # noqa: E402
    normalize,
    sha256_bytes,
    short_source_ref,
    stable_id,
    validate_pipeline_definition,
    validate_schema,
)


SPEC = importlib.util.spec_from_file_location("experiment55_build_inputs", EXP55_TOOLS / "build_inputs.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load experiment-55 input builder")
build55 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build55)
build55.EXP_DIR = EXP_DIR


COHORT = EXP_DIR / "config/cohort-v1.json"
STATIC_INDEX = EXP_DIR / "results/static-index-v1.json"
CONTROL_SPEC = EXP_DIR / "config/legal-controls-v1.json"
IR_INDEX = REPO_ROOT / "experiments/53-principal-binding-detector-staged/results/ir-index-v1.json"
CATALOG_ROOT = REPO_ROOT / "experiments/53-principal-binding-detector-staged/results/catalog-v1"
TASK_SCHEMA = REPO_ROOT / "experiments/56-role-capability-effect-alignment/schema/role-capability-effect-task-v1.schema.json"
BASE_TASK_ROOT = EXP_DIR / "inputs/base-tasks-v1"
TASK_ROOT = EXP_DIR / "inputs/tasks-v1"
CLAIM_ROOT = EXP_DIR / "results/claims-v1"
TASK_INDEX = EXP_DIR / "results/task-index-v1.json"


DECISION_OBLIGATIONS = [
    "Resolve every supplied role without replacing the selected effect-subject relationship.",
    "Verify the selected entry-to-effect path, argument bindings, guards, and protected effect.",
    "Determine whether the selected effect subject and source-derived entitlement subject are equal, separable, or conditionally equal.",
    "Determine who may choose the effect subject and whether any delegation or payer-beneficiary split authorizes that choice.",
    "Map each policy witness to the same protected object, semantic domain, and effect before using it.",
    "Test both direction predicates independently: unauthorized effect reachability and authorized effect blocking.",
    "Execute the counterfactual and test the strongest benign role-separation explanation.",
    "Separate source-confirmable authorization status from deployment or project-policy activation conditions.",
]


def artifact(path: Path) -> dict[str, Any]:
    return {"path": relative(path), "sha256": sha256_file(path), "bytes": path.stat().st_size}


def assertion(statement: str, status: str, refs: list[str]) -> dict[str, Any]:
    refs = list(dict.fromkeys(refs))
    if not refs:
        raise RuntimeError(f"assertion lacks source evidence: {statement}")
    return {"statement": statement, "epistemic_status": status, "source_refs": refs}


def claim_assertion(statement: str, status: str, evidence_refs: list[str]) -> dict[str, Any]:
    evidence_refs = list(dict.fromkeys(evidence_refs))
    if not evidence_refs:
        raise RuntimeError(f"claim assertion lacks source evidence: {statement}")
    return {"statement": statement, "epistemic_status": status, "evidence_refs": evidence_refs}


def refs(values: list[dict[str, Any]]) -> list[str]:
    return list(dict.fromkeys(short_source_ref(item) for item in values))


def patched_slot_key(parent: dict[str, Any]) -> str:
    slot = parent["consumer"]["slot"]
    if slot["kind"] == "effect_subject":
        return f"effect_subject:{slot['position']}:{slot['name']}"
    return build55_original_slot_key(parent)


build55_original_slot_key = build55.slot_key
build55.slot_key = patched_slot_key


def control_parent(control: dict[str, Any], relation: dict[str, Any]) -> dict[str, Any]:
    sites = {item["site_id"]: item for item in relation["call_formal_sites"]}
    effect_site = sites[control["effect_site_id"]]
    authority_site = sites[control["authority_site_id"]]
    source_refs = relation54.dedupe_refs([*effect_site["source_refs"], *authority_site["source_refs"]])
    consumer = {
        "consumer_ref": f"effect-subject:{effect_site['site_id']}",
        "canonical_name": effect_site["consumer_signature"],
        "slot": {
            "kind": "effect_subject",
            "name": effect_site["formal"],
            "position": effect_site["position"],
        },
        "entrypoint_refs": effect_site["entrypoint_refs"],
        "source_refs": source_refs,
    }
    return detect54.atomic_claim(
        project_id=control["project_id"],
        query_id="effect_subject_legal_neighbor",
        carrier_kind="effect_subject_entitlement",
        consumer=consumer,
        observed=detect54.binding(
            effect_site["actual_expression"], effect_site["site_id"], effect_site["source_refs"]
        ),
        competing=detect54.binding(
            authority_site["actual_expression"], authority_site["site_id"], authority_site["source_refs"]
        ),
        continuation={
            "statement": (
                f"The selected subject is passed to beneficiary-like formal {effect_site['formal']} "
                f"of sensitive effect {effect_site['target']}."
            ),
            "effect_refs": effect_site["controlled_effect_refs"],
            "source_refs": relation54.dedupe_refs(
                [*effect_site["source_refs"], *effect_site["continuation_source_refs"]]
            ),
        },
        trace=[effect_site["caller_frame_ref"], *effect_site["consumer_frame_refs"]],
        source_refs=source_refs,
    )


def adapt_claim(claim: dict[str, Any], parent: dict[str, Any]) -> dict[str, Any]:
    observed = parent["observed_binding"]["expression"]
    alternative = parent["competing_binding"]["expression"]
    observed_refs = refs(parent["observed_binding"]["source_refs"])
    alternative_refs = refs(parent["competing_binding"]["source_refs"])
    effect_refs = claim["protected_object_hypothesis"]["evidence_refs"]

    claim["origin"] = {
        "detector": "relational_consistency",
        "detector_version": "effect-subject-entitlement-v1",
        "run_id": "ABR2-GATE-v1",
        "fact_query_ids": sorted({parent["origin"]["fact_query_id"], parent["claim_id"]}),
    }
    claim["expected_relation_hypothesis"]["basis"] = [
        claim_assertion(
            f"Source evidence identifies {alternative} as a candidate entitlement or authority subject in the same semantic domain; whether it governs this exact effect remains to be judged.",
            "hypothesis",
            alternative_refs,
        )
    ]
    claim["expected_relation_hypothesis"]["assertion"] = claim_assertion(
        f"Candidate entitlement subject {alternative} may constrain who can select the effect subject for this exact protected effect.",
        "hypothesis",
        alternative_refs + effect_refs,
    )
    claim["suspected_deviation"]["summary"] = claim_assertion(
        f"The protected effect selects {observed}, while source evidence exposes {alternative} as a potentially governing entitlement subject.",
        "hypothesis",
        observed_refs + alternative_refs + effect_refs,
    )
    if len(claim["witnesses"]) >= 2:
        claim["witnesses"][1] = claim_assertion(
            f"Alternative producer evidence exposes {alternative} in the same semantic domain; it is a policy witness candidate, not a presumed answer.",
            "hypothesis",
            alternative_refs,
        )
    claim["open_obligations"][0]["question"] = (
        "Confirm the selected effect-subject binding and the source-derived entitlement candidate without assuming that the two roles must be equal."
    )
    claim["open_obligations"][0]["completion_condition"] = (
        "Both role expressions and their relationship to the same effect domain are resolved, or a precise missing fact is identified."
    )
    validate_pipeline_definition(claim, "authorization_risk_claim")
    return claim


def ranges_overlap(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return (
        left["source_id"] == right["source_id"]
        and left["start_line"] <= right["end_line"]
        and right["start_line"] <= left["end_line"]
    )


def reproject_effect(
    claim: dict[str, Any],
    details: dict[str, Any],
    parent: dict[str, Any],
    graph: IRGraph,
    catalog: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Resolve the protected effect at the effect-subject consumer boundary.

    The BR-1 adapter intentionally looked beyond a comparison point for the
    nearest continuation.  An effect-subject binding has different semantics:
    the controlled effect normally occurs inside the callee receiving that
    subject (or at the call expression itself).  This projection is driven by
    frame/source/role overlap only and does not inspect evaluation labels.
    """

    resolution = details["resolution"]
    anchor_id = resolution["anchor_frame_ref"].removeprefix("frame:")
    consumer_id = resolution["consumer_frame_ref"].removeprefix("frame:")
    observed_refs = parent["observed_binding"]["source_refs"]
    formal = normalize(parent["consumer"]["slot"]["name"])
    actual = normalize(parent["observed_binding"]["expression"])
    trace_frames = {
        frame["frame_ref"].removeprefix("frame:")
        for frame in claim["execution_hypothesis"]["frames"]
    }
    kind_rank = {
        "asset_movement": 0,
        "authority_state_change": 1,
        "state_transition": 2,
        "capability_use": 3,
        "external_call": 4,
        "other": 5,
    }
    candidates: list[tuple[tuple[Any, ...], dict[str, Any], str]] = []
    for effect in catalog["effects"]:
        try:
            frame_id = build55.frame_for_effect(effect, graph, anchor_id)
        except RuntimeError:
            continue
        if frame_id not in trace_frames:
            continue
        at_callsite = any(
            ranges_overlap(effect_ref, observed_ref)
            for effect_ref in effect["source_refs"]
            for observed_ref in observed_refs
        )
        in_consumer = frame_id == consumer_id
        if not at_callsite and not in_consumer:
            continue
        role_expressions = {
            normalize(effect.get("affected_subject_expression")),
            normalize(effect.get("beneficiary_expression")),
        } - {""}
        role_match = formal in role_expressions or actual in role_expressions
        rank = (
            0 if role_match else 1,
            0 if at_callsite else 1,
            kind_rank.get(effect["kind"], 9),
            effect["effect_id"],
        )
        candidates.append((rank, effect, frame_id))
    if not candidates:
        return claim, details

    _, effect, effect_frame_id = min(candidates, key=lambda item: item[0])
    effect_id = effect["effect_id"]
    effect_refs = [short_source_ref(item) for item in effect["source_refs"]]
    claim["effect_catalog_refs"] = [effect_id]
    claim["protected_object_hypothesis"] = {
        "statement": f"The candidate controls {effect['kind']} over {effect['object_expression']}.",
        "epistemic_status": "derived_fact",
        "evidence_refs": effect_refs,
    }
    claim["observed_authorization"]["effect_ref"] = effect_id
    claim["expected_relation_hypothesis"]["effect_ref"] = effect_id
    claim["dedup_components"]["protected_object_key"] = normalize(effect["object_expression"])
    claim["dedup_components"]["effect_key"] = effect_id
    claim["source_refs"] = relation54.dedupe_refs([*claim["source_refs"], *effect["source_refs"]])
    for frame in claim["execution_hypothesis"]["frames"]:
        frame["effect_refs"] = []
    matching_frames = [
        frame for frame in claim["execution_hypothesis"]["frames"]
        if frame["frame_ref"] == f"frame:{effect_frame_id}"
    ]
    if not matching_frames:
        raise RuntimeError(f"projected effect frame is absent from trace: {effect_id}")
    matching_frames[-1]["effect_refs"] = [effect_id]
    if len(claim["witnesses"]) >= 3:
        claim["witnesses"][2] = {
            "statement": (
                f"The selected route reaches Catalog effect {effect_id} "
                f"({effect['kind']}: {effect['object_expression']})."
            ),
            "epistemic_status": "derived_fact",
            "evidence_refs": effect_refs,
        }
    resolution.update({
        "primary_effect_id": effect_id,
        "primary_effect_kind": effect["kind"],
        "primary_effect_object": effect["object_expression"],
        "primary_effect_frame_ref": f"frame:{effect_frame_id}",
        "selected_by": "effect_subject_consumer_role_overlap",
        "effect_catalog_refs": [effect_id],
    })
    return claim, details


def principal_expression(claim: dict[str, Any], role: str, fallback: str) -> str:
    for principal in claim["principals"]:
        if principal["role"] == role:
            return principal["expression"]
    return fallback


def build_alignment(claim: dict[str, Any], parent: dict[str, Any]) -> dict[str, Any]:
    observed = parent["observed_binding"]["expression"]
    alternative = parent["competing_binding"]["expression"]
    caller = principal_expression(claim, "external_caller", "msg.sender")
    observed_refs = refs(parent["observed_binding"]["source_refs"])
    alternative_refs = refs(parent["competing_binding"]["source_refs"])
    anchor_refs = refs(claim["anchors"][0]["source_refs"])
    effect_refs = claim["protected_object_hypothesis"]["evidence_refs"]
    all_refs = list(dict.fromkeys(observed_refs + alternative_refs + effect_refs + anchor_refs))
    effects = claim["effect_catalog_refs"]
    protected_object = claim["dedup_components"]["protected_object_key"]

    roles = [
        {
            "role_id": "role-selected-effect-subject",
            "role_kinds": ["beneficiary"],
            "expression": observed,
            "context": "address expression selected as the beneficiary or subject of the protected effect",
            "assertion": assertion(
                f"The selected effect path supplies {observed} to its beneficiary-like address slot.",
                "source_fact",
                observed_refs,
            ),
        },
        {
            "role_id": "role-entitlement-candidate",
            "role_kinds": ["authority_holder", "affected_subject", "beneficiary"],
            "expression": alternative,
            "context": "source-derived entitlement or authority candidate in the same semantic domain",
            "assertion": assertion(
                f"Source evidence exposes {alternative} as an entitlement-role expression; its policy force for the selected effect is unresolved.",
                "hypothesis",
                alternative_refs,
            ),
        },
        {
            "role_id": "role-entry-caller",
            "role_kinds": ["caller", "executor"],
            "expression": caller,
            "context": "external caller or executor reaching the selected path",
            "assertion": assertion(
                f"The selected external entry is executed under caller expression {caller}.",
                "source_fact",
                anchor_refs,
            ),
        },
    ]
    alignment = {
        "protected_effect": {
            "effect_refs": effects,
            "protected_object": protected_object,
            "summary": claim["protected_object_hypothesis"]["statement"],
            "source_refs": effect_refs,
        },
        "roles": roles,
        "checked_role_ref": "role-selected-effect-subject",
        "authority_role_refs": ["role-entitlement-candidate"],
        "affected_subject_refs": ["role-entitlement-candidate"],
        "executor_role_refs": ["role-entry-caller"],
        "beneficiary_role_refs": ["role-selected-effect-subject"],
        "capabilities": [
            {
                "capability_id": "capability-select-effect-subject",
                "grantor_ref": "role-entitlement-candidate",
                "grantee_ref": "role-selected-effect-subject",
                "action": "select or receive the protected effect",
                "object": protected_object,
                "scope": "the exact selected entry, effect-subject slot, and protected effect",
                "assertion": assertion(
                    "Whether the selected subject has authority from the entitlement candidate for this exact effect is the capability question to resolve.",
                    "hypothesis",
                    observed_refs + alternative_refs + effect_refs,
                ),
            }
        ],
        "constraints": [
            {
                "constraint_id": "constraint-selected-subject-effect",
                "kind": "effect_binding",
                "left_ref": "role-selected-effect-subject",
                "right_ref": effects[0],
                "assertion": assertion(
                    f"The selected path binds {observed} to the protected effect subject.",
                    "source_fact",
                    observed_refs + effect_refs,
                ),
            },
            {
                "constraint_id": "constraint-entitlement-effect-policy",
                "kind": "cross_path_equivalence",
                "left_ref": "role-entitlement-candidate",
                "right_ref": effects[0],
                "assertion": assertion(
                    f"Test whether the source-derived entitlement expression {alternative} governs this same effect domain.",
                    "hypothesis",
                    alternative_refs + effect_refs,
                ),
            },
            {
                "constraint_id": "constraint-role-separability",
                "kind": "runtime_inequality",
                "left_ref": "role-selected-effect-subject",
                "right_ref": "role-entitlement-candidate",
                "assertion": assertion(
                    f"Determine whether {observed} and {alternative} can differ on a feasible execution reaching the effect.",
                    "hypothesis",
                    observed_refs + alternative_refs,
                ),
            },
        ],
        "target_path": assertion(
            "The Claim supplies a source-derived external-entry trace to the selected effect-subject binding and protected effect; verify it with the query tools.",
            "derived_fact",
            all_refs,
        ),
        "policy_witnesses": [
            {
                "witness_id": "witness-entitlement-producer",
                "kind": "neighboring_path",
                "assertion": assertion(
                    f"The producer evidence for {alternative} is a candidate policy witness for the same semantic domain.",
                    "hypothesis",
                    alternative_refs,
                ),
            }
        ],
        "benign_hypotheses": [
            assertion(
                "The selected subject and entitlement candidate may be equal at runtime, or may intentionally differ because an authorized payer, administrator, or owner may nominate a beneficiary.",
                "hypothesis",
                observed_refs + alternative_refs,
            )
        ],
        "counterfactuals": [
            assertion(
                f"Assume {observed} differs from {alternative} while all other path conditions hold; determine independently whether the differing subject can receive an unauthorized effect and whether a fully authorized subject is blocked.",
                "hypothesis",
                all_refs,
            )
        ],
        "activation_conditions": [
            assertion(
                "The selected entry must reach the protected effect and the compared roles must be separable for a role-binding deviation to activate.",
                "derived_fact",
                all_refs,
            )
        ],
        "decision_obligations": DECISION_OBLIGATIONS,
    }
    alignment["alignment_id"] = stable_id("alignment", claim["claim_id"], alignment)
    return alignment


def assert_no_label_leak(task: dict[str, Any]) -> None:
    text = canonical_bytes(task).decode().lower()
    forbidden = (
        "benddao-h7", "vault-h4", '"arm"', '"expected_direction"',
        '"expected_authorization_status"', '"rationale"', "ground truth",
    )
    leaked = [item for item in forbidden if item in text]
    if leaked:
        raise RuntimeError(f"evaluation label leaked into task: {leaked}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    cohort = load_json(COHORT)
    static_index = load_json(STATIC_INDEX)
    controls = load_json(CONTROL_SPEC)
    ir_rows = {item["project_id"]: item for item in load_json(IR_INDEX)["projects"]}
    static_rows = {item["project_id"]: item for item in static_index["projects"]}
    control_rows: dict[str, list[dict[str, Any]]] = {}
    for item in controls["controls"]:
        control_rows.setdefault(item["project_id"], []).append(item)

    projects: dict[str, dict[str, Any]] = {}
    project_irs: dict[str, dict[str, Any]] = {}
    task_rows = []
    order = 0
    for project_config in cohort["projects"]:
        project_id = project_config["project_id"]
        index_row = ir_rows[project_id]
        ir_path = REPO_ROOT / index_row["ir"]["path"]
        if sha256_file(ir_path) != index_row["ir"]["sha256"]:
            raise RuntimeError(f"IR changed: {project_id}")
        ir = load_json(ir_path)
        graph = IRGraph(ir, index_row)
        project = build55.materialize_project(ir, index_row, check=args.check)
        projects[project_id] = project
        project_irs[project_id] = ir
        catalog_path = CATALOG_ROOT / f"{project_id}.json"
        catalog = load_json(catalog_path)
        validate_pipeline_definition(catalog, "effect_decision_catalog")

        bundle_path = REPO_ROOT / static_rows[project_id]["candidate_bundle"]["path"]
        if sha256_file(bundle_path) != static_rows[project_id]["candidate_bundle"]["sha256"]:
            raise RuntimeError(f"candidate bundle changed: {project_id}")
        bundle = load_json(bundle_path)
        relation = load_json(REPO_ROOT / static_rows[project_id]["relation_index"]["path"])
        parents: list[tuple[str, str, dict[str, Any], dict[str, Any] | None]] = [
            (f"candidate-{item['claim']['claim_id']}", "production_candidate", item["claim"], item)
            for item in bundle["candidates"]
        ]
        parents.extend(
            (
                item["relation_id"],
                "legal_control",
                control_parent(item, relation),
                None,
            )
            for item in control_rows.get(project_id, [])
        )

        for relation_id, evaluation_kind, parent, candidate_meta in parents:
            order += 1
            row = {
                "relation_id": relation_id,
                "project_id": project_id,
                "parent_claim_id": parent["claim_id"],
                "variant": "effect_subject_entitlement",
            }
            claim, details = build55.build_claim(row, parent, graph, catalog)
            claim, details = reproject_effect(claim, details, parent, graph, catalog)
            claim = adapt_claim(claim, parent)
            claim_path = CLAIM_ROOT / f"{claim['claim_id']}.json"
            write_json(claim_path, claim, check=args.check)

            base_task = build55.build_task(claim, ir, project)
            base_task_path = BASE_TASK_ROOT / f"{base_task['task_id']}.json"
            write_json(base_task_path, base_task, check=args.check)

            alignment = build_alignment(claim, parent)
            task_id = stable_id("role-task", claim["claim_id"], alignment)
            task = {
                "schema_version": "role-capability-effect-task-v1",
                "task_id": task_id,
                "claim_id": claim["claim_id"],
                "project_id": project_id,
                "claim_snapshot": claim,
                "role_alignment": alignment,
                "project": project,
            }
            validate_schema(task, load_json(TASK_SCHEMA))
            assert_no_label_leak(task)
            task_path = TASK_ROOT / f"{task_id}.json"
            write_json(task_path, task, check=args.check)
            task_rows.append({
                "order": order,
                "relation_id": relation_id,
                "evaluation_kind": evaluation_kind,
                "task_id": task_id,
                "claim_id": claim["claim_id"],
                "alignment_id": alignment["alignment_id"],
                "project_id": project_id,
                "input": artifact(task_path),
                "base_task": artifact(base_task_path),
                "claim": artifact(claim_path),
                "project": project,
                "candidate_score": candidate_meta["candidate_score"] if candidate_meta else None,
                "candidate_signals": candidate_meta["candidate_signals"] if candidate_meta else [],
                "effect_resolution": details["resolution"],
            })

    index = {
        "schema_version": "abr2-role-task-index-v1",
        "stage_id": "ABR2-GATE",
        "model_calls": 0,
        "bindings": {
            "cohort": {"path": relative(COHORT), "sha256": sha256_file(COHORT)},
            "static_index": {"path": relative(STATIC_INDEX), "sha256": sha256_file(STATIC_INDEX)},
            "legal_controls": {"path": relative(CONTROL_SPEC), "sha256": sha256_file(CONTROL_SPEC)},
            "task_schema": {"path": relative(TASK_SCHEMA), "sha256": sha256_file(TASK_SCHEMA)},
        },
        "metrics": {
            "production_candidate_tasks": sum(row["evaluation_kind"] == "production_candidate" for row in task_rows),
            "legal_control_tasks": sum(row["evaluation_kind"] == "legal_control" for row in task_rows),
            "total_tasks": len(task_rows),
        },
        "tasks": task_rows,
    }
    write_json(TASK_INDEX, index, check=args.check)
    print(json.dumps(index["metrics"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
