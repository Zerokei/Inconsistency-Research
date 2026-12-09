#!/usr/bin/env python3
"""Prepare and execute the isolated experiment 45 smoke v2.

S/H expose one Code Mode surface whose nested tool world is restricted to the
local read-only MCP server.  Generic shell, network, apps and host tools remain
disabled.  J remains tool-free.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any

import run_model as v1
from common45 import (
    EXP_DIR,
    file_manifest,
    load_json,
    manifest_digest,
    relative,
    repo_path,
    sha256_bytes,
    sha256_file,
    write_json,
)


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v2.json"
CODE_MODE_FEATURES = [
    "code_mode",
    "code_mode_host",
    "code_mode_only",
    "code_mode_only_strict_3p_tools",
]
BASE_DISABLED = [feature for feature in v1.DISABLED if feature not in {"code_mode", "code_mode_host"}]
J_DISABLED = BASE_DISABLED + CODE_MODE_FEATURES
COMMON_ENABLED = ["skip_host_skill_discovery", "omit_skill_descriptions"]


class RunnerV2Error(v1.RunnerError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def config_path(value: str | None) -> Path:
    if value is None:
        return DEFAULT_CONFIG
    path = repo_path(value)
    path.relative_to((EXP_DIR / "config").resolve())
    return path


def _validate_binding(binding: dict[str, Any]) -> None:
    path = repo_path(binding["path"])
    if sha256_file(path) != binding["sha256"]:
        raise RunnerV2Error(f"frozen binding changed: {binding['path']}")


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value["status"] != "frozen_before_first_smoke_v2_turn":
        raise RunnerV2Error("run config is not frozen for smoke v2")
    if value["model"] != "gpt-6-luna" or value["reasoning_effort"] != "high":
        raise RunnerV2Error("model must remain gpt-6-luna / high")
    if value["concurrency"] != 1 or value["automatic_semantic_retries"] != 0:
        raise RunnerV2Error("isolation or retry policy changed")
    if value["planned_main_tasks"] != 9 or value["max_cli_tasks"] != 18:
        raise RunnerV2Error("smoke v2 task cardinality changed")
    for binding in value["bindings"].values():
        _validate_binding(binding)
    rows = value["execution_order"]
    if len(rows) != 9 or len({row["attempt_id"] for row in rows}) != 9:
        raise RunnerV2Error("smoke v2 order must contain nine unique attempts")
    expected = {
        (case_id, arm)
        for case_id in value["development_cases"]
        for arm in ("J", "S", "H")
    }
    if {(row["case_id"], row["arm"]) for row in rows} != expected:
        raise RunnerV2Error("smoke v2 order does not cover the 3x3 matrix")
    if set(value["allowed_tools"]["J"]):
        raise RunnerV2Error("judgment arm must have no tools")
    if set(value["allowed_tools"]["S"]) != v1.SOURCE_TOOLS:
        raise RunnerV2Error("source-only tool policy changed")
    if set(value["allowed_tools"]["H"]) != v1.SOURCE_TOOLS | v1.IR_TOOLS:
        raise RunnerV2Error("hybrid tool policy changed")
    policy = value["code_mode_policy"]
    if policy["enabled_arms"] != ["S", "H"] or policy["features"] != CODE_MODE_FEATURES:
        raise RunnerV2Error("Code Mode isolation policy changed")
    canaries = value["tool_delivery_canaries"]
    if {item["arm"] for item in canaries} != {"S", "H"}:
        raise RunnerV2Error("S/H tool-delivery canaries are required")
    row_ids = {row["attempt_id"] for row in rows}
    if any(item["attempt_id"] not in row_ids for item in canaries):
        raise RunnerV2Error("tool-delivery canary is outside the frozen order")
    return value


def request_id(attempt_id: str, retry_suffix: str | None = None) -> str:
    value = f"smoke-v2-{attempt_id}"
    if retry_suffix:
        if not retry_suffix.replace("-", "").isalnum():
            raise RunnerV2Error("retry suffix must be alphanumeric or hyphenated")
        value += f"-{retry_suffix}"
    return value


def prepare_request(
    attempt_id: str,
    run_config_path: Path = DEFAULT_CONFIG,
    retry_suffix: str | None = None,
) -> Path:
    run_config = config(run_config_path)
    rows = {row["attempt_id"]: row for row in run_config["execution_order"]}
    row = rows.get(attempt_id)
    if row is None:
        raise RunnerV2Error(f"attempt is not frozen: {attempt_id}")
    index = v1.input_index(run_config)
    identity = request_id(attempt_id, retry_suffix)
    requests = v1.request_root(run_config)
    payload_path = requests / "payloads" / f"{request_id(attempt_id)}.txt"
    payload = v1.build_payload(row, index)
    if payload_path.exists() and payload_path.read_bytes() != payload:
        raise RunnerV2Error("immutable payload differs")
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    if not payload_path.exists():
        payload_path.write_bytes(payload)

    retry_of = None
    if retry_suffix:
        original_path = requests / f"{request_id(attempt_id)}.json"
        if not original_path.exists():
            raise RunnerV2Error("transport retry requires an original request")
        original = load_json(original_path)
        metadata_path = v1.result_root(run_config) / original["request_id"] / "metadata.json"
        if not metadata_path.exists():
            raise RunnerV2Error("transport retry requires original metadata")
        metadata = load_json(metadata_path)
        if metadata.get("turn_started"):
            raise RunnerV2Error("a started model turn cannot be retried")
        if retry_suffix != "preturn1":
            raise RunnerV2Error("only one pre-turn retry is allowed")
        retry_of = original["request_id"]

    arm = row["arm"]
    task_id = row["task_id"]
    prompts = run_config["arm_prompts"][arm]
    request: dict[str, Any] = {
        "schema_version": "luna-authorization-capability-request-v2",
        "request_id": identity,
        "logical_attempt_id": attempt_id,
        "retry_of": retry_of,
        "phase": "smoke-v2",
        "arm": arm,
        "case_id": row["case_id"],
        "task_id": task_id,
        "replication": row["replication"],
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "model_context_window": run_config["model_context_window"],
        "automatic_semantic_retries": 0,
        "payload": {
            "path": relative(payload_path),
            "sha256": sha256_bytes(payload),
            "bytes": len(payload),
        },
        "instructions": [
            run_config["bindings"]["common_prompt"],
            run_config["bindings"][prompts],
        ],
        "response_schema": run_config["bindings"]["output_schema"],
        "allowed_tools": run_config["allowed_tools"][arm],
        "run_config": {
            "path": relative(run_config_path),
            "sha256": sha256_file(run_config_path),
        },
    }
    if arm == "J":
        judgment = v1.judgment_rows(index)[task_id]
        packet_path = repo_path(judgment["input"]["path"])
        request["judgment_packet"] = {
            "path": judgment["input"]["path"],
            "sha256": judgment["input"]["sha256"],
            "bytes": packet_path.stat().st_size,
        }
        packet = load_json(packet_path)
        request["source_line_counts"] = {
            item["id"]: item["line_count"] for item in packet["sources"]
        }
    else:
        project = v1.project_rows(index)[task_id]
        request["project_view"] = v1.project_view(project, arm)
        request["source_line_counts"] = v1.source_line_counts_for_project(project)
    path = requests / f"{identity}.json"
    immutable = v1.result_root(run_config).exists() and any(v1.result_root(run_config).iterdir())
    write_json(path, request, immutable=immutable)
    return path


def prepare_all(run_config_path: Path = DEFAULT_CONFIG) -> list[Path]:
    run_config = config(run_config_path)
    return [
        prepare_request(row["attempt_id"], run_config_path)
        for row in run_config["execution_order"]
    ]


def fatal_interface_errors(metadata: dict[str, Any]) -> list[str]:
    messages = [str(item.get("message", "")) for item in metadata["item_errors"]]
    markers = (
        "Code Mode is unavailable",
        "code-mode host is disabled",
        "MCP server failed",
        "failed to start MCP",
    )
    return [message for message in messages if any(marker in message for marker in markers)]


def run_request(path: Path, run_config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    run_config = config(run_config_path)
    request = load_json(path)
    if request["run_config"]["path"] != relative(run_config_path):
        raise RunnerV2Error("request belongs to another run config")
    if request["run_config"]["sha256"] != sha256_file(run_config_path):
        raise RunnerV2Error("request run config changed")
    if request["phase"] != "smoke-v2" or request["automatic_semantic_retries"] != 0:
        raise RunnerV2Error("request phase or retry policy changed")
    destination = v1.result_root(run_config) / request["request_id"]
    destination.mkdir(parents=True, exist_ok=True)
    metadata_path = destination / "metadata.json"
    request_hash = sha256_file(path)
    if metadata_path.exists():
        prior = load_json(metadata_path)
        if prior.get("request_sha256") != request_hash:
            raise RunnerV2Error("existing attempt belongs to another request")
        return prior
    if sum(1 for _ in v1.result_root(run_config).glob("*/metadata.json")) >= run_config["max_cli_tasks"]:
        raise RunnerV2Error("CLI task bound exhausted")
    if not v1.CODEX.is_file():
        raise RunnerV2Error("Codex CLI not found")
    payload_path = repo_path(request["payload"]["path"])
    if sha256_file(payload_path) != request["payload"]["sha256"]:
        raise RunnerV2Error("request payload changed")
    if payload_path.stat().st_size != request["payload"]["bytes"]:
        raise RunnerV2Error("request payload size changed")

    env = {key: value for key, value in os.environ.items() if key in v1.SAFE_ENV}
    version = subprocess.run([str(v1.CODEX), "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([str(v1.CODEX), "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerV2Error("working ChatGPT subscription login required")

    arm = request["arm"]
    disabled = J_DISABLED if arm == "J" else BASE_DISABLED
    enabled = COMMON_ENABLED + ([] if arm == "J" else CODE_MODE_FEATURES)
    metadata: dict[str, Any] = {
        "schema_version": "luna-authorization-capability-attempt-v2",
        "status": "starting",
        "request_id": request["request_id"],
        "logical_attempt_id": request["logical_attempt_id"],
        "retry_of": request.get("retry_of"),
        "phase": request["phase"],
        "arm": arm,
        "task_id": request["task_id"],
        "request_path": relative(path),
        "request_sha256": request_hash,
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "started_at": utc(),
        "timeout_seconds": run_config["timeout_seconds"],
        "automatic_semantic_retries": 0,
        "allowed_tools": request["allowed_tools"],
        "tools_disabled": disabled,
        "features_enabled": enabled,
        "code_mode_enabled": arm in {"S", "H"},
        "tool_events": [],
        "item_errors": [],
        "errors": [],
        "turn_started": False,
        "turn_completed": False,
        "cli_version": version.stdout.strip(),
    }
    write_json(metadata_path, metadata)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=f"ac45-v2-{arm.lower()}-") as temp_name:
        work = Path(temp_name)
        try:
            visible = v1.materialize_workspace(request, work)
            write_json(destination / "workspace-manifest.json", {
                "schema_version": "luna-authorization-capability-workspace-v2",
                "arm": arm,
                "task_id": request["task_id"],
                "files": visible,
                "sha256": manifest_digest(visible),
            })
            final_file = work / "response.txt"
            audit_file = work / "tool-audit.jsonl"
            command = [
                str(v1.CODEX), "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json",
                "--color", "never", "--model", request["model"], "--cd", str(work),
                "--output-schema", str(work / "response.schema.json"),
                "--output-last-message", str(final_file),
            ]
            settings: list[tuple[str, Any]] = [
                ("model_reasoning_effort", request["reasoning_effort"]),
                ("forced_login_method", "chatgpt"),
                ("model_provider", "openai"),
                ("model_context_window", request["model_context_window"]),
                ("approval_policy", "never"),
                ("web_search", "disabled"),
                ("project_doc_max_bytes", 0),
                ("model_instructions_file", str(work / "instructions.md")),
                ("developer_instructions", ""),
                ("check_for_update_on_startup", False),
                ("suppress_unstable_features_warning", True),
            ]
            if arm == "J":
                settings.append(("mcp_servers", {}))
            else:
                mcp_args = [
                    str(v1.MCP_SERVER), "--workspace", str(work), "--arm", arm,
                    "--audit-log", str(audit_file), "--query-tool", str(v1.QUERY_TOOL),
                ]
                settings.extend([
                    ("mcp_servers.authz.command", sys.executable),
                    ("mcp_servers.authz.args", mcp_args),
                    ("mcp_servers.authz.enabled", True),
                    ("mcp_servers.authz.startup_timeout_sec", run_config["mcp_startup_timeout_seconds"]),
                    ("mcp_servers.authz.tool_timeout_sec", run_config["mcp_tool_timeout_seconds"]),
                ])
            for key, value in settings:
                command.extend(["-c", f"{key}={v1.toml(value)}"])
            for feature in disabled:
                command.extend(["--disable", feature])
            for feature in enabled:
                command.extend(["--enable", feature])
            command.append("-")
            metadata["cli_arguments"] = [
                item.replace(temp_name, "<isolated-temp-dir>") for item in command[1:]
            ]
            events_path = destination / "events.jsonl"
            stderr_path = destination / "stderr.log"
            with events_path.open("x", encoding="utf-8") as events, stderr_path.open("x", encoding="utf-8") as stderr:
                child = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=events,
                    stderr=stderr,
                    env=env,
                    cwd=work,
                    text=True,
                    start_new_session=True,
                )
                metadata.update(status="running", child_pid=child.pid)
                write_json(metadata_path, metadata)
                try:
                    child.communicate(
                        payload_path.read_text(encoding="utf-8"),
                        timeout=run_config["timeout_seconds"],
                    )
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    metadata["errors"].append("request_timeout")
                metadata["exit_code"] = child.returncode
            v1.parse_events(events_path, metadata)
            audit_raw = audit_file.read_bytes() if audit_file.exists() else b""
            (destination / "tool-audit.jsonl").write_bytes(audit_raw)
            audits = v1.load_tool_audit(
                destination / "tool-audit.jsonl", set(request["allowed_tools"])
            )
            metadata["tool_audit_count"] = len(audits)
            metadata["source_tool_calls"] = sum(
                item["tool"] in v1.SOURCE_TOOLS for item in audits
            )
            metadata["ir_tool_calls"] = sum(item["tool"] in v1.IR_TOOLS for item in audits)
            metadata["tool_error_count"] = sum(bool(item["is_error"]) for item in audits)
            if arm == "J" and (metadata["tool_events"] or audits):
                raise RunnerV2Error("judgment arm used a tool")
            interface_errors = fatal_interface_errors(metadata)
            metadata["fatal_interface_errors"] = interface_errors
            if interface_errors:
                raise RunnerV2Error("Code Mode or MCP interface failed")
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode())
            if (
                metadata.get("exit_code")
                or metadata["errors"]
                or not metadata["turn_started"]
                or not metadata["turn_completed"]
                or not output
            ):
                raise RunnerV2Error("execution, isolation, or output completeness failed")
            parsed = json.loads(output)
            v1.validate_output(request, parsed)
            write_json(destination / "parsed.json", parsed)
            metadata["finding_count"] = len(parsed["findings"])
            metadata["model_verdict"] = parsed["verdict"]
            metadata["usage_missing"] = not bool(metadata.get("usage"))
            metadata["status"] = "ok"
        except Exception as exc:
            metadata["status"] = "failed"
            metadata["errors"].append(str(exc))
        finally:
            metadata["completed_at"] = utc()
            metadata["latency_seconds"] = round(time.monotonic() - started, 3)
            write_json(metadata_path, metadata)
    return metadata


def canary_error(run_config: dict[str, Any], metadata: dict[str, Any]) -> str | None:
    policy = next(
        (
            item
            for item in run_config["tool_delivery_canaries"]
            if item["attempt_id"] == metadata["logical_attempt_id"]
        ),
        None,
    )
    if policy is None:
        return None
    if metadata["status"] != "ok":
        return "canary task failed"
    if metadata.get("source_tool_calls", 0) < policy["minimum_source_tool_calls"]:
        return "source tool-delivery canary was not satisfied"
    if metadata.get("ir_tool_calls", 0) < policy["minimum_ir_tool_calls"]:
        return "IR tool-delivery canary was not satisfied"
    return None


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
        error = canary_error(run_config, metadata)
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
