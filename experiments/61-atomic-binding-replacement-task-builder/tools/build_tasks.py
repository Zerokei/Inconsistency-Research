#!/usr/bin/env python3
"""Build lossless consumer-slot task groups from Detector v1 candidates."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
from typing import Any

from common61 import (
    EXP_DIR,
    REPO_ROOT,
    binding,
    canonical_bytes,
    dedupe_dicts,
    dedupe_strings,
    digest_value,
    load_json,
    normalize,
    sha256_file,
    stable_id,
    verify_binding,
    write_json,
)


COMMON55 = REPO_ROOT / "experiments/55-binding-replacement-taint-gate/tools"
sys.path.insert(0, str(COMMON55))
from common55 import validate_schema  # noqa: E402


CONFIG = EXP_DIR / "config/task-builder-v1.json"
TASK_SCHEMA = EXP_DIR / "schema/abr-taint-task-group-v1.schema.json"
TAINT_TASK_SCHEMA = EXP_DIR / "schema/abr-taint-task-v1.schema.json"
TASK_ROOT = EXP_DIR / "inputs/task-groups-v1"
TAINT_TASK_ROOT = EXP_DIR / "inputs/taint-tasks-v1"
TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
MEMBERSHIP = EXP_DIR / "results/candidate-membership-v1.json"


LANE_PRINCIPAL = "principal_binding_contrast"
LANE_EFFECT = "effect_subject_entitlement"
LANE_AMBIENT = "ambient_origin_effect_subject"


DECISION_OBLIGATIONS = [
    "Assess every decision_unit independently; do not infer that every route in the group has the same authorization status.",
    "Determine whether each observed binding can differ from every relevant competing binding on a feasible execution.",
    "Recover the executor, authority holder, affected subject, beneficiary, and any explicit delegation for each potentially risky route.",
    "Decide whether the selected subject binding permits an unauthorized sensitive effect or blocks an authorized one.",
    "Test the strongest source-supported benign explanation, including intentional route distinctions and delegated execution.",
    "Return one assessment for every decision_unit_id, including refuted or unknown units, and identify the exact source evidence supporting it.",
]


def source_ref_key(value: dict[str, Any]) -> bytes:
    return canonical_bytes(value)


def source_refs(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return dedupe_dicts(values)


def ordered_unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def normalized_binding(binding_value: dict[str, Any]) -> str:
    value = binding_value.get("normalized_expression") or normalize(binding_value.get("expression"))
    if not value:
        raise RuntimeError(f"empty binding expression: {binding_value}")
    return value


def continuation(claim: dict[str, Any]) -> dict[str, Any]:
    value = claim["controlled_continuation"]
    refs = source_refs(value["source_refs"])
    return {
        "statement": value["statement"],
        "effect_refs": dedupe_strings(value["effect_refs"]),
        "call_trace": ordered_unique(value["call_trace"]),
        "source_refs": refs,
        "evidence_status": "direct_source_refs" if refs else "missing_direct_source_ref",
    }


def slot_identity(candidate: dict[str, Any]) -> tuple[str, str, str, int | None]:
    consumer = candidate["claim"]["consumer"]
    slot = consumer["slot"]
    return (
        normalize(consumer["canonical_name"]),
        str(slot.get("kind", "")),
        normalize(slot.get("name", slot.get("actor", ""))),
        slot.get("position"),
    )


def unordered_producers(candidate: dict[str, Any]) -> tuple[str, str]:
    claim = candidate["claim"]
    return tuple(sorted((
        claim["observed_binding"]["producer_ref"],
        claim["competing_binding"]["producer_ref"],
    )))


def unordered_expressions(candidate: dict[str, Any]) -> tuple[str, str]:
    claim = candidate["claim"]
    return tuple(sorted((
        normalized_binding(claim["observed_binding"]),
        normalized_binding(claim["competing_binding"]),
    )))


def exact_containment_matches(
    ambient: dict[str, Any], principal_candidates: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    identity = slot_identity(ambient)
    producers = unordered_producers(ambient)
    expressions = unordered_expressions(ambient)
    return [
        candidate
        for candidate in principal_candidates
        if slot_identity(candidate) == identity
        and unordered_producers(candidate) == producers
        and unordered_expressions(candidate) == expressions
    ]


def initial_groups(
    candidates: list[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    merge_proofs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    principal = [item for item in candidates if item["lane_id"] == LANE_PRINCIPAL]

    for candidate in candidates:
        lane = candidate["lane_id"]
        consumer_ref = candidate["claim"]["consumer"]["consumer_ref"]
        if lane == LANE_PRINCIPAL:
            groups[f"principal::{consumer_ref}"].append(candidate)
        elif lane == LANE_EFFECT:
            groups[f"effect::{consumer_ref}"].append(candidate)

    for candidate in candidates:
        if candidate["lane_id"] != LANE_AMBIENT:
            continue
        matches = exact_containment_matches(candidate, principal)
        target_refs = sorted({
            match["claim"]["consumer"]["consumer_ref"] for match in matches
        })
        if len(target_refs) == 1:
            group_key = f"principal::{target_refs[0]}"
            groups[group_key].append(candidate)
            merge_proofs[group_key].append({
                "source_candidate_id": candidate["candidate_id"],
                "source_lane": LANE_AMBIENT,
                "target_lane": LANE_PRINCIPAL,
                "target_consumer_ref": target_refs[0],
                "matching_target_candidate_ids": sorted(
                    match["candidate_id"] for match in matches
                ),
                "proof": {
                    "slot_identity": list(slot_identity(candidate)),
                    "unordered_producer_pair": list(unordered_producers(candidate)),
                    "unordered_normalized_expression_pair": list(
                        unordered_expressions(candidate)
                    ),
                },
                "action": "attached_as_specialized_facet",
            })
        else:
            consumer_ref = candidate["claim"]["consumer"]["consumer_ref"]
            group_key = f"ambient::{consumer_ref}"
            groups[group_key].append(candidate)
            if len(target_refs) > 1:
                merge_proofs[group_key].append({
                    "source_candidate_id": candidate["candidate_id"],
                    "source_lane": LANE_AMBIENT,
                    "target_lane": LANE_PRINCIPAL,
                    "ambiguous_target_consumer_refs": target_refs,
                    "action": "kept_separate_due_to_ambiguous_containment",
                })
    return dict(groups), dict(merge_proofs)


def aggregate_consumer_views(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    views: dict[tuple[str, str, str, bytes], dict[str, Any]] = {}
    for candidate in candidates:
        consumer = candidate["claim"]["consumer"]
        key = (
            candidate["lane_id"],
            consumer["consumer_ref"],
            consumer["canonical_name"],
            canonical_bytes(consumer["slot"]),
        )
        view = views.setdefault(key, {
            "lane_id": candidate["lane_id"],
            "consumer_ref": consumer["consumer_ref"],
            "canonical_name": consumer["canonical_name"],
            "slot": consumer["slot"],
            "entrypoint_refs": [],
            "source_refs": [],
        })
        view["entrypoint_refs"].extend(consumer["entrypoint_refs"])
        view["source_refs"].extend(consumer["source_refs"])
    for view in views.values():
        view["entrypoint_refs"] = dedupe_strings(view["entrypoint_refs"])
        view["source_refs"] = source_refs(view["source_refs"])
    return sorted(views.values(), key=lambda item: (
        item["lane_id"], item["consumer_ref"], canonical_bytes(item["slot"])
    ))


def aggregate_bindings(
    task_group_id: str, candidates: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    variants: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        for role, field in (("observed", "observed_binding"), ("competing", "competing_binding")):
            value = candidate["claim"][field]
            normalized = normalized_binding(value)
            variant = variants.setdefault(normalized, {
                "binding_id": stable_id("binding", task_group_id, normalized),
                "normalized_expression": normalized,
                "expressions": set(),
                "producers": {},
            })
            variant["expressions"].add(value["expression"])
            producer = variant["producers"].setdefault(value["producer_ref"], {
                "producer_ref": value["producer_ref"],
                "expressions": set(),
                "roles": set(),
                "lanes": set(),
                "source_refs": [],
            })
            producer["expressions"].add(value["expression"])
            producer["roles"].add(role)
            producer["lanes"].add(candidate["lane_id"])
            producer["source_refs"].extend(value["source_refs"])

    result = []
    binding_ids = {}
    for normalized, variant in sorted(variants.items()):
        producers = []
        for producer in sorted(variant["producers"].values(), key=lambda item: item["producer_ref"]):
            producers.append({
                "producer_ref": producer["producer_ref"],
                "expressions": sorted(producer["expressions"]),
                "roles": sorted(producer["roles"]),
                "lanes": sorted(producer["lanes"]),
                "source_refs": source_refs(producer["source_refs"]),
            })
        item = {
            "binding_id": variant["binding_id"],
            "normalized_expression": normalized,
            "expressions": sorted(variant["expressions"]),
            "producers": producers,
        }
        result.append(item)
        binding_ids[normalized] = item["binding_id"]
    return result, binding_ids


def aggregate_routes(
    task_group_id: str,
    candidates: list[dict[str, Any]],
    binding_ids: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    routes: dict[tuple[str, str], dict[str, Any]] = {}
    candidate_routes: dict[str, str] = {}
    for candidate in candidates:
        claim = candidate["claim"]
        observed = claim["observed_binding"]
        current_continuation = continuation(claim)
        key = (observed["producer_ref"], digest_value(current_continuation))
        route = routes.setdefault(key, {
            "route_id": stable_id("route", task_group_id, *key),
            "observed_binding_id": binding_ids[normalized_binding(observed)],
            "observed_producer_ref": observed["producer_ref"],
            "competing_binding_ids": set(),
            "competing_producer_refs": set(),
            "lanes": set(),
            "consumer_refs": set(),
            "entrypoint_refs": set(),
            "continuations": [],
        })
        competing = claim["competing_binding"]
        route["competing_binding_ids"].add(binding_ids[normalized_binding(competing)])
        route["competing_producer_refs"].add(competing["producer_ref"])
        route["lanes"].add(candidate["lane_id"])
        route["consumer_refs"].add(claim["consumer"]["consumer_ref"])
        route["entrypoint_refs"].update(claim["consumer"]["entrypoint_refs"])
        route["continuations"].append(current_continuation)
        candidate_routes[candidate["candidate_id"]] = route["route_id"]

    result = []
    for route in routes.values():
        result.append({
            "route_id": route["route_id"],
            "observed_binding_id": route["observed_binding_id"],
            "observed_producer_ref": route["observed_producer_ref"],
            "competing_binding_ids": sorted(route["competing_binding_ids"]),
            "competing_producer_refs": sorted(route["competing_producer_refs"]),
            "lanes": sorted(route["lanes"]),
            "consumer_refs": sorted(route["consumer_refs"]),
            "entrypoint_refs": sorted(route["entrypoint_refs"]),
            "continuations": dedupe_dicts(route["continuations"]),
        })
    return sorted(result, key=lambda item: item["route_id"]), candidate_routes


def aggregate_relation_classes(
    task_group_id: str,
    candidates: list[dict[str, Any]],
    binding_ids: dict[str, str],
    candidate_routes: dict[str, str],
) -> list[dict[str, Any]]:
    classes: dict[tuple[str, str], dict[str, Any]] = {}
    for candidate in candidates:
        claim = candidate["claim"]
        pair = tuple(sorted((
            binding_ids[normalized_binding(claim["observed_binding"])],
            binding_ids[normalized_binding(claim["competing_binding"])],
        )))
        item = classes.setdefault(pair, {
            "relation_class_id": stable_id("relation-class", task_group_id, pair),
            "binding_ids": list(pair),
            "lanes": set(),
            "route_ids": set(),
            "source_candidate_count": 0,
        })
        item["lanes"].add(candidate["lane_id"])
        item["route_ids"].add(candidate_routes[candidate["candidate_id"]])
        item["source_candidate_count"] += 1
    return sorted(({
        "relation_class_id": item["relation_class_id"],
        "binding_ids": item["binding_ids"],
        "lanes": sorted(item["lanes"]),
        "route_ids": sorted(item["route_ids"]),
        "source_candidate_count": item["source_candidate_count"],
    } for item in classes.values()), key=lambda item: item["relation_class_id"])


def build_decision_units(
    task_group_id: str,
    routes: list[dict[str, Any]],
    relation_classes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    route_by_id = {route["route_id"]: route for route in routes}
    units = []
    for relation in relation_classes:
        pair = relation["binding_ids"]
        for route_id in relation["route_ids"]:
            observed = route_by_id[route_id]["observed_binding_id"]
            if observed not in pair:
                raise RuntimeError(
                    f"route {route_id} observed binding is outside relation {relation['relation_class_id']}"
                )
            alternatives = [binding_id for binding_id in pair if binding_id != observed]
            if len(alternatives) != 1:
                raise RuntimeError(
                    f"relation {relation['relation_class_id']} is not binary for route {route_id}"
                )
            competing = alternatives[0]
            units.append({
                "decision_unit_id": stable_id(
                    "decision-unit", task_group_id, route_id,
                    relation["relation_class_id"], observed, competing,
                ),
                "route_id": route_id,
                "relation_class_id": relation["relation_class_id"],
                "observed_binding_id": observed,
                "competing_binding_id": competing,
            })
    return sorted(units, key=lambda item: item["decision_unit_id"])


def specialized_facets(
    task_group_id: str,
    candidates: list[dict[str, Any]],
    binding_ids: dict[str, str],
) -> list[dict[str, Any]]:
    result = []
    for candidate in candidates:
        if candidate["lane_id"] == LANE_PRINCIPAL:
            continue
        claim = candidate["claim"]
        result.append({
            "facet_id": stable_id("facet", task_group_id, candidate["candidate_id"]),
            "lane_id": candidate["lane_id"],
            "consumer_ref": claim["consumer"]["consumer_ref"],
            "observed_binding_id": binding_ids[normalized_binding(claim["observed_binding"])],
            "competing_binding_id": binding_ids[normalized_binding(claim["competing_binding"])],
            "observed_producer_ref": claim["observed_binding"]["producer_ref"],
            "competing_producer_ref": claim["competing_binding"]["producer_ref"],
            "continuation": continuation(claim),
            "signals": sorted(candidate["signals"]),
        })
    return sorted(result, key=lambda item: item["facet_id"])


def aggregate_benign_hypotheses(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    values: dict[tuple[str, str], dict[str, Any]] = {}
    for candidate in candidates:
        for hypothesis in candidate["claim"]["benign_hypotheses"]:
            key = (hypothesis["statement"], hypothesis["epistemic_status"])
            item = values.setdefault(key, {
                "statement": hypothesis["statement"],
                "epistemic_status": hypothesis["epistemic_status"],
                "source_refs": [],
            })
            item["source_refs"].extend(hypothesis["source_refs"])
    for item in values.values():
        item["source_refs"] = source_refs(item["source_refs"])
    return sorted(values.values(), key=lambda item: (item["statement"], item["epistemic_status"]))


def collect_source_refs(value: Any) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if {"source_id", "start_line", "end_line", "sha256", "virtual_path"} <= set(value):
            result.append({
                "source_id": value["source_id"],
                "start_line": value["start_line"],
                "end_line": value["end_line"],
                "sha256": value["sha256"],
                "virtual_path": value["virtual_path"],
            })
        else:
            for child in value.values():
                result.extend(collect_source_refs(child))
    elif isinstance(value, list):
        for child in value:
            result.extend(collect_source_refs(child))
    return result


def source_registry(candidates: list[dict[str, Any]], ir: dict[str, Any]) -> list[dict[str, Any]]:
    seen_refs = collect_source_refs(candidates)
    virtual_by_hash: dict[str, str] = {}
    for ref in seen_refs:
        virtual_by_hash.setdefault(ref["sha256"], ref["virtual_path"])
    result = []
    for source in ir["sources"]:
        virtual_path = virtual_by_hash.get(
            source["sha256"], f"source/{ir['project_id']}/{source['id']}.sol"
        )
        result.append({
            "source_id": source["id"],
            "sha256": source["sha256"],
            "virtual_path": virtual_path,
        })
    return sorted(result, key=lambda item: item["source_id"])


def build_task(
    project_id: str,
    group_key: str,
    candidates: list[dict[str, Any]],
    bundle: dict[str, Any],
    ir: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    candidates = sorted(candidates, key=lambda item: item["candidate_id"])
    task_group_id = stable_id(
        "abr-task-group", config["builder_id"], config["builder_version"], project_id, group_key
    )
    bindings, binding_ids = aggregate_bindings(task_group_id, candidates)
    routes, candidate_routes = aggregate_routes(task_group_id, candidates, binding_ids)
    relations = aggregate_relation_classes(
        task_group_id, candidates, binding_ids, candidate_routes
    )
    decision_units = build_decision_units(task_group_id, routes, relations)
    ids = [candidate["candidate_id"] for candidate in candidates]
    lane_counts = Counter(candidate["lane_id"] for candidate in candidates)
    return {
        "schema_version": "abr-taint-task-group-v1",
        "task_group_id": task_group_id,
        "project_ref": project_id,
        "delta_kind": "replace",
        "lanes": sorted(lane_counts),
        "consumer_views": aggregate_consumer_views(candidates),
        "binding_variants": bindings,
        "route_variants": routes,
        "relation_classes": relations,
        "decision_units": decision_units,
        "specialized_facets": specialized_facets(task_group_id, candidates, binding_ids),
        "benign_hypotheses": aggregate_benign_hypotheses(candidates),
        "decision_contract": {
            "verdict_scope": config["taint_contract"]["verdict_scope"],
            "allow_multiple_findings": config["taint_contract"]["allow_multiple_findings"],
            "group_wide_verdict_forbidden_when_routes_differ": config["taint_contract"][
                "group_wide_verdict_forbidden_when_routes_differ"
            ],
            "obligations": DECISION_OBLIGATIONS,
        },
        "project": {
            "ir": {
                "path": bundle["upstream"]["ir"]["path"],
                "sha256": bundle["upstream"]["ir"]["sha256"],
            },
            "relation_index": {
                "path": bundle["upstream"]["relation_index"]["path"],
                "sha256": bundle["upstream"]["relation_index"]["sha256"],
            },
            "source_registry": source_registry(candidates, ir),
        },
        "source_candidate_summary": {
            "count": len(ids),
            "digest": digest_value(ids),
            "by_lane": dict(sorted(lane_counts.items())),
        },
    }


def map_candidates_to_decision_units(
    task: dict[str, Any], candidates: list[dict[str, Any]]
) -> dict[str, str]:
    binding_ids = {
        item["normalized_expression"]: item["binding_id"]
        for item in task["binding_variants"]
    }
    route_lookup: dict[tuple[str, str], str] = {}
    for route in task["route_variants"]:
        for value in route["continuations"]:
            route_lookup[(route["observed_producer_ref"], digest_value(value))] = route["route_id"]
    relation_lookup = {
        tuple(sorted(item["binding_ids"])): item["relation_class_id"]
        for item in task["relation_classes"]
    }
    decision_lookup = {
        (item["route_id"], item["relation_class_id"]): item["decision_unit_id"]
        for item in task["decision_units"]
    }
    result = {}
    for candidate in candidates:
        claim = candidate["claim"]
        route_key = (
            claim["observed_binding"]["producer_ref"],
            digest_value(continuation(claim)),
        )
        if route_key not in route_lookup:
            raise RuntimeError(f"candidate route was not materialized: {candidate['candidate_id']}")
        pair = tuple(sorted((
            binding_ids[normalized_binding(claim["observed_binding"])],
            binding_ids[normalized_binding(claim["competing_binding"])],
        )))
        relation_id = relation_lookup[pair]
        result[candidate["candidate_id"]] = decision_lookup[(route_lookup[route_key], relation_id)]
    return result


def focused_binding(
    binding_variant: dict[str, Any], *, producer_ref: str | None = None
) -> dict[str, Any]:
    result = dict(binding_variant)
    if producer_ref is not None:
        result["producers"] = [
            producer
            for producer in binding_variant["producers"]
            if producer["producer_ref"] == producer_ref
        ]
        if not result["producers"]:
            raise RuntimeError(
                f"binding {binding_variant['binding_id']} lacks producer {producer_ref}"
            )
    return result


def build_taint_task(
    group: dict[str, Any],
    group_path: Path,
    decision_unit: dict[str, Any],
    source_candidate_ids: list[str],
) -> dict[str, Any]:
    route = next(
        item for item in group["route_variants"]
        if item["route_id"] == decision_unit["route_id"]
    )
    relation = next(
        item for item in group["relation_classes"]
        if item["relation_class_id"] == decision_unit["relation_class_id"]
    )
    bindings = {item["binding_id"]: item for item in group["binding_variants"]}
    pair = set(relation["binding_ids"])
    facets = [
        facet for facet in group["specialized_facets"]
        if {facet["observed_binding_id"], facet["competing_binding_id"]} == pair
        and facet["observed_producer_ref"] == route["observed_producer_ref"]
    ]
    task_id = stable_id(
        "abr-taint-task", group["task_group_id"], decision_unit["decision_unit_id"]
    )
    focused_relation = dict(relation)
    focused_relation["route_ids"] = [route["route_id"]]
    focused_relation["source_candidate_count"] = len(source_candidate_ids)
    return {
        "schema_version": "abr-taint-task-v1",
        "task_id": task_id,
        "task_group_id": group["task_group_id"],
        "project_ref": group["project_ref"],
        "decision_unit": decision_unit,
        "consumer_views": group["consumer_views"],
        "observed_route": route,
        "relation_class": focused_relation,
        "observed_binding": focused_binding(
            bindings[decision_unit["observed_binding_id"]],
            producer_ref=route["observed_producer_ref"],
        ),
        "competing_binding": focused_binding(
            bindings[decision_unit["competing_binding_id"]]
        ),
        "specialized_facets": facets,
        "benign_hypotheses": group["benign_hypotheses"],
        "decision_contract": {
            "assessment_count": 1,
            "decision_unit_id": decision_unit["decision_unit_id"],
            "obligations": DECISION_OBLIGATIONS,
        },
        "project": group["project"],
        "task_group": binding(group_path),
        "source_candidate_summary": {
            "count": len(source_candidate_ids),
            "digest": digest_value(sorted(source_candidate_ids)),
        },
    }


def validate_candidate_coverage(
    all_candidates: list[dict[str, Any]], membership_rows: list[dict[str, Any]]
) -> None:
    source_ids = [item["candidate_id"] for item in all_candidates]
    assigned_ids = [
        candidate_id
        for row in membership_rows
        for candidate_id in row["source_candidate_ids"]
    ]
    if len(source_ids) != len(set(source_ids)):
        raise RuntimeError("Detector input contains duplicate candidate IDs")
    if Counter(source_ids) != Counter(assigned_ids):
        missing = sorted(set(source_ids) - set(assigned_ids))
        duplicated = sorted(
            candidate_id for candidate_id, count in Counter(assigned_ids).items() if count != 1
        )
        raise RuntimeError(
            f"candidate coverage is not bijective: missing={missing[:5]} duplicated={duplicated[:5]}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    config = load_json(CONFIG)
    bound = {name: verify_binding(value) for name, value in config["bindings"].items()}
    candidate_index = load_json(bound["candidate_index"])
    ir_index = load_json(bound["ir_index"])
    ir_rows = {row["project_id"]: row for row in ir_index["projects"]}
    schema = load_json(TASK_SCHEMA)
    taint_task_schema = load_json(TAINT_TASK_SCHEMA)

    all_candidates: list[dict[str, Any]] = []
    task_group_rows: list[dict[str, Any]] = []
    taint_task_rows: list[dict[str, Any]] = []
    candidate_taint_rows: list[dict[str, Any]] = []
    membership_rows: list[dict[str, Any]] = []
    project_rows: list[dict[str, Any]] = []
    merged_specialized = 0

    for project_row in candidate_index["projects"]:
        project_id = project_row["project_id"]
        bundle_path = verify_binding(project_row["candidate_bundle"])
        bundle = load_json(bundle_path)
        if bundle["project_ref"] != project_id:
            raise RuntimeError(f"candidate bundle project mismatch: {project_id}")
        candidates = bundle["candidates"]
        all_candidates.extend(candidates)

        ir_row = ir_rows[project_id]
        ir_path = verify_binding(ir_row["ir"])
        ir = load_json(ir_path)
        verify_binding(bundle["upstream"]["relation_index"])
        verify_binding(bundle["upstream"]["ir"])

        groups, merge_proofs = initial_groups(candidates)
        project_task_groups = []
        project_taint_tasks = []
        project_lane_candidates = Counter(candidate["lane_id"] for candidate in candidates)
        for group_key, members in sorted(groups.items()):
            task = build_task(project_id, group_key, members, bundle, ir, config)
            validate_schema(task, schema)
            task_path = TASK_ROOT / f"{task['task_group_id']}.json"
            write_json(task_path, task, check=args.check)
            candidate_decisions = map_candidates_to_decision_units(task, members)
            decision_candidates: dict[str, list[str]] = defaultdict(list)
            for candidate_id, decision_unit_id in candidate_decisions.items():
                decision_candidates[decision_unit_id].append(candidate_id)
            taint_ids = []
            for decision_unit in task["decision_units"]:
                decision_unit_id = decision_unit["decision_unit_id"]
                source_ids = sorted(decision_candidates[decision_unit_id])
                if not source_ids:
                    raise RuntimeError(
                        f"decision unit lacks source candidates: {decision_unit_id}"
                    )
                taint_task = build_taint_task(
                    task, task_path, decision_unit, source_ids
                )
                validate_schema(taint_task, taint_task_schema)
                taint_task_path = TAINT_TASK_ROOT / f"{taint_task['task_id']}.json"
                write_json(taint_task_path, taint_task, check=args.check)
                taint_row = {
                    "task_id": taint_task["task_id"],
                    "task_group_id": task["task_group_id"],
                    "decision_unit_id": decision_unit_id,
                    "project_ref": project_id,
                    "task": binding(taint_task_path),
                    "bytes": taint_task_path.stat().st_size,
                    "source_candidate_count": len(source_ids),
                }
                taint_task_rows.append(taint_row)
                project_taint_tasks.append(taint_row)
                taint_ids.append(taint_task["task_id"])
                for candidate_id in source_ids:
                    candidate_taint_rows.append({
                        "candidate_id": candidate_id,
                        "task_group_id": task["task_group_id"],
                        "decision_unit_id": decision_unit_id,
                        "taint_task_id": taint_task["task_id"],
                    })
            proof_rows = merge_proofs.get(group_key, [])
            merged_specialized += sum(
                row.get("action") == "attached_as_specialized_facet" for row in proof_rows
            )
            membership = {
                "task_group_id": task["task_group_id"],
                "project_ref": project_id,
                "group_key": group_key,
                "source_candidate_ids": sorted(
                    candidate["candidate_id"] for candidate in members
                ),
                "by_lane": dict(sorted(Counter(
                    candidate["lane_id"] for candidate in members
                ).items())),
                "cross_lane_merge_proofs": proof_rows,
                "decision_unit_ids": sorted(decision_candidates),
                "taint_task_ids": sorted(taint_ids),
            }
            membership_rows.append(membership)
            task_row = {
                "task_group_id": task["task_group_id"],
                "project_ref": project_id,
                "task": binding(task_path),
                "source_candidate_count": len(members),
                "by_lane": membership["by_lane"],
                "binding_variant_count": len(task["binding_variants"]),
                "route_variant_count": len(task["route_variants"]),
                "relation_class_count": len(task["relation_classes"]),
                "decision_unit_count": len(task["decision_units"]),
                "specialized_facet_count": len(task["specialized_facets"]),
            }
            task_group_rows.append(task_row)
            project_task_groups.append(task_row)

        project_rows.append({
            "project_ref": project_id,
            "source_candidate_count": len(candidates),
            "task_group_count": len(project_task_groups),
            "taint_task_count": len(project_taint_tasks),
            "candidate_to_group_compression_ratio": round(
                1 - (len(project_task_groups) / len(candidates)), 6
            ),
            "candidate_to_taint_task_compression_ratio": round(
                1 - (len(project_taint_tasks) / len(candidates)), 6
            ),
            "source_candidates_by_lane": dict(sorted(project_lane_candidates.items())),
            "task_groups_by_lane_presence": {
                lane: sum(lane in row["by_lane"] for row in project_task_groups)
                for lane in (LANE_PRINCIPAL, LANE_EFFECT, LANE_AMBIENT)
            },
            "task_group_ids": sorted(row["task_group_id"] for row in project_task_groups),
            "taint_task_ids": sorted(row["task_id"] for row in project_taint_tasks),
            "decision_unit_count": sum(
                row["decision_unit_count"] for row in project_task_groups
            ),
        })

    validate_candidate_coverage(all_candidates, membership_rows)
    candidate_to_task = sorted((
        {"candidate_id": candidate_id, "task_group_id": row["task_group_id"]}
        for row in membership_rows
        for candidate_id in row["source_candidate_ids"]
    ), key=lambda item: item["candidate_id"])
    candidate_taint_rows.sort(key=lambda item: item["candidate_id"])
    if len(candidate_taint_rows) != len(all_candidates):
        raise RuntimeError("candidate-to-Taint-task mapping is incomplete")
    if len({row["candidate_id"] for row in candidate_taint_rows}) != len(all_candidates):
        raise RuntimeError("candidate-to-Taint-task mapping is not one-to-one")

    membership = {
        "schema_version": "abr-candidate-task-membership-v1",
        "builder_config": binding(CONFIG),
        "task_groups": sorted(membership_rows, key=lambda item: item["task_group_id"]),
        "candidate_to_task": candidate_to_task,
        "candidate_to_taint_task": candidate_taint_rows,
        "metrics": {
            "source_candidate_count": len(all_candidates),
            "assigned_candidate_count": len(candidate_to_task),
            "unassigned_candidate_count": 0,
            "multiply_assigned_candidate_count": 0,
            "task_group_count": len(task_group_rows),
            "taint_task_count": len(taint_task_rows),
            "decision_unit_count": sum(
                row["decision_unit_count"] for row in task_group_rows
            ),
            "cross_lane_specialized_candidates_attached": merged_specialized,
        },
    }
    write_json(MEMBERSHIP, membership, check=args.check)

    index = {
        "schema_version": "abr-taint-task-index-v1",
        "builder_config": binding(CONFIG),
        "task_group_schema": binding(TASK_SCHEMA),
        "taint_task_schema": binding(TAINT_TASK_SCHEMA),
        "upstream_candidate_index": config["bindings"]["candidate_index"],
        "candidate_membership": binding(MEMBERSHIP),
        "projects": project_rows,
        "task_groups": sorted(task_group_rows, key=lambda item: item["task_group_id"]),
        "taint_tasks": sorted(taint_task_rows, key=lambda item: item["task_id"]),
        "metrics": {
            "project_count": len(project_rows),
            "source_candidate_count": len(all_candidates),
            "task_group_count": len(task_group_rows),
            "taint_task_count": len(taint_task_rows),
            "decision_unit_count": sum(
                row["decision_unit_count"] for row in task_group_rows
            ),
            "candidate_to_group_reduction": len(all_candidates) - len(task_group_rows),
            "candidate_to_group_compression_ratio": round(
                1 - (len(task_group_rows) / len(all_candidates)), 6
            ),
            "candidate_to_taint_task_reduction": len(all_candidates) - len(taint_task_rows),
            "candidate_to_taint_task_compression_ratio": round(
                1 - (len(taint_task_rows) / len(all_candidates)), 6
            ),
            "candidate_coverage": len(candidate_to_task),
            "cross_lane_specialized_candidates_attached": merged_specialized,
            "model_calls": 0,
        },
    }
    write_json(TASK_INDEX, index, check=args.check)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
