#!/usr/bin/env python3
"""Build focused ABR-3 role/capability/effect tasks from frozen candidates."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from typing import Any

from common59 import EXP_DIR, REPO_ROOT


EXP58_TOOL = REPO_ROOT / "experiments/58-abr2-effect-subject-detection/tools/build_inputs.py"
SPEC = importlib.util.spec_from_file_location("experiment58_build_inputs_for_abr3", EXP58_TOOL)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load experiment-58 task builder")
build58 = importlib.util.module_from_spec(SPEC)
sys.path.insert(0, str(EXP58_TOOL.parent))
SPEC.loader.exec_module(build58)


# Reuse the already validated source-query task materializer while moving every
# mutable artifact into experiment 59.  Experiment 58 remains byte-for-byte
# frozen.
build58.EXP_DIR = EXP_DIR
build58.COHORT = EXP_DIR / "config/cohort-v1.json"
build58.STATIC_INDEX = EXP_DIR / "results/static-index-v1.json"
build58.CONTROL_SPEC = EXP_DIR / "config/legal-controls-v1.json"
build58.BASE_TASK_ROOT = EXP_DIR / "inputs/base-tasks-v1"
build58.TASK_ROOT = EXP_DIR / "inputs/tasks-v1"
build58.CLAIM_ROOT = EXP_DIR / "results/claims-v1"
build58.TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
build58.build55.EXP_DIR = EXP_DIR

original_materialize_project = build58.build55.materialize_project


def materialize_project(
    ir: dict[str, Any], index_row: dict[str, Any], *, check: bool
) -> dict[str, Any]:
    # The upstream IR keeps the dataset case_id for research traceability.  It
    # is not needed by any query and can reveal a report identifier, so remove
    # it from the model-visible copy while preserving the frozen upstream IR.
    neutral_ir = dict(ir)
    neutral_ir.pop("case_id", None)
    neutral_index = dict(index_row)
    neutral_index.pop("case_id", None)
    return original_materialize_project(neutral_ir, neutral_index, check=check)


build58.build55.materialize_project = materialize_project


def exact_line_refs(site: dict[str, Any], line: int) -> list[dict[str, Any]]:
    refs = [
        item for item in site["source_refs"]
        if item["start_line"] <= line <= item["end_line"]
        and item["start_line"] == item["end_line"] == line
    ]
    if not refs:
        raise RuntimeError(f"missing exact source ref for {site['site_id']} at line {line}")
    return build58.relation54.dedupe_refs(refs)


def control_parent(control: dict[str, Any], relation: dict[str, Any]) -> dict[str, Any]:
    sites = {item["site_id"]: item for item in relation["call_formal_sites"]}
    effect_site = sites[control["effect_site_id"]]
    authority_site = sites[control["authority_site_id"]]
    effect_refs = exact_line_refs(effect_site, control["effect_call_line"])
    authority_refs = exact_line_refs(authority_site, control["authority_call_line"])
    source_refs = build58.relation54.dedupe_refs([*effect_refs, *authority_refs])
    consumer = {
        "consumer_ref": (
            f"legal-neighbor:{effect_site['target']}:"
            f"{build58.normalize(effect_site['formal'])}:{effect_site['position']}"
        ),
        "canonical_name": effect_site["consumer_signature"],
        "slot": {
            "kind": "formal",
            "name": effect_site["formal"],
            "position": effect_site["position"],
        },
        "entrypoint_refs": sorted(set(effect_site["entrypoint_refs"])),
        "source_refs": source_refs,
    }
    return build58.detect54.atomic_claim(
        project_id=control["project_id"],
        query_id="caller_scoped_and_delegated_legal_neighbor",
        carrier_kind="ambient_origin_legal_neighbor",
        consumer=consumer,
        observed=build58.detect54.binding(
            effect_site["actual_expression"], effect_site["site_id"], effect_refs
        ),
        competing=build58.detect54.binding(
            authority_site["actual_expression"], authority_site["site_id"], authority_refs
        ),
        continuation={
            "statement": "The compared subject occupies the same sensitive effect slot under two authorization modes.",
            "effect_refs": effect_site["controlled_effect_refs"],
            "source_refs": effect_refs,
        },
        trace=[effect_site["caller_frame_ref"], control["consumer_frame_ref"]],
        source_refs=source_refs,
    )


build58.control_parent = control_parent

original_adapt_claim = build58.adapt_claim


def adapt_claim(
    claim: dict[str, Any], parent: dict[str, Any]
) -> dict[str, Any]:
    claim = original_adapt_claim(claim, parent)
    claim["origin"] = {
        "detector": "relational_consistency",
        "detector_version": "ambient-origin-effect-subject-v1",
        "run_id": "ABR3-GATE-v1",
        "fact_query_ids": sorted({parent["origin"]["fact_query_id"], parent["claim_id"]}),
    }
    claim["suspected_deviation"]["summary"]["statement"] = (
        f"The sensitive effect subject is bound to {parent['observed_binding']['expression']}; "
        f"the same exact consumer slot has a caller-scoped neighbor bound to "
        f"{parent['competing_binding']['expression']}. Determine whether an intermediary can "
        "exercise the origin account's control without transaction-specific authorization."
    )
    return claim


build58.adapt_claim = adapt_claim

original_no_leak = build58.assert_no_label_leak


def assert_no_label_leak(task: dict[str, Any]) -> None:
    original_no_leak(task)
    text = build58.canonical_bytes(task).decode().casefold()
    forbidden = (
        "vader-h14", "vader-m1", "vader-m11",
        "ac-usdv-origin-01", "ac-vader-origin-01",
        '"family_id"', '"registered_gt_records"', '"expected_direction_predicates"',
    )
    leaked = [item for item in forbidden if item in text]
    if leaked:
        raise RuntimeError(f"evaluation label leaked into task: {leaked}")


build58.assert_no_label_leak = assert_no_label_leak


if __name__ == "__main__":
    raise SystemExit(build58.main())
