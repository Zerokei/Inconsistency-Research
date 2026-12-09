#!/usr/bin/env python3
"""Strip every known focus from the active compilation plans.

Compilation-unit provenance is preserved byte-for-byte.  The accompanying
lineage audit partitions historically focus-conditioned contexts away from the
context-neutral validation set; removing focus here does not rewrite history.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


PARENT_INDEX = REPO_ROOT / "experiments/19-lane-only-unified-replay/config/plan-index-v1.json"
LINEAGE = EXP_DIR / "evaluation/input-lineage-audit-v1.json"
OUTPUT_DIR = EXP_DIR / "config/neutral-plans-v1"
OUTPUT_INDEX = EXP_DIR / "config/neutral-plan-index-v1.json"


def main() -> None:
    parent = load_json(PARENT_INDEX)
    lineage = load_json(LINEAGE)
    lineage_by_sample = {item["sample_id"]: item for item in lineage["samples"]}
    samples: list[dict[str, Any]] = []
    for item in parent["samples"]:
        parent_plan_path = repo_path(item["plan"])
        parent_plan = load_json(parent_plan_path)
        if not parent_plan.get("focus"):
            raise ValueError(f"expected historical focus in {item['sample_id']}")
        neutral_plan = {
            "schema_version": 1,
            "case_id": parent_plan["case_id"],
            "compiler_adapter": parent_plan["compiler_adapter"],
            "compilation_units": parent_plan["compilation_units"],
            "limits": parent_plan["limits"],
        }
        plan_path = OUTPUT_DIR / f"{item['sample_id']}-plan-v1.json"
        write_json(plan_path, neutral_plan)
        lineage_item = lineage_by_sample[item["sample_id"]]
        samples.append(
            {
                "sample_id": item["sample_id"],
                "case_id": item["case_id"],
                "source_cohort": item["source_cohort"],
                "evaluation_partition": lineage_item["evaluation_partition"],
                "context_conditioning": lineage_item["context_conditioning"],
                "plan": rel(plan_path),
                "plan_sha256": sha256_file(plan_path),
                "parent_plan": rel(parent_plan_path),
                "parent_plan_sha256": sha256_file(parent_plan_path),
                "compilation_unit_count": len(neutral_plan["compilation_units"]),
                "focus_field_present": False,
            }
        )
    output = {
        "schema_version": 1,
        "scope": "focus-free plans preserving audited active compilation units",
        "parent_plan_index": rel(PARENT_INDEX),
        "parent_plan_index_sha256": sha256_file(PARENT_INDEX),
        "input_lineage_audit": rel(LINEAGE),
        "input_lineage_audit_sha256": sha256_file(LINEAGE),
        "sample_count": len(samples),
        "samples": samples,
    }
    write_json(OUTPUT_INDEX, output)
    print(rel(OUTPUT_INDEX))


if __name__ == "__main__":
    main()
