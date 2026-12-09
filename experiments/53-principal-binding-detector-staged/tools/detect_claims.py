#!/usr/bin/env python3
"""Generate broad deterministic principal-binding risk claims without GT labels."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
from typing import Any, Iterable

from common53 import EXP_DIR, canonical_bytes, load_json, sha256_bytes, sha256_file, stable_id, write_json
from ir_semantics import (
    IRGraph,
    assertion,
    effect_kind,
    effect_subjects,
    infer_role,
    is_sensitive_call,
    known_address_names,
    normalize_expression,
)


IR_INDEX = EXP_DIR / "results/ir-index-v1.json"
CATALOG_INDEX = EXP_DIR / "results/catalog-index-v1.json"
SLOT_INDEX = EXP_DIR / "results/principal-slot-index-v1.json"
STAGE_PLAN = EXP_DIR / "config/stage-plan-v1.json"
OUTPUT_ROOT = EXP_DIR / "results/claims"
INDEX_ROOT = EXP_DIR / "results"

AUTHORIZATION_TERMS = (
    "admin", "allow", "approv", "authoriz", "caller", "guardian", "keeper", "manager",
    "minter", "operator", "owner", "permission", "role", "sender", "signer", "whitelist",
)
AFFECTED_ROLE_TERMS = ("account", "from", "holder", "owner", "payer", "subject")


def is_authorization_decision(decision: dict[str, Any]) -> bool:
    text = normalize_expression(
        " ".join([
            str(decision.get("result_expression") or ""),
            str(decision.get("governed_operation") or ""),
            *[str(item) for item in decision.get("subject_expressions", [])],
        ])
    )
    return bool(decision.get("subject_expressions")) and any(term in text for term in AUTHORIZATION_TERMS)


def map_decision_frames(graph: IRGraph, catalog: dict[str, Any]) -> dict[str, tuple[str, dict[str, Any]]]:
    lookup: dict[tuple[str, str, str], tuple[str, dict[str, Any]]] = {}
    for frame in graph.ir["frames"]:
        for record in frame["records"]:
            if record.get("kind") == "CHECK":
                lookup[(frame["name"], record.get("source_ref", ""), str(record.get("condition") or record.get("source_context") or "unknown"))] = (frame["id"], record)
    result: dict[str, tuple[str, dict[str, Any]]] = {}
    for decision in catalog["decisions"]:
        source = decision["source_refs"][0]
        compact_ref = f"{source['source_id']}:L{source['start_line']}" + (f"-L{source['end_line']}" if source["end_line"] != source["start_line"] else "")
        item = lookup.get((decision["governed_operation"], compact_ref, decision["result_expression"]))
        if item:
            result[decision["decision_id"]] = item
    return result


def effect_frame_map(graph: IRGraph, catalog: dict[str, Any]) -> tuple[dict[str, list[str]], dict[str, dict[str, Any]]]:
    valid = {item["effect_id"]: item for item in catalog["effects"]}
    by_frame: dict[str, list[str]] = defaultdict(list)
    for frame in graph.ir["frames"]:
        seen: set[tuple[str, str, str, str]] = set()
        for record in frame["records"]:
            if record.get("kind") not in {"WRITE", "EFFECT"} and not is_sensitive_call(record):
                continue
            key = (frame["id"], record.get("kind", ""), record.get("source_ref", ""), str(record.get("target") or record.get("statement") or ""))
            if key in seen:
                continue
            seen.add(key)
            effect_id = stable_id("effect", graph.project_id, *key)
            if effect_id in valid:
                by_frame[frame["id"]].append(effect_id)
    return dict(by_frame), valid


def first_effect_frontier(graph: IRGraph, start: str, by_frame: dict[str, list[str]], max_depth: int = 8) -> tuple[list[str], list[str]]:
    queue = deque([(start, 0)])
    seen = {start}
    effect_ids: set[str] = set()
    frames: set[str] = {start}
    while queue:
        current, depth = queue.popleft()
        local = by_frame.get(current, [])
        if local:
            effect_ids.update(local)
            frames.add(current)
            continue
        if depth >= max_depth:
            continue
        for edge in graph.forward.get(current, []):
            if edge.callee_id in seen:
                continue
            seen.add(edge.callee_id)
            frames.add(edge.callee_id)
            queue.append((edge.callee_id, depth + 1))
    return sorted(effect_ids), sorted(frames)


def slots_for_frames(slot_index: dict[str, Any], frame_ids: Iterable[str]) -> list[dict[str, Any]]:
    refs = {f"frame:{item}" for item in frame_ids}
    return [slot for slot in slot_index["slots"] if slot["frame_ref"] in refs]


def relevant_alternatives(
    observed: list[str],
    slots: list[dict[str, Any]],
    effects: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    observed_norm = {normalize_expression(item) for item in observed}
    effect_subjects_norm = {
        normalize_expression(value)
        for effect in effects
        for value in (effect.get("affected_subject_expression"), effect.get("beneficiary_expression"))
        if value
    }
    result: dict[str, dict[str, Any]] = {}
    for slot in slots:
        normalized = slot["normalized_expression"]
        if normalized in observed_norm:
            continue
        roles = set(slot["role_hints"])
        provenances = set(slot["provenance_kinds"])
        affected_role = any(term in normalized for term in AFFECTED_ROLE_TERMS)
        affected_formal = any(
            any(term in normalize_expression(formal) for term in AFFECTED_ROLE_TERMS)
            for formal in slot.get("formal_names", [])
        )
        relevant = (
            normalized in effect_subjects_norm
            or affected_role
            or affected_formal
            or ("callee_formal_role" in provenances and "authority_holder" in roles)
        )
        if relevant:
            result.setdefault(normalized, slot)
    return sorted(result.values(), key=lambda row: row["slot_id"])


def entrypoint(graph: IRGraph, frame_id: str) -> dict[str, Any]:
    frame = graph.frames[frame_id]
    return {
        "entry_ref": f"entry:{frame_id}",
        "canonical_name": frame["name"],
        "source_refs": [graph.source_ref(frame["source_ref"])],
    }


def call_frame(
    graph: IRGraph,
    ordinal: int,
    frame_id: str,
    *,
    edge: Any | None = None,
    guard_refs: Iterable[str] = (),
    effect_refs: Iterable[str] = (),
) -> dict[str, Any]:
    frame = graph.frames[frame_id]
    if edge is None:
        source_ref = frame["source_ref"]
        caller = frame.get("caller") or "msg.sender"
        callee = frame["name"]
        kind = "external_entry" if frame.get("external_entry") else "internal_frame"
        bindings: list[dict[str, Any]] = []
    else:
        record = edge.record
        source_ref = edge.source_ref
        caller = str(record.get("callee_visible_caller") or graph.frames[edge.caller_id].get("caller") or "unknown")
        callee = str(record.get("target") or frame["name"])
        kind = str(record.get("call_kind") or "unknown")
        bindings = [
            assertion(
                f"{binding.get('formal') or 'arg' + str(binding.get('position', '?'))} <- {binding.get('actual') or binding.get('source_expression') or 'unknown'}",
                "source_fact",
                [source_ref],
            )
            for binding in record.get("bindings", [])
        ]
    return {
        "ordinal": ordinal,
        "frame_ref": f"frame:{frame_id}",
        "caller_expression": str(caller),
        "callee_expression": str(callee),
        "call_kind": kind,
        "argument_bindings": bindings,
        "guard_refs": sorted(set(guard_refs)),
        "effect_refs": sorted(set(effect_refs)),
        "source_refs": [graph.source_ref(source_ref)],
    }


def trace_frames(
    graph: IRGraph,
    entry_id: str,
    decision_frame_id: str,
    effect_frame_ids: set[str],
    decision_id: str,
    effect_ids: list[str],
) -> list[dict[str, Any]]:
    edges = graph.shortest_trace(entry_id, decision_frame_id)
    frames = [call_frame(graph, 0, entry_id)]
    ordinal = 1
    for edge in edges:
        frames.append(call_frame(graph, ordinal, edge.callee_id, edge=edge))
        ordinal += 1
    if decision_frame_id == entry_id:
        frames[0]["guard_refs"] = [decision_id]
    elif frames:
        frames[-1]["guard_refs"] = [decision_id]
    for effect_frame_id in sorted(effect_frame_ids):
        if effect_frame_id == decision_frame_id:
            frames[-1]["effect_refs"] = effect_ids
            continue
        continuation = graph.shortest_trace(decision_frame_id, effect_frame_id)
        if not continuation:
            continue
        for edge in continuation:
            if any(frame["frame_ref"] == f"frame:{edge.callee_id}" for frame in frames):
                continue
            frames.append(call_frame(graph, ordinal, edge.callee_id, edge=edge))
            ordinal += 1
        if frames:
            frames[-1]["effect_refs"] = sorted(set(frames[-1]["effect_refs"]) | set(effect_ids))
    for index, frame in enumerate(frames):
        frame["ordinal"] = index
    return frames


def principal(expression: str, role: str, refs: Iterable[str], status: str) -> dict[str, Any]:
    return {
        "principal_id": stable_id("principal", expression, role),
        "role": role,
        "expression": expression,
        "assertion": assertion(f"{role} is represented by {expression}", status, refs),
    }


def authorization_relation(subject_ref: str, object_ref: str, effect_ref: str, statement: str, status: str, refs: Iterable[str]) -> dict[str, Any]:
    return {
        "subject_ref": subject_ref,
        "object_ref": object_ref,
        "effect_ref": effect_ref,
        "basis": [assertion(statement, status, refs)],
        "scope": [],
        "context": [],
        "assertion": assertion(statement, status, refs),
    }


def build_local_claims(
    graph: IRGraph,
    catalog: dict[str, Any],
    slots: dict[str, Any],
    run_id: str,
) -> list[dict[str, Any]]:
    decision_frames = map_decision_frames(graph, catalog)
    by_frame, effect_lookup = effect_frame_map(graph, catalog)
    claims: list[dict[str, Any]] = []
    for decision in catalog["decisions"]:
        if decision["decision_id"] not in decision_frames or not is_authorization_decision(decision):
            continue
        frame_id, record = decision_frames[decision["decision_id"]]
        effect_ids, closure_frames = first_effect_frontier(graph, frame_id, by_frame)
        if not effect_ids:
            continue
        # A sensitive call can itself be an effect while its callee still defines the
        # protected object's subject (for example an inherited approval routine that
        # resolves an owner).  Include every statically resolved direct callee as a
        # semantic role boundary; this is exhaustive at depth one, not a ranked Top-K.
        closure_frames = sorted(set(closure_frames) | {edge.callee_id for edge in graph.forward.get(frame_id, [])})
        effect_items = [effect_lookup[item] for item in effect_ids]
        # PB-0 asks whether a local authorization decision omitted or substituted
        # the principal whose state/asset is affected.  If the decision already
        # names an affected-role expression, later milestones handle relational
        # key/provenance drift instead of duplicating it here.
        if any(any(term in normalize_expression(subject) for term in AFFECTED_ROLE_TERMS) for subject in decision["subject_expressions"]):
            continue
        alternatives = relevant_alternatives(
            decision["subject_expressions"],
            slots_for_frames(slots, closure_frames),
            effect_items,
        )
        if not alternatives:
            continue

        observed_expression = " | ".join(decision["subject_expressions"])
        expected_expression = " | ".join(slot["expression"] for slot in alternatives)
        refs = [record["source_ref"]]
        observed_binding = principal(observed_expression, "guard_subject", refs, "source_fact")
        expected_binding = principal(expected_expression, "affected_subject", refs, "hypothesis")
        all_principals = [observed_binding, expected_binding]
        for actor in ("msg.sender", "tx.origin"):
            if actor in normalize_expression(observed_expression + " " + expected_expression):
                all_principals.append(principal(actor, "external_caller", refs, "source_fact"))

        entries = graph.reachable_entries(frame_id)
        if not entries:
            continue
        primary_entry = entries[0]
        effect_frame_ids = {frame for frame, ids in by_frame.items() if set(ids) & set(effect_ids)}
        frames = trace_frames(graph, primary_entry, frame_id, effect_frame_ids, decision["decision_id"], effect_ids)
        source_refs = {(
            item["source_id"], item["virtual_path"], item["sha256"], item["start_line"], item["end_line"]
        ): item for item in decision["source_refs"]}
        for effect in effect_items:
            for item in effect["source_refs"]:
                source_refs[(item["source_id"], item["virtual_path"], item["sha256"], item["start_line"], item["end_line"])] = item
        for slot in alternatives:
            for item in slot["source_refs"]:
                source_refs[(item["source_id"], item["virtual_path"], item["sha256"], item["start_line"], item["end_line"])] = item

        protected = " | ".join(sorted({effect["object_expression"] for effect in effect_items}))
        effect_ref = effect_ids[0]
        claim_id = stable_id("claim", graph.project_id, "local_decision_subject", decision["decision_id"], observed_expression, expected_expression, effect_ids)
        claim = {
            "schema_version": "authorization-risk-claim-v2",
            "claim_id": claim_id,
            "origin": {
                "detector": "semantic_direct",
                "detector_version": "principal-binding-detector-v1",
                "run_id": run_id,
                "fact_query_ids": ["local_decision_subject"],
            },
            "anchors": [entrypoint(graph, item) for item in entries],
            "effect_catalog_refs": effect_ids,
            "principals": all_principals,
            "protected_object_hypothesis": assertion(f"The guarded path controls {protected}", "hypothesis", refs),
            "observed_authorization": authorization_relation(
                observed_binding["principal_id"], protected, effect_ref,
                f"The observed decision evaluates {observed_expression}", "source_fact", refs,
            ),
            "expected_relation_hypothesis": authorization_relation(
                expected_binding["principal_id"], protected, effect_ref,
                f"The protected effect may instead require the principal represented by {expected_expression}", "hypothesis", refs,
            ),
            "suspected_deviation": {
                "mismatch_dimension": "principal_binding",
                "direction_hypothesis": "unknown",
                "summary": assertion(
                    f"Authorization is evaluated for {observed_expression}, while same-path address roles expose {expected_expression}; determine whether these roles can differ and which role the policy protects.",
                    "hypothesis", refs,
                    "Generated by role-slot substitution without assuming the project policy.",
                ),
            },
            "execution_hypothesis": {
                "transaction_boundary": "single_transaction",
                "call_context": assertion("The decision and effect are connected by an in-scope single-transaction call closure.", "derived_fact", refs),
                "frames": frames,
            },
            "witnesses": [
                assertion(
                    f"Check whether {observed_expression} can differ from {expected_expression} while reaching {protected}.",
                    "hypothesis", refs,
                )
            ],
            "benign_hypotheses": [
                assertion("The compared address roles may be guaranteed equal on every reachable path.", "hypothesis", refs),
                assertion("Project policy may intentionally protect the observed guard subject rather than the affected role.", "hypothesis", refs),
            ],
            "open_obligations": [
                {
                    "obligation_id": stable_id("obligation", claim_id, "role-separation"),
                    "question": "Can the observed guard subject and the competing address role differ on a feasible external path?",
                    "required_evidence_kind": "entry-to-effect path and principal binding trace",
                    "completion_condition": "Produce a feasible differing binding or prove equality on all relevant paths.",
                },
                {
                    "obligation_id": stable_id("obligation", claim_id, "policy"),
                    "question": "Which principal does the guarded policy or protected object attach to?",
                    "required_evidence_kind": "source-level policy evidence, legal neighbor, or explicit project semantics",
                    "completion_condition": "Support or reject the expected relation without treating naming alone as proof.",
                },
            ],
            "evidence_ceiling_hint": "requires_project_semantics",
            "source_refs": sorted(source_refs.values(), key=lambda item: (item["source_id"], item["start_line"], item["end_line"])),
            "dedup_components": {
                "protected_object_key": normalize_expression(protected),
                "effect_key": "|".join(effect_ids),
                "affected_subject_key": normalize_expression(expected_expression),
                "deviation_key": f"local_decision_subject:{normalize_expression(observed_expression)}->{normalize_expression(expected_expression)}",
                "transaction_boundary_key": "single_transaction",
            },
        }
        claims.append(claim)
    unique: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    for claim in claims:
        key = tuple(claim["dedup_components"].values())
        unique.setdefault(key, claim)
    return sorted(unique.values(), key=lambda row: row["claim_id"])


def load_bound(path: str, expected: str) -> dict[str, Any]:
    actual = EXP_DIR.parents[1] / path
    if sha256_file(actual) != expected:
        raise RuntimeError(f"bound artifact changed: {path}")
    return load_json(actual)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=["PB-0", "PB-1", "PB-2", "PB-3"])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    ir_index = load_json(IR_INDEX)
    catalog_index = load_json(CATALOG_INDEX)
    slot_index = load_json(SLOT_INDEX)
    stage_plan = load_json(STAGE_PLAN)
    stage = next(item for item in stage_plan["stages"] if item["stage_id"] == args.stage)
    active_ids = set(stage["cumulative_project_ids"]) | set(stage["sentinel_project_ids"])
    ir_rows = {item["project_id"]: item for item in ir_index["projects"]}
    catalog_rows = {item["project_id"]: item for item in catalog_index["projects"]}
    slot_rows = {item["project_id"]: item for item in slot_index["projects"]}
    run_id = stable_id("run", args.stage, sha256_file(STAGE_PLAN), sha256_file(CATALOG_INDEX), sha256_file(SLOT_INDEX))
    rows = []
    for project_id in sorted(active_ids):
        ir_row = ir_rows[project_id]
        ir = load_bound(ir_row["ir"]["path"], ir_row["ir"]["sha256"])
        catalog_row = catalog_rows[project_id]
        catalog = load_bound(catalog_row["path"], catalog_row["sha256"])
        slot_row = slot_rows[project_id]
        slots = load_bound(slot_row["path"], slot_row["sha256"])
        graph = IRGraph(ir, ir_row)
        claims: list[dict[str, Any]] = []
        if "local_decision_subject" in stage["enabled_relation_kinds"]:
            claims.extend(build_local_claims(graph, catalog, slots, run_id))
        if len(claims) > stage_plan["candidate_overflow_per_project"]:
            raise RuntimeError(f"candidate overflow: {project_id} produced {len(claims)} claims")
        output = OUTPUT_ROOT / args.stage / f"{project_id}.json"
        bundle = {
            "schema_version": "authorization-risk-claim-bundle-v1",
            "stage_id": args.stage,
            "project_ref": project_id,
            "run_id": run_id,
            "claims": claims,
            "model_calls": 0,
        }
        write_json(output, bundle, check=args.check)
        rows.append({
            "project_id": project_id,
            "path": str(output.relative_to(EXP_DIR.parents[1])),
            "sha256": sha256_file(output),
            "claim_count": len(claims),
            "origin_counts": {
                kind: sum(1 for claim in claims if claim["origin"]["detector"] == kind)
                for kind in ("semantic_direct", "relational_consistency")
            },
        })
    index = {
        "schema_version": "authorization-risk-claim-index-v1",
        "stage_id": args.stage,
        "run_id": run_id,
        "stage_plan": {"path": str(STAGE_PLAN.relative_to(EXP_DIR.parents[1])), "sha256": sha256_file(STAGE_PLAN)},
        "catalog_index": {"path": str(CATALOG_INDEX.relative_to(EXP_DIR.parents[1])), "sha256": sha256_file(CATALOG_INDEX)},
        "principal_slot_index": {"path": str(SLOT_INDEX.relative_to(EXP_DIR.parents[1])), "sha256": sha256_file(SLOT_INDEX)},
        "projects": rows,
        "candidate_overflow_per_project": stage_plan["candidate_overflow_per_project"],
        "model_calls": 0,
    }
    output_index = INDEX_ROOT / f"claim-index-{args.stage}.json"
    write_json(output_index, index, check=args.check)
    print(json.dumps({"stage": args.stage, "projects": len(rows), "claims": sum(row["claim_count"] for row in rows), "max_per_project": max((row["claim_count"] for row in rows), default=0)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
