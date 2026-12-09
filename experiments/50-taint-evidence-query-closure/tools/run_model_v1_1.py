#!/usr/bin/env python3
"""Run smoke v1.1 with the compatible output schema; v1 remains frozen."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import copy
import json
from pathlib import Path

from common50 import EXP_DIR, relative, repo_path
import run_model as base


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v1.1.json"


def validate_output_v2_1(request: dict, parsed: dict, audits: list[dict]) -> None:
    if parsed.get("schema_version") != "taint-evidence-output-v2.1":
        raise base.RunnerError("unexpected v2.1 output schema")
    compatible = copy.deepcopy(parsed)
    compatible["schema_version"] = "taint-evidence-output-v2"
    base.validate_output_original(request, compatible, audits)


@contextmanager
def bindings():
    previous = base.validate_output
    base.validate_output_original = previous
    base.validate_output = validate_output_v2_1
    try:
        yield
    finally:
        base.validate_output = previous
        delattr(base, "validate_output_original")


def config_path(value: str | None) -> Path:
    return base.config_path(value) if value else DEFAULT_CONFIG


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare-all")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--pipeline-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = commands.add_parser("run")
    run.add_argument("request")
    commands.add_parser("run-all")
    args = parser.parse_args()
    config = config_path(args.config)
    if args.command == "prepare-all":
        for path in base.prepare_all(config):
            print(relative(path))
        return 0
    if args.command == "prepare":
        print(relative(base.prepare_request(args.pipeline_id, config, args.retry_suffix)))
        return 0
    if args.command == "run":
        with bindings(), base.exclusive_slot():
            metadata = base.run_request(repo_path(args.request), config)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    failures = 0
    for path in base.prepare_all(config):
        with bindings(), base.exclusive_slot():
            metadata = base.run_request(path, config)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "status": metadata["status"],
            "verdict": metadata.get("model_verdict"),
            "mechanism": metadata.get("mechanism_verdict"),
            "direction": metadata.get("direction"),
            "tool_calls": metadata.get("tool_audit_count"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

