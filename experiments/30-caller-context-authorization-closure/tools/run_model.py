#!/usr/bin/env python3
"""Prepare and run isolated Luna High tasks for experiment 30."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
from typing import Any

from common30 import EXP_DIR, load_json, rel, repo_path, sha256_bytes, sha256_file, write_json


CONFIG = EXP_DIR / "config/run-v1.json"
REQUESTS = EXP_DIR / "requests/luna-v1"
RESULTS = EXP_DIR / "results/raw"
LOCK = EXP_DIR / "results/.runner.lock"
CODEX = Path(
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/"
    "CodexCLI.app/Contents/MacOS/codex"
)
DISABLED = [
    "shell_tool",
    "unified_exec",
    "apps",
    "plugins",
    "hooks",
    "multi_agent",
    "multi_agent_v2",
    "browser_use",
    "browser_use_external",
    "browser_use_full_cdp_access",
    "computer_use",
    "in_app_browser",
    "in_app_chat",
    "in_app_local_automation",
    "image_generation",
    "memories",
    "external_agent_memory_import",
    "shell_snapshot",
    "code_mode",
    "code_mode_host",
    "tool_suggest",
    "workspace_dependencies",
    "goals",
    "skill_search",
    "view_image",
    "sleep_tool",
    "remote_plugin",
]
SAFE_ENV = {
    "PATH",
    "HOME",
    "CODEX_HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "no_proxy",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
}


class RunnerError(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def config() -> dict[str, Any]:
    value = load_json(CONFIG)
    if value["status"] != "frozen_before_first_model_turn":
        raise RunnerError("run config is not frozen")
    if value["model"] != "gpt-6-luna" or value["reasoning_effort"] != "high":
        raise RunnerError("model must remain gpt-6-luna / high")
    if value["tools"] is not False or value["automatic_semantic_retries"] != 0:
        raise RunnerError("tools must be disabled and semantic retries zero")
    if value["concurrency"] != 1 or value["planned_main_tasks"] != 4:
        raise RunnerError("run budget changed")
    for binding in [*value["bindings"].values(), *value["evaluation_bindings"].values()]:
        path = repo_path(binding["path"])
        if sha256_file(path) != binding["sha256"]:
            raise RunnerError(f"frozen binding changed: {binding['path']}")
    gate = load_json(repo_path(value["bindings"]["evidence_gate"]["path"]))
    if gate.get("v3_model_gate") is not True:
        raise RunnerError("relation-level evidence gate did not pass")
    return value


def input_rows(run_config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    index = load_json(repo_path(run_config["bindings"]["input_index"]["path"]))
    return {row["task_id"]: row for row in index["tasks"]}


def request_id(task_id: str, retry_suffix: str | None = None) -> str:
    value = f"luna-v1-{task_id}"
    if retry_suffix:
        if not retry_suffix.replace("-", "").isalnum():
            raise RunnerError("retry suffix must be alphanumeric or hyphenated")
        value += f"-{retry_suffix}"
    return value


def prepare_request(task_id: str, *, retry_suffix: str | None = None) -> Path:
    run_config = config()
    rows = input_rows(run_config)
    if task_id not in rows:
        raise RunnerError(f"input task not frozen: {task_id}")
    row = rows[task_id]
    input_path = repo_path(row["model_input"]["path"])
    if sha256_file(input_path) != row["model_input"]["sha256"]:
        raise RunnerError("frozen model input changed")
    identity = request_id(task_id, retry_suffix)
    request = {
        "schema_version": "caller-context-model-request-v1",
        "request_id": identity,
        "task_id": task_id,
        "arm": "source_only",
        "sample_id": row["sample_id"],
        "opaque_project_id": row["opaque_project_id"],
        "entry_refs": row["entry_refs"],
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "model_context_window": run_config["model_context_window"],
        "tools": False,
        "automatic_semantic_retries": 0,
        "instructions_path": run_config["bindings"]["instructions"]["path"],
        "instructions_sha256": run_config["bindings"]["instructions"]["sha256"],
        "response_schema_path": run_config["bindings"]["response_schema"]["path"],
        "response_schema_sha256": run_config["bindings"]["response_schema"]["sha256"],
        "input_path": row["model_input"]["path"],
        "input_sha256": row["model_input"]["sha256"],
        "input_bytes": row["model_input"]["bytes"],
        "run_config_path": rel(CONFIG),
        "run_config_sha256": sha256_file(CONFIG),
    }
    path = REQUESTS / f"{identity}.json"
    write_json(path, request, immutable=True)
    return path


def prepare_all() -> list[Path]:
    run_config = config()
    return [prepare_request(item["task_id"]) for item in run_config["execution_order"]]


def _attempt_count() -> int:
    return sum(1 for _ in RESULTS.glob("*/metadata.json"))


def _parse_events(path: Path, metadata: dict[str, Any]) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            metadata["errors"].append("malformed_event")
            continue
        kind = event.get("type")
        if kind == "turn.started":
            metadata["turn_started"] = True
        elif kind == "turn.completed":
            metadata["turn_completed"] = True
            metadata["usage"] = event.get("usage", {})
        elif kind in {"turn.failed", "error"}:
            metadata["errors"].append(event)
        item = event.get("item", {})
        if isinstance(item, dict) and item.get("type") not in {
            None,
            "agent_message",
            "reasoning",
            "error",
        }:
            metadata["tool_events"].append(item)


def validate_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "source-task-candidates-v1":
        raise RunnerError("unexpected output schema")
    if parsed.get("task_id") != request["task_id"] or parsed.get("arm") != "source_only":
        raise RunnerError("output identity mismatch")
    reviewed = parsed.get("reviewed_entry_refs")
    if (
        not isinstance(reviewed, list)
        or len(reviewed) != len(set(reviewed))
        or set(reviewed) != set(request["entry_refs"])
    ):
        raise RunnerError("entry review coverage mismatch")
    candidates = parsed.get("candidates")
    if not isinstance(candidates, list) or len(candidates) > 12:
        raise RunnerError("candidate budget violated")
    ids = [item.get("candidate_id") for item in candidates]
    if any(not item for item in ids) or len(ids) != len(set(ids)):
        raise RunnerError("candidate identifiers must be unique and non-empty")
    input_text = repo_path(request["input_path"]).read_text(encoding="utf-8")
    for candidate in candidates:
        entries = candidate.get("entry_refs")
        if not isinstance(entries, list) or not entries or not set(entries) <= set(
            request["entry_refs"]
        ):
            raise RunnerError("candidate cites an unknown entry")
        evidence = candidate.get("evidence_refs")
        if not isinstance(evidence, list) or any(
            not isinstance(item, str) or item not in input_text for item in evidence
        ):
            raise RunnerError("candidate cites evidence absent from input")


@contextmanager
def exclusive_slot():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment 30 model task is running") from exc
        yield


def run_request(path: Path) -> dict[str, Any]:
    run_config = config()
    request = load_json(path)
    if request["run_config_sha256"] != sha256_file(CONFIG):
        raise RunnerError("request belongs to another run config")
    destination = RESULTS / request["request_id"]
    destination.mkdir(parents=True, exist_ok=True)
    metadata_path = destination / "metadata.json"
    request_hash = sha256_file(path)
    if metadata_path.exists():
        prior = load_json(metadata_path)
        if prior.get("request_sha256") != request_hash:
            raise RunnerError("existing attempt belongs to another request")
        return prior
    if _attempt_count() >= run_config["max_cli_tasks"]:
        raise RunnerError("CLI task budget exhausted")
    if not CODEX.is_file():
        raise RunnerError("Codex CLI not found")
    input_path = repo_path(request["input_path"])
    instructions_path = repo_path(request["instructions_path"])
    schema_path = repo_path(request["response_schema_path"])
    for artifact_path, expected in (
        (input_path, request["input_sha256"]),
        (instructions_path, request["instructions_sha256"]),
        (schema_path, request["response_schema_sha256"]),
    ):
        if sha256_file(artifact_path) != expected:
            raise RunnerError(f"request artifact changed: {artifact_path}")
    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run(
        [str(CODEX), "--version"], env=env, capture_output=True, text=True
    )
    login = subprocess.run(
        [str(CODEX), "login", "status"], env=env, capture_output=True, text=True
    )
    if (
        version.returncode
        or login.returncode
        or "Logged in using ChatGPT" not in login.stdout + login.stderr
    ):
        raise RunnerError("working ChatGPT subscription login required")
    metadata: dict[str, Any] = {
        "schema_version": "caller-context-model-attempt-v1",
        "status": "starting",
        "request_id": request["request_id"],
        "task_id": request["task_id"],
        "sample_id": request["sample_id"],
        "arm": "source_only",
        "request_path": rel(path),
        "request_sha256": request_hash,
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "input_bytes": request["input_bytes"],
        "started_at": utc(),
        "timeout_seconds": run_config["timeout_seconds"],
        "automatic_retries": 0,
        "tools_disabled": DISABLED,
        "tool_events": [],
        "errors": [],
        "turn_started": False,
        "turn_completed": False,
        "cli_version": version.stdout.strip(),
    }
    write_json(metadata_path, metadata)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac30-isolated-") as temp_name:
        work = Path(temp_name)
        isolated_instructions = work / "instructions.md"
        isolated_schema = work / "response.schema.json"
        isolated_instructions.write_bytes(instructions_path.read_bytes())
        isolated_schema.write_bytes(schema_path.read_bytes())
        final_file = work / "response.txt"
        command = [
            str(CODEX),
            "exec",
            "--strict-config",
            "--ignore-user-config",
            "--ignore-rules",
            "--skip-git-repo-check",
            "--ephemeral",
            "--sandbox",
            "read-only",
            "--json",
            "--color",
            "never",
            "--model",
            request["model"],
            "--cd",
            str(work),
            "--output-schema",
            str(isolated_schema),
            "--output-last-message",
            str(final_file),
        ]
        settings = {
            "model_reasoning_effort": request["reasoning_effort"],
            "forced_login_method": "chatgpt",
            "model_provider": "openai",
            "model_context_window": request["model_context_window"],
            "approval_policy": "never",
            "web_search": "disabled",
            "project_doc_max_bytes": 0,
            "skills.max_context_tokens": 1,
            "model_instructions_file": str(isolated_instructions),
            "developer_instructions": "",
            "mcp_servers": {},
            "check_for_update_on_startup": False,
        }
        for key, value in settings.items():
            encoded = "{}" if value == {} else json.dumps(value)
            command += ["-c", f"{key}={encoded}"]
        for feature in DISABLED:
            command += ["--disable", feature]
        command += ["--enable", "skip_host_skill_discovery", "-"]
        metadata["cli_arguments"] = [
            item.replace(temp_name, "<isolated-temp-dir>") for item in command[1:]
        ]
        try:
            with (destination / "events.jsonl").open(
                "x", encoding="utf-8"
            ) as events, (destination / "stderr.log").open("x", encoding="utf-8") as stderr:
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
                        input_path.read_text(encoding="utf-8"),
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
            _parse_events(destination / "events.jsonl", metadata)
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode("utf-8"))
            if (
                metadata.get("exit_code")
                or metadata["errors"]
                or metadata["tool_events"]
                or not output
            ):
                raise RunnerError("execution, isolation, or output completeness failed")
            if not metadata.get("usage") and run_config["stop_on_missing_usage"]:
                raise RunnerError("usage missing; budget safety stop")
            parsed = json.loads(output)
            validate_output(request, parsed)
            write_json(destination / "parsed.json", parsed)
            metadata["candidate_count"] = len(parsed["candidates"])
            metadata["model_status"] = parsed["status"]
            metadata["status"] = "ok"
        except Exception as exc:
            metadata["status"] = "failed"
            metadata["errors"].append(str(exc))
        finally:
            metadata["completed_at"] = utc()
            metadata["latency_seconds"] = round(time.monotonic() - started, 3)
            write_json(metadata_path, metadata)
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare-all")
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--task-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = sub.add_parser("run")
    run.add_argument("request")
    sub.add_parser("run-all")
    args = parser.parse_args()
    if args.command == "prepare-all":
        for path in prepare_all():
            print(rel(path))
        return 0
    if args.command == "prepare":
        path = prepare_request(args.task_id, retry_suffix=args.retry_suffix)
        print(rel(path))
        return 0
    if args.command == "run":
        with exclusive_slot():
            metadata = run_request(repo_path(args.request))
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    if args.command == "run-all":
        for path in prepare_all():
            with exclusive_slot():
                metadata = run_request(path)
            print(json.dumps(metadata, ensure_ascii=False, indent=2))
            if metadata["status"] != "ok":
                return 1
        return 0
    raise AssertionError(args.command)


if __name__ == "__main__":
    raise SystemExit(main())
