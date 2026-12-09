#!/usr/bin/env python3
"""Execute smoke v2.1 using the frozen v2 runner plus MCP approval repair."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
from typing import Any

import codex_v2_1_launcher as launcher
import run_model as v1
import run_model_v2 as v2
from common45 import EXP_DIR, load_json, relative, repo_path, sha256_file, write_json


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v2.1.json"
LAUNCHER = EXP_DIR / "tools/codex_v2_1_launcher.py"


class RunnerV21Error(v2.RunnerV2Error):
    pass


def _validate_binding(binding: dict[str, Any]) -> None:
    path = repo_path(binding["path"])
    if sha256_file(path) != binding["sha256"]:
        raise RunnerV21Error(f"frozen binding changed: {binding['path']}")


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value["status"] != "frozen_before_first_smoke_v2_1_turn":
        raise RunnerV21Error("run config is not frozen for smoke v2.1")
    if value["model"] != "gpt-6-luna" or value["reasoning_effort"] != "high":
        raise RunnerV21Error("model must remain gpt-6-luna / high")
    if value["concurrency"] != 1 or value["automatic_semantic_retries"] != 0:
        raise RunnerV21Error("isolation or retry policy changed")
    if value["planned_main_tasks"] != 9 or value["max_cli_tasks"] != 18:
        raise RunnerV21Error("smoke v2.1 task cardinality changed")
    for binding in value["bindings"].values():
        _validate_binding(binding)
    rows = value["execution_order"]
    if len(rows) != 9 or len({row["attempt_id"] for row in rows}) != 9:
        raise RunnerV21Error("smoke v2.1 order must contain nine unique attempts")
    expected = {
        (case_id, arm)
        for case_id in value["development_cases"]
        for arm in ("J", "S", "H")
    }
    if {(row["case_id"], row["arm"]) for row in rows} != expected:
        raise RunnerV21Error("smoke v2.1 order does not cover the 3x3 matrix")
    if set(value["allowed_tools"]["J"]):
        raise RunnerV21Error("judgment arm must have no tools")
    if set(value["allowed_tools"]["S"]) != v1.SOURCE_TOOLS:
        raise RunnerV21Error("source-only tool policy changed")
    if set(value["allowed_tools"]["H"]) != v1.SOURCE_TOOLS | v1.IR_TOOLS:
        raise RunnerV21Error("hybrid tool policy changed")
    approval = value["mcp_approval_policy"]
    if approval["default_tools_approval_mode"] != "approve":
        raise RunnerV21Error("local read-only MCP must be pre-approved")
    expected_approval = {
        "S": v1.SOURCE_TOOLS,
        "H": v1.SOURCE_TOOLS | v1.IR_TOOLS,
    }
    if {
        arm: set(tools)
        for arm, tools in approval["enabled_tools_by_arm"].items()
    } != expected_approval:
        raise RunnerV21Error("arm-specific MCP approval allowlist changed")
    if value["code_mode_policy"]["features"] != v2.CODE_MODE_FEATURES:
        raise RunnerV21Error("Code Mode policy changed")
    canaries = value["tool_delivery_canaries"]
    if {item["arm"] for item in canaries} != {"S", "H"}:
        raise RunnerV21Error("S/H tool-delivery canaries are required")
    return value


def config_path(value: str | None) -> Path:
    if value is None:
        return DEFAULT_CONFIG
    path = repo_path(value)
    path.relative_to((EXP_DIR / "config").resolve())
    return path


def request_id(attempt_id: str, retry_suffix: str | None = None) -> str:
    value = f"smoke-v2.1-{attempt_id}"
    if retry_suffix:
        if not retry_suffix.replace("-", "").isalnum():
            raise RunnerV21Error("retry suffix must be alphanumeric or hyphenated")
        value += f"-{retry_suffix}"
    return value


@contextmanager
def v2_bindings(*, use_launcher: bool = False):
    """Scope the v2 library substitutions to one deterministic operation."""
    previous_config = v2.config
    previous_request_id = v2.request_id
    previous_codex = v2.v1.CODEX
    v2.config = config
    v2.request_id = request_id
    if use_launcher:
        v2.v1.CODEX = LAUNCHER
    try:
        yield
    finally:
        v2.config = previous_config
        v2.request_id = previous_request_id
        v2.v1.CODEX = previous_codex


def prepare_request(
    attempt_id: str,
    run_config_path: Path = DEFAULT_CONFIG,
    retry_suffix: str | None = None,
) -> Path:
    with v2_bindings():
        path = v2.prepare_request(attempt_id, run_config_path, retry_suffix)
    request = load_json(path)
    request["runner_revision"] = "v2.1"
    request["repair_scope"] = "local_read_only_mcp_approval_boundary"
    immutable = v1.result_root(config(run_config_path)).exists() and any(
        v1.result_root(config(run_config_path)).iterdir()
    )
    write_json(path, request, immutable=immutable)
    return path


def prepare_all(run_config_path: Path = DEFAULT_CONFIG) -> list[Path]:
    run_config = config(run_config_path)
    return [
        prepare_request(row["attempt_id"], run_config_path)
        for row in run_config["execution_order"]
    ]


def failed_mcp_events(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item
        for item in metadata.get("tool_events", [])
        if item.get("type") == "mcp_tool_call" and item.get("status") == "failed"
    ]


def run_request(path: Path, run_config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    with v2_bindings(use_launcher=True):
        metadata = v2.run_request(path, run_config_path)
    failures = failed_mcp_events(metadata)
    metadata["runner_revision"] = "v2.1"
    metadata["mcp_default_tools_approval_mode"] = "approve"
    metadata["effective_cli_arguments"] = launcher.effective_args(
        metadata.get("cli_arguments", [])
    )
    metadata["failed_mcp_tool_events"] = failures
    if failures:
        metadata["status"] = "failed"
        message = "one or more MCP calls failed before reaching the read-only server"
        if message not in metadata["errors"]:
            metadata["errors"].append(message)
    run_config = config(run_config_path)
    metadata_path = v1.result_root(run_config) / metadata["request_id"] / "metadata.json"
    write_json(metadata_path, metadata)
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", dest="config_value")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare-all")
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--attempt-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = sub.add_parser("run")
    run.add_argument("request")
    sub.add_parser("run-all")
    args = parser.parse_args()
    run_config_path = config_path(args.config_value)
    if args.command == "prepare-all":
        for path in prepare_all(run_config_path):
            print(relative(path))
        return 0
    if args.command == "prepare":
        print(relative(prepare_request(args.attempt_id, run_config_path, args.retry_suffix)))
        return 0
    if args.command == "run":
        with v1.exclusive_slot():
            metadata = run_request(repo_path(args.request), run_config_path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1

    run_config = config(run_config_path)
    failures = 0
    for path in prepare_all(run_config_path):
        with v1.exclusive_slot():
            metadata = run_request(path, run_config_path)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "arm": metadata["arm"],
            "status": metadata["status"],
            "verdict": metadata.get("model_verdict"),
            "findings": metadata.get("finding_count"),
            "source_tool_calls": metadata.get("source_tool_calls"),
            "ir_tool_calls": metadata.get("ir_tool_calls"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
        error = v2.canary_error(run_config, metadata)
        if error:
            print(json.dumps({
                "status": "halted_by_tool_delivery_canary",
                "logical_attempt_id": metadata["logical_attempt_id"],
                "reason": error,
            }, ensure_ascii=False), flush=True)
            return 2
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
