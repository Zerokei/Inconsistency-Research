#!/usr/bin/env python3
"""Generate and rank authorization-path candidates without reading GT focus.

The input adapter exposes only four allowlisted fields from the frozen facts:
case identity, compilation provenance, source identities, and function_index.
Every focus-projected detail is ignored.  Function/contract names are retained
for reporting but are explicitly excluded from the score.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from common import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, rel, repo_path, sha256_file, write_json


DEFAULT_CONFIG = EXP_DIR / "config/structural-ranking-v1.json"
DEFAULT_RUN_INDEX = (
    REPO_ROOT
    / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json"
)
DEFAULT_OUTPUT = EXP_DIR / "results/structural-ranking-v1"
ALLOWLISTED_TOP_LEVEL_FIELDS = ("case_id", "compilation_units", "sources", "function_index")


def neutral_view(facts: dict[str, Any]) -> dict[str, Any]:
    missing = [field for field in ALLOWLISTED_TOP_LEVEL_FIELDS if field not in facts]
    if missing:
        raise ValueError(f"facts missing neutral fields: {missing}")
    return {field: facts[field] for field in ALLOWLISTED_TOP_LEVEL_FIELDS}


def stable_id(prefix: str, *values: Any) -> str:
    payload = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"{prefix}-{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:20]}"


def candidate_identity(
    record: dict[str, Any], source: dict[str, Any]
) -> tuple[str, int, int, str, str]:
    source_ref = record["source_ref"]
    return (
        source["sha256"],
        int(source_ref["start"]),
        int(source_ref["length"]),
        record["contract"],
        record["signature"],
    )


def eligible(record: dict[str, Any], config: dict[str, Any]) -> bool:
    rule = config["candidate_filter"]
    return (
        record["external_entry"] is rule["external_entry"]
        and record["implemented"] is rule["implemented"]
        and record["target_scope"] == rule["target_scope"]
        and record["function_kind"] in set(rule["function_kinds"])
        and record.get("source_ref") is not None
    )


def score_features(counts: dict[str, int], config: dict[str, Any]) -> tuple[int, dict[str, int]]:
    weights = config["weights"]
    caps = config["caps"]
    activity_count = counts["state_writes"] + counts["effects"] + counts["call_edges"] + counts["unresolved"]
    state_change_count = counts["state_writes"] + counts["effects"]
    guard_count = counts["guards"] + counts["modifiers"]
    features = {
        "has_activity": int(activity_count > 0),
        "unguarded_state_change": int(state_change_count > 0 and guard_count == 0),
        "has_state_write": int(counts["state_writes"] > 0),
        "has_effect": int(counts["effects"] > 0),
        "has_call_edge": int(counts["call_edges"] > 0),
        "has_unresolved_boundary": int(counts["unresolved"] > 0),
        "has_explicit_guard_or_modifier": int(guard_count > 0),
        "state_write_each_capped": min(counts["state_writes"], caps["state_writes"]),
        "effect_each_capped": min(counts["effects"], caps["effects"]),
        "call_edge_each_capped": min(counts["call_edges"], caps["call_edges"]),
        "unresolved_each_capped": min(counts["unresolved"], caps["unresolved"]),
        "data_edge_each_capped": min(counts["data_edges"], caps["data_edges"]),
    }
    score = sum(features[name] * weights[name] for name in features)
    return score, features


def generate_from_facts(facts: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    view = neutral_view(facts)
    sources = {item["id"]: item for item in view["sources"]}
    grouped: dict[tuple[str, int, int, str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in view["function_index"]:
        if not eligible(record, config):
            continue
        source = sources[record["source_ref"]["source_id"]]
        grouped[candidate_identity(record, source)].append(record)

    candidates: list[dict[str, Any]] = []
    for identity, records in grouped.items():
        records.sort(key=lambda item: item["id"])
        representative = records[0]
        source_ref = representative["source_ref"]
        source = sources[source_ref["source_id"]]
        count_vectors = {canonical_bytes(record["summary_counts"]) for record in records}
        if len(count_vectors) != 1:
            raise ValueError(f"deduplicated aliases disagree on summary counts: {identity}")
        counts = representative["summary_counts"]
        score, features = score_features(counts, config)
        candidate_id = stable_id("candidate", *identity)
        candidates.append(
            {
                "candidate_id": candidate_id,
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
                "score_features": features,
                "score": score,
            }
        )

    candidates.sort(key=lambda item: (-item["score"], item["candidate_id"]))
    for rank, candidate in enumerate(candidates, start=1):
        candidate["rank"] = rank

    return {
        "schema_version": 1,
        "case_id": view["case_id"],
        "input_contract": {
            "allowlisted_top_level_fields": list(ALLOWLISTED_TOP_LEVEL_FIELDS),
            "neutral_view_sha256": hashlib.sha256(canonical_bytes(view)).hexdigest(),
            "indexed_function_count": len(view["function_index"]),
            "compilation_unit_count": len(view["compilation_units"]),
            "source_count": len(view["sources"]),
        },
        "ranking": {
            "name": config["name"],
            "lexical_features_used": False,
            "candidate_count": len(candidates),
            "deduplicated_function_ref_count": sum(len(item["function_refs"]) for item in candidates),
        },
        "candidates": candidates,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--run-index", type=Path, default=DEFAULT_RUN_INDEX)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    run_index_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    config = load_json(config_path)
    run_index = load_json(run_index_path)
    samples: list[dict[str, Any]] = []
    for run in run_index["samples"]:
        if run["status"] != "success":
            raise ValueError(f"cannot generate candidates from failed run: {run['sample_id']}")
        facts_path = repo_path(run["facts"]["path"])
        facts = load_json(facts_path)
        output = generate_from_facts(facts, config)
        sample_path = output_dir / run["sample_id"] / "candidates.json"
        output["provenance"] = {
            "sample_id": run["sample_id"],
            "source_cohort": run["source_cohort"],
            "facts": rel(facts_path),
            "facts_sha256": sha256_file(facts_path),
            "config": rel(config_path),
            "config_sha256": sha256_file(config_path),
            "generator": rel(Path(__file__)),
            "generator_sha256": sha256_file(Path(__file__)),
        }
        write_json(sample_path, output)
        samples.append(
            {
                "sample_id": run["sample_id"],
                "case_id": run["case_id"],
                "source_cohort": run["source_cohort"],
                "path": rel(sample_path),
                "sha256": sha256_file(sample_path),
                "bytes": sample_path.stat().st_size,
                "candidate_count": len(output["candidates"]),
                "deduplicated_function_ref_count": output["ranking"]["deduplicated_function_ref_count"],
                "neutral_view_sha256": output["input_contract"]["neutral_view_sha256"],
            }
        )

    index = {
        "schema_version": 1,
        "scope": "focus-free structural candidate generation over allowlisted function indexes",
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
    write_json(index_path, index)
    print(rel(index_path))
    print(
        {
            "samples": len(samples),
            "candidates": sum(item["candidate_count"] for item in samples),
            "bytes": sum(item["bytes"] for item in samples),
        }
    )


if __name__ == "__main__":
    main()
