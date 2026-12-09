#!/usr/bin/env python3
"""Evidence query v1.3: close shared-state sequences and separable role aliases."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import sys
from typing import Any

from common50 import load_json
import query_evidence as base
import query_evidence_v1_2 as previous


INTERNAL_ANALYSIS_LIMIT = 500


def _source_refs(values: list[dict[str, Any]]) -> list[str]:
    return sorted({str(value["source_ref"]) for value in values if value.get("source_ref")})


def _augment_role_aliases(result: dict[str, Any]) -> None:
    facts_by_root: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fact in result.get("facts", []):
        facts_by_root[fact["root_frame_id"]].append(fact)
    for alias in result.get("role_aliases", []):
        alias["role_separation_witness"] = None
        alias["supporting_source_refs"] = []
        if not {"owner", "spender"}.issubset(set(alias.get("formal_roles", []))):
            continue
        support = [
            fact for fact in facts_by_root.get(alias["root_frame_id"], [])
            if "spender" in str(fact.get("statement") or "").casefold()
            and "owner" in str(fact.get("statement") or "").casefold()
            and "approved" in str(fact.get("statement") or "").casefold()
        ]
        alias["supporting_source_refs"] = _source_refs(support)
        if support:
            alias["role_separation_witness"] = (
                f"Choose {alias['root_actual']} as an approved spender distinct from the asset owner for the "
                "spender-role check; then review the later call where that same expression is supplied to an "
                "owner-role formal. The source permits the two roles to denote different principals."
            )


def _augment_sequences(result: dict[str, Any]) -> None:
    facts_by_entry: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fact in result.get("facts", []):
        if fact.get("path"):
            facts_by_entry[fact["path"][0]].append(fact)
    for sequence in result.get("symbolic_sequences", []):
        first_writes = [
            value for value in facts_by_entry.get(sequence["first_entry"], [])
            if value.get("kind") == "WRITE" and value.get("state")
        ]
        second_writes = [
            value for value in facts_by_entry.get(sequence["second_entry"], [])
            if value.get("kind") == "WRITE" and value.get("state")
        ]
        first_by_state: dict[str, list[dict[str, Any]]] = defaultdict(list)
        second_by_state: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for value in first_writes:
            first_by_state[str(value["state"])].append(value)
        for value in second_writes:
            second_by_state[str(value["state"])].append(value)
        shared = []
        for state in sorted(set(first_by_state) & set(second_by_state)):
            shared.append({
                "state": state,
                "first_source_refs": _source_refs(first_by_state[state]),
                "second_source_refs": _source_refs(second_by_state[state]),
            })
        sequence["shared_state_writes"] = shared
        sequence["effect_closure_review"] = (
            "For each shared state, inspect the common writer's branch conditions and update order under the "
            "symbolic same-boundary sequence. Determine whether the two writes commute or leave a stale snapshot."
            if shared else
            "No shared source-resolved state write was recovered; determine whether an external or missing effect links the calls."
        )


def closed_principal_audit(ir: dict[str, Any], index: dict[str, Any], selectors: list[str], depth: int, include_candidates: bool, limit: int) -> dict[str, Any]:
    analysis_limit = max(limit, INTERNAL_ANALYSIS_LIMIT)
    result = previous.enhanced_principal_audit(ir, index, selectors, depth, include_candidates, analysis_limit)
    _augment_role_aliases(result)
    _augment_sequences(result)
    analysis_counts = {
        "facts": len(result.get("facts", [])),
        "role_bindings": len(result.get("role_bindings", [])),
        "principal_set_differences": len(result.get("principal_set_differences", [])),
        "traversed_edges": len(result.get("traversed_edges", [])),
    }
    result["facts"] = result.get("facts", [])[:limit]
    result["role_bindings"] = result.get("role_bindings", [])[:max(limit, 100)]
    result["principal_set_differences"] = result.get("principal_set_differences", [])[:100]
    result["traversed_edges"] = result.get("traversed_edges", [])[:max(limit, 100)]
    result["page"] = {
        "returned_facts": len(result["facts"]),
        "requested_limit": limit,
        "internal_analysis_limit_per_root": analysis_limit,
        "analysis_counts": analysis_counts,
        "display_truncated": analysis_counts["facts"] > len(result["facts"]),
        "analysis_truncated": bool(result.get("page", {}).get("truncated", False)),
    }
    result["note"] = (
        "Role-separation witnesses, principal differences, symbolic sequences, and shared-state closures are "
        "source-derived review targets. They neither assign expected policy nor prove a vulnerability."
    )
    return result


def principal_main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ir", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--sources-root", type=Path, required=True)
    parser.add_argument("principal-bindings")
    parser.add_argument("--selector", action="append", required=True)
    parser.add_argument("--depth", type=int, default=4)
    parser.add_argument("--include-candidates", action="store_true")
    parser.add_argument("--limit", type=int, default=500)
    args = parser.parse_args()
    if not 0 <= args.depth <= 12:
        raise ValueError("depth must be within 0..12")
    if not 1 <= args.limit <= 1000:
        raise ValueError("limit must be within 1..1000")
    ir = load_json(args.ir)
    index = load_json(args.index)
    if ir.get("schema_version") != "authorization-program-ir-v4":
        raise ValueError("unexpected IR schema")
    if index.get("schema_version") != "authorization-evidence-index-v1":
        raise ValueError("unexpected evidence index schema")
    base.dump(closed_principal_audit(ir, index, args.selector, args.depth, args.include_candidates, args.limit))
    return 0


def main() -> int:
    if "principal-bindings" in sys.argv:
        return principal_main()
    return base.main()


if __name__ == "__main__":
    raise SystemExit(main())
