#!/usr/bin/env python3
"""Bind every prepared request and raw model-turn artifact for experiment 55."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from common55 import EXP_DIR, binding, load_json, write_json


CONFIG = EXP_DIR / "config/run-BR-GATE-v1.json"
REQUEST_ROOT = EXP_DIR / "requests/BR-GATE-v1"
RAW_ROOT = EXP_DIR / "results/raw/BR-GATE-v1"
OUTPUT = EXP_DIR / "results/run-inventory-v1.json"


def build() -> dict:
    config = load_json(CONFIG)
    requests = []
    attempts = []
    for row in config["execution_order"]:
        request_path = REQUEST_ROOT / f"{row['pipeline_id']}-taint.json"
        raw_root = RAW_ROOT / f"{row['pipeline_id']}-taint"
        if not request_path.is_file() or not raw_root.is_dir():
            raise RuntimeError(f"missing run artifact for {row['pipeline_id']}")
        request = load_json(request_path)
        metadata = load_json(raw_root / "metadata.json")
        if request["claim_id"] != row["claim_id"] or metadata["claim_id"] != row["claim_id"]:
            raise RuntimeError(f"claim identity mismatch for {row['pipeline_id']}")
        requests.append({"request_id": request["request_id"], "claim_id": row["claim_id"], "artifact": binding(request_path)})
        files = [binding(path) for path in sorted(raw_root.rglob("*")) if path.is_file()]
        attempts.append(
            {
                "order": row["order"],
                "request_id": request["request_id"],
                "claim_id": row["claim_id"],
                "raw_status": metadata["status"],
                "turn_started": metadata["turn_started"],
                "turn_completed": metadata["turn_completed"],
                "resolution": (
                    load_json(raw_root / "resolution.json")["resolution"]
                    if (raw_root / "resolution.json").is_file()
                    else None
                ),
                "files": files,
            }
        )
    return {
        "schema_version": "binding-replacement-run-inventory-v1",
        "stage_id": "BR-GATE",
        "run_config": binding(CONFIG),
        "request_count": len(requests),
        "attempt_count": len(attempts),
        "requests": requests,
        "attempts": attempts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    value = build()
    write_json(OUTPUT, value, check=args.check)
    print(
        json.dumps(
            {
                "status": "pass",
                "requests": value["request_count"],
                "attempts": value["attempt_count"],
                "raw_files": sum(len(item["files"]) for item in value["attempts"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
