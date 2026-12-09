#!/usr/bin/env python3
"""Freeze the 24-turn J-only run configuration after zero-model input build."""

from __future__ import annotations

import json
from pathlib import Path

from common46 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


INDEX = EXP_DIR / "results/input-index-v1.json"
OUTPUT = EXP_DIR / "config/run-v1.json"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    index = load_json(INDEX)
    findings = [row for row in index["tasks"] if row["task_kind"] == "finding"]
    controls = [row for row in index["tasks"] if row["task_kind"] == "legal_control"]
    if len(findings) != 14 or len(controls) != 10:
        raise RuntimeError("frozen J-only cohort must be 14 findings plus 10 controls")
    ordered = []
    for position, finding in enumerate(findings):
        ordered.append(finding)
        if position < len(controls):
            ordered.append(controls[position])
    execution = [
        {
            "order": order,
            "attempt_id": f"j-{row['task_id']}-r1",
            "task_id": row["task_id"],
            "task_kind": row["task_kind"],
            "case_id": row["case_id"],
            "control_id": row.get("control_id"),
            "replication": 1,
        }
        for order, row in enumerate(ordered, 1)
    ]
    config = {
        "schema_version": "j-only-run-v1",
        "status": "frozen_before_first_model_turn",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": 872000,
        "concurrency": 1,
        "planned_main_tasks": 24,
        "max_cli_tasks": 48,
        "automatic_semantic_retries": 0,
        "transport_retry_policy": "Only one byte-identical preturn1 retry is allowed when original metadata proves turn_started=false.",
        "timeout_seconds": 3600,
        "allowed_tools": [],
        "token_budget": None,
        "requests_root": "experiments/46-j-only-authorization-judgment/requests/run-v1",
        "results_root": "experiments/46-j-only-authorization-judgment/results/raw/run-v1",
        "execution_order": execution,
        "bindings": {
            "dataset_manifest": binding(REPO_ROOT / "datasets/manifest.json"),
            "selection": binding(EXP_DIR / "config/selection-v1.json"),
            "opaque_map": binding(EXP_DIR / "config/opaque-map-v1.json"),
            "input_index": binding(INDEX),
            "source_snapshot": binding(EXP_DIR / "results/source-snapshot-v1.json"),
            "evidence_audit": binding(EXP_DIR / "results/evidence-audit-v1.json"),
            "evaluation_oracle": binding(EXP_DIR / "evaluation/oracle-v1.json"),
            "common_prompt": binding(EXP_DIR / "prompts/common-v1.md"),
            "judgment_prompt": binding(EXP_DIR / "prompts/judgment-v1.md"),
            "output_schema": binding(EXP_DIR / "schema/model-output-v1.schema.json"),
            "common": binding(EXP_DIR / "tools/common46.py"),
            "input_builder": binding(EXP_DIR / "tools/prepare_inputs.py"),
            "runner": binding(EXP_DIR / "tools/run_model.py"),
        },
        "interface_canary_attempt_id": execution[0]["attempt_id"],
        "claim_boundary": "This is a judgment-only run. It must not start source-discovery or hybrid-query tasks.",
    }
    write_json(OUTPUT, config, immutable=OUTPUT.exists())
    print(json.dumps({"tasks": len(execution), "config": relative(OUTPUT), "sha256": sha256_file(OUTPUT)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

