#!/usr/bin/env python3
"""Run smoke v1.4 with sequence evidence and recoverable query handling."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
from typing import Any

from common50 import EXP_DIR, load_json, parse_anchor, relative, repo_path, write_json
import run_model as base
import run_model_v1_2 as semantic


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v1.4.json"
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
RECOVERABLE_MESSAGES = (
    "query must be non-empty",
    "source/start/end have invalid types",
    "unknown requested source",
    "unknown source id",
    "source window must contain",
    "start exceeds source length",
    "context out of range",
    "limit out of range",
    "result exceeds",
)
MAX_RECOVERABLE_TOOL_ERRORS = 2
BASE_REF_ALLOWED = semantic._ref_allowed

base.ALLOWED_TOOLS = NEW_ALLOWED_TOOLS
base.LAUNCHER = EXP_DIR / "tools/codex_launcher_v1_1.py"
base.MCP_SERVER = EXP_DIR / "tools/mcp_server_v1_1.py"
base.QUERY_TOOL = EXP_DIR / "tools/query_evidence_v1_2.py"


def _ref_allowed_with_blank_gaps(request: dict[str, Any], ref: str, line_counts: dict[str, int], intervals: dict[str, list[tuple[int, int]]]) -> bool:
    if BASE_REF_ALLOWED(ref, line_counts, intervals):
        return True
    source_id, start, end = parse_anchor(ref)
    if source_id not in line_counts or end > line_counts[source_id]:
        return False
    covered = {
        line
        for left, right in intervals.get(source_id, [])
        for line in range(max(start, left), min(end, right) + 1)
    }
    source_path = repo_path(request["project"]["root"]) / "sources" / f"{source_id}.sol"
    if not source_path.is_file():
        return False
    lines = source_path.read_text(encoding="utf-8").splitlines()
    return all(line in covered or not lines[line - 1].strip() for line in range(start, end + 1))


def validate_output_v2_4(request: dict[str, Any], parsed: dict[str, Any], audits: list[dict[str, Any]]) -> None:
    previous = semantic._ref_allowed
    semantic._ref_allowed = lambda ref, line_counts, intervals: _ref_allowed_with_blank_gaps(request, ref, line_counts, intervals)
    try:
        semantic.validate_output_v2_2(request, parsed, audits)
    finally:
        semantic._ref_allowed = previous


def _error_message(audit: dict[str, Any]) -> str:
    path = Path(str(audit.get("result_path", "")))
    if not path.is_file():
        return ""
    try:
        return str(load_json(path).get("message", ""))
    except Exception:
        return ""


def _is_recoverable(audit: dict[str, Any]) -> bool:
    message = _error_message(audit).casefold()
    return any(marker in message for marker in RECOVERABLE_MESSAGES)


@contextmanager
def bindings(recovered: list[dict[str, Any]]):
    previous_validator = base.validate_output
    previous_loader = base.load_audits

    def filtered_loader(path: Path) -> list[dict[str, Any]]:
        values = previous_loader(path)
        candidates = [value for value in values if value.get("is_error") and _is_recoverable(value)]
        allowed = {value["query_id"] for value in candidates[:MAX_RECOVERABLE_TOOL_ERRORS]}
        recovered.extend({**value, "message": _error_message(value)} for value in candidates[:MAX_RECOVERABLE_TOOL_ERRORS])
        return [value for value in values if value.get("query_id") not in allowed]

    base.validate_output = validate_output_v2_4
    base.load_audits = filtered_loader
    try:
        yield
    finally:
        base.validate_output = previous_validator
        base.load_audits = previous_loader


def config_path(value: str | None) -> Path:
    return base.config_path(value) if value else DEFAULT_CONFIG


def run_one(request_path: Path, selected_config: Path) -> dict[str, Any]:
    recovered: list[dict[str, Any]] = []
    with bindings(recovered), base.exclusive_slot():
        metadata = base.run_request(request_path, selected_config)
    request = load_json(request_path)
    destination = base.result_root(base.config(selected_config)) / request["request_id"]
    all_audits = base.load_audits(destination / "tool-audit.jsonl")
    metadata["tool_audit_count"] = len(all_audits)
    metadata["tool_error_count"] = sum(value["is_error"] for value in all_audits)
    metadata["recoverable_tool_error_count"] = len(recovered)
    metadata["recoverable_tool_errors"] = [
        {"query_id": value["query_id"], "tool": value["tool"], "message": value["message"]}
        for value in recovered
    ]
    metadata["fatal_tool_error_count"] = metadata["tool_error_count"] - len(recovered)
    metadata["tool_result_bytes"] = sum(value["result_bytes"] for value in all_audits)
    write_json(destination / "metadata.json", metadata)
    return metadata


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
        metadata = run_one(repo_path(args.request), selected_config)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    failures = 0
    for path in base.prepare_all(selected_config):
        metadata = run_one(path, selected_config)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "status": metadata["status"],
            "verdict": metadata.get("model_verdict"),
            "mechanism": metadata.get("mechanism_verdict"),
            "direction": metadata.get("direction"),
            "tool_calls": metadata.get("tool_audit_count"),
            "recoverable_tool_errors": metadata.get("recoverable_tool_error_count"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
