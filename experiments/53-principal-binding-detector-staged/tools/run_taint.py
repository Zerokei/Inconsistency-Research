#!/usr/bin/env python3
"""Run isolated gpt-6-luna/high principal-binding Taint tasks."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any

from common53 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, sha256_bytes, sha256_file, stable_id, write_json
from ir_semantics import assertion


EXP50_TOOLS = REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools"
sys.path.insert(0, str(EXP50_TOOLS))
import run_model as base50  # noqa: E402


LOCK = EXP_DIR / "results/.runner.lock"
ALLOWED_TOOLS = {
    "audit_principal_bindings", "compare_authorization_routes", "expand_evidence", "get_frame",
    "inspect_state", "list_sources", "read_source", "resolve_boundary", "search_source",
    "trace_authorization_path",
}
base50.ALLOWED_TOOLS = ALLOWED_TOOLS


class RunnerError(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def config_path(stage: str, version: str = "v1") -> Path:
    return EXP_DIR / f"config/run-{stage}-{version}.json"


def config(stage: str, version: str = "v1") -> dict[str, Any]:
    path = config_path(stage, version)
    value = load_json(path)
    if value.get("schema_version") != "principal-binding-taint-run-v1" or value.get("status") != "frozen_before_first_model_turn":
        raise RunnerError("run config is not frozen")
    if value.get("model") != "gpt-6-luna" or value.get("reasoning_effort") != "high":
        raise RunnerError("model must remain gpt-6-luna/high")
    if value.get("concurrency") != 1 or value.get("automatic_semantic_retries") != 0:
        raise RunnerError("concurrency or retry policy changed")
    if set(value.get("allowed_tools", [])) != ALLOWED_TOOLS:
        raise RunnerError("tool allowlist changed")
    for binding in value["bindings"].values():
        target = REPO_ROOT / binding["path"]
        if sha256_file(target) != binding["sha256"]:
            raise RunnerError(f"frozen binding changed: {binding['path']}")
    if len(value["execution_order"]) != value["planned_tasks"]:
        raise RunnerError("execution order changed")
    return value


def task_index(run_config: dict[str, Any]) -> dict[str, Any]:
    return load_json(REPO_ROOT / run_config["bindings"]["task_index"]["path"])


def task_rows(run_config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["task_id"]: row for row in task_index(run_config)["tasks"]}


def request_root(run_config: dict[str, Any]) -> Path:
    return REPO_ROOT / run_config["requests_root"]


def result_root(run_config: dict[str, Any]) -> Path:
    return REPO_ROOT / run_config["results_root"]


def request_id(pipeline_id: str, retry_suffix: str | None = None) -> str:
    return f"{pipeline_id}-taint" + ("-preturn1" if retry_suffix else "")


def prepare_request(stage: str, pipeline_id: str, retry_suffix: str | None = None, version: str = "v1") -> Path:
    run_config = config(stage, version)
    execution = {row["pipeline_id"]: row for row in run_config["execution_order"]}
    if pipeline_id not in execution:
        raise RunnerError("pipeline is not frozen")
    row = execution[pipeline_id]
    task_row = task_rows(run_config)[row["task_id"]]
    input_path = REPO_ROOT / task_row["input"]["path"]
    if sha256_file(input_path) != task_row["input"]["sha256"]:
        raise RunnerError("task input changed")
    payload = (
        f"TASK_ID: {row['task_id']}\nCLAIM_ID: {row['claim_id']}\n\n"
        "Review this neutral principal-binding claim. Query complete registered source whenever the focused closure does not resolve a material fact.\n\n"
        "BEGIN TAINT TASK\n"
        + input_path.read_text(encoding="utf-8")
        + "END TAINT TASK\n"
    ).encode()
    requests = request_root(run_config)
    payload_path = requests / "payloads" / f"{request_id(pipeline_id)}.txt"
    if payload_path.exists() and payload_path.read_bytes() != payload:
        raise RunnerError("immutable payload differs")
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    if not payload_path.exists():
        payload_path.write_bytes(payload)

    retry_of = None
    if retry_suffix:
        if retry_suffix != "preturn1":
            raise RunnerError("only preturn1 retry is allowed")
        original_path = requests / f"{request_id(pipeline_id)}.json"
        if not original_path.is_file():
            raise RunnerError("transport retry requires original request")
        original = load_json(original_path)
        metadata_path = result_root(run_config) / original["request_id"] / "metadata.json"
        if not metadata_path.is_file() or load_json(metadata_path).get("turn_started"):
            raise RunnerError("only a non-started turn can be retried")
        retry_count = sum(1 for path in result_root(run_config).glob("*-preturn1/metadata.json") if path.is_file())
        if retry_count >= run_config["max_transport_retries"]:
            raise RunnerError("stage transport retry budget exhausted")
        retry_of = original["request_id"]

    identity = request_id(pipeline_id, retry_suffix)
    request = {
        "schema_version": "principal-binding-taint-request-v1",
        "request_id": identity,
        "logical_attempt_id": pipeline_id,
        "retry_of": retry_of,
        "stage_id": stage,
        "task_id": row["task_id"],
        "claim_id": row["claim_id"],
        "project_id": row["project_id"],
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "model_context_window": run_config["model_context_window"],
        "payload": {"path": str(payload_path.relative_to(REPO_ROOT)), "sha256": sha256_bytes(payload), "bytes": len(payload)},
        "instructions": [run_config["bindings"]["prompt"]],
        "response_schema": run_config["bindings"]["response_schema"],
        "allowed_tools": sorted(ALLOWED_TOOLS),
        "project": task_row["project"],
        "run_config": {"path": str(config_path(stage, version).relative_to(REPO_ROOT)), "sha256": sha256_file(config_path(stage, version))},
    }
    output = requests / f"{identity}.json"
    write_json(output, request, check=output.exists())
    return output


def prepare_all(stage: str, version: str = "v1") -> list[Path]:
    run_config = config(stage, version)
    return [prepare_request(stage, row["pipeline_id"], version=version) for row in run_config["execution_order"]]


def semantic_assertion_from_text(text: str, refs: list[str], status: str = "derived_fact") -> dict[str, Any]:
    return assertion(text, status, refs)


def convert_verdict(raw: dict[str, Any], claim: dict[str, Any]) -> dict[str, Any]:
    refs = list(dict.fromkeys(raw["evidence_used"]))
    principals = []
    for item in raw["resolved_principals"]:
        principals.append({
            "principal_id": stable_id("principal", claim["claim_id"], item["role"], item["expression"]),
            "role": item["role"],
            "expression": item["expression"],
            "assertion": semantic_assertion_from_text(
                f"{item['role']} is resolved as {item['expression']}",
                item["evidence_refs"],
                "source_fact" if item["evidence_refs"] else "derived_fact",
            ),
        })
    return {
        "schema_version": "authorization-risk-verdict-v1",
        "claim_id": raw["claim_id"],
        "mechanism_state": raw["mechanism_state"],
        "policy_state": raw["policy_state"],
        "overall_status": raw["overall_status"],
        "resolved_direction": raw["resolved_direction"],
        "resolved_principals": principals,
        "resolved_call_trace": claim["execution_hypothesis"]["frames"],
        "resolved_effect": semantic_assertion_from_text(raw["resolved_effect"], refs),
        "expected_relation_assessment": semantic_assertion_from_text(raw["expected_relation_assessment"], refs),
        "observed_relation_assessment": semantic_assertion_from_text(raw["observed_relation_assessment"], refs),
        "exact_violation": semantic_assertion_from_text(raw["exact_violation"], refs),
        "feasibility_conditions": [semantic_assertion_from_text(item, refs) for item in raw["feasibility_conditions"]],
        "benign_boundary": semantic_assertion_from_text(raw["benign_boundary"], refs),
        "evidence_used": refs,
        "remaining_gaps": raw["remaining_gaps"],
        "query_log": raw["query_log"],
    }


def validate_raw(raw: dict[str, Any], request: dict[str, Any], audits: list[dict[str, Any]]) -> None:
    required = {
        "schema_version", "claim_id", "mechanism_state", "policy_state", "overall_status", "resolved_direction",
        "resolved_principals", "resolved_effect", "expected_relation_assessment", "observed_relation_assessment",
        "exact_violation", "feasibility_conditions", "benign_boundary", "evidence_used", "remaining_gaps", "query_log",
    }
    if set(raw) != required or raw["schema_version"] != "principal-binding-model-taint-output-v1":
        raise RunnerError("raw verdict schema mismatch")
    if raw["claim_id"] != request["claim_id"]:
        raise RunnerError("claim identity mismatch")
    if raw["overall_status"] in {"confirmed", "conditional"} and raw["mechanism_state"] != "confirmed":
        raise RunnerError("positive/conditional status lacks confirmed mechanism")
    if raw["overall_status"] == "confirmed" and raw["policy_state"] != "supported":
        raise RunnerError("confirmed status lacks supported policy")
    if raw["overall_status"] == "refuted" and (raw["mechanism_state"] != "refuted" or raw["resolved_direction"] != "none"):
        raise RunnerError("refuted verdict is inconsistent")
    if raw["overall_status"] == "unresolved" and raw["mechanism_state"] == "refuted":
        raise RunnerError("unresolved status conflicts with refuted mechanism")
    successful_ids = {item["query_id"] for item in audits if not item["is_error"]}
    logged_ids = {
        match.group(0)
        for item in raw["query_log"]
        for match in [re.match(r"Q\d+", item)]
        if match
    }
    if not logged_ids.issubset(successful_ids):
        raise RunnerError("query log cites missing or failed query")
    if not any(item["tool"] == "audit_principal_bindings" and not item["is_error"] for item in audits):
        raise RunnerError("required principal-binding audit was not performed")


def adjudicate_existing(stage: str, path: Path, version: str = "v1") -> dict[str, Any]:
    run_config = config(stage, version)
    request = load_json(path)
    destination = result_root(run_config) / request["request_id"]
    metadata_path = destination / "metadata.json"
    output_path = destination / "output.txt"
    if not metadata_path.is_file() or not output_path.is_file():
        raise RunnerError("completed raw attempt is required")
    metadata = load_json(metadata_path)
    if not metadata.get("turn_completed"):
        raise RunnerError("only a completed model turn can be deterministically adjudicated")
    audits = base50.load_audits(destination / "tool-audit.jsonl")
    raw = json.loads(output_path.read_text(encoding="utf-8"))
    validate_raw(raw, request, audits)
    task = load_json(REPO_ROOT / task_rows(run_config)[request["task_id"]]["input"]["path"])
    verdict = convert_verdict(raw, task["claim_snapshot"])
    write_json(destination / "parsed.json", raw)
    write_json(destination / "verdict.json", verdict)
    resolution = {
        "schema_version": "principal-binding-attempt-resolution-v1",
        "request_id": request["request_id"],
        "raw_attempt_metadata_sha256": sha256_file(metadata_path),
        "raw_output_sha256": sha256_file(output_path),
        "resolution": "accepted_without_model_retry",
        "reason": "Model emitted a valid query-log entry using the form 'Qnnn: description'; the original validator accepted only a bare query ID.",
        "mechanism_state": verdict["mechanism_state"],
        "policy_state": verdict["policy_state"],
        "overall_status": verdict["overall_status"],
        "resolved_direction": verdict["resolved_direction"],
    }
    write_json(destination / "resolution.json", resolution)
    return resolution


@contextmanager
def exclusive_slot():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment-53 model task is running") from exc
        yield


def run_request(stage: str, path: Path, version: str = "v1") -> dict[str, Any]:
    run_config = config(stage, version)
    request = load_json(path)
    destination = result_root(run_config) / request["request_id"]
    destination.mkdir(parents=True, exist_ok=True)
    metadata_path = destination / "metadata.json"
    request_hash = sha256_file(path)
    if metadata_path.exists():
        prior = load_json(metadata_path)
        if prior.get("request_sha256") != request_hash:
            raise RunnerError("existing result belongs to another request")
        return prior
    if sum(1 for _ in result_root(run_config).glob("*/metadata.json")) >= run_config["max_cli_attempts"]:
        raise RunnerError("CLI attempt bound exhausted")

    launcher_path = REPO_ROOT / run_config["bindings"]["launcher"]["path"]
    mcp_path = REPO_ROOT / run_config["bindings"]["mcp_server"]["path"]
    query_path = REPO_ROOT / run_config["bindings"]["query_tool"]["path"]
    launcher = [sys.executable, str(launcher_path)]
    env = {key: value for key, value in os.environ.items() if key in base50.SAFE_ENV}
    version = subprocess.run([*launcher, "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([*launcher, "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required")

    payload_path = REPO_ROOT / request["payload"]["path"]
    if sha256_file(payload_path) != request["payload"]["sha256"]:
        raise RunnerError("payload changed")
    metadata: dict[str, Any] = {
        "schema_version": "principal-binding-taint-attempt-v1",
        "status": "starting",
        "request_id": request["request_id"],
        "logical_attempt_id": request["logical_attempt_id"],
        "request_path": str(path.relative_to(REPO_ROOT)),
        "request_sha256": request_hash,
        "task_id": request["task_id"],
        "claim_id": request["claim_id"],
        "project_id": request["project_id"],
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "started_at": utc(),
        "turn_started": False,
        "turn_completed": False,
        "errors": [],
        "item_errors": [],
        "tool_events": [],
        "cli_version": version.stdout.strip(),
    }
    write_json(metadata_path, metadata)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac53-taint-") as temp_name:
        work = Path(temp_name)
        try:
            base50.materialize_workspace(request, work)
            final_file = work / "response.txt"
            audit_file = work / "tool-audit.jsonl"
            query_results = work / "query-results"
            command = [
                *launcher, "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json", "--color", "never",
                "--model", request["model"], "--cd", str(work), "--output-schema", str(work / "response.schema.json"),
                "--output-last-message", str(final_file),
            ]
            settings = [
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
                ("mcp_servers.evidence.command", sys.executable),
                ("mcp_servers.evidence.args", [
                    str(mcp_path), "--workspace", str(work), "--audit-log", str(audit_file),
                    "--result-dir", str(query_results), "--query-tool", str(query_path),
                ]),
                ("mcp_servers.evidence.enabled", True),
                ("mcp_servers.evidence.startup_timeout_sec", run_config["mcp_startup_timeout_seconds"]),
                ("mcp_servers.evidence.tool_timeout_sec", run_config["mcp_tool_timeout_seconds"]),
            ]
            for key, value in settings:
                command.extend(["-c", f"{key}={base50.toml(value)}"])
            for feature in base50.DISABLED:
                command.extend(["--disable", feature])
            for feature in ["skip_host_skill_discovery", "omit_skill_descriptions", *base50.CODE_MODE_FEATURES]:
                command.extend(["--enable", feature])
            command.append("-")
            events_path = destination / "events.jsonl"
            stderr_path = destination / "stderr.log"
            with events_path.open("x", encoding="utf-8") as events, stderr_path.open("x", encoding="utf-8") as stderr:
                child = subprocess.Popen(
                    command, stdin=subprocess.PIPE, stdout=events, stderr=stderr, env=env, cwd=work,
                    text=True, start_new_session=True,
                )
                metadata.update(status="running", child_pid=child.pid)
                write_json(metadata_path, metadata)
                try:
                    child.communicate(payload_path.read_text(encoding="utf-8"), timeout=run_config["timeout_seconds"])
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    metadata["errors"].append("request_timeout")
                metadata["exit_code"] = child.returncode
            base50.parse_events(events_path, metadata)
            if audit_file.exists():
                shutil.copyfile(audit_file, destination / "tool-audit.jsonl")
            audits = base50.load_audits(destination / "tool-audit.jsonl")
            if query_results.exists():
                shutil.copytree(query_results, destination / "query-results")
            metadata["tool_audit_count"] = len(audits)
            metadata["tool_error_count"] = sum(item["is_error"] for item in audits)
            metadata["tool_result_bytes"] = sum(item["result_bytes"] for item in audits)
            if len(audits) > run_config["max_tool_calls_per_turn"]:
                raise RunnerError("tool-call ceiling exceeded")
            if any(item["result_bytes"] > run_config["max_tool_result_bytes"] for item in audits):
                raise RunnerError("tool-result byte ceiling exceeded")
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode())
            if metadata.get("exit_code") or metadata["errors"] or not metadata["turn_started"] or not metadata["turn_completed"] or not output:
                raise RunnerError("execution, isolation, or output completeness failed")
            raw = json.loads(output)
            validate_raw(raw, request, audits)
            task = load_json(REPO_ROOT / task_rows(run_config)[request["task_id"]]["input"]["path"])
            verdict = convert_verdict(raw, task["claim_snapshot"])
            write_json(destination / "parsed.json", raw)
            write_json(destination / "verdict.json", verdict)
            metadata.update(
                status="ok",
                mechanism_state=verdict["mechanism_state"],
                policy_state=verdict["policy_state"],
                overall_status=verdict["overall_status"],
                resolved_direction=verdict["resolved_direction"],
            )
        except Exception as exc:
            metadata["status"] = "failed"
            metadata["errors"].append(str(exc))
        finally:
            metadata["completed_at"] = utc()
            metadata["latency_seconds"] = round(time.monotonic() - started, 3)
            write_json(metadata_path, metadata)
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=["PB-0", "PB-1", "PB-2", "PB-3"])
    parser.add_argument("--run-version", default="v1", choices=["v1", "v1.1"])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare-all")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--pipeline-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = commands.add_parser("run")
    run.add_argument("request")
    adjudicate = commands.add_parser("adjudicate-existing")
    adjudicate.add_argument("request")
    commands.add_parser("run-all")
    args = parser.parse_args()
    if args.command == "prepare-all":
        for path in prepare_all(args.stage, args.run_version):
            print(path.relative_to(REPO_ROOT))
        return 0
    if args.command == "prepare":
        print(prepare_request(args.stage, args.pipeline_id, args.retry_suffix, args.run_version).relative_to(REPO_ROOT))
        return 0
    if args.command == "run":
        with exclusive_slot():
            metadata = run_request(args.stage, REPO_ROOT / args.request, args.run_version)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    if args.command == "adjudicate-existing":
        resolution = adjudicate_existing(args.stage, REPO_ROOT / args.request, args.run_version)
        print(json.dumps(resolution, ensure_ascii=False, indent=2))
        return 0
    failures = 0
    for path in prepare_all(args.stage, args.run_version):
        with exclusive_slot():
            metadata = run_request(args.stage, path, args.run_version)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "claim_id": metadata["claim_id"],
            "project_id": metadata["project_id"],
            "status": metadata["status"],
            "mechanism_state": metadata.get("mechanism_state"),
            "overall_status": metadata.get("overall_status"),
            "direction": metadata.get("resolved_direction"),
            "tool_calls": metadata.get("tool_audit_count"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
