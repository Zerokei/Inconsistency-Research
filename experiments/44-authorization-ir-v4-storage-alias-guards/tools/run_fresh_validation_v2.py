#!/usr/bin/env python3
"""Build the replacement v4 fresh holdout once, then permit check-only replay."""

from __future__ import annotations

import argparse
import json

import build_ir_v4 as builder
from common44 import EXP_DIR, REPO_ROOT, load_json, sha256_file


FREEZE = EXP_DIR / "config/fresh-validation-freeze-v2.json"
SELECTION = EXP_DIR / "config/fresh-validation-run-v2.json"
PREFLIGHT = EXP_DIR / "results/fresh-validation-preflight-v4.json"
IR_ROOT = EXP_DIR / "results/ir-v4-fresh-validation-v2"
INPUT_ROOT = EXP_DIR / "inputs/ir-v4-fresh-validation-v2"
INDEX = EXP_DIR / "results/fresh-validation-input-index-v2.json"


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


def ensure_first_write() -> None:
    occupied = [path for path in (IR_ROOT, INPUT_ROOT, INDEX) if path.exists()]
    if occupied:
        joined = ", ".join(str(path.relative_to(EXP_DIR)) for path in occupied)
        raise RuntimeError(f"fresh validation v2 was already started: {joined}; use --check")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    freeze = verify_freeze()
    if not args.check:
        ensure_first_write()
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
