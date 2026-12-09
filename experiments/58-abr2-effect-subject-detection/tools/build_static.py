#!/usr/bin/env python3
"""Build ABR-2 candidates without GT-guided source or relation selection."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable

from common58 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, verify_binding, write_json


EXP53_TOOLS = REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools"
EXP54_TOOLS = REPO_ROOT / "experiments/54-binding-replacement-detector/tools"
sys.path.insert(0, str(EXP53_TOOLS))
sys.path.insert(0, str(EXP54_TOOLS))

import build_relation_index as relation54  # noqa: E402
import detect_replacements as detect54  # noqa: E402
from ir_semantics import IRGraph, is_address_type, normalize_expression  # noqa: E402


COHORT = EXP_DIR / "config/cohort-v1.json"
RELATION_ROOT = EXP_DIR / "results/relation-index"
CANDIDATE_ROOT = EXP_DIR / "results/candidates"
INDEX_PATH = EXP_DIR / "results/static-index-v1.json"

ASSET_ACTIONS = {
    "burn", "claim", "distribute", "liquidate", "mint", "redeem", "refund",
    "release", "send", "supply", "sweep", "transfer", "withdraw",
}
BENEFICIARY_FORMALS = {
    "account", "beneficiary", "holder", "owner", "receiver", "recipient", "to",
}
ENTITLEMENT_ROLES = {
    "account", "beneficiary", "bidder", "borrower", "buyer", "depositor", "holder",
    "lender", "owner", "recipient", "seller", "staker", "treasury", "winner",
}
GENERIC_TOKENS = {
    "address", "amount", "asset", "data", "id", "ids", "index", "input", "item",
    "last", "old", "on", "params", "token", "tokens", "total", "value", "values", "vars",
}
UNTRUSTED_TOKENS = {"caller", "msgsender", "sender"}


def words(value: Any) -> set[str]:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(value or ""))
    return {item.lower() for item in re.findall(r"[A-Za-z][A-Za-z0-9]*", text)}


def expression_root(value: str) -> str | None:
    match = re.match(r"_?([A-Za-z][A-Za-z0-9_]*)\.", value.strip())
    return match.group(1) if match else None


def is_asset_subject_site(site: dict[str, Any]) -> bool:
    target_words = words(site["target"])
    formal_words = words(site["formal"])
    return bool(target_words & ASSET_ACTIONS) and bool(formal_words & BENEFICIARY_FORMALS)


def caller_parameter_names(frame: dict[str, Any]) -> set[str]:
    return {
        normalize_expression(item["name"])
        for item in frame.get("parameters", [])
        if item.get("name") and is_address_type(item.get("type"))
    }


def is_untrusted_effect_subject(site: dict[str, Any], graph: IRGraph) -> bool:
    expression = str(site["actual_expression"])
    normalized = normalize_expression(expression)
    if words(expression) & UNTRUSTED_TOKENS:
        return True
    frame_id = site["caller_frame_ref"].removeprefix("frame:")
    frame = graph.frames[frame_id]
    return normalized in caller_parameter_names(frame)


def frame_context(frame: dict[str, Any]) -> tuple[str, set[str]]:
    parts = [frame.get("name", ""), frame.get("contract", "")]
    for record in frame.get("records", []):
        parts.extend(
            str(record.get(key) or "")
            for key in ("statement", "target", "state", "condition", "source_context")
        )
    text = " ".join(parts)
    return normalize_expression(text), words(text)


def source_ref(graph: IRGraph, value: str) -> dict[str, Any]:
    return graph.source_ref(value)


def entitlement_alternatives(
    ir: dict[str, Any],
    slots: dict[str, Any],
    relation: dict[str, Any],
    graph: IRGraph,
) -> list[dict[str, Any]]:
    values: dict[str, dict[str, Any]] = {}

    def merge(
        expression: str,
        producer_ref: str,
        refs: Iterable[dict[str, Any]],
        producer_kind: str,
        frame_ref: str | None,
    ) -> None:
        normalized = normalize_expression(expression)
        if not normalized or words(expression).isdisjoint(ENTITLEMENT_ROLES):
            return
        row = values.setdefault(
            normalized,
            {
                "expression": expression,
                "normalized_expression": normalized,
                "producer_refs": set(),
                "producer_kinds": set(),
                "frame_refs": set(),
                "source_refs": {},
            },
        )
        row["producer_refs"].add(producer_ref)
        row["producer_kinds"].add(producer_kind)
        if frame_ref:
            row["frame_refs"].add(frame_ref)
        for ref in refs:
            key = (ref["source_id"], ref["start_line"], ref["end_line"], ref["sha256"])
            row["source_refs"][key] = ref

    for state in ir.get("states", []):
        if not is_address_type(state.get("type")):
            continue
        refs = [source_ref(graph, state["source_ref"])]
        documentation = state.get("documentation") or {}
        if documentation.get("source_ref"):
            refs.append(source_ref(graph, documentation["source_ref"]))
        merge(
            str(state["name"]),
            f"state:{state['id']}",
            refs,
            "typed_address_state",
            None,
        )

    # Stable object-qualified beneficiaries used by another asset effect are
    # source-derived entitlement candidates. Plain local variables and public
    # parameters are deliberately excluded from this producer class.
    for site in relation["call_formal_sites"]:
        expression = str(site["actual_expression"])
        if not is_asset_subject_site(site) or expression_root(expression) is None:
            continue
        if words(expression) & UNTRUSTED_TOKENS:
            continue
        merge(
            expression,
            site["site_id"],
            site["source_refs"],
            "neighbor_asset_beneficiary",
            site["caller_frame_ref"],
        )

    # Preserve state-field producer evidence even when the address type is
    # recovered only through a neighboring call binding (common for structs).
    for link in slots.get("state_links", []):
        normalized = normalize_expression(link["state_expression"])
        if normalized in values:
            merge(
                values[normalized]["expression"],
                link["link_id"],
                link["source_refs"],
                f"state_{link['access_kind']}",
                link["frame_ref"],
            )

    result = []
    for row in values.values():
        producer_refs = sorted(row.pop("producer_refs"))
        producer_kinds = sorted(row.pop("producer_kinds"))
        frame_refs = sorted(row.pop("frame_refs"))
        refs = sorted(
            row.pop("source_refs").values(),
            key=lambda ref: (ref["source_id"], ref["start_line"], ref["end_line"]),
        )
        result.append(
            {
                **row,
                "producer_ref": detect54.stable_id(
                    "entitlement-producer", graph.project_id, row["normalized_expression"], producer_refs
                ),
                "producer_refs": producer_refs,
                "producer_kinds": producer_kinds,
                "frame_refs": frame_refs,
                "source_refs": refs,
            }
        )
    return sorted(result, key=lambda row: row["producer_ref"])


def relationship_score(
    site: dict[str, Any],
    alternative: dict[str, Any],
    graph: IRGraph,
) -> tuple[int, list[str]]:
    frame_id = site["caller_frame_ref"].removeprefix("frame:")
    frame = graph.frames[frame_id]
    normalized_context, context_words = frame_context(frame)
    alternative_words = words(alternative["expression"])
    domain_words = alternative_words - ENTITLEMENT_ROLES - GENERIC_TOKENS
    overlap = sorted(domain_words & (context_words - GENERIC_TOKENS))
    root = expression_root(alternative["expression"])
    root_present = bool(root and normalize_expression(root) in normalized_context)
    same_contract = any(
        ref.removeprefix("frame:") in graph.frames
        and graph.frames[ref.removeprefix("frame:")].get("contract") == frame.get("contract")
        for ref in alternative["frame_refs"]
    ) or "typed_address_state" in alternative["producer_kinds"]

    signals = ["untrusted_effect_subject", "entitlement_role"]
    score = 4
    if overlap:
        score += min(3, len(overlap))
        signals.append("shared_domain:" + ",".join(overlap))
    if root_present:
        score += 2
        signals.append(f"shared_object_root:{root}")
    if "typed_address_state" in alternative["producer_kinds"]:
        score += 1
        signals.append("typed_address_state")
    if "neighbor_asset_beneficiary" in alternative["producer_kinds"]:
        score += 1
        signals.append("neighbor_asset_beneficiary")
    if same_contract:
        score += 1
        signals.append("same_contract_domain")
    if not overlap and not root_present:
        return 0, []
    signals.append("shared_domain")
    return score, sorted(set(signals))


def effect_subject_claims(
    project_id: str,
    ir: dict[str, Any],
    slots: dict[str, Any],
    relation: dict[str, Any],
    graph: IRGraph,
    min_score: int,
) -> list[dict[str, Any]]:
    alternatives = entitlement_alternatives(ir, slots, relation, graph)
    candidates: list[dict[str, Any]] = []
    for site in relation["call_formal_sites"]:
        if (
            not site["entrypoint_refs"]
            or not is_asset_subject_site(site)
            or not is_untrusted_effect_subject(site, graph)
        ):
            continue
        for alternative in alternatives:
            if site["normalized_actual"] == alternative["normalized_expression"]:
                continue
            score, signals = relationship_score(site, alternative, graph)
            if score < min_score:
                continue
            signals = sorted({*signals, "externally_reachable_entry"})
            consumer_refs = relation54.dedupe_refs([*site["source_refs"], *alternative["source_refs"]])
            consumer = {
                "consumer_ref": f"effect-subject:{site['site_id']}",
                "canonical_name": site["consumer_signature"],
                "slot": {
                    "kind": "effect_subject",
                    "name": site["formal"],
                    "position": site["position"],
                },
                "entrypoint_refs": site["entrypoint_refs"],
                "source_refs": consumer_refs,
            }
            continuation_refs = relation54.dedupe_refs(
                [*site["source_refs"], *site["continuation_source_refs"]]
            )
            claim = detect54.atomic_claim(
                project_id=project_id,
                query_id="effect_subject_entitlement_contrast",
                carrier_kind="effect_subject_entitlement",
                consumer=consumer,
                observed=detect54.binding(site["actual_expression"], site["site_id"], site["source_refs"]),
                competing=detect54.binding(
                    alternative["expression"], alternative["producer_ref"], alternative["source_refs"]
                ),
                continuation={
                    "statement": (
                        f"The selected subject is passed to beneficiary-like formal {site['formal']} "
                        f"of sensitive effect {site['target']}."
                    ),
                    "effect_refs": site["controlled_effect_refs"],
                    "source_refs": continuation_refs,
                },
                trace=[site["caller_frame_ref"], *site["consumer_frame_refs"]],
                source_refs=consumer_refs,
            )
            candidates.append(
                {
                    "claim": claim,
                    "candidate_score": score,
                    "candidate_signals": signals,
                    "observed_site_id": site["site_id"],
                    "alternative_producer_refs": alternative["producer_refs"],
                    "alternative_producer_kinds": alternative["producer_kinds"],
                }
            )
    return sorted(candidates, key=lambda row: (-row["candidate_score"], row["claim"]["claim_id"]))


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

        ir = load_json(ir_path)
        slots = load_json(slot_path)
        graph = IRGraph(ir, ir_row)
        relation = relation54.build_project(ir, ir_row, slots, slot_row["sha256"])
        relation_path = RELATION_ROOT / f"{project_id}.json"
        write_json(relation_path, relation, check=args.check)

        baseline_claims = [
            *detect54.call_formal_claims(project_id, relation),
            *detect54.authority_claims(project_id, relation),
            *detect54.state_key_claims(project_id, relation),
        ]
        candidates = effect_subject_claims(
            project_id,
            ir,
            slots,
            relation,
            graph,
            cohort["production_rule"]["effect_subject_min_score"],
        )
        candidate_path = CANDIDATE_ROOT / f"{project_id}.json"
        bundle = {
            "schema_version": "effect-subject-entitlement-candidate-bundle-v1",
            "project_id": project_id,
            "case_id": project["case_id"],
            "relation_index": {
                "path": relative(relation_path),
                "sha256": sha256_file(relation_path),
            },
            "candidates": candidates,
            "metrics": {
                "legacy_replacement_claim_count": len(baseline_claims),
                "effect_subject_candidate_count": len(candidates),
                "max_candidate_score": max((row["candidate_score"] for row in candidates), default=0),
            },
        }
        write_json(candidate_path, bundle, check=args.check)
        output_rows.append(
            {
                "case_id": project["case_id"],
                "project_id": project_id,
                "relation_index": {
                    "path": relative(relation_path),
                    "sha256": sha256_file(relation_path),
                },
                "candidate_bundle": {
                    "path": relative(candidate_path),
                    "sha256": sha256_file(candidate_path),
                },
                **bundle["metrics"],
            }
        )

    limit = cohort["production_rule"]["candidate_overflow_per_project"]
    index = {
        "schema_version": "abr2-static-index-v1",
        "cohort": {"path": relative(COHORT), "sha256": sha256_file(COHORT)},
        "projects": output_rows,
        "metrics": {
            "project_count": len(output_rows),
            "legacy_replacement_claim_count": sum(row["legacy_replacement_claim_count"] for row in output_rows),
            "effect_subject_candidate_count": sum(row["effect_subject_candidate_count"] for row in output_rows),
            "max_candidates_per_project": max((row["effect_subject_candidate_count"] for row in output_rows), default=0),
            "overflow": any(row["effect_subject_candidate_count"] > limit for row in output_rows),
            "model_calls": 0,
        },
    }
    write_json(INDEX_PATH, index, check=args.check)
    print(json.dumps(index["metrics"], indent=2))
    return 1 if index["metrics"]["overflow"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
