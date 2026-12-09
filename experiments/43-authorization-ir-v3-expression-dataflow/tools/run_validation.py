#!/usr/bin/env python3
"""Run the frozen v3 validation cohort with the development-frozen encoder."""

from __future__ import annotations

import argparse
import json

import build_ir_v3
from common43 import EXP_DIR, REPO_ROOT, load_json, sha256_file


FREEZE = EXP_DIR / "config/validation-freeze-v3.json"
RUN_SELECTION = EXP_DIR / "config/validation-run-v1.json"
PREFLIGHT = EXP_DIR / "results/validation-preflight-v3.json"
IR_ROOT = EXP_DIR / "results/ir-v3-validation-v1"
INPUT_ROOT = EXP_DIR / "inputs/ir-v3-validation-v1"
INDEX = EXP_DIR / "results/validation-input-index-v1.json"


def verify_freeze() -> dict:
    freeze = load_json(FREEZE)
    for section in ("production", "evaluation", "validation"):
        for item in freeze[section].values():
            if not isinstance(item, dict) or "path" not in item or "sha256" not in item:
                continue
            path = REPO_ROOT / item["path"]
            actual = sha256_file(path)
            if actual != item["sha256"]:
                raise RuntimeError(f"frozen artifact changed: {item['path']}")
    return freeze


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    freeze = verify_freeze()
    index = build_ir_v3.build(
        RUN_SELECTION,
        PREFLIGHT,
        IR_ROOT,
        INPUT_ROOT,
        INDEX,
        split="validation",
        check=args.check,
    )
    print(json.dumps({
        "status": "byte_identical" if args.check else "built",
        "projects": len(index["projects"]),
        "model_calls": 0,
        "production_freeze": freeze["schema_version"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
