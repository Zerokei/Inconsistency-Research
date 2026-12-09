#!/usr/bin/env python3
"""Run ABR-2 with the API-compatible v2 response Schema."""

from __future__ import annotations

import importlib.util
from pathlib import Path


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("experiment58_run_taint_v1", HERE / "run_taint.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load ABR-2 v1 runner")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)

runner.VERSION = "v2"
runner.RESPONSE_SCHEMA = HERE.parent / "schema/model-effect-subject-output-v2.schema.json"
runner.runner56.VERSION = "v2"
runner.runner56.RESPONSE_SCHEMA = runner.RESPONSE_SCHEMA


if __name__ == "__main__":
    raise SystemExit(runner.main())
