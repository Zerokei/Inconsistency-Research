#!/usr/bin/env python3
"""Reuse the frozen neutral source-bundle builder for experiment 13.

The reused implementation is content-bound in this experiment's manifest. It
reads only the registered dataset manifest and buggy Solidity bytes; evaluation
data and experiment-12 detector outputs are not inputs.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
BUILDER = ROOT / "experiments" / "12-relational-authorization" / "tools" / "prepare.py"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_builder():
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    expected = manifest["input"]["builder_implementation_sha256"]
    if sha256(BUILDER.read_bytes()) != expected:
        raise RuntimeError("neutral bundle builder differs from the experiment-13 frozen identity")
    spec = importlib.util.spec_from_file_location("experiment13_neutral_builder", BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load neutral bundle builder: {BUILDER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    index = load_builder().prepare(root=ROOT, here=HERE)
    print(json.dumps({
        "prepared": index["sample_count"],
        "registered_cases": index["registered_case_count"],
        "canonical_gt_metadata_not_model_visible": index["canonical_gt_count"],
        "index": str((HERE / "inputs" / "index.json").relative_to(ROOT)),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
