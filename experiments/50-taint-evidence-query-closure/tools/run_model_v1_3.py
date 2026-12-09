#!/usr/bin/env python3
"""Run smoke v1.3 with principal-binding evidence and v2.2 output semantics."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path

from common50 import EXP_DIR, relative, repo_path
import run_model as base
from run_model_v1_2 import validate_output_v2_2


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v1.3.json"
NEW_ALLOWED_TOOLS = {
    "audit_principal_bindings",
    "compare_authorization_routes",
    "expand_evidence",
    "get_frame",
    "inspect_state",
    "list_sources",
    "read_source",
    "resolve_boundary",
    "search_source",
    "trace_authorization_path",
}

base.ALLOWED_TOOLS = NEW_ALLOWED_TOOLS
base.LAUNCHER = EXP_DIR / "tools/codex_launcher_v1_1.py"
base.MCP_SERVER = EXP_DIR / "tools/mcp_server_v1_1.py"
base.QUERY_TOOL = EXP_DIR / "tools/query_evidence_v1_1.py"


@contextmanager
def bindings():
    previous = base.validate_output
    base.validate_output = validate_output_v2_2
    try:
        yield
    finally:
        base.validate_output = previous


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
    selected_config = config_path(args.config)
    if args.command == "prepare-all":
        for path in base.prepare_all(selected_config):
            print(relative(path))
        return 0
    if args.command == "prepare":
        print(relative(base.prepare_request(args.pipeline_id, selected_config, args.retry_suffix)))
        return 0
    if args.command == "run":
        with bindings(), base.exclusive_slot():
            metadata = base.run_request(repo_path(args.request), selected_config)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    failures = 0
    for path in base.prepare_all(selected_config):
        with bindings(), base.exclusive_slot():
            metadata = base.run_request(path, selected_config)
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
