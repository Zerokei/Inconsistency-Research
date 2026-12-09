#!/usr/bin/env python3
"""Build the hash-frozen v4 fresh holdout exactly once (plus check replay)."""

from __future__ import annotations

import argparse
import json

import build_ir_v4 as builder
from common44 import EXP_DIR, REPO_ROOT, load_json, sha256_file


FREEZE = EXP_DIR / "config/fresh-validation-freeze-v1.json"
SELECTION = EXP_DIR / "config/fresh-validation-run-v1.json"
PREFLIGHT = EXP_DIR / "results/fresh-validation-preflight-v3.json"
IR_ROOT = EXP_DIR / "results/ir-v4-fresh-validation-v1"
INPUT_ROOT = EXP_DIR / "inputs/ir-v4-fresh-validation-v1"
INDEX = EXP_DIR / "results/fresh-validation-input-index-v1.json"


def verify_freeze() -> dict:
    freeze = load_json(FREEZE)
    for section in ("production", "selection", "evaluation"):
        for item in freeze[section].values():
            if not isinstance(item, dict) or "path" not in item:
                continue
            path = REPO_ROOT / item["path"]
            if sha256_file(path) != item["sha256"]:
                raise RuntimeError(f"frozen artifact changed: {item['path']}")
    return freeze


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    freeze = verify_freeze()
    builder.SELECTION = SELECTION
    builder.SOURCE_SNAPSHOT = PREFLIGHT
    index = builder.build(
        split="validation",
        ir_root=IR_ROOT,
        input_root=INPUT_ROOT,
        index_path=INDEX,
        check=args.check,
    )
    print(json.dumps({
        "status": "byte_identical" if args.check else "built",
        "projects": len(index["projects"]),
        "model_calls": 0,
        "freeze": freeze["schema_version"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
