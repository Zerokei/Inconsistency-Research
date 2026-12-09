#!/usr/bin/env python3
"""Generate authorization-relevant candidates from the focus-free v2 index."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from common import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, rel, repo_path, sha256_file, write_json


DEFAULT_RUN_INDEX = EXP_DIR / "results/static-index-v2/run-index.json"
DEFAULT_CONFIG = EXP_DIR / "config/authorization-ranking-v3.json"


DANGEROUS_EFFECTS = (
    "asset_send",
    "contract_creation",
    "delegate_call",
    "low_level_call",
    "selfdestruct",
)


def stable_id(prefix: str, *values: Any) -> str:
    payload = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"{prefix}-{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:20]}"


def eligible(record: dict[str, Any]) -> bool:
    return (
        record["external_entry"]
        and record["implemented"]
        and record["target_scope"] == "target"
        and record["function_kind"] in {"function", "fallback", "receive"}
        and record.get("source_ref") is not None
    )


def merge_count_maps(values: list[dict[str, int]]) -> dict[str, int]:
    keys = {key for value in values for key in value}
    return {key: max(value.get(key, 0) for value in values) for key in sorted(keys)}


def merge_aliases(records: list[dict[str, Any]]) -> tuple[dict[str, int], dict[str, Any], bool]:
    summaries = [record["summary_counts"] for record in records]
    counts = {
        key: max(summary[key] for summary in summaries)
        for key in sorted(summaries[0])
    }
    features = [record["authorization_features"] for record in records]
    mutabilities = {feature["state_mutability"] for feature in features}
    if len(mutabilities) != 1:
        raise ValueError("source-identical aliases disagree on state mutability")
    merged: dict[str, Any] = {"state_mutability": next(iter(mutabilities))}
    bool_fields = (
        "direct_caller_read",
        "guard_uses_caller",
        "call_argument_uses_caller",
        "external_destination_uses_parameter",
    )
    for field in bool_fields:
        merged[field] = any(feature[field] for feature in features)
    int_fields = ("address_parameter_count", "external_call_count")
    for field in int_fields:
        merged[field] = max(feature[field] for feature in features)
    map_fields = (
        "effect_kind_counts",
        "guard_kind_counts",
        "call_kind_counts",
        "caller_context_counts",
        "unresolved_kind_counts",
        "state_write_type_counts",
    )
    for field in map_fields:
        merged[field] = merge_count_maps([feature[field] for feature in features])
    disagreement = len({canonical_bytes(value) for value in summaries}) > 1 or len(
        {canonical_bytes(value) for value in features}
    ) > 1
    return counts, merged, disagreement


def derived_features(
    counts: dict[str, int], auth: dict[str, Any], config: dict[str, Any]
) -> tuple[int, dict[str, int]]:
    effect_kinds = auth["effect_kind_counts"]
    dangerous_count = sum(effect_kinds.get(kind, 0) for kind in DANGEROUS_EFFECTS)
    state_effects = effect_kinds.get("state_write", 0)
    external_effects = effect_kinds.get("external_call", 0)
    mutating = auth["state_mutability"] in {"nonpayable", "payable"}
    sensitive = state_effects + external_effects + dangerous_count > 0
    boundary_activity = sensitive or counts["call_edges"] > 0
    caller_relevant = (
        auth["direct_caller_read"]
        or auth["guard_uses_caller"]
        or auth["call_argument_uses_caller"]
    )
    explicit_policy = auth["guard_uses_caller"] or counts["modifiers"] > 0
    missing_constraint = mutating and boundary_activity and not explicit_policy
    mutating_wrapper = (
        mutating
        and counts["call_edges"] > 0
        and state_effects == 0
        and external_effects == 0
        and dangerous_count == 0
    )
    external_boundary = (
        auth["external_call_count"] > 0
        or dangerous_count > 0
        or auth["external_destination_uses_parameter"]
    )
    caps = config["caps"]
    features = {
        "mutating_entry": int(mutating),
        "has_sensitive_effect": int(sensitive),
        "missing_caller_constraint": int(missing_constraint),
        "direct_state_write": int(state_effects > 0 or counts["state_writes"] > 0),
        "external_boundary": int(external_boundary),
        "caller_relevant": int(caller_relevant),
        "explicit_caller_policy": int(explicit_policy),
        "parameterized_external_destination": int(auth["external_destination_uses_parameter"]),
        "mutating_wrapper": int(mutating_wrapper),
        "dangerous_effect_each_capped": min(dangerous_count, caps["dangerous_effects"]),
        "state_write_each_capped": min(state_effects, caps["state_writes"]),
        "external_call_each_capped": min(
            auth["external_call_count"], caps["external_calls"]
        ),
        "unresolved_each_capped": min(counts["unresolved"], caps["unresolved"]),
    }
    score = sum(features[key] * config["weights"][key] for key in features)
    return score, features


def structural_size(item: dict[str, Any]) -> int:
    counts = item["summary_counts"]
    return sum(
        counts[field]
        for field in (
            "state_writes",
            "effects",
            "call_edges",
            "data_edges",
            "guards",
            "modifiers",
            "unresolved",
        )
    )


def lane_definitions() -> dict[str, tuple[Callable[[dict[str, Any]], bool], Callable[[dict[str, Any]], tuple[Any, ...]]]]:
    return {
        "missing_caller_constraint": (
            lambda item: bool(item["ranking_features"]["missing_caller_constraint"]),
            lambda item: (-item["score"], structural_size(item), item["candidate_id"]),
        ),
        "explicit_caller_policy": (
            lambda item: bool(item["ranking_features"]["explicit_caller_policy"]),
            lambda item: (-item["score"], structural_size(item), item["candidate_id"]),
        ),
        "dangerous_external_boundary": (
            lambda item: bool(item["ranking_features"]["external_boundary"]),
            lambda item: (-item["score"], structural_size(item), item["candidate_id"]),
        ),
        "direct_state_change": (
            lambda item: bool(item["ranking_features"]["direct_state_write"]),
            lambda item: (-item["score"], structural_size(item), item["candidate_id"]),
        ),
        "mutating_wrapper": (
            lambda item: bool(item["ranking_features"]["mutating_wrapper"]),
            lambda item: (-item["score"], structural_size(item), item["candidate_id"]),
        ),
        "base_score": (
            lambda item: True,
            lambda item: (-item["score"], structural_size(item), item["candidate_id"]),
        ),
    }


def rank_candidates(
    candidates: list[dict[str, Any]], strategy: str, config: dict[str, Any]
) -> list[dict[str, Any]]:
    if strategy == "score":
        output = sorted(
            candidates,
            key=lambda item: (-item["score"], structural_size(item), item["candidate_id"]),
        )
        for item in output:
            item["selected_from_lane"] = "base_score"
            item["lane_memberships"] = []
    elif strategy == "lanes":
        definitions = lane_definitions()
        queues: dict[str, deque[dict[str, Any]]] = {}
        memberships: dict[str, list[str]] = defaultdict(list)
        for lane in config["lane_order"]:
            predicate, key = definitions[lane]
            selected = sorted((item for item in candidates if predicate(item)), key=key)
            queues[lane] = deque(selected)
            for item in selected:
                memberships[item["candidate_id"]].append(lane)
        output = []
        emitted: set[str] = set()
        while len(emitted) < len(candidates):
            progress = False
            for lane in config["lane_order"]:
                queue = queues[lane]
                while queue:
                    item = queue.popleft()
                    if item["candidate_id"] in emitted:
                        continue
                    item["selected_from_lane"] = lane
                    item["lane_memberships"] = memberships[item["candidate_id"]]
                    output.append(item)
                    emitted.add(item["candidate_id"])
                    progress = True
                    break
            if not progress:
                raise RuntimeError("lane scheduler stopped early")
    else:
        raise ValueError(f"unknown strategy: {strategy}")
    for rank, item in enumerate(output, start=1):
        item["rank"] = rank
    return output


def generate(index: dict[str, Any], config: dict[str, Any], strategy: str) -> dict[str, Any]:
    sources = {item["id"]: item for item in index["sources"]}
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for record in index["function_index"]:
        if not eligible(record):
            continue
        source_ref = record["source_ref"]
        source = sources[source_ref["source_id"]]
        identity = (
            source["sha256"],
            source_ref["start"],
            source_ref["length"],
            record["contract"],
            record["signature"],
        )
        grouped[identity].append(record)
    candidates: list[dict[str, Any]] = []
    for identity, records in grouped.items():
        records.sort(key=lambda item: item["id"])
        representative = records[0]
        source_ref = representative["source_ref"]
        source = sources[source_ref["source_id"]]
        counts, auth, disagreement = merge_aliases(records)
        score, features = derived_features(counts, auth, config)
        candidates.append(
            {
                "candidate_id": stable_id("candidate", *identity),
                "function_refs": [record["id"] for record in records],
                "unit_ids": sorted({record["unit_id"] for record in records}),
                "contract": representative["contract"],
                "canonical_name": representative["canonical_name"],
                "signature": representative["signature"],
                "visibility": representative["visibility"],
                "function_kind": representative["function_kind"],
                "source": {
                    "path": source["path"],
                    "sha256": source["sha256"],
                    "start": source_ref["start"],
                    "length": source_ref["length"],
                    "line_start": source_ref["line_start"],
                    "line_end": source_ref["line_end"],
                },
                "summary_counts": counts,
                "authorization_features": auth,
                "alias_feature_disagreement": disagreement,
                "ranking_features": features,
                "score": score,
            }
        )
    ranked = rank_candidates(candidates, strategy, config)
    return {
        "schema_version": 3,
        "case_id": index["case_id"],
        "input_contract": {
            "schema_version": index["schema_version"],
            "focus_count": index["metrics"]["focus_count"],
            "indexed_function_count": len(index["function_index"]),
            "source_count": len(index["sources"]),
        },
        "ranking": {
            "name": config["name"],
            "strategy": strategy,
            "lexical_features_used": False,
            "candidate_count": len(ranked),
            "deduplicated_function_ref_count": sum(len(item["function_refs"]) for item in ranked),
            "alias_feature_disagreement_count": sum(
                item["alias_feature_disagreement"] for item in ranked
            ),
        },
        "candidates": ranked,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", type=Path, default=DEFAULT_RUN_INDEX)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--strategy", choices=("score", "lanes"), required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_index_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    run_index = load_json(run_index_path)
    config = load_json(config_path)
    samples: list[dict[str, Any]] = []
    for run in run_index["samples"]:
        if run["status"] != "success":
            raise ValueError(f"failed static index: {run['sample_id']}")
        static_path = repo_path(run["static_index"]["path"])
        static_index = load_json(static_path)
        if static_index["metrics"]["focus_count"] != 0:
            raise ValueError("focus leaked into static candidate index")
        output = generate(static_index, config, args.strategy)
        output["provenance"] = {
            "sample_id": run["sample_id"],
            "source_cohort": run["source_cohort"],
            "evaluation_partition": run["evaluation_partition"],
            "static_index": rel(static_path),
            "static_index_sha256": sha256_file(static_path),
            "config": rel(config_path),
            "config_sha256": sha256_file(config_path),
            "generator": rel(Path(__file__)),
            "generator_sha256": sha256_file(Path(__file__)),
        }
        sample_path = output_dir / run["sample_id"] / "candidates.json"
        write_json(sample_path, output)
        samples.append(
            {
                "sample_id": run["sample_id"],
                "case_id": run["case_id"],
                "source_cohort": run["source_cohort"],
                "evaluation_partition": run["evaluation_partition"],
                "path": rel(sample_path),
                "sha256": sha256_file(sample_path),
                "bytes": sample_path.stat().st_size,
                "candidate_count": len(output["candidates"]),
                "deduplicated_function_ref_count": output["ranking"]["deduplicated_function_ref_count"],
            }
        )
    candidate_index = {
        "schema_version": 3,
        "scope": "focus-free authorization candidate generation",
        "strategy": args.strategy,
        "run_index": rel(run_index_path),
        "run_index_sha256": sha256_file(run_index_path),
        "config": rel(config_path),
        "config_sha256": sha256_file(config_path),
        "generator": rel(Path(__file__)),
        "generator_sha256": sha256_file(Path(__file__)),
        "sample_count": len(samples),
        "samples": samples,
    }
    index_path = output_dir / "candidate-index.json"
    write_json(index_path, candidate_index)
    print(rel(index_path))
    print({"samples": len(samples), "candidates": sum(item["candidate_count"] for item in samples)})


if __name__ == "__main__":
    main()
