#!/usr/bin/env python3
"""Recover neutral, atomic authorization-binding relations from frozen IR v4.

This step does not decide that either side of a contrast is the intended policy.
It only materializes source facts that the replacement detector may pair later.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable

from common54 import (
    EXP_DIR,
    REPO_ROOT,
    UPSTREAM_DIR,
    dedupe_refs,
    load_json,
    relative,
    sha256_file,
    stable_id,
    verify_binding,
    write_json,
)

sys.path.insert(0, str(UPSTREAM_DIR / "tools"))
from ir_semantics import IRGraph, is_address_type, looks_like_address_expression, normalize_expression  # noqa: E402


COHORT = EXP_DIR / "config/cohort-v1.json"
OUTPUT_ROOT = EXP_DIR / "results/relation-index-v1"
INDEX_PATH = EXP_DIR / "results/relation-index-v1.json"
RUNTIME_ACTORS = ("msg.sender", "tx.origin", "_msgSender()", "msgSender()")
AFFECTED_WORDS = ("account", "from", "holder", "owner", "payer", "subject", "wallet")
ENFORCING = {"reverting_guard", "terminating_guard"}
SOURCE_REF_RE = re.compile(r"^(S\d+):L(\d+)(?:-L?(\d+))?$")
TOKEN_RE = re.compile(r"\b[A-Za-z_$][A-Za-z0-9_$]*(?:\(\))?")


def target_signature(target: str) -> str:
    return normalize_expression(str(target).rsplit(".", 1)[-1])


def source_line(source_ref: str) -> int:
    match = SOURCE_REF_RE.match(source_ref)
    return int(match.group(2)) if match else 0


def enforcing_checks(frame: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        record
        for record in frame["records"]
        if record.get("kind") == "CHECK" and record.get("enforcement") in ENFORCING
    ]


def record_ref(project_id: str, frame_id: str, record: dict[str, Any]) -> str:
    return stable_id(
        "record",
        project_id,
        frame_id,
        record.get("kind"),
        record.get("source_ref"),
        record.get("target"),
        record.get("statement"),
    )


def actor_in(text: str) -> str | None:
    for actor in RUNTIME_ACTORS:
        if actor in text:
            return actor
    return None


def authority_expressions(
    graph: IRGraph,
    frame: dict[str, Any],
    check: dict[str, Any],
    address_states: set[str],
) -> list[str]:
    condition = str(check.get("condition") or check.get("source_context") or "")
    same_source_calls = [
        record
        for record in frame["records"]
        if record.get("kind") == "CALL" and record.get("source_ref") == check.get("source_ref")
    ]
    candidates: set[str] = set()
    for call in same_source_calls:
        if "address" not in {normalize_expression(item) for item in call.get("return_type_candidates", [])}:
            continue
        target = str(call.get("target") or "")
        if any(normalize_expression(actor) in normalize_expression(target) for actor in RUNTIME_ACTORS):
            continue
        name = target.rsplit(".", 1)[-1]
        candidates.add(name)
    address_parameters = {
        str(parameter["name"])
        for parameter in frame.get("parameters", [])
        if parameter.get("name") and is_address_type(parameter.get("type"))
    }
    for token in TOKEN_RE.findall(condition):
        base = token[:-2] if token.endswith("()") else token
        normalized = normalize_expression(base)
        if any(normalized == normalize_expression(actor).removesuffix("()") for actor in RUNTIME_ACTORS):
            continue
        # Restrict producers to typed program values.  Revert messages commonly
        # contain words such as "caller" or "allowed"; names alone are not an
        # address binding and must not create an authority candidate.
        if base in address_states or base in address_parameters:
            candidates.add(token)
    return sorted(
        (item for item in candidates if actor_in(item) is None),
        key=lambda item: (normalize_expression(item), item),
    )


def controlled_continuation(
    graph: IRGraph,
    caller_frame: dict[str, Any],
    call_record: dict[str, Any],
    consumer_frames: Iterable[dict[str, Any]],
) -> tuple[list[str], list[dict[str, Any]]]:
    effect_refs: set[str] = set()
    refs: list[dict[str, Any]] = []
    relevant_checks: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for check in enforcing_checks(caller_frame):
        if check.get("source_ref") == call_record.get("source_ref"):
            relevant_checks.append((caller_frame, check))
    for frame in consumer_frames:
        for check in enforcing_checks(frame):
            relevant_checks.append((frame, check))
    for frame, check in relevant_checks:
        effect_refs.update(str(item) for item in check.get("controls", []))
        refs.append(graph.source_ref(check["source_ref"]))
    call_line = source_line(str(call_record.get("source_ref") or ""))
    for record in caller_frame["records"]:
        if source_line(str(record.get("source_ref") or "")) < call_line:
            continue
        if record.get("kind") == "WRITE" or (
            record.get("kind") == "CALL" and record.get("call_kind") in {"external", "low_level", "delegatecall"}
        ):
            effect_refs.add(record_ref(graph.project_id, caller_frame["id"], record))
            refs.append(graph.source_ref(record["source_ref"]))
    return sorted(effect_refs), dedupe_refs(refs)


def build_call_sites(graph: IRGraph) -> list[dict[str, Any]]:
    sites: list[dict[str, Any]] = []
    for frame in graph.ir["frames"]:
        known = {str(item["name"]) for item in frame.get("parameters", []) if is_address_type(item.get("type"))}
        for record in frame["records"]:
            if record.get("kind") != "CALL":
                continue
            target = str(record.get("target") or "unknown")
            consumer_ids: set[str] = set()
            for candidate in [target, *record.get("static_target_candidates", [])]:
                consumer_ids.update(graph.names.get(str(candidate), []))
            consumer_frames = [graph.frames[item] for item in sorted(consumer_ids)]
            effect_refs, continuation_refs = controlled_continuation(graph, frame, record, consumer_frames)
            for binding in record.get("bindings", []):
                expression = str(binding.get("source_expression") or binding.get("actual") or binding.get("principal_expression") or "").strip()
                formal = str(binding.get("formal") or f"arg{binding.get('position', '?')}")
                if not expression:
                    continue
                if not (
                    is_address_type(binding.get("formal_type"))
                    or looks_like_address_expression(formal, known)
                    or looks_like_address_expression(expression, known)
                ):
                    continue
                downstream_checks = [
                    check
                    for consumer in consumer_frames
                    for check in enforcing_checks(consumer)
                    if normalize_expression(formal) in normalize_expression(check.get("condition"))
                ]
                authorization_relevant = record.get("result_use") in {
                    "guard_condition", "branch_condition", "returned"
                } or bool(downstream_checks)
                refs = [graph.source_ref(record["source_ref"])]
                refs.extend(graph.source_ref(check["source_ref"]) for check in downstream_checks)
                sites.append({
                    "site_id": stable_id(
                        "call-site", graph.project_id, frame["id"], record.get("source_ref"),
                        target_signature(target), formal, binding.get("position"), expression,
                    ),
                    "caller_frame_ref": f"frame:{frame['id']}",
                    "caller_name": frame["name"],
                    "entrypoint_refs": [f"frame:{item}" for item in graph.reachable_entries(frame["id"])],
                    "target": target,
                    "consumer_signature": target_signature(target),
                    "formal": formal,
                    "position": int(binding.get("position", 0)),
                    "formal_type": str(binding.get("formal_type") or "unknown"),
                    "actual_expression": expression,
                    "normalized_actual": normalize_expression(expression),
                    "call_kind": str(record.get("call_kind") or "unknown"),
                    "result_use": str(record.get("result_use") or "unknown"),
                    "authorization_relevant": authorization_relevant,
                    "consumer_frame_refs": [f"frame:{item}" for item in sorted(consumer_ids)],
                    "controlled_effect_refs": effect_refs,
                    "continuation_source_refs": continuation_refs,
                    "source_refs": dedupe_refs(refs),
                })
    return sorted(sites, key=lambda row: row["site_id"])


def build_modifier_policies(graph: IRGraph) -> list[dict[str, Any]]:
    address_states = {
        str(state["name"])
        for state in graph.ir.get("states", [])
        if is_address_type(state.get("type"))
    }
    policies: list[dict[str, Any]] = []
    for modifier in graph.ir["frames"]:
        if modifier.get("function_kind") != "modifier":
            continue
        for frame_id in graph.forward_closure(modifier["id"], max_depth=4):
            frame = graph.frames[frame_id]
            for check in enforcing_checks(frame):
                condition = str(check.get("condition") or check.get("source_context") or "")
                actor = actor_in(condition)
                if actor is None:
                    continue
                for authority in authority_expressions(graph, frame, check, address_states):
                    policies.append({
                        "policy_id": stable_id(
                            "authority-policy", graph.project_id, modifier["id"], frame_id,
                            check.get("source_ref"), actor, authority,
                        ),
                        "modifier_frame_ref": f"frame:{modifier['id']}",
                        "modifier_name": modifier["name"],
                        "declaring_contract": modifier.get("contract"),
                        "check_frame_ref": f"frame:{frame_id}",
                        "actor_expression": actor,
                        "authority_expression": authority,
                        "condition": condition,
                        "source_refs": [graph.source_ref(check["source_ref"])],
                    })
    return sorted(policies, key=lambda row: row["policy_id"])


def continuation_from_entry(graph: IRGraph, entry: dict[str, Any]) -> tuple[list[str], list[dict[str, Any]]]:
    effect_refs: set[str] = set()
    refs: list[dict[str, Any]] = []
    for frame_id in graph.forward_closure(entry["id"], max_depth=4):
        frame = graph.frames[frame_id]
        for record in frame["records"]:
            if record.get("kind") == "WRITE" or (
                record.get("kind") == "CALL" and record.get("call_kind") in {"external", "low_level", "delegatecall"}
            ):
                effect_refs.add(record_ref(graph.project_id, frame_id, record))
                refs.append(graph.source_ref(record["source_ref"]))
    return sorted(effect_refs), dedupe_refs(refs)


def build_authority_applications(graph: IRGraph, policies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_modifier: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for policy in policies:
        by_modifier[policy["modifier_frame_ref"]].append(policy)
    applications: list[dict[str, Any]] = []
    for frame in graph.ir["frames"]:
        if not frame.get("external_entry") or not frame.get("modifiers"):
            continue
        observed = [
            policy
            for modifier in frame["modifiers"]
            for policy in by_modifier.get(f"frame:{modifier.get('function_ref')}", [])
        ]
        if not observed:
            continue
        alternatives = [
            policy
            for policy in policies
            if policy.get("declaring_contract") == frame.get("contract")
            and policy["modifier_frame_ref"] not in {item["modifier_frame_ref"] for item in observed}
        ]
        if not alternatives:
            continue
        effects, continuation_refs = continuation_from_entry(graph, frame)
        incoming_refs = [
            graph.source_ref(edge.source_ref)
            for edge in graph.reverse.get(frame["id"], [])
        ]
        applications.append({
            "application_id": stable_id("authority-application", graph.project_id, frame["id"]),
            "entry_frame_ref": f"frame:{frame['id']}",
            "entry_name": frame["name"],
            "effective_contract": frame.get("contract"),
            "reachable_entry_refs": [f"frame:{item}" for item in graph.reachable_entries(frame["id"])],
            "observed_policy_ids": sorted(item["policy_id"] for item in observed),
            "alternative_policy_ids": sorted(item["policy_id"] for item in alternatives),
            "controlled_effect_refs": effects,
            "call_trace_refs": dedupe_refs(incoming_refs),
            "continuation_source_refs": continuation_refs,
            "source_refs": [graph.source_ref(frame["source_ref"])],
        })
    return sorted(applications, key=lambda row: row["application_id"])


def preferred_state_subject(expressions: Iterable[str]) -> str | None:
    values = list(expressions)
    for preferred in ("_msgSender()", "msg.sender", "msgSender()", "tx.origin"):
        if preferred in values:
            return preferred
    return values[0] if values else None


def build_keyed_state_routes(
    graph: IRGraph,
    slot_index: dict[str, Any],
    call_sites: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    links_by_frame_state: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for link in slot_index["state_links"]:
        links_by_frame_state[(link["frame_ref"], link["state_expression"])].append(link)
    sites_by_frame: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for site in call_sites:
        sites_by_frame[site["caller_frame_ref"]].append(site)

    routes: list[dict[str, Any]] = []
    for (guard_frame_ref, state), links in links_by_frame_state.items():
        if {item["access_kind"] for item in links} != {"read", "write"}:
            continue
        guard_id = guard_frame_ref.removeprefix("frame:")
        guard_frame = graph.frames.get(guard_id)
        if guard_frame is None or not enforcing_checks(guard_frame):
            continue
        subject = preferred_state_subject(
            expression
            for link in links
            for expression in link.get("principal_expressions", [])
            if actor_in(expression)
        )
        if subject is None:
            continue
        consumer_refs = dedupe_refs([
            *[ref for link in links for ref in link["source_refs"]],
            *[graph.source_ref(check["source_ref"]) for check in enforcing_checks(guard_frame)],
        ])
        for entry in graph.ir["frames"]:
            if not entry.get("external_entry"):
                continue
            closure = set(graph.forward_closure(entry["id"], max_depth=6))
            if guard_id not in closure:
                continue
            entry_address_parameters = {
                normalize_expression(parameter["name"]): parameter["name"]
                for parameter in entry.get("parameters", [])
                if parameter.get("name") and is_address_type(parameter.get("type"))
            }
            if not entry_address_parameters:
                continue
            subject_sites = []
            for frame_id in closure:
                for site in sites_by_frame.get(f"frame:{frame_id}", []):
                    formal = normalize_expression(site["formal"])
                    actual = normalize_expression(site["actual_expression"])
                    if actual not in entry_address_parameters:
                        continue
                    if not any(word in formal for word in AFFECTED_WORDS):
                        continue
                    if normalize_expression(subject) == actual:
                        continue
                    subject_sites.append(site)
            if not subject_sites:
                continue
            routes.append({
                "route_id": stable_id("state-route", graph.project_id, entry["id"], guard_id, state),
                "entry_frame_ref": f"frame:{entry['id']}",
                "entry_name": entry["name"],
                "guard_frame_ref": guard_frame_ref,
                "guard_name": guard_frame["name"],
                "state_expression": state,
                "key_expression": subject,
                "subject_site_ids": sorted({site["site_id"] for site in subject_sites}),
                "controlled_effect_refs": sorted({ref for site in subject_sites for ref in site["controlled_effect_refs"]}),
                "consumer_source_refs": consumer_refs,
                "source_refs": dedupe_refs([
                    graph.source_ref(entry["source_ref"]),
                    *consumer_refs,
                    *[ref for site in subject_sites for ref in site["source_refs"]],
                ]),
            })
    return sorted(routes, key=lambda row: row["route_id"])


def build_project(
    ir: dict[str, Any],
    ir_row: dict[str, Any],
    slots: dict[str, Any],
    slot_artifact_sha256: str,
) -> dict[str, Any]:
    graph = IRGraph(ir, ir_row)
    call_sites = build_call_sites(graph)
    policies = build_modifier_policies(graph)
    applications = build_authority_applications(graph, policies)
    routes = build_keyed_state_routes(graph, slots, call_sites)
    return {
        "schema_version": "authorization-binding-relation-index-v1",
        "project_ref": graph.project_id,
        "upstream_ir_sha256": ir_row["ir"]["sha256"],
        "upstream_principal_slot_sha256": slot_artifact_sha256,
        "call_formal_sites": call_sites,
        "modifier_policies": policies,
        "authority_applications": applications,
        "keyed_state_routes": routes,
        "metrics": {
            "call_formal_sites": len(call_sites),
            "modifier_policies": len(policies),
            "authority_applications": len(applications),
            "keyed_state_routes": len(routes),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    cohort = load_json(COHORT)
    verify_binding(cohort["dataset_manifest"])
    for binding in cohort["upstream"].values():
        verify_binding(binding)
    ir_index = load_json(REPO_ROOT / cohort["upstream"]["ir_index"]["path"])
    slot_index = load_json(REPO_ROOT / cohort["upstream"]["principal_slot_index"]["path"])
    ir_rows = {row["project_id"]: row for row in ir_index["projects"]}
    slot_rows = {row["project_id"]: row for row in slot_index["projects"]}
    projects = [
        project
        for stage in cohort["stages"]
        for project in stage["added_projects"]
    ]
    output_rows = []
    for project in projects:
        project_id = project["project_id"]
        ir_row = ir_rows[project_id]
        slot_row = slot_rows[project_id]
        ir_path = REPO_ROOT / ir_row["ir"]["path"]
        slot_path = REPO_ROOT / slot_row["path"]
        if sha256_file(ir_path) != ir_row["ir"]["sha256"] or sha256_file(slot_path) != slot_row["sha256"]:
            raise RuntimeError(f"upstream project artifact changed: {project_id}")
        result = build_project(load_json(ir_path), ir_row, load_json(slot_path), slot_row["sha256"])
        output = OUTPUT_ROOT / f"{project_id}.json"
        write_json(output, result, check=args.check)
        output_rows.append({
            "project_id": project_id,
            "path": relative(output),
            "sha256": sha256_file(output),
            **result["metrics"],
        })
    index = {
        "schema_version": "authorization-binding-relation-index-bundle-v1",
        "cohort": {"path": relative(COHORT), "sha256": sha256_file(COHORT)},
        "projects": output_rows,
        "model_calls": 0,
    }
    write_json(INDEX_PATH, index, check=args.check)
    print(json.dumps({
        "projects": len(output_rows),
        "call_formal_sites": sum(row["call_formal_sites"] for row in output_rows),
        "authority_applications": sum(row["authority_applications"] for row in output_rows),
        "keyed_state_routes": sum(row["keyed_state_routes"] for row in output_rows),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
