#!/usr/bin/env python3
"""Evidence query v1.2: add neutral role-alias and cross-entry sequence views."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import re
import sys
from typing import Any

from common50 import load_json
import query_evidence as base
import query_evidence_v1_1 as previous


TEMPORAL_MARKERS = (
    "block", "timestamp", "lastblock", "last_block", "nonce", "cooldown", "epoch", "delay",
    "already", "used", "executed", "reentrant", "same block", "sameblock",
)


def _role_aliases(result: dict[str, Any]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for binding in result.get("role_bindings", []):
        role = binding.get("formal_role_hint")
        actual = binding.get("root_actual")
        root = binding.get("root_frame_id")
        if role and actual and root:
            grouped[(root, actual)].append(binding)
    aliases = []
    for (root, actual), bindings in sorted(grouped.items()):
        roles = sorted({value["formal_role_hint"] for value in bindings})
        if len(roles) < 2:
            continue
        aliases.append({
            "root_frame_id": root,
            "root_actual": actual,
            "formal_roles": roles,
            "bindings": [
                {
                    "formal": value["formal"],
                    "formal_role_hint": value["formal_role_hint"],
                    "target": value["target"],
                    "source_ref": value["source_ref"],
                }
                for value in bindings
            ],
            "note": "One root expression is bound to distinct interface roles. This is a review target, not proof that the roles must denote different principals.",
        })
    return aliases


def _is_temporal(fact: dict[str, Any]) -> bool:
    text = " ".join(str(fact.get(key) or "") for key in ("statement", "state")).casefold()
    return any(marker in text for marker in TEMPORAL_MARKERS)


def _canonical_principal(value: str) -> str:
    result = value.strip()
    while result.startswith("(") and result.endswith(")"):
        result = result[1:-1].strip()
    return result


def _symbolic_sequences(result: dict[str, Any]) -> list[dict[str, Any]]:
    facts_by_root: dict[str, list[dict[str, Any]]] = defaultdict(list)
    root_names: dict[str, str] = {}
    for fact in result.get("facts", []):
        root = fact["root_frame_id"]
        facts_by_root[root].append(fact)
        if fact.get("path"):
            root_names[root] = fact["path"][0]

    candidates = []
    seen: set[tuple[Any, ...]] = set()
    roots = sorted(facts_by_root)
    for first_root in roots:
        first_guards = [
            value for value in facts_by_root[first_root]
            if value["kind"] == "CHECK" and value["root_principal_refs"] and _is_temporal(value)
        ]
        first_effects = [
            value for value in facts_by_root[first_root]
            if value["kind"] in {"WRITE", "EFFECT"} and value["root_principal_refs"]
        ]
        for guard in first_guards:
            for effect in first_effects:
                guard_principals = {_canonical_principal(value) for value in guard["root_principal_refs"]}
                effect_principals = {_canonical_principal(value) for value in effect["root_principal_refs"]}
                if guard_principals == effect_principals or "msg.sender" not in guard_principals:
                    continue
                affected = sorted(
                    value for value in effect_principals - guard_principals
                    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value)
                    and value not in {"msg", "sender", "this"}
                    and not value.startswith("TMP_")
                )
                if not affected:
                    continue
                for second_root in roots:
                    if second_root == first_root:
                        continue
                    second_guards = [
                        value for value in facts_by_root[second_root]
                        if value["kind"] == "CHECK"
                        and "msg.sender" in {_canonical_principal(item) for item in value["root_principal_refs"]}
                        and _is_temporal(value)
                    ]
                    second_effects = [
                        value for value in facts_by_root[second_root]
                        if value["kind"] in {"WRITE", "EFFECT"}
                        and "msg.sender" in {_canonical_principal(item) for item in value["root_principal_refs"]}
                    ]
                    if not second_guards or not second_effects:
                        continue
                    second_guard = second_guards[0]
                    second_effect = second_effects[0]
                    key = (
                        first_root, guard.get("source_ref"), effect.get("source_ref"), tuple(affected),
                        second_root, second_guard.get("source_ref"), second_effect.get("source_ref"),
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    subject = affected[0]
                    candidates.append({
                        "first_entry": root_names.get(first_root, first_root),
                        "first_guard_source_ref": guard.get("source_ref"),
                        "first_guard_principals": guard["root_principal_refs"],
                        "first_effect_source_ref": effect.get("source_ref"),
                        "first_effect_principals": effect["root_principal_refs"],
                        "second_entry": root_names.get(second_root, second_root),
                        "second_guard_source_ref": second_guard.get("source_ref"),
                        "second_guard_principals": second_guard["root_principal_refs"],
                        "second_effect_source_ref": second_effect.get("source_ref"),
                        "second_effect_principals": second_effect["root_principal_refs"],
                        "symbolic_witness": (
                            f"Choose first caller msg.sender != {subject}; bind the first effect's {subject} "
                            f"to the second call's msg.sender. The two temporal/repetition guards then consult distinct principal keys."
                        ),
                        "review_question": (
                            "Can both calls occur within the guarded time/block boundary, and does the first effect create "
                            "the state consumed by the second? This mechanical witness is not a vulnerability conclusion."
                        ),
                    })
                    if len(candidates) >= 100:
                        return candidates
    return candidates


def enhanced_principal_audit(ir: dict[str, Any], index: dict[str, Any], selectors: list[str], depth: int, include_candidates: bool, limit: int) -> dict[str, Any]:
    roots, resolutions = base._selectors(ir, selectors)
    pieces = [previous.principal_audit(ir, index, [root], depth, include_candidates, limit) for root in roots]
    if pieces:
        result = {
            **base.common_status("resolved", ceiling="source_confirmable"),
            "selector_resolution": resolutions,
            "depth": depth,
            "include_candidates": include_candidates,
            "facts": [value for piece in pieces for value in piece.get("facts", [])],
            "role_bindings": [value for piece in pieces for value in piece.get("role_bindings", [])],
            "principal_set_differences": [value for piece in pieces for value in piece.get("principal_set_differences", [])],
            "traversed_edges": [value for piece in pieces for value in piece.get("traversed_edges", [])],
            "page": {
                "returned": sum(piece.get("page", {}).get("returned", 0) for piece in pieces),
                "limit_per_root": limit,
                "roots": len(pieces),
                "truncated": any(piece.get("page", {}).get("truncated", False) for piece in pieces),
            },
        }
    else:
        result = {
            **base.common_status("unavailable", ceiling="requires_dependency_source"),
            "selector_resolution": resolutions,
            "depth": depth,
            "include_candidates": include_candidates,
            "facts": [],
            "role_bindings": [],
            "principal_set_differences": [],
            "traversed_edges": [],
            "page": {"returned": 0, "limit_per_root": limit, "roots": 0, "truncated": False},
        }
    result["role_aliases"] = _role_aliases(result)
    result["symbolic_sequences"] = _symbolic_sequences(result)
    result["note"] = (
        "This is a source-derived binding ledger. Principal differences, role aliases, and symbolic sequences are "
        "neutral review targets; none assigns expected authorization policy or proves a vulnerability."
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
    base.dump(enhanced_principal_audit(ir, index, args.selector, args.depth, args.include_candidates, args.limit))
    return 0


def main() -> int:
    if "principal-bindings" in sys.argv:
        return principal_main()
    return base.main()


if __name__ == "__main__":
    raise SystemExit(main())
