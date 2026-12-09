#!/usr/bin/env python3
"""Run the versioned target-identity-preserving lane extractor."""

from __future__ import annotations

import importlib.util
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
V1_RUNNER = REPO_ROOT / "experiments/18-evidence-lane-expansion/tools/run_replay.py"
SPEC = importlib.util.spec_from_file_location("exp18_run_v1", V1_RUNNER)
if SPEC is None or SPEC.loader is None:  # pragma: no cover
    raise RuntimeError(f"cannot import {V1_RUNNER}")
RUN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUN)
RUN.EXTRACTOR = REPO_ROOT / "experiments/18-evidence-lane-expansion/tools/extract_evidence_lanes_v2.py"


if __name__ == "__main__":
    raise SystemExit(RUN.main())
