#!/usr/bin/env python3
"""Build ABR-3 ambient-origin candidates from frozen source-derived IR.

The production rule is intentionally relation based.  It does not inspect GT,
reports, function names, or fixed code.  A candidate is emitted when an
externally reachable route binds ``tx.origin`` to an address slot of an exact
contract-qualified internal consumer, that slot controls a state/effect, and a
caller-scoped neighboring route binds a different subject to the same slot.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from common59 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, verify_binding, write_json


EXP53_TOOLS = REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools"
EXP54_TOOLS = REPO_ROOT / "experiments/54-binding-replacement-detector/tools"
sys.path.insert(0, str(EXP53_TOOLS))
sys.path.insert(0, str(EXP54_TOOLS))

from ir_semantics import IRGraph, normalize_expression  # noqa: E402
import build_relation_index as relation54  # noqa: E402
import detect_replacements as detect54  # noqa: E402


COHORT = EXP_DIR / "config/cohort-v1.json"
RELATION_ROOT = EXP_DIR / "results/relation-index"
CANDIDATE_ROOT = EXP_DIR / "results/candidates"
INDEX_PATH = EXP_DIR / "results/static-index-v1.json"

ORIGIN = normalize_expression("tx.origin")
CALLER_SCOPED = {
    normalize_expression("msg.sender"),
    normalize_expression("_msgSender()"),
    normalize_expression("msgSender()"),
}
SENSITIVE_WRITE_WORDS = {
    "allowance", "approval", "balance", "balances", "collateral", "credit",
    "debt", "deposit", "liquidity", "owner", "position", "reserve", "share",
    "shares", "stake", "supply", "token", "unit", "units", "weight",
}


def exact_consumer_frames(site: dict[str, Any], graph: IRGraph) -> list[dict[str, Any]]:
    """Resolve only the exact contract-qualified target.

    IR v4 also records same-signature static candidates.  Those are useful for
    open-world dispatch, but joining them here would merge unrelated contracts
    that happen to expose the same ABI and would manufacture comparisons.
    """

    return [graph.frames[item] for item in sorted(graph.names.get(site["target"], []))]


def norm_set(values: list[str]) -> set[str]:
    return {normalize_expression(value) for value in values}


def exact_call_source_refs(site: dict[str, Any], graph: IRGraph) -> list[dict[str, Any]]:
    """Recover the declaring callsite only, excluding broad dispatch guards."""

    frame = graph.frames[site["caller_frame_ref"].removeprefix("frame:")]
    result: list[dict[str, Any]] = []
    for record in frame.get("records", []):
        if record.get("kind") != "CALL" or record.get("target") != site["target"]:
            continue
        for binding in record.get("bindings", []):
            expression = str(
                binding.get("source_expression")
                or binding.get("actual")
                or binding.get("principal_expression")
                or ""
            )
            if (
                int(binding.get("position", -1)) == site["position"]
                and normalize_expression(binding.get("formal")) == normalize_expression(site["formal"])
                and normalize_expression(expression) == site["normalized_actual"]
            ):
                result.append(graph.source_ref(record["source_ref"]))
    if not result:
        raise RuntimeError(f"cannot recover exact callsite evidence: {site['site_id']}")
    return relation54.dedupe_refs(result)


def controlled_effect_evidence(
    site: dict[str, Any], graph: IRGraph
) -> tuple[list[dict[str, Any]], list[str]]:
    formal = normalize_expression(site["formal"])
    refs: list[dict[str, Any]] = []
    descriptors: list[str] = []
    for current in exact_consumer_frames(site, graph):
        # Keep this proof local to the exact consumer.  Following the generic
        # call graph here can cross same-signature static candidates and merge
        # unrelated implementations.  Deeper propagation belongs in a future
        # explicit actual-to-formal dataflow lane.
        for record in current.get("records", []):
            principals = norm_set([str(item) for item in record.get("principal_refs", [])])
            statement = normalize_expression(record.get("statement", ""))
            uses_subject = formal in principals or formal in statement
            if not uses_subject:
                continue
            if record.get("kind") == "WRITE":
                target = str(record.get("target") or record.get("state") or "state")
                target_words = {
                    word.casefold() for word in target.replace("_", " ").replace(".", " ").split()
                }
                # A subject-keyed write is intrinsically authorization relevant.
                # The lexical signal is retained for auditability, not used as a
                # project/function-name whitelist.
                refs.append(graph.source_ref(record["source_ref"]))
                descriptors.append(
                    f"state_write:{current['name']}:{target}:"
                    f"lexical_sensitive={bool(target_words & SENSITIVE_WRITE_WORDS)}"
                )
            elif record.get("kind") == "CALL" and record.get("call_kind") in {
                "external", "low_level", "delegatecall"
            }:
                refs.append(graph.source_ref(record["source_ref"]))
                descriptors.append(f"external_effect:{current['name']}:{record.get('target')}")
    refs = relation54.dedupe_refs(refs)
    return refs, sorted(set(descriptors))


def has_origin_caller_equality_guard(site: dict[str, Any], graph: IRGraph) -> bool:
    frame = graph.frames[site["caller_frame_ref"].removeprefix("frame:")]
    for record in frame.get("records", []):
        if record.get("kind") != "CHECK" or record.get("enforcement") not in {
            "reverting_guard", "terminating_guard"
        }:
            continue
        condition = normalize_expression(record.get("condition") or record.get("source_context") or "")
        if ORIGIN in condition and any(actor in condition for actor in CALLER_SCOPED):
            return True
    return False


def call_context(site: dict[str, Any], sites: list[dict[str, Any]]) -> dict[int, str]:
    refs = {
        (item["source_id"], item["start_line"], item["end_line"])
        for item in site["source_refs"]
    }
    return {
        item["position"]: item["normalized_actual"]
        for item in sites
        if item["caller_frame_ref"] == site["caller_frame_ref"]
        and item["target"] == site["target"]
        and refs & {
            (ref["source_id"], ref["start_line"], ref["end_line"])
            for ref in item["source_refs"]
        }
    }


def peer_priority(
    observed: dict[str, Any], site: dict[str, Any], sites: list[dict[str, Any]], graph: IRGraph
) -> tuple[int, int, int, str]:
    actual = site["normalized_actual"]
    observed_context = call_context(observed, sites)
    peer_context = call_context(site, sites)
    matching_other_slots = sum(
        peer_context.get(position) == expression
        for position, expression in observed_context.items()
        if position != observed["position"] and position in peer_context
    )
    frame = graph.frames[site["caller_frame_ref"].removeprefix("frame:")]
    direct_external_entry = int(bool(frame.get("external_entry")))
    if actual in CALLER_SCOPED:
        return (0, -matching_other_slots, -direct_external_entry, site["site_id"])
    parameter_names = {
        normalize_expression(item.get("name"))
        for item in frame.get("parameters", [])
        if item.get("name")
    }
    if actual in parameter_names:
        # Explicit address parameters are weaker policy neighbors than direct
        # caller bindings.  Keep them as supporting evidence; task judgment can
        # verify allowance/delegation from the full source.
        return (1, -matching_other_slots, -direct_external_entry, site["site_id"])
    return (2, -matching_other_slots, -direct_external_entry, site["site_id"])


def same_exact_slot(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return (
        left["target"] == right["target"]
        and normalize_expression(left["formal"]) == normalize_expression(right["formal"])
        and left["position"] == right["position"]
    )


def ambient_origin_claims(
    project_id: str,
    relation: dict[str, Any],
    graph: IRGraph,
) -> list[dict[str, Any]]:
    sites = relation["call_formal_sites"]
    candidates: list[dict[str, Any]] = []
    for observed in sites:
        if (
            observed["normalized_actual"] != ORIGIN
            or observed["call_kind"] != "internal"
            or not observed["entrypoint_refs"]
            or "." not in observed["target"]
        ):
            continue
        effect_refs, effect_descriptors = controlled_effect_evidence(observed, graph)
        if not effect_refs:
            continue
        peers = [
            item for item in sites
            if item["site_id"] != observed["site_id"]
            and same_exact_slot(observed, item)
            and item["normalized_actual"] != ORIGIN
            and item["entrypoint_refs"]
        ]
        caller_peers = [item for item in peers if item["normalized_actual"] in CALLER_SCOPED]
        if not caller_peers:
            continue
        peers.sort(key=lambda item: peer_priority(observed, item, sites, graph))
        competing = peers[0]
        observed_refs = exact_call_source_refs(observed, graph)
        competing_refs = exact_call_source_refs(competing, graph)
        source_refs = relation54.dedupe_refs([
            *observed_refs,
            *competing_refs,
            *effect_refs,
        ])
        consumer = {
            "consumer_ref": (
                f"ambient-origin:{observed['target']}:"
                f"{normalize_expression(observed['formal'])}:{observed['position']}"
            ),
            "canonical_name": observed["consumer_signature"],
            "slot": {
                "kind": "formal",
                "name": observed["formal"],
                "position": observed["position"],
            },
            "entrypoint_refs": sorted(set(observed["entrypoint_refs"])),
            "source_refs": source_refs,
        }
        exact_frames = [f"frame:{item['id']}" for item in exact_consumer_frames(observed, graph)]
        claim = detect54.atomic_claim(
            project_id=project_id,
            query_id="ambient_origin_effect_subject_contrast",
            carrier_kind="ambient_origin_effect_subject",
            consumer=consumer,
            observed=detect54.binding(
                observed["actual_expression"], observed["site_id"], observed_refs
            ),
            competing=detect54.binding(
                competing["actual_expression"], competing["site_id"], competing_refs
            ),
            continuation={
                "statement": (
                    f"The selected address slot {observed['formal']} controls a subject-keyed "
                    "state transition or external effect in the exact internal consumer."
                ),
                "effect_refs": sorted(set(observed["controlled_effect_refs"])),
                "source_refs": effect_refs,
            },
            trace=[observed["caller_frame_ref"], *exact_frames],
            source_refs=source_refs,
        )
        candidates.append({
            "claim": claim,
            "candidate_score": 8 + int(not has_origin_caller_equality_guard(observed, graph)),
            "candidate_signals": [
                "ambient_origin_bound_to_address_slot",
                "externally_reachable_entry",
                "same_concrete_consumer_slot_has_caller_scoped_neighbor",
                "slot_controls_sensitive_effect",
                *([] if has_origin_caller_equality_guard(observed, graph) else ["no_local_origin_caller_equality_guard"]),
            ],
            "observed_site_id": observed["site_id"],
            "observed_caller_frame_ref": observed["caller_frame_ref"],
            "exact_consumer_target": observed["target"],
            "selected_competing_site_id": competing["site_id"],
            "neighbor_bindings": [
                {
                    "site_id": item["site_id"],
                    "caller_frame_ref": item["caller_frame_ref"],
                    "actual_expression": item["actual_expression"],
                    "source_refs": exact_call_source_refs(item, graph),
                }
                for item in peers
            ],
            "controlled_effect_source_refs": effect_refs,
            "controlled_effect_descriptors": effect_descriptors,
            "origin_caller_equality_guard": has_origin_caller_equality_guard(observed, graph),
        })
    return sorted(candidates, key=lambda row: row["claim"]["claim_id"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    cohort = load_json(COHORT)
    verify_binding(cohort["dataset_manifest"])
    verify_binding(cohort["roadmap"])
    upstream_paths = {name: verify_binding(value) for name, value in cohort["upstream"].items()}
    ir_index = load_json(upstream_paths["ir_index"])
    slot_index = load_json(upstream_paths["principal_slot_index"])
    catalog_index = load_json(upstream_paths["catalog_index"])
    ir_rows = {row["project_id"]: row for row in ir_index["projects"]}
    slot_rows = {row["project_id"]: row for row in slot_index["projects"]}
    catalog_rows = {row["project_id"]: row for row in catalog_index["projects"]}

    output_rows = []
    for project in cohort["projects"]:
        project_id = project["project_id"]
        ir_row = ir_rows[project_id]
        slot_row = slot_rows[project_id]
        catalog_row = catalog_rows[project_id]
        ir_path = REPO_ROOT / ir_row["ir"]["path"]
        slot_path = REPO_ROOT / slot_row["path"]
        catalog_path = REPO_ROOT / catalog_row["path"]
        if sha256_file(ir_path) != ir_row["ir"]["sha256"]:
            raise RuntimeError(f"IR hash mismatch: {project_id}")
        if sha256_file(slot_path) != slot_row["sha256"]:
            raise RuntimeError(f"slot hash mismatch: {project_id}")
        if sha256_file(catalog_path) != catalog_row["sha256"]:
            raise RuntimeError(f"catalog hash mismatch: {project_id}")
        if sha256_file(REPO_ROOT / project["source"]["path"]) != project["source"]["sha256"]:
            raise RuntimeError(f"registered source hash mismatch: {project_id}")

        ir = load_json(ir_path)
        graph = IRGraph(ir, ir_row)
        relation = relation54.build_project(ir, ir_row, load_json(slot_path), slot_row["sha256"])
        relation_path = RELATION_ROOT / f"{project_id}.json"
        write_json(relation_path, relation, check=args.check)

        baseline_claims = [
            *detect54.call_formal_claims(project_id, relation),
            *detect54.authority_claims(project_id, relation),
            *detect54.state_key_claims(project_id, relation),
        ]
        candidates = ambient_origin_claims(project_id, relation, graph)
        candidate_path = CANDIDATE_ROOT / f"{project_id}.json"
        bundle = {
            "schema_version": "ambient-origin-candidate-bundle-v1",
            "project_id": project_id,
            "representative_case_id": project["representative_case_id"],
            "registered_record_case_ids": project["registered_record_case_ids"],
            "relation_index": {"path": relative(relation_path), "sha256": sha256_file(relation_path)},
            "candidates": candidates,
            "metrics": {
                "legacy_replacement_claim_count": len(baseline_claims),
                "ambient_origin_candidate_count": len(candidates),
                "max_candidate_score": max((item["candidate_score"] for item in candidates), default=0),
            },
        }
        write_json(candidate_path, bundle, check=args.check)
        output_rows.append({
            "project_id": project_id,
            "representative_case_id": project["representative_case_id"],
            "registered_record_case_ids": project["registered_record_case_ids"],
            "relation_index": {"path": relative(relation_path), "sha256": sha256_file(relation_path)},
            "candidate_bundle": {"path": relative(candidate_path), "sha256": sha256_file(candidate_path)},
            **bundle["metrics"],
        })

    limit = cohort["production_rule"]["candidate_overflow_per_project"]
    index = {
        "schema_version": "abr3-static-index-v1",
        "cohort": {"path": relative(COHORT), "sha256": sha256_file(COHORT)},
        "projects": output_rows,
        "metrics": {
            "project_count": len(output_rows),
            "legacy_replacement_claim_count": sum(item["legacy_replacement_claim_count"] for item in output_rows),
            "ambient_origin_candidate_count": sum(item["ambient_origin_candidate_count"] for item in output_rows),
            "max_candidates_per_project": max((item["ambient_origin_candidate_count"] for item in output_rows), default=0),
            "overflow": any(item["ambient_origin_candidate_count"] > limit for item in output_rows),
            "model_calls": 0,
        },
    }
    write_json(INDEX_PATH, index, check=args.check)
    print(json.dumps(index["metrics"], ensure_ascii=False, indent=2))
    return 1 if index["metrics"]["overflow"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
