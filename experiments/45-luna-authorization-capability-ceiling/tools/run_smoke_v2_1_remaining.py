#!/usr/bin/env python3
"""Run the seven post-canary smoke v2.1 tasks with the frozen runner."""

from __future__ import annotations

import json

import run_model as v1
import run_model_v2 as v2
import run_model_v2_1 as v21
from common45 import EXP_DIR, load_json


def require_passed_canaries() -> None:
    run = v21.config()
    raw = EXP_DIR / "results/raw/smoke-v2.1"
    source = load_json(
        raw
        / "smoke-v2.1-s-project45-2f344b90ab90c4f5-v21-r1-preturn1"
        / "metadata.json"
    )
    source_original = load_json(
        raw
        / "smoke-v2.1-s-project45-2f344b90ab90c4f5-v21-r1"
        / "metadata.json"
    )
    hybrid = load_json(
        raw
        / "smoke-v2.1-h-project45-ebd0e942109fa7ef-v21-r1"
        / "metadata.json"
    )
    if source_original.get("turn_started"):
        raise RuntimeError("source preturn retry is not permitted")
    if source.get("retry_of") != source_original.get("request_id"):
        raise RuntimeError("source canary retry linkage is invalid")
    for metadata in (source, hybrid):
        error = v2.canary_error(run, metadata)
        if error:
            raise RuntimeError(f"tool-delivery canary did not pass: {error}")


def main() -> int:
    require_passed_canaries()
    run = v21.config()
    requests = v1.request_root(run)
    paths = [
        requests / f"{v21.request_id(row['attempt_id'])}.json"
        for row in run["execution_order"][2:]
    ]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise RuntimeError(f"frozen smoke request is missing: {missing}")
    failures = 0
    for path in paths:
        with v1.exclusive_slot():
            metadata = v21.run_request(path)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "arm": metadata["arm"],
            "status": metadata["status"],
            "verdict": metadata.get("model_verdict"),
            "findings": metadata.get("finding_count"),
            "source_tool_calls": metadata.get("source_tool_calls"),
            "ir_tool_calls": metadata.get("ir_tool_calls"),
            "usage": metadata.get("usage"),
            "latency_seconds": metadata.get("latency_seconds"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
