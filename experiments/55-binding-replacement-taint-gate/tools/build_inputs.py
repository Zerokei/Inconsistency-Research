#!/usr/bin/env python3
"""Build ten focused Claim/Task inputs for the binding-replacement Taint gate."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
import sys
from typing import Any

from common55 import (
    EXP_DIR,
    REPO_ROOT,
    binding,
    canonical_bytes,
    dedup_dicts,
    load_json,
    normalize,
    relative,
    sha256_bytes,
    sha256_file,
    short_source_ref,
    stable_id,
    validate_pipeline_definition,
    write_json,
)


EXP53_TOOLS = REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools"
EXP50_TOOLS = REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools"
sys.path.insert(0, str(EXP53_TOOLS))
sys.path.insert(0, str(EXP50_TOOLS))

from ir_semantics import IRGraph, SOURCE_REF_RE, assertion, infer_role  # noqa: E402
import evidence_index as evidence50  # noqa: E402


SELECTION = EXP_DIR / "config/relation-selection-v1.json"
ORACLE_SPEC = EXP_DIR / "evaluation/oracle-spec-v1.json"
IR_INDEX = REPO_ROOT / "experiments/53-principal-binding-detector-staged/results/ir-index-v1.json"
PARENT_CLAIMS = REPO_ROOT / "experiments/54-binding-replacement-detector/results/claims/BR-1"
CATALOG_ROOT = REPO_ROOT / "experiments/53-principal-binding-detector-staged/results/catalog-v1"
PIPELINE_SCHEMA = REPO_ROOT / "experiments/51-authorization-risk-contract-freeze/schema/authorization-risk-pipeline-v1.schema.json"


def parse_source_ref(value: str) -> tuple[str, int, int]:
    match = SOURCE_REF_RE.match(value)
    if not match:
        raise RuntimeError(f"invalid source ref: {value}")
    start = int(match.group("start"))
    return match.group("source"), start, int(match.group("end") or start)


def overlaps(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return (
        left["source_id"] == right["source_id"]
        and left["start_line"] <= right["end_line"]
        and right["start_line"] <= left["end_line"]
    )


def parent_claims() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for path in sorted(PARENT_CLAIMS.glob("*.json")):
        for claim in load_json(path)["claims"]:
            if claim["claim_id"] in result:
                raise RuntimeError(f"duplicate parent claim: {claim['claim_id']}")
            result[claim["claim_id"]] = claim
    return result


def frame_span(frame: dict[str, Any]) -> tuple[str, int, int]:
    return parse_source_ref(frame["source_ref"])


def frame_for_effect(effect: dict[str, Any], graph: IRGraph, anchor_id: str) -> str:
    reachable = set(graph.forward_closure(anchor_id, max_depth=12))
    matches: list[tuple[int, int, str]] = []
    for ref in effect["source_refs"]:
        for frame in graph.frames.values():
            source_id, start, end = frame_span(frame)
            if frame["id"] not in reachable or source_id != ref["source_id"]:
                continue
            if start <= ref["start_line"] <= end:
                path = graph.shortest_trace(anchor_id, frame["id"], max_depth=12)
                if anchor_id != frame["id"] and not path:
                    continue
                matches.append((len(path), end - start, frame["id"]))
    if not matches:
        raise RuntimeError(f"no reachable frame contains effect {effect['effect_id']}")
    return min(matches)[2]


def path_ids(graph: IRGraph, start: str, end: str) -> list[str]:
    if start == end:
        return [start]
    edges = graph.shortest_trace(start, end, max_depth=12)
    if not edges:
        raise RuntimeError(f"no call path: {start} -> {end}")
    return [start, *[edge.callee_id for edge in edges]]


def choose_anchor(parent: dict[str, Any], row: dict[str, Any], graph: IRGraph) -> str:
    if row.get("anchor_frame_ref"):
        anchor = row["anchor_frame_ref"].split(":", 1)[1]
        if anchor not in graph.frames or not graph.frames[anchor].get("external_entry"):
            raise RuntimeError(f"anchor is not an external entry: {row['anchor_frame_ref']}")
        return anchor
    consumer_ref = parent["consumer"]["consumer_ref"]
    if "frame:" in consumer_ref:
        candidate = consumer_ref.rsplit("frame:", 1)[1].split(":", 1)[0]
        if candidate in graph.frames and graph.frames[candidate].get("external_entry"):
            return candidate
    trace = [item.split(":", 1)[1] for item in parent["controlled_continuation"]["call_trace"]]
    for candidate in trace:
        if candidate in graph.frames and graph.frames[candidate].get("external_entry"):
            return candidate
    for ref in parent["consumer"]["entrypoint_refs"]:
        candidate = ref.split(":", 1)[1]
        if candidate in graph.frames and graph.frames[candidate].get("external_entry"):
            return candidate
    raise RuntimeError(f"no external anchor for {parent['claim_id']}")


def choose_consumer_frame(parent: dict[str, Any], graph: IRGraph, anchor_id: str) -> str:
    candidates = []
    for ref in parent["controlled_continuation"]["call_trace"]:
        frame_id = ref.split(":", 1)[1]
        if frame_id not in graph.frames:
            continue
        try:
            distance = len(path_ids(graph, anchor_id, frame_id)) - 1
        except RuntimeError:
            continue
        candidates.append((distance, frame_id))
    if not candidates:
        return anchor_id
    return max(candidates, key=lambda item: (item[0], item[1]))[1]


KIND_RANK = {
    "asset_movement": 0,
    "authority_state_change": 1,
    "state_transition": 2,
    "capability_use": 3,
    "external_call": 4,
    "other": 5,
}


def effect_rank(effect: dict[str, Any]) -> tuple[int, int, str]:
    first_line = min(ref["start_line"] for ref in effect["source_refs"])
    return KIND_RANK.get(effect["kind"], 9), first_line, effect["effect_id"]


def resolve_effects(
    parent: dict[str, Any],
    catalog: dict[str, Any],
    graph: IRGraph,
    anchor_id: str,
    consumer_id: str,
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, Any]]:
    continuation_refs = parent["controlled_continuation"]["source_refs"]
    consumer_path = path_ids(graph, anchor_id, consumer_id)
    consumer_closure = set(graph.forward_closure(consumer_id, max_depth=12))
    path_return_thresholds: dict[str, int] = {}
    for left, right in zip(consumer_path, consumer_path[1:]):
        edge = next(item for item in graph.forward[left] if item.callee_id == right)
        path_return_thresholds[left] = parse_source_ref(edge.source_ref)[1]

    eligible: list[tuple[dict[str, Any], str]] = []
    for effect in catalog["effects"]:
        try:
            frame_id = frame_for_effect(effect, graph, anchor_id)
        except RuntimeError:
            continue
        if frame_id in consumer_closure:
            eligible.append((effect, frame_id))
            continue
        if frame_id in path_return_thresholds:
            effect_line = min(ref["start_line"] for ref in effect["source_refs"])
            if effect_line >= path_return_thresholds[frame_id]:
                eligible.append((effect, frame_id))
    if not eligible:
        raise RuntimeError(f"no controlled Catalog effect for {parent['claim_id']}")

    direct = [
        (effect, frame_id)
        for effect, frame_id in eligible
        if any(overlaps(effect_ref, continuation_ref) for effect_ref in effect["source_refs"] for continuation_ref in continuation_refs)
    ]
    if direct:
        selected_pairs = sorted(direct, key=lambda item: effect_rank(item[0]))[:8]
    else:
        minimum_distance = min(len(path_ids(graph, anchor_id, frame_id)) - 1 for _, frame_id in eligible)
        nearest = [
            (effect, frame_id)
            for effect, frame_id in eligible
            if len(path_ids(graph, anchor_id, frame_id)) - 1 == minimum_distance
        ]
        selected_pairs = [min(nearest, key=lambda item: effect_rank(item[0]))]
    primary, primary_frame = min(selected_pairs, key=lambda item: effect_rank(item[0]))
    selected = [item[0] for item in selected_pairs]
    frames = {item[0]["effect_id"]: item[1] for item in selected_pairs}
    resolution = {
        "primary_effect_id": primary["effect_id"],
        "primary_effect_kind": primary["kind"],
        "primary_effect_object": primary["object_expression"],
        "primary_effect_frame_ref": f"frame:{primary_frame}",
        "selected_by": "continuation_source_overlap" if direct else "nearest_controlled_effect_frontier",
    }
    return selected, frames, resolution


def edge_between(graph: IRGraph, left: str, right: str) -> tuple[str, Any | None]:
    for edge in graph.forward.get(left, []):
        if edge.callee_id == right:
            return "call", edge
    for edge in graph.forward.get(right, []):
        if edge.callee_id == left:
            return "return", edge
    raise RuntimeError(f"non-contiguous trace transition: {left} -> {right}")


def build_walk(graph: IRGraph, anchor_id: str, consumer_id: str, effect_frame_id: str) -> list[str]:
    consumer_path = path_ids(graph, anchor_id, consumer_id)
    effect_path = path_ids(graph, anchor_id, effect_frame_id)
    if effect_path[: len(consumer_path)] == consumer_path:
        walk = effect_path
    elif consumer_path[: len(effect_path)] == effect_path:
        if len(effect_path) == len(consumer_path):
            walk = consumer_path
        else:
            walk = consumer_path + list(reversed(consumer_path[len(effect_path) - 1 : -1]))
    else:
        walk = consumer_path + list(reversed(consumer_path[:-1])) + effect_path[1:]
    result = []
    for frame_id in walk:
        if not result or result[-1] != frame_id:
            result.append(frame_id)
    for left, right in zip(result, result[1:]):
        edge_between(graph, left, right)
    return result


def frame_call(
    graph: IRGraph,
    walk: list[str],
    index: int,
    selected_effects: list[dict[str, Any]],
    effect_frames: dict[str, str],
) -> dict[str, Any]:
    frame_id = walk[index]
    frame = graph.frames[frame_id]
    incoming_kind = "external_entry"
    incoming_edge = None
    if index:
        incoming_kind, incoming_edge = edge_between(graph, walk[index - 1], frame_id)
    arguments = []
    if incoming_kind == "call" and incoming_edge is not None:
        for item in incoming_edge.record.get("bindings", []):
            actual = item.get("source_expression") or item.get("actual") or "unknown"
            formal = item.get("formal") or f"position {item.get('position', '?')}"
            arguments.append(
                assertion(
                    f"actual {actual} binds formal {formal} at position {item.get('position', '?')}",
                    "source_fact",
                    [incoming_edge.source_ref],
                )
            )
    guard_refs = sorted(
        {
            record.get("check_id", f"check:{frame_id}:{record['source_ref']}")
            for record in frame["records"]
            if record.get("kind") == "CHECK"
        }
    )
    guard_refs.extend(
        sorted(
            {
                f"modifier:{item.get('modifier_ref') or item.get('name') or item}"
                for item in frame.get("modifier_applications", [])
            }
        )
    )
    last_position = max(pos for pos, item in enumerate(walk) if item == frame_id)
    effect_refs = []
    if index == last_position:
        effect_refs = sorted(
            effect["effect_id"]
            for effect in selected_effects
            if effect_frames[effect["effect_id"]] == frame_id
        )
    caller = frame.get("caller") or "msg.sender"
    if index and incoming_kind == "call":
        caller = graph.frames[walk[index - 1]]["name"]
    elif index and incoming_kind == "return":
        caller = f"return from {graph.frames[walk[index - 1]]['name']}"
    return {
        "ordinal": index,
        "frame_ref": f"frame:{frame_id}",
        "caller_expression": caller,
        "callee_expression": frame["name"],
        "call_kind": incoming_edge.record.get("call_kind", "internal") if incoming_kind == "call" else incoming_kind,
        "argument_bindings": arguments,
        "guard_refs": sorted(set(guard_refs)),
        "effect_refs": effect_refs,
        "source_refs": [graph.source_ref(frame["source_ref"])],
    }


def binding_principal(
    claim_id: str,
    label: str,
    role: str,
    binding_value: dict[str, Any],
) -> dict[str, Any]:
    evidence = [short_source_ref(ref) for ref in binding_value["source_refs"]]
    producer = binding_value["producer_ref"]
    return {
        "principal_id": stable_id("principal", claim_id, label, producer, binding_value["normalized_expression"]),
        "role": role,
        "expression": binding_value["expression"],
        "assertion": assertion(
            f"{label} binding is {binding_value['expression']} from producer {producer}",
            "source_fact",
            evidence,
            derivation=f"producer_ref={producer}",
        ),
    }


def slot_key(parent: dict[str, Any]) -> str:
    slot = parent["consumer"]["slot"]
    if slot["kind"] == "formal":
        return f"formal:{slot['position']}:{slot['name']}"
    if slot["kind"] == "authority_reference":
        return f"authority_reference:{slot['actor']}"
    if slot["kind"] == "mapping_key":
        return f"mapping_key:{slot['position']}"
    raise RuntimeError(f"unsupported slot: {slot}")


def route_equality_witness(row: dict[str, Any], graph: IRGraph, anchor_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    paths = []
    for edge in graph.forward.get(anchor_id, []):
        for item in edge.record.get("bindings", []):
            if normalize(item.get("formal")) == "account" and normalize(item.get("actual")) == "msg.sender":
                paths.append((edge, item))
    if len(paths) != 1:
        raise RuntimeError(f"route_equality requires one msg.sender -> account binding, got {len(paths)}")
    edge, item = paths[0]
    source = graph.source_ref(edge.source_ref)
    return (
        assertion(
            "On this selected entry route, msg.sender is passed unchanged into formal account before the keyed guard and effect.",
            "derived_fact",
            [edge.source_ref],
            derivation=f"actual={item.get('actual')};formal={item.get('formal')}",
        ),
        source,
    )


def parent_assertions(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for value in values:
        refs = [short_source_ref(ref) for ref in value.get("source_refs", [])]
        result.append(assertion(value["statement"], value["epistemic_status"], refs))
    return result


def build_claim(
    row: dict[str, Any],
    parent: dict[str, Any],
    graph: IRGraph,
    catalog: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    anchor_id = choose_anchor(parent, row, graph)
    consumer_id = choose_consumer_frame(parent, graph, anchor_id)
    selected_effects, effect_frames, resolution = resolve_effects(parent, catalog, graph, anchor_id, consumer_id)
    primary = next(item for item in selected_effects if item["effect_id"] == resolution["primary_effect_id"])
    primary_frame = resolution["primary_effect_frame_ref"].split(":", 1)[1]
    walk = build_walk(graph, anchor_id, consumer_id, primary_frame)
    frames = [frame_call(graph, walk, index, selected_effects, effect_frames) for index in range(len(walk))]

    claim_id = stable_id(
        "risk-claim",
        "BR-GATE-v1",
        row["project_id"],
        row["parent_claim_id"],
        row["variant"],
        anchor_id,
    )
    observed = binding_principal(claim_id, "observed", "guard_subject", parent["observed_binding"])
    expected_role = infer_role(parent["competing_binding"]["expression"])
    if expected_role in {"external_caller", "other"}:
        expected_role = "effective_subject"
    competing = binding_principal(claim_id, "competing", expected_role, parent["competing_binding"])
    principals = [observed, competing]
    if all(normalize(item["expression"]) != "msg.sender" for item in principals):
        principals.append(
            {
                "principal_id": stable_id("principal", claim_id, "external-caller"),
                "role": "external_caller",
                "expression": "msg.sender",
                "assertion": assertion("The external entry observes msg.sender as its immediate caller.", "source_fact", [graph.frames[anchor_id]["source_ref"]]),
            }
        )
    for role, expression in (
        ("affected_subject", primary.get("affected_subject_expression")),
        ("beneficiary", primary.get("beneficiary_expression")),
    ):
        if expression and all(normalize(item["expression"]) != normalize(expression) for item in principals):
            principals.append(
                {
                    "principal_id": stable_id("principal", claim_id, role, expression),
                    "role": role,
                    "expression": expression,
                    "assertion": assertion(
                        f"Catalog resolves the {role} as {expression}.",
                        "derived_fact",
                        [short_source_ref(ref) for ref in primary["source_refs"]],
                    ),
                }
            )

    object_ref = f"{parent['consumer']['consumer_ref']}#slot={slot_key(parent)}"
    observed_refs = [short_source_ref(ref) for ref in parent["observed_binding"]["source_refs"]]
    competing_refs = [short_source_ref(ref) for ref in parent["competing_binding"]["source_refs"]]
    effect_refs = [short_source_ref(ref) for ref in primary["source_refs"]]
    witnesses = [
        assertion(
            f"Observed producer {parent['observed_binding']['producer_ref']} binds {parent['observed_binding']['expression']} to {object_ref}.",
            "source_fact",
            observed_refs,
        ),
        assertion(
            f"Competing producer {parent['competing_binding']['producer_ref']} binds {parent['competing_binding']['expression']} to the same consumer slot.",
            "source_fact",
            competing_refs,
        ),
        assertion(
            f"The selected route reaches Catalog effect {primary['effect_id']} ({primary['kind']}: {primary['object_expression']}).",
            "derived_fact",
            effect_refs,
            derivation="shortest static call path from the selected external entry to the controlled effect frontier",
        ),
    ]
    extra_source_refs = []
    benign = parent_assertions(parent["benign_hypotheses"])
    if row["variant"] == "route_equality":
        equality, equality_ref = route_equality_witness(row, graph, anchor_id)
        witnesses.append(equality)
        benign.insert(0, equality)
        extra_source_refs.append(equality_ref)

    anchor_frame = graph.frames[anchor_id]
    source_refs = []
    source_refs.extend(parent["source_refs"])
    source_refs.extend(extra_source_refs)
    source_refs.extend(ref for frame in frames for ref in frame["source_refs"])
    source_refs.extend(ref for effect in selected_effects for ref in effect["source_refs"])
    source_refs = sorted(
        dedup_dicts(source_refs),
        key=lambda ref: (ref["source_id"], ref["start_line"], ref["end_line"], ref["virtual_path"]),
    )

    claim = {
        "schema_version": "authorization-risk-claim-v2",
        "claim_id": claim_id,
        "origin": {
            "detector": "relational_consistency",
            "detector_version": "binding-replacement-adapter-v1",
            "run_id": "BR-GATE-v1",
            "fact_query_ids": sorted(
                {
                    parent["origin"]["fact_query_id"],
                    parent["claim_id"],
                }
            ),
        },
        "anchors": [
            {
                "entry_ref": f"entry:{anchor_id}",
                "canonical_name": anchor_frame["name"],
                "source_refs": [graph.source_ref(anchor_frame["source_ref"])],
            }
        ],
        "effect_catalog_refs": sorted(effect["effect_id"] for effect in selected_effects),
        "principals": principals,
        "protected_object_hypothesis": assertion(
            f"The candidate controls {primary['kind']} over {primary['object_expression']}.",
            "derived_fact",
            effect_refs,
        ),
        "observed_authorization": {
            "subject_ref": observed["principal_id"],
            "object_ref": object_ref,
            "effect_ref": primary["effect_id"],
            "basis": [
                assertion(
                    f"The observed relation supplies {parent['observed_binding']['expression']} from {parent['observed_binding']['producer_ref']}.",
                    "source_fact",
                    observed_refs,
                )
            ],
            "scope": [assertion(f"Exact consumer slot: {slot_key(parent)}.", "source_fact", observed_refs + competing_refs)],
            "context": [assertion(f"Selected external entry: {anchor_frame['name']}.", "source_fact", [anchor_frame["source_ref"]])],
            "assertion": assertion(
                f"Observed subject {parent['observed_binding']['expression']} governs {primary['effect_id']} through {object_ref}.",
                "derived_fact",
                observed_refs + effect_refs,
            ),
        },
        "expected_relation_hypothesis": {
            "subject_ref": competing["principal_id"],
            "object_ref": object_ref,
            "effect_ref": primary["effect_id"],
            "basis": [
                assertion(
                    f"A source-derived neighboring producer supplies {parent['competing_binding']['expression']} to the same consumer slot; whether it is the intended policy remains to be judged.",
                    "hypothesis",
                    competing_refs,
                )
            ],
            "scope": [assertion(f"Exact consumer slot: {slot_key(parent)}.", "source_fact", observed_refs + competing_refs)],
            "context": [assertion("Compare only the selected binding atom and its controlled continuation.", "hypothesis", observed_refs + competing_refs)],
            "assertion": assertion(
                f"Candidate alternative subject {parent['competing_binding']['expression']} may be the intended binding for {object_ref}.",
                "hypothesis",
                competing_refs,
            ),
        },
        "suspected_deviation": {
            "mismatch_dimension": "principal_binding",
            "direction_hypothesis": "unknown",
            "summary": assertion(
                f"The same authorization slot is bound to {parent['observed_binding']['expression']} on the selected route and {parent['competing_binding']['expression']} on a neighboring route.",
                "hypothesis",
                observed_refs + competing_refs,
            ),
        },
        "execution_hypothesis": {
            "transaction_boundary": "single_transaction",
            "call_context": assertion(
                "The ordered frames represent calls and returns from one external entry to the authorization consumer and controlled effect.",
                "derived_fact",
                [short_source_ref(ref) for ref in source_refs],
            ),
            "frames": frames,
        },
        "witnesses": witnesses,
        "benign_hypotheses": benign,
        "open_obligations": [
            {
                "obligation_id": stable_id("obligation", claim_id, "atom"),
                "question": "Confirm the exact consumer slot, observed producer, competing producer, and actual-to-formal or state-key binding without substituting another finding.",
                "required_evidence_kind": "source and IR binding facts",
                "completion_condition": "All four atom components are resolved or a precise missing fact is identified.",
            },
            {
                "obligation_id": stable_id("obligation", claim_id, "separability"),
                "question": "Determine whether the observed and competing subjects can differ on the selected feasible route.",
                "required_evidence_kind": "entry-to-consumer call path and equality constraints",
                "completion_condition": "Separability is proved, disproved, or bounded by an explicit evidence ceiling.",
            },
            {
                "obligation_id": stable_id("obligation", claim_id, "effect"),
                "question": "Confirm whether this exact binding controls the referenced effect after all guards and returns.",
                "required_evidence_kind": "contiguous entry-to-effect trace",
                "completion_condition": "The controlled continuation and effect are confirmed or refuted.",
            },
            {
                "obligation_id": stable_id("obligation", claim_id, "policy"),
                "question": "Test the strongest benign explanation and judge which subject, if either, is authorized for this exact object and effect.",
                "required_evidence_kind": "source policy signals and legal neighboring routes",
                "completion_condition": "Policy is supported, rejected, or assigned a justified non-source evidence ceiling.",
            },
        ],
        "evidence_ceiling_hint": "source_confirmable",
        "source_refs": source_refs,
        "dedup_components": {
            "protected_object_key": normalize(primary["object_expression"]),
            "effect_key": primary["effect_id"],
            "affected_subject_key": normalize(primary.get("affected_subject_expression") or parent["competing_binding"]["expression"]),
            "deviation_key": f"{normalize(parent['consumer']['consumer_ref'])}:{slot_key(parent)}",
            "transaction_boundary_key": "single_transaction",
        },
    }
    validate_pipeline_definition(claim, "authorization_risk_claim")
    atom = {
        "object_ref": object_ref,
        "observed_subject_ref": observed["principal_id"],
        "expected_subject_ref": competing["principal_id"],
        "observed_expression": parent["observed_binding"]["expression"],
        "competing_expression": parent["competing_binding"]["expression"],
        "observed_producer_ref": parent["observed_binding"]["producer_ref"],
        "competing_producer_ref": parent["competing_binding"]["producer_ref"],
    }
    resolution.update(
        {
            "relation_id": row["relation_id"],
            "project_id": row["project_id"],
            "parent_claim_id": row["parent_claim_id"],
            "claim_id": claim_id,
            "anchor_frame_ref": f"frame:{anchor_id}",
            "consumer_frame_ref": f"frame:{consumer_id}",
            "trace": [f"frame:{item}" for item in walk],
            "effect_catalog_refs": claim["effect_catalog_refs"],
        }
    )
    return claim, {"atom": atom, "resolution": resolution}


def source_bindings(ir: dict[str, Any], index_row: dict[str, Any]) -> list[dict[str, Any]]:
    registered: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in index_row["registered_sources"]:
        registered[item["sha256"]].append(item)
    result = []
    for source in ir["sources"]:
        matches = sorted(registered.get(source["sha256"], []), key=lambda item: item["path"])
        if not matches:
            raise RuntimeError(f"no registered source for {index_row['project_id']}:{source['id']}")
        selected = matches[0]
        result.append(
            {
                "id": source["id"],
                "display_path": Path(selected["path"]).name,
                "registered_path": selected["path"],
                "sha256": source["sha256"],
                "line_count": source["line_count"],
            }
        )
    return result


def materialize_project(ir: dict[str, Any], index_row: dict[str, Any], *, check: bool) -> dict[str, Any]:
    project_id = index_row["project_id"]
    root = EXP_DIR / "inputs/projects" / project_id
    ir_path = root / "ir/authorization-ir-v4.json"
    write_json(ir_path, ir, check=check)
    evidence = evidence50.build_index(ir, project_id=project_id, ir_sha256=sha256_file(ir_path))
    evidence_path = root / "ir/authorization-evidence-index-v1.json"
    write_json(evidence_path, evidence, check=check)
    sources = source_bindings(ir, index_row)
    source_map = {
        "schema_version": "authorization-source-map-v1",
        "project_id": project_id,
        "sources": [{key: item[key] for key in ("id", "display_path", "sha256", "line_count")} for item in sources],
    }
    source_map_path = root / "source-map.json"
    write_json(source_map_path, source_map, check=check)
    for source in sources:
        original = REPO_ROOT / source["registered_path"]
        if sha256_file(original) != source["sha256"]:
            raise RuntimeError(f"registered source changed: {source['registered_path']}")
        destination = root / "sources" / f"{source['id']}.sol"
        if check:
            if not destination.is_file() or destination.read_bytes() != original.read_bytes():
                raise RuntimeError(f"materialized source differs: {relative(destination)}")
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, destination)
    return {
        "project_id": project_id,
        "root": relative(root),
        "ir": {"path": relative(ir_path), "sha256": sha256_file(ir_path), "bytes": ir_path.stat().st_size},
        "evidence_index": {"path": relative(evidence_path), "sha256": sha256_file(evidence_path), "bytes": evidence_path.stat().st_size},
        "source_map": {"path": relative(source_map_path), "sha256": sha256_file(source_map_path)},
        "sources": [{key: item[key] for key in ("id", "display_path", "sha256", "line_count")} for item in sources],
    }


def merge_ranges(values: list[tuple[int, int]], line_count: int, context: int = 12) -> list[tuple[int, int]]:
    expanded = sorted((max(1, start - context), min(line_count, end + context)) for start, end in values)
    merged: list[list[int]] = []
    for start, end in expanded:
        if merged and start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def source_pack(claim: dict[str, Any], project: dict[str, Any]) -> list[dict[str, Any]]:
    ranges: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for ref in claim["source_refs"]:
        ranges[ref["source_id"]].append((ref["start_line"], ref["end_line"]))
    meta = {item["id"]: item for item in project["sources"]}
    result = []
    for source_id, values in sorted(ranges.items()):
        source = meta[source_id]
        merged = merge_ranges(values, source["line_count"])
        path = REPO_ROOT / project["root"] / "sources" / f"{source_id}.sol"
        lines = path.read_text(encoding="utf-8").splitlines()
        rendered = []
        for start, end in merged:
            rendered.append(f"// {source_id}:L{start}-L{end}")
            rendered.extend(f"{line:>6}: {lines[line - 1]}" for line in range(start, end + 1))
        virtual_path = next(ref["virtual_path"] for ref in claim["source_refs"] if ref["source_id"] == source_id)
        result.append(
            {
                "source_id": source_id,
                "virtual_path": virtual_path,
                "sha256": source["sha256"],
                "line_ranges": [{"start_line": start, "end_line": end} for start, end in merged],
                "exact_source": "\n".join(rendered),
            }
        )
    return result


def build_task(claim: dict[str, Any], ir: dict[str, Any], project: dict[str, Any]) -> dict[str, Any]:
    frames_by_id = {frame["id"]: frame for frame in ir["frames"]}
    selected = [frame["frame_ref"].split(":", 1)[1] for frame in claim["execution_hypothesis"]["frames"]]
    guard_refs = sorted({item for frame in claim["execution_hypothesis"]["frames"] for item in frame["guard_refs"]})
    effect_refs = sorted({item for frame in claim["execution_hypothesis"]["frames"] for item in frame["effect_refs"]})
    state_readers = sorted({f"state:{state}:reader:{frame_id}" for frame_id in selected for state in frames_by_id[frame_id].get("state_reads", [])})
    state_writers = sorted({f"state:{state}:writer:{frame_id}" for frame_id in selected for state in frames_by_id[frame_id].get("state_writes", [])})
    legal_neighbors = sorted(
        {
            f"check:{frame_id}:{record.get('check_id', record.get('source_ref'))}"
            for frame_id in selected
            for record in frames_by_id[frame_id]["records"]
            if record.get("kind") == "CHECK"
        }
    )
    unresolved = sorted(
        {
            f"unresolved:{frame_id}:{record.get('unresolved_kind', record.get('source_ref'))}"
            for frame_id in selected
            for record in frames_by_id[frame_id]["records"]
            if record.get("kind") == "UNRESOLVED"
        }
    )
    task = {
        "schema_version": "taint-task-v1",
        "task_id": stable_id("task", claim["claim_id"], project["ir"]["sha256"]),
        "claim_snapshot": claim,
        "claim_sha256": sha256_bytes(canonical_bytes(claim)),
        "evidence_closure": {
            "entry_to_effect_traces": [claim["execution_hypothesis"]["frames"]],
            "guard_refs": guard_refs,
            "principal_binding_refs": sorted(item["principal_id"] for item in claim["principals"]),
            "state_reader_refs": state_readers,
            "state_writer_refs": state_writers,
            "decision_consumer_refs": sorted(set(guard_refs + effect_refs)),
            "alternative_path_refs": sorted(item["entry_ref"] for item in claim["anchors"]),
            "legal_neighbor_refs": legal_neighbors,
            "unresolved_boundary_refs": unresolved,
        },
        "source_pack": source_pack(claim, project),
        "obligations": [item["question"] for item in claim["open_obligations"]],
        "query_capabilities": [
            "list_sources",
            "read_source",
            "search_source",
            "get_frame",
            "expand_evidence",
            "trace_authorization_path",
            "inspect_state",
            "compare_authorization_routes",
            "resolve_boundary",
            "audit_principal_bindings",
        ],
        "coverage_statement": {
            "included": [
                "one atomic consumer-slot binding hypothesis",
                "ordered call/return trace to a real Catalog effect",
                "source-derived competing producer and strongest benign hypothesis",
                "focused exact-source windows with read-only complete-source queries",
            ],
            "omitted": [
                "GT labels and reports",
                "fixed source",
                "evaluation arm and expected verdict",
                "deployment facts absent from registered buggy source",
            ],
            "completeness": "bounded_complete",
        },
    }
    validate_pipeline_definition(task, "taint_task")
    return task


def assert_no_label_leak(task: dict[str, Any]) -> None:
    rendered = canonical_bytes(task).decode().lower()
    forbidden = [
        "lens-m8",
        "traitforge-m17",
        "traitforge-h6",
        "malt-m5",
        "olas-h2",
        "legal-owner-transfer",
        "legal-owner-approval",
        "legal-owner-setter",
        "legal-self-bond",
        "legal-bridge-sender",
        '"arm"',
        '"expected_direction"',
    ]
    leaked = [item for item in forbidden if item in rendered]
    if leaked:
        raise RuntimeError(f"evaluation label leaked into task: {leaked}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    selection = load_json(SELECTION)
    oracle_spec = load_json(ORACLE_SPEC)
    if {item["relation_id"] for item in selection["relations"]} != {item["relation_id"] for item in oracle_spec["relations"]}:
        raise RuntimeError("selection and Oracle relation identities differ")
    parents = parent_claims()
    ir_rows = {item["project_id"]: item for item in load_json(IR_INDEX)["projects"]}
    oracle_rows = {item["relation_id"]: item for item in oracle_spec["relations"]}

    projects: dict[str, dict[str, Any]] = {}
    project_irs: dict[str, dict[str, Any]] = {}
    claims = []
    tasks = []
    resolutions = []
    oracle_output = []
    for order, row in enumerate(selection["relations"], start=1):
        project_id = row["project_id"]
        parent = parents.get(row["parent_claim_id"])
        if parent is None or parent["project_ref"] != project_id:
            raise RuntimeError(f"parent claim mismatch: {row}")
        if project_id not in projects:
            index_row = ir_rows[project_id]
            ir_path = REPO_ROOT / index_row["ir"]["path"]
            if sha256_file(ir_path) != index_row["ir"]["sha256"]:
                raise RuntimeError(f"IR changed: {project_id}")
            ir = load_json(ir_path)
            projects[project_id] = materialize_project(ir, index_row, check=args.check)
            project_irs[project_id] = ir
        ir = project_irs[project_id]
        graph = IRGraph(ir, ir_rows[project_id])
        catalog_path = CATALOG_ROOT / f"{project_id}.json"
        catalog = load_json(catalog_path)
        validate_pipeline_definition(catalog, "effect_decision_catalog")
        claim, details = build_claim(row, parent, graph, catalog)
        claim_path = EXP_DIR / "results/claims-v1" / f"{claim['claim_id']}.json"
        write_json(claim_path, claim, check=args.check)
        task = build_task(claim, ir, projects[project_id])
        assert_no_label_leak(task)
        task_path = EXP_DIR / "inputs/tasks-v1" / f"{task['task_id']}.json"
        write_json(task_path, task, check=args.check)
        claims.append(
            {
                "order": order,
                "relation_id": row["relation_id"],
                "project_id": project_id,
                "parent_claim_id": row["parent_claim_id"],
                "claim_id": claim["claim_id"],
                "claim": {"path": relative(claim_path), "sha256": sha256_file(claim_path), "bytes": claim_path.stat().st_size},
            }
        )
        tasks.append(
            {
                "order": order,
                "relation_id": row["relation_id"],
                "project_id": project_id,
                "claim_id": claim["claim_id"],
                "task_id": task["task_id"],
                "input": {"path": relative(task_path), "sha256": sha256_file(task_path), "bytes": task_path.stat().st_size},
                "project": projects[project_id],
            }
        )
        resolutions.append(details["resolution"])
        oracle = oracle_rows[row["relation_id"]]
        oracle_output.append(
            {
                **oracle,
                "project_id": project_id,
                "claim_id": claim["claim_id"],
                "task_id": task["task_id"],
                "expected_atom": details["atom"],
                "evidence_ceiling": claim["evidence_ceiling_hint"],
            }
        )

    claim_index = {
        "schema_version": "binding-replacement-risk-claim-index-v1",
        "stage_id": "BR-GATE",
        "selection": binding(SELECTION),
        "claims": claims,
        "model_calls": 0,
    }
    claim_index_path = EXP_DIR / "results/claim-index-v1.json"
    write_json(claim_index_path, claim_index, check=args.check)
    task_index = {
        "schema_version": "binding-replacement-taint-task-index-v1",
        "stage_id": "BR-GATE",
        "claim_index": binding(claim_index_path),
        "projects": list(projects.values()),
        "tasks": tasks,
        "model_calls": 0,
    }
    task_index_path = EXP_DIR / "results/task-index-v1.json"
    write_json(task_index_path, task_index, check=args.check)
    resolution_path = EXP_DIR / "results/effect-resolution-v1.json"
    write_json(
        resolution_path,
        {
            "schema_version": "binding-replacement-effect-resolution-v1",
            "stage_id": "BR-GATE",
            "relations": resolutions,
        },
        check=args.check,
    )
    oracle_path = EXP_DIR / "evaluation/oracle-v1.json"
    write_json(
        oracle_path,
        {
            "schema_version": "binding-replacement-taint-oracle-v1",
            "stage_id": "BR-GATE",
            "status": "frozen_before_first_model_turn",
            "development_exposure": oracle_spec["development_exposure"],
            "claim_boundary": oracle_spec["claim_boundary"],
            "relations": oracle_output,
            "acceptance": oracle_spec["acceptance"],
            "bindings": {
                "oracle_spec": binding(ORACLE_SPEC),
                "selection": binding(SELECTION),
                "claim_index": binding(claim_index_path),
                "task_index": binding(task_index_path),
                "effect_resolution": binding(resolution_path),
                "pipeline_schema": binding(PIPELINE_SCHEMA),
            },
        },
        check=args.check,
    )
    print(
        json.dumps(
            {
                "status": "pass",
                "claims": len(claims),
                "tasks": len(tasks),
                "projects": len(projects),
                "target_tasks": sum(item["arm"] == "target" for item in oracle_output),
                "control_tasks": sum(item["arm"] == "control" for item in oracle_output),
                "task_bytes": sum(item["input"]["bytes"] for item in tasks),
                "oracle_sha256": sha256_file(oracle_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
