#!/usr/bin/env python3
"""Build lane extraction plans from frozen top-k candidates, never from GT."""

from __future__ import annotations

from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


FREEZE = EXP_DIR / "config/validation-freeze-v3.json"
NEUTRAL_PLAN_INDEX = EXP_DIR / "config/neutral-plan-index-v1.json"
STATIC_RUN_INDEX = EXP_DIR / "results/static-index-v2/run-index.json"
CANDIDATE_INDEX = EXP_DIR / "results/authorization-lanes-v3/candidate-index.json"
OUTPUT_DIR = EXP_DIR / "config/candidate-lane-plans-v3"
OUTPUT_INDEX = EXP_DIR / "config/candidate-lane-plan-index-v3.json"
TOP_K = 10


def verify_freeze() -> None:
    freeze = load_json(FREEZE)
    for binding in freeze["bindings"]:
        path = repo_path(binding["path"])
        if sha256_file(path) != binding["sha256"]:
            raise ValueError(f"frozen binding changed: {binding['path']}")


def main() -> None:
    verify_freeze()
    neutral_index = load_json(NEUTRAL_PLAN_INDEX)
    static_index = load_json(STATIC_RUN_INDEX)
    candidate_index = load_json(CANDIDATE_INDEX)
    neutral_by_sample = {item["sample_id"]: item for item in neutral_index["samples"]}
    static_by_sample = {item["sample_id"]: item for item in static_index["samples"]}
    candidates_by_sample = {item["sample_id"]: item for item in candidate_index["samples"]}
    samples: list[dict[str, Any]] = []
    total_focuses = 0

    for sample_id in (item["sample_id"] for item in neutral_index["samples"]):
        neutral_item = neutral_by_sample[sample_id]
        neutral_plan_path = repo_path(neutral_item["plan"])
        neutral_plan = load_json(neutral_plan_path)
        if "focus" in neutral_plan:
            raise ValueError(f"neutral parent plan contains focus: {sample_id}")
        static_item = static_by_sample[sample_id]
        static_path = repo_path(static_item["static_index"]["path"])
        static = load_json(static_path)
        functions = {record["id"]: record for record in static["function_index"]}
        candidate_item = candidates_by_sample[sample_id]
        candidate_path = repo_path(candidate_item["path"])
        candidates = load_json(candidate_path)["candidates"][:TOP_K]

        focus: list[dict[str, str]] = []
        focus_map: list[dict[str, Any]] = []
        for candidate in candidates:
            aliases = sorted(
                (functions[ref] for ref in candidate["function_refs"]),
                key=lambda record: (record["unit_id"], record["id"]),
            )
            selected = aliases[0]
            focus.append(
                {"unit_id": selected["unit_id"], "function": selected["canonical_name"]}
            )
            focus_map.append(
                {
                    "rank": candidate["rank"],
                    "candidate_id": candidate["candidate_id"],
                    "function_ref": selected["id"],
                    "unit_id": selected["unit_id"],
                    "canonical_name": selected["canonical_name"],
                }
            )
        if not focus:
            raise ValueError(f"no candidates available: {sample_id}")
        plan = {**neutral_plan, "focus": focus}
        plan_path = OUTPUT_DIR / f"{sample_id}-plan-v3.json"
        write_json(plan_path, plan)
        total_focuses += len(focus)
        samples.append(
            {
                "sample_id": sample_id,
                "case_id": neutral_item["case_id"],
                "source_cohort": neutral_item["source_cohort"],
                "evaluation_partition": neutral_item["evaluation_partition"],
                "context_conditioning": neutral_item["context_conditioning"],
                "plan": rel(plan_path),
                "plan_sha256": sha256_file(plan_path),
                "neutral_parent_plan": rel(neutral_plan_path),
                "neutral_parent_plan_sha256": sha256_file(neutral_plan_path),
                "candidate_output": rel(candidate_path),
                "candidate_output_sha256": sha256_file(candidate_path),
                "focus_count": len(focus),
                "focus_map": focus_map,
            }
        )
    output = {
        "schema_version": 3,
        "scope": "top-k candidate-derived lane-only plans; no GT focus",
        "top_k": TOP_K,
        "validation_freeze": rel(FREEZE),
        "validation_freeze_sha256": sha256_file(FREEZE),
        "neutral_plan_index": rel(NEUTRAL_PLAN_INDEX),
        "neutral_plan_index_sha256": sha256_file(NEUTRAL_PLAN_INDEX),
        "static_run_index": rel(STATIC_RUN_INDEX),
        "static_run_index_sha256": sha256_file(STATIC_RUN_INDEX),
        "candidate_index": rel(CANDIDATE_INDEX),
        "candidate_index_sha256": sha256_file(CANDIDATE_INDEX),
        "sample_count": len(samples),
        "focus_count": total_focuses,
        "samples": samples,
    }
    write_json(OUTPUT_INDEX, output)
    print(rel(OUTPUT_INDEX))
    print({"samples": len(samples), "focuses": total_focuses})


if __name__ == "__main__":
    main()
