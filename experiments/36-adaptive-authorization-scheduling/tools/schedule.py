#!/usr/bin/env python3
"""Build GT-neutral adaptive authorization candidate schedules."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
import re
from typing import Any, Iterable

from common36 import (
    EXP_DIR,
    REPO_ROOT,
    load_json,
    load_module,
    rel,
    repo_path,
    sha256_file,
    verify,
    write_json,
)


DEFAULT_CONFIG = EXP_DIR / "config/scheduler-development-v1.json"
HANDOFF_MODULE = REPO_ROOT / "experiments/26-static-to-llm-handoff/tools/handoff.py"


def load_config(path: Path) -> dict[str, Any]:
    config = load_json(path)
    if config["status"] not in {"development_before_freeze", "frozen_before_full_run"}:
        raise RuntimeError(f"unsupported scheduler status: {config['status']}")
    for key in ("dataset_manifest", "handoff_config", "candidate_run", "sample_registry"):
        verify(config["bindings"][key])
    for binding in config["bindings"].get("development_selection", []):
        verify(binding)
    if config.get("model_calls") != 0:
        raise RuntimeError("experiment 36 scheduler must remain zero-model")
    return config


def development_sample_ids(config: dict[str, Any]) -> set[str]:
    output: set[str] = set()
    for binding in config["bindings"].get("development_selection", []):
        selection = load_json(repo_path(binding["path"]))
        output.update(row["sample_id"] for row in selection["cases"])
    return output


def _item(category: str, value: str) -> str:
    return f"{category}|{value}"


def _category(item: str) -> str:
    return item.split("|", 1)[0]


def _literal_class(expression: str) -> str | None:
    compact = re.sub(r"\s+", "", expression).lower()
    if compact in {"true", "false"}:
        return f"bool:{compact}"
    if compact in {"0", "0x0", "address(0)"}:
        return "zero"
    if re.fullmatch(r"(?:0x[0-9a-f]+|[0-9]+)", compact):
        return "numeric"
    if compact.startswith("type(") and compact.endswith(".max"):
        return "type_max"
    return None


def _binding_class(
    binding: dict[str, Any],
    *,
    parameter_refs: set[str],
    state_refs: set[str],
) -> str:
    expression = str(binding.get("actual_expression") or "")
    lowered = expression.lower()
    if any(token in lowered for token in ("msg.sender", "_msgsender", "tx.origin", "caller()")):
        return "caller"
    literal = _literal_class(expression)
    if literal:
        return f"constant:{literal}"
    refs = set(binding.get("actual_variable_refs") or [])
    if refs & parameter_refs:
        return "entry_parameter"
    if refs & state_refs:
        return "state_value"
    return "derived_or_local"


def _caller_guard(guard: dict[str, Any]) -> bool:
    expression = str(guard.get("expression") or "").lower()
    return any(token in expression for token in ("msg.sender", "_msgsender", "tx.origin", "caller()"))


def candidate_features(
    handoff: Any,
    ctx: Any,
    candidate: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    functions = [ctx.functions[ref] for ref in candidate["function_refs"] if ref in ctx.functions]
    target_functions = [item for item in functions if item.get("target_scope") == "target"]
    function_kind = candidate.get("function_kind")

    direct_calls: list[dict[str, Any]] = []
    direct_call_relations: list[dict[str, Any]] = []
    guards: list[dict[str, Any]] = []
    lifecycle: list[dict[str, Any]] = []
    state_reads: set[str] = set()
    state_writes: set[str] = set()
    parameter_refs: set[str] = set()
    unresolved: set[str] = set(candidate.get("uncertainty", {}).get("direct_unresolved_refs", []))
    for function in functions:
        direct_calls.extend(
            ctx.calls[ref] for ref in function.get("call_edge_refs", []) if ref in ctx.calls
        )
        guards.extend(ctx.guards_by_function.get(function["id"], []))
        lifecycle.extend(ctx.lifecycle_by_function.get(function["id"], []))
        state_reads.update(function.get("state_read_refs", []))
        state_writes.update(function.get("state_write_refs", []))
        parameter_refs.update(
            item["variable_ref"]
            for item in function.get("parameters", [])
            if item.get("variable_ref")
        )
        unresolved.update(function.get("unresolved_refs", []))

    effects = handoff.entry_effects(ctx, candidate["entry_ref"])
    sensitive = set(config["eligibility"]["sensitive_effect_kinds"])
    sensitive_effects = [item for item in effects if item.get("kind") in sensitive]
    state_refs = set(ctx.state_by_variable)

    items: set[str] = set()
    contract = str(candidate.get("contract") or "<unknown>")
    items.add(_item("contract", contract))

    lanes = set(candidate.get("soft_lane_memberships") or [])
    for lane in sorted(lanes):
        items.add(_item("soft_lane", lane))
    if "explicit_caller_policy" in lanes:
        guard_profile = "explicit"
    elif "missing_caller_constraint" in lanes:
        guard_profile = "missing"
    else:
        guard_profile = "unclassified"
    items.add(_item("guard_profile", f"{contract}:{guard_profile}"))

    for effect in sensitive_effects:
        kind = str(effect.get("kind") or "unknown")
        items.add(_item("contract_effect", f"{contract}:{kind}"))
        protected = effect.get("protected_object") or {}
        object_ref = protected.get("object_ref")
        if object_ref:
            items.add(_item("protected_object", str(object_ref)))
        if kind in {"external_call", "low_level_call", "delegate_call", "contract_creation", "selfdestruct"}:
            items.add(_item("boundary", f"{contract}:{kind}"))

    for ref in sorted(state_writes):
        items.add(_item("state_write", ref))
    for ref in sorted(state_reads):
        items.add(_item("state_read", ref))

    for guard in guards:
        caller = "caller" if _caller_guard(guard) else "noncaller"
        items.add(_item("guard_profile", f"{contract}:{guard.get('kind', 'unknown')}:{caller}"))
        for ref in guard.get("variable_refs", []):
            if ref in state_refs:
                items.add(_item("guard_state", ref))

    for call in direct_calls:
        target = call.get("target_function_ref") or call.get("target_signature") or call.get("unresolved_ref")
        if target:
            items.add(_item("direct_call_target", f"{call.get('kind', 'unknown')}:{target}"))
        kind = str(call.get("kind") or "unknown")
        if kind in {"external", "high_level", "low_level", "delegatecall", "delegate_call", "staticcall", "call"}:
            items.add(_item("boundary", f"{contract}:call:{kind}"))
        relation_bindings: dict[str, str] = {}
        for binding in call.get("argument_bindings", []):
            binding_class = _binding_class(
                binding,
                parameter_refs=parameter_refs,
                state_refs=state_refs,
            )
            relation_bindings[str(binding.get("position", -1))] = binding_class
            target_key = call.get("target_function_ref") or call.get("target_signature") or "unresolved"
            items.add(
                _item(
                    "direct_call_binding",
                    f"{target_key}:{binding.get('position', -1)}:{binding_class}",
                )
            )
            if binding_class.startswith("constant:"):
                items.add(
                    _item(
                        "constant_call_binding",
                        f"{target_key}:{binding.get('position', -1)}:{binding_class}",
                    )
                )
        if target:
            direct_call_relations.append(
                {
                    "target": str(target),
                    "kind": kind,
                    "binding_classes": dict(sorted(relation_bindings.items())),
                }
            )

    if lifecycle or function_kind == "constructor":
        items.add(_item("lifecycle", contract))
    if unresolved:
        items.add(_item("unresolved", contract))

    has_sensitive_effect = bool(sensitive_effects)
    has_explicit_policy = "explicit_caller_policy" in lanes
    has_lifecycle = bool(lifecycle)
    has_guarded_relation = bool(guards) and bool(
        direct_calls or state_reads or state_writes
    )
    has_unresolved_mutating = bool(unresolved) and bool(
        lanes & {"mutating_wrapper", "dangerous_external_boundary", "direct_state_change"}
    )
    eligible = bool(functions)
    if config["eligibility"]["require_target_scope"]:
        eligible = eligible and bool(target_functions)
    if config["eligibility"]["exclude_constructors_as_primary_candidates"] and function_kind == "constructor":
        eligible = False
    eligible = eligible and (
        has_sensitive_effect
        or (config["eligibility"]["allow_explicit_caller_policy_without_effect"] and has_explicit_policy)
        or (config["eligibility"]["allow_lifecycle_without_effect"] and has_lifecycle)
        or (
            config["eligibility"].get(
                "allow_guarded_relation_without_effect", False
            )
            and has_guarded_relation
        )
        or (config["eligibility"]["allow_unresolved_mutating_boundary"] and has_unresolved_mutating)
    )

    cost_model = config["cost_model"]
    estimated_cost = (
        int(cost_model["base_bytes"])
        + int(candidate.get("source_ref", {}).get("length", 0))
        + int(cost_model["per_direct_call_bytes"]) * len(direct_calls)
        + int(cost_model["per_effect_object_bytes"])
        * len({item for item in items if _category(item) == "protected_object"})
        + int(cost_model["per_guard_bytes"]) * len(guards)
        + int(cost_model["per_state_relation_bytes"]) * (len(state_reads) + len(state_writes))
    )

    return {
        "candidate_id": candidate["candidate_id"],
        "entry_ref": candidate["entry_ref"],
        "function_refs": candidate["function_refs"],
        "canonical_name": candidate["canonical_name"],
        "contract": contract,
        "guard_class": guard_profile,
        "signature": candidate.get("signature"),
        "canonical_implementation_ref": candidate.get("canonical_implementation_ref"),
        "direct_call_relations": sorted(
            direct_call_relations,
            key=lambda item: (
                item["target"],
                item["kind"],
                tuple(item["binding_classes"].items()),
            ),
        ),
        "rank": candidate.get("rank"),
        "soft_rank": candidate.get("soft_rank"),
        "soft_score": candidate.get("soft_score"),
        "source_length": int(candidate.get("source_ref", {}).get("length", 0)),
        "eligible": eligible,
        "items": sorted(items),
        "estimated_cost_bytes": max(1, estimated_cost),
        "summary": {
            "direct_calls": len(direct_calls),
            "guards": len(guards),
            "state_reads": len(state_reads),
            "state_writes": len(state_writes),
            "sensitive_effects": len(sensitive_effects),
            "protected_objects": len(
                {item for item in items if _category(item) == "protected_object"}
            ),
            "unresolved": len(unresolved),
        },
    }


def _weighted_items(
    features: list[dict[str, Any]], config: dict[str, Any]
) -> tuple[dict[str, float], Counter[str]]:
    eligible = [item for item in features if item["eligible"]]
    frequencies: Counter[str] = Counter(
        key for candidate in eligible for key in set(candidate["items"])
    )
    n = max(1, len(eligible))
    strength = float(config["objective"]["inverse_frequency_strength"])
    base_weights = config["coverage_weights"]
    weights: dict[str, float] = {}
    for key, frequency in frequencies.items():
        category = _category(key)
        base = float(base_weights.get(category, 0.0))
        idf = 1.0 + strength * math.log((n + 1.0) / (frequency + 1.0))
        weights[key] = max(0.0, base * idf)
    return weights, frequencies


def _adaptive_cap(
    eligible_count: int,
    domain_count: int,
    config: dict[str, Any],
) -> int:
    budget = config["budget"]
    floor = max(
        int(budget["minimum_candidates"]),
        int(budget.get("priority_prefix_candidates", 0)),
    )
    raw = (
        floor
        + float(budget["entry_count_sqrt_factor"]) * math.sqrt(max(0, eligible_count))
        + float(budget["domain_count_sqrt_factor"]) * math.sqrt(max(0, domain_count))
    )
    return min(
        eligible_count,
        int(budget["absolute_maximum_candidates"]),
        max(floor, math.ceil(raw)),
    )


def _rank_key(candidate: dict[str, Any]) -> tuple[int, str]:
    return (int(candidate.get("rank") or 10**9), candidate["candidate_id"])


def _contrast_seed_budget(eligible_count: int, config: dict[str, Any]) -> int:
    budget = config["budget"]
    raw = math.ceil(
        float(budget.get("contrast_seed_sqrt_factor", 0.0))
        * math.sqrt(max(0, eligible_count))
    )
    return min(
        eligible_count,
        int(budget.get("absolute_maximum_contrast_seed_candidates", 0)),
        raw,
    )


def schedule_project(
    *,
    sample_id: str,
    case_id: str,
    features: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any]:
    eligible = [item for item in features if item["eligible"]]
    callable_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    implementation_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    downstream_groups: dict[
        tuple[str, str], dict[str, dict[str, Any]]
    ] = defaultdict(dict)
    contrast_groups: list[dict[str, Any]] = []
    for candidate in eligible:
        short_name = candidate["canonical_name"].split(".")[-1].split("(", 1)[0]
        callable_groups[(candidate["contract"], short_name)].append(candidate)
        implementation_groups[candidate["canonical_name"]].append(candidate)
        for relation in candidate["direct_call_relations"]:
            group = downstream_groups[(candidate["contract"], relation["target"])]
            row = group.setdefault(
                candidate["candidate_id"],
                {"candidate": candidate, "position_classes": defaultdict(set)},
            )
            for position, binding_class in relation["binding_classes"].items():
                row["position_classes"][position].add(binding_class)
    for (contract, short_name), candidates in callable_groups.items():
        signatures = {candidate.get("signature") for candidate in candidates}
        if len(signatures) > 1:
            for candidate in candidates:
                candidate["items"].append(
                    _item(
                        "callable_variant",
                        f"{contract}:{short_name}:{candidate.get('signature')}:{candidate.get('canonical_implementation_ref')}",
                    )
                )
                candidate["items"] = sorted(set(candidate["items"]))
    for canonical_name, candidates in implementation_groups.items():
        implementations = {
            candidate.get("canonical_implementation_ref") for candidate in candidates
        }
        if len(implementations) > 1:
            for candidate in candidates:
                candidate["items"].append(
                    _item(
                        "implementation_variant",
                        f"{canonical_name}:{candidate.get('canonical_implementation_ref')}",
                    )
                )
                candidate["items"] = sorted(set(candidate["items"]))
        guard_classes = {candidate["guard_class"] for candidate in candidates}
        if len(guard_classes) > 1:
            for candidate in candidates:
                candidate["items"].append(
                    _item(
                        "guard_contrast",
                        f"implementation:{canonical_name}:{candidate['guard_class']}",
                    )
                )
                candidate["items"] = sorted(set(candidate["items"]))
            contrast_groups.append(
                {
                    "type": "implementation_guard",
                    "key": f"implementation:{canonical_name}",
                    "profiles": {
                        guard_class: sorted(
                            [
                                candidate
                                for candidate in candidates
                                if candidate["guard_class"] == guard_class
                            ],
                            key=_rank_key,
                        )
                        for guard_class in sorted(guard_classes)
                    },
                }
            )
    for (contract, short_name), candidates in callable_groups.items():
        guard_classes = {candidate["guard_class"] for candidate in candidates}
        if len(guard_classes) > 1:
            for candidate in candidates:
                candidate["items"].append(
                    _item(
                        "guard_contrast",
                        f"callable:{contract}:{short_name}:{candidate['guard_class']}",
                    )
                )
                candidate["items"] = sorted(set(candidate["items"]))
            contrast_groups.append(
                {
                    "type": "callable_guard",
                    "key": f"callable:{contract}:{short_name}",
                    "profiles": {
                        guard_class: sorted(
                            [
                                candidate
                                for candidate in candidates
                                if candidate["guard_class"] == guard_class
                            ],
                            key=_rank_key,
                        )
                        for guard_class in sorted(guard_classes)
                    },
                }
            )
    principal_contrast_groups: dict[
        tuple[tuple[str, ...], tuple[str, ...]], dict[str, Any]
    ] = {}
    for (contract, target), candidate_rows in downstream_groups.items():
        if len(candidate_rows) < 2:
            continue
        positions = sorted(
            {
                position
                for row in candidate_rows.values()
                for position in row["position_classes"]
            }
        )
        for position in positions:
            profiles = {
                "+".join(sorted(row["position_classes"].get(position, set())))
                for row in candidate_rows.values()
                if row["position_classes"].get(position)
            }
            if "caller" not in profiles or len(profiles) < 2:
                continue
            caller_candidates = sorted(
                [
                    row["candidate"]
                    for row in candidate_rows.values()
                    if "caller" in row["position_classes"].get(position, set())
                ],
                key=_rank_key,
            )
            noncaller_candidates = sorted(
                [
                    row["candidate"]
                    for row in candidate_rows.values()
                    if row["position_classes"].get(position)
                    and "caller" not in row["position_classes"][position]
                ],
                key=_rank_key,
            )
            if not caller_candidates or not noncaller_candidates:
                continue
            for row in candidate_rows.values():
                classes = row["position_classes"].get(position)
                if not classes:
                    continue
                candidate = row["candidate"]
                profile = "+".join(sorted(classes))
                candidate["items"].append(
                    _item(
                        "principal_binding_contrast",
                        f"{contract}:{target}:{position}:{profile}",
                    )
                )
                candidate["items"] = sorted(set(candidate["items"]))
            signature = (
                tuple(item["candidate_id"] for item in caller_candidates),
                tuple(item["candidate_id"] for item in noncaller_candidates),
            )
            group = {
                "type": "principal_binding",
                "key": f"principal:{contract}:{target}:{position}",
                "profiles": {
                    "caller": caller_candidates,
                    "noncaller": noncaller_candidates,
                },
            }
            previous = principal_contrast_groups.get(signature)
            if previous is None or group["key"] < previous["key"]:
                principal_contrast_groups[signature] = group
    contrast_groups.extend(principal_contrast_groups.values())
    contrast_type_order = {
        "implementation_guard": 0,
        "callable_guard": 1,
        "principal_binding": 2,
    }
    contrast_groups.sort(
        key=lambda group: (
            contrast_type_order[group["type"]],
            len(
                {
                    candidate["candidate_id"]
                    for candidates in group["profiles"].values()
                    for candidate in candidates
                }
            ),
            max(_rank_key(candidates[0])[0] for candidates in group["profiles"].values()),
            group["key"],
        )
    )
    weights, frequencies = _weighted_items(features, config)
    high_value_categories = {
        "protected_object",
        "state_write",
        "guard_state",
        "direct_call_target",
        "constant_call_binding",
        "direct_call_binding",
        "callable_variant",
        "implementation_variant",
        "guard_contrast",
        "principal_binding_contrast",
        "boundary",
        "lifecycle",
        "unresolved",
    }
    domain_count = len(
        {
            key
            for candidate in eligible
            for key in candidate["items"]
            if _category(key) in high_value_categories
        }
    )
    cap = _adaptive_cap(len(eligible), domain_count, config)
    contrast_seed_budget = _contrast_seed_budget(len(eligible), config)
    minimum = min(
        len(eligible),
        max(
            int(config["budget"]["minimum_candidates"]),
            int(config["budget"].get("priority_prefix_candidates", 0)),
        ),
    )
    target = float(config["budget"]["weighted_coverage_target"])
    total_weight = sum(weights.values())
    covered: set[str] = set()
    selected: list[dict[str, Any]] = []
    remaining = {item["candidate_id"]: item for item in eligible}

    def select_candidate(
        candidate: dict[str, Any],
        *,
        reason: str,
        score: float | None,
        detail: str | None = None,
    ) -> None:
        new_items = [key for key in candidate["items"] if key not in covered]
        gain = sum(weights.get(key, 0.0) for key in new_items)
        covered.update(new_items)
        selected.append(
            {
                key: candidate[key]
                for key in (
                    "candidate_id",
                    "entry_ref",
                    "function_refs",
                    "canonical_name",
                    "contract",
                    "guard_class",
                    "rank",
                    "soft_rank",
                    "soft_score",
                    "source_length",
                    "estimated_cost_bytes",
                    "summary",
                )
            }
            | {
                "selection_order": len(selected) + 1,
                "selection_reason": reason,
                "selection_detail": detail,
                "selection_score": score,
                "marginal_weight": gain,
                "new_coverage_items": len(new_items),
                "new_coverage_by_category": dict(
                    sorted(Counter(_category(key) for key in new_items).items())
                ),
            }
        )
        del remaining[candidate["candidate_id"]]

    priority_prefix = min(
        len(eligible), int(config["budget"].get("priority_prefix_candidates", 0))
    )
    for candidate in sorted(
        eligible,
        key=_rank_key,
    )[:priority_prefix]:
        select_candidate(candidate, reason="priority_prefix", score=None)

    seeded_contrast_groups = 0
    contrast_seed_candidates = 0
    for group in contrast_groups:
        selected_ids = {item["candidate_id"] for item in selected}
        missing: list[dict[str, Any]] = []
        for candidates in group["profiles"].values():
            if not any(item["candidate_id"] in selected_ids for item in candidates):
                missing.append(candidates[0])
        missing = list(
            {
                candidate["candidate_id"]: candidate for candidate in missing
            }.values()
        )
        missing.sort(key=_rank_key)
        if not missing:
            seeded_contrast_groups += 1
            continue
        if contrast_seed_candidates + len(missing) > contrast_seed_budget:
            continue
        if len(selected) + len(missing) > cap:
            continue
        for candidate in missing:
            if candidate["candidate_id"] not in remaining:
                continue
            select_candidate(
                candidate,
                reason="authorization_contrast",
                score=None,
                detail=group["key"],
            )
            contrast_seed_candidates += 1
        seeded_contrast_groups += 1

    while remaining and len(selected) < cap:
        scored: list[tuple[float, int, str, dict[str, Any], list[str], float]] = []
        for candidate in remaining.values():
            new_items = [key for key in candidate["items"] if key not in covered]
            gain = sum(weights.get(key, 0.0) for key in new_items)
            cost = float(candidate["estimated_cost_bytes"])
            score = gain / (cost ** float(config["objective"]["cost_exponent"]))
            rank = int(candidate.get("rank") or 10**9)
            score += float(config["objective"]["soft_rank_prior_weight"]) / max(1, rank)
            score += (
                float(config["objective"]["soft_score_prior_weight"])
                * float(candidate.get("soft_score") or 0.0)
                / 100.0
            )
            scored.append((score, -rank, candidate["candidate_id"], candidate, new_items, gain))
        scored.sort(key=lambda item: (-item[0], -item[1], item[2]))
        score, _, _, candidate, new_items, gain = scored[0]
        coverage_before = 0.0 if total_weight == 0 else sum(weights.get(key, 0.0) for key in covered) / total_weight
        if (
            len(selected) >= minimum
            and coverage_before >= target
            and gain <= float(config["budget"]["minimum_marginal_gain"])
        ):
            break
        select_candidate(candidate, reason="marginal_coverage", score=score)
        coverage_after = 0.0 if total_weight == 0 else sum(weights.get(key, 0.0) for key in covered) / total_weight
        if len(selected) >= minimum and coverage_after >= target:
            break

    covered_weight = sum(weights.get(key, 0.0) for key in covered)
    uncovered_by_category = Counter(
        _category(key) for key in weights if key not in covered
    )
    selected_ids = {item["candidate_id"] for item in selected}
    return {
        "schema_version": "adaptive-authorization-schedule-v1",
        "sample_id": sample_id,
        "case_id": case_id,
        "evidence_semantics": "gt_neutral_static_coverage_schedule",
        "complexity": {
            "canonical_candidates": len(features),
            "eligible_candidates": len(eligible),
            "effective_high_value_domains": domain_count,
            "coverage_items": len(weights),
            "coverage_items_by_category": dict(
                sorted(Counter(_category(key) for key in weights).items())
            ),
        },
        "budget": {
            "minimum_candidates": minimum,
            "adaptive_cap": cap,
            "contrast_seed_candidates": contrast_seed_budget,
            "weighted_coverage_target": target,
            "cap_reached": len(selected) == cap and len(selected) < len(eligible),
        },
        "selection": {
            "selected_candidates": len(selected),
            "selected_candidate_ids": sorted(selected_ids),
            "selected_estimated_cost_bytes": sum(
                item["estimated_cost_bytes"] for item in selected
            ),
            "selected_source_bytes": sum(item["source_length"] for item in selected),
            "weighted_coverage": 1.0 if total_weight == 0 else covered_weight / total_weight,
            "covered_items": len(covered),
            "uncovered_items": len(weights) - len(covered),
            "uncovered_by_category": dict(sorted(uncovered_by_category.items())),
            "contrast_groups_detected": len(contrast_groups),
            "contrast_groups_seeded_or_already_represented": seeded_contrast_groups,
            "contrast_seed_candidates_selected": contrast_seed_candidates,
        },
        "selected": selected,
        "production_isolation": {
            "uses_ground_truth": False,
            "uses_finding": False,
            "uses_reports": False,
            "uses_fixed_source": False,
            "model_calls": 0,
        },
    }


def build(
    *,
    config_path: Path,
    output_tag: str,
    sample_ids: set[str] | None = None,
    reverse_samples: bool = False,
) -> dict[str, Any]:
    config = load_config(config_path)
    handoff = load_module("experiment36_handoff26", HANDOFF_MODULE)
    handoff_config = handoff.load_config(repo_path(config["bindings"]["handoff_config"]["path"]))
    registry = handoff.load_registry(handoff_config)
    sample_rows = list(registry["samples"])
    if sample_ids is not None:
        sample_rows = [row for row in sample_rows if row["sample_id"] in sample_ids]
    sample_rows.sort(key=lambda row: row["sample_id"], reverse=reverse_samples)

    run_index = load_json(repo_path(config["bindings"]["candidate_run"]["path"]))
    queue_by_sample = {row["sample_id"]: row["output"] for row in run_index["samples"]}
    out_dir = EXP_DIR / "results" / output_tag
    project_rows: list[dict[str, Any]] = []
    for position, sample_row in enumerate(sample_rows, start=1):
        sample_id = sample_row["sample_id"]
        queue_binding = queue_by_sample[sample_id]
        queue_path = verify(queue_binding)
        queue = load_json(queue_path)
        ctx = handoff.load_context(sample_row, handoff_config)
        features = [
            candidate_features(handoff, ctx, candidate, config)
            for candidate in queue["candidates"]
        ]
        schedule = schedule_project(
            sample_id=sample_id,
            case_id=sample_row["case_id"],
            features=features,
            config=config,
        )
        schedule["bindings"] = {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "candidate_queue": queue_binding,
            "catalog": sample_row["catalog"],
        }
        path = out_dir / sample_id / "schedule.json"
        write_json(path, schedule)
        project_rows.append(
            {
                "position": position,
                "sample_id": sample_id,
                "case_id": sample_row["case_id"],
                "evaluation_partition": sample_row["evaluation_partition"],
                "context_conditioning": sample_row["context_conditioning"],
                "schedule": {
                    "path": rel(path),
                    "sha256": sha256_file(path),
                    "bytes": path.stat().st_size,
                },
                "complexity": schedule["complexity"],
                "budget": schedule["budget"],
                "selection": schedule["selection"],
            }
        )

    selected_counts = [row["selection"]["selected_candidates"] for row in project_rows]
    index = {
        "schema_version": "adaptive-authorization-schedule-index-v1",
        "status": "complete_zero_model",
        "output_tag": output_tag,
        "bindings": {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "candidate_run": config["bindings"]["candidate_run"],
        },
        "reverse_samples": reverse_samples,
        "projects": sorted(project_rows, key=lambda row: row["sample_id"]),
        "summary": {
            "projects": len(project_rows),
            "canonical_candidates": sum(
                row["complexity"]["canonical_candidates"] for row in project_rows
            ),
            "eligible_candidates": sum(
                row["complexity"]["eligible_candidates"] for row in project_rows
            ),
            "selected_candidates": sum(selected_counts),
            "selected_estimated_cost_bytes": sum(
                row["selection"]["selected_estimated_cost_bytes"] for row in project_rows
            ),
            "selected_source_bytes": sum(
                row["selection"]["selected_source_bytes"] for row in project_rows
            ),
            "cap_reached_projects": sum(row["budget"]["cap_reached"] for row in project_rows),
            "minimum_selected": min(selected_counts, default=0),
            "maximum_selected": max(selected_counts, default=0),
            "model_calls": 0,
        },
        "production_isolation": {
            "ground_truth_inputs": 0,
            "finding_inputs": 0,
            "report_inputs": 0,
            "fixed_source_inputs": 0,
        },
    }
    index_path = out_dir / "index.json"
    write_json(index_path, index)
    return index


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-tag", default="development-v1")
    parser.add_argument("--samples", help="Comma-separated sample IDs; default is every registered sample")
    parser.add_argument("--development-only", action="store_true")
    parser.add_argument("--reverse-samples", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    requested = set(filter(None, (args.samples or "").split(","))) or None
    if args.development_only:
        development = development_sample_ids(config)
        requested = development if requested is None else requested & development
    index = build(
        config_path=args.config,
        output_tag=args.output_tag,
        sample_ids=requested,
        reverse_samples=args.reverse_samples,
    )
    print(
        f"projects={index['summary']['projects']} selected={index['summary']['selected_candidates']} "
        f"eligible={index['summary']['eligible_candidates']} output={output_tag_path(args.output_tag)}"
    )


def output_tag_path(tag: str) -> str:
    return rel(EXP_DIR / "results" / tag / "index.json")


if __name__ == "__main__":
    main()

