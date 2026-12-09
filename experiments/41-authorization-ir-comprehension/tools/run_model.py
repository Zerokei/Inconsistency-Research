#!/usr/bin/env python3
"""Prepare and run the four isolated Luna High comprehension turns."""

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

from common41 import (
    EXP_DIR,
    directory_digest,
    load_json,
    parse_anchor,
    relative,
    repo_path,
    sha256_bytes,
    sha256_file,
    write_json,
)


CONFIG = EXP_DIR / "config/run-v1.json"
REQUESTS = EXP_DIR / "requests/luna-v1"
RESULTS = EXP_DIR / "results/raw"
LOCK = EXP_DIR / "results/.runner.lock"
CODEX = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")
QUESTION_IDS = {"role_state", "entry_effect", "check_scope", "cross_frame", "uncertainty"}
DISABLED = [
    "shell_tool", "unified_exec", "apps", "plugins", "hooks", "multi_agent", "multi_agent_v2",
    "browser_use", "browser_use_external", "browser_use_full_cdp_access", "computer_use",
    "in_app_browser", "in_app_chat", "in_app_local_automation", "image_generation", "memories",
    "external_agent_memory_import", "shell_snapshot", "code_mode", "code_mode_host", "tool_suggest",
    "workspace_dependencies", "goals", "skill_search", "view_image", "sleep_tool", "remote_plugin",
]
SAFE_ENV = {
    "PATH", "HOME", "CODEX_HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy",
    "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
}


class RunnerError(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_binding(binding: dict[str, Any]) -> None:
    path = repo_path(binding["path"])
    if binding.get("kind") == "directory":
        digest, file_count = directory_digest(path)
        if digest != binding["sha256"] or file_count != binding["file_count"]:
            raise RunnerError(f"frozen directory binding changed: {binding['path']}")
    elif sha256_file(path) != binding["sha256"]:
        raise RunnerError(f"frozen binding changed: {binding['path']}")


def config() -> dict[str, Any]:
    value = load_json(CONFIG)
    if value["status"] != "frozen_before_first_model_turn":
        raise RunnerError("run config is not frozen")
    if value["model"] != "gpt-6-luna" or value["reasoning_effort"] != "high":
        raise RunnerError("model must remain gpt-6-luna / high")
    if value["tools"] is not False or value["automatic_semantic_retries"] != 0 or value["concurrency"] != 1:
        raise RunnerError("isolation policy changed")
    if value["planned_main_tasks"] != 4 or value["max_cli_tasks"] != 4:
        raise RunnerError("run budget changed")
    for binding in value["bindings"].values():
        if isinstance(binding, dict) and "path" in binding:
            _validate_binding(binding)
    for binding in value["fact_store_bindings"].values():
        _validate_binding(binding)
    for binding in value["evaluation_bindings"].values():
        _validate_binding(binding)
    rows = value["execution_order"]
    if len(rows) != 4 or len({row["attempt_id"] for row in rows}) != 4:
        raise RunnerError("execution order must contain four unique attempts")
    if {(row["task_id"], row["representation"]) for row in rows} != {
        ("project-a", "source"), ("project-a", "ir"), ("project-b", "source"), ("project-b", "ir")
    }:
        raise RunnerError("execution order does not cover the 2x2 comparison")
    for row in rows:
        input_path = repo_path(row["input"]["path"])
        if sha256_file(input_path) != row["input"]["sha256"] or input_path.stat().st_size != row["input"]["bytes"]:
            raise RunnerError(f"frozen input changed: {row['attempt_id']}")
    return value


def attempt_rows(run_config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["attempt_id"]: row for row in run_config["execution_order"]}


def prepare_request(attempt_id: str) -> Path:
    run_config = config()
    row = attempt_rows(run_config).get(attempt_id)
    if row is None:
        raise RunnerError(f"attempt is not frozen: {attempt_id}")
    request = {
        "schema_version": "authorization-ir-comprehension-request-v1",
        "request_id": f"luna-v1-{attempt_id}",
        "attempt_id": attempt_id,
        "task_id": row["task_id"],
        "representation": row["representation"],
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "model_context_window": run_config["model_context_window"],
        "tools": False,
        "automatic_semantic_retries": 0,
        "instructions_path": run_config["bindings"]["instructions"]["path"],
        "instructions_sha256": run_config["bindings"]["instructions"]["sha256"],
        "response_schema_path": run_config["bindings"]["response_schema"]["path"],
        "response_schema_sha256": run_config["bindings"]["response_schema"]["sha256"],
        "input_path": row["input"]["path"],
        "input_sha256": row["input"]["sha256"],
        "input_bytes": row["input"]["bytes"],
        "source_line_counts": row["source_line_counts"],
        "run_config_path": relative(CONFIG),
        "run_config_sha256": sha256_file(CONFIG),
    }
    path = REQUESTS / f"{request['request_id']}.json"
    raw_exists = RESULTS.exists() and any(RESULTS.iterdir())
    write_json(path, request, immutable=raw_exists)
    return path


def prepare_all() -> list[Path]:
    run_config = config()
    return [prepare_request(row["attempt_id"]) for row in run_config["execution_order"]]


def validate_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "authorization-ir-comprehension-v1":
        raise RunnerError("unexpected output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RunnerError("output task identity mismatch")
    answers = parsed.get("answers")
    if not isinstance(answers, list) or len(answers) != 5:
        raise RunnerError("answer cardinality mismatch")
    answer_ids = [item.get("question_id") for item in answers]
    if len(answer_ids) != len(set(answer_ids)) or set(answer_ids) != QUESTION_IDS:
        raise RunnerError("question coverage mismatch")
    observation_ids: list[str] = []
    line_counts = request["source_line_counts"]
    for answer in answers:
        observations = answer.get("observations")
        if not isinstance(observations, list) or not 1 <= len(observations) <= 10:
            raise RunnerError("observation cardinality mismatch")
        for observation in observations:
            observation_ids.append(observation.get("observation_id"))
            if not observation.get("claim", "").strip():
                raise RunnerError("empty claim")
            refs = observation.get("evidence_refs")
            if not isinstance(refs, list) or not refs:
                raise RunnerError("claim lacks evidence")
            for ref in refs:
                source_id, start, end = parse_anchor(ref)
                if source_id not in line_counts or end > line_counts[source_id]:
                    raise RunnerError(f"citation outside registered input: {ref}")
    if any(not value for value in observation_ids) or len(observation_ids) != len(set(observation_ids)):
        raise RunnerError("observation identifiers must be globally unique")


def parse_events(path: Path, metadata: dict[str, Any]) -> None:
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
        if not isinstance(item, dict):
            continue
        if item.get("type") == "error":
            metadata["item_errors"].append(item)
        elif item.get("type") not in {None, "agent_message", "reasoning"}:
            metadata["tool_events"].append(item)


@contextmanager
def exclusive_slot():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment 41 model task is running") from exc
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
    if sum(1 for _ in RESULTS.glob("*/metadata.json")) >= run_config["max_cli_tasks"]:
        raise RunnerError("CLI task budget exhausted")
    if not CODEX.is_file():
        raise RunnerError("Codex CLI not found")
    input_path = repo_path(request["input_path"])
    instructions_path = repo_path(request["instructions_path"])
    schema_path = repo_path(request["response_schema_path"])
    for artifact, expected in (
        (input_path, request["input_sha256"]),
        (instructions_path, request["instructions_sha256"]),
        (schema_path, request["response_schema_sha256"]),
    ):
        if sha256_file(artifact) != expected:
            raise RunnerError(f"request artifact changed: {artifact}")
    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run([str(CODEX), "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([str(CODEX), "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required")
    metadata: dict[str, Any] = {
        "schema_version": "authorization-ir-comprehension-attempt-v1",
        "status": "starting",
        "request_id": request["request_id"],
        "attempt_id": request["attempt_id"],
        "task_id": request["task_id"],
        "representation": request["representation"],
        "request_path": relative(path),
        "request_sha256": request_hash,
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "input_bytes": request["input_bytes"],
        "started_at": utc(),
        "timeout_seconds": run_config["timeout_seconds"],
        "automatic_retries": 0,
        "tools_disabled": DISABLED,
        "tool_events": [],
        "item_errors": [],
        "errors": [],
        "turn_started": False,
        "turn_completed": False,
        "cli_version": version.stdout.strip(),
    }
    write_json(metadata_path, metadata)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac41-isolated-") as temp_name:
        work = Path(temp_name)
        isolated_instructions = work / "instructions.md"
        isolated_schema = work / "response.schema.json"
        isolated_instructions.write_bytes(instructions_path.read_bytes())
        isolated_schema.write_bytes(schema_path.read_bytes())
        final_file = work / "response.txt"
        command = [
            str(CODEX), "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
            "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json", "--color", "never",
            "--model", request["model"], "--cd", str(work), "--output-schema", str(isolated_schema),
            "--output-last-message", str(final_file),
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
            command += ["-c", f"{key}={'{}' if value == {} else json.dumps(value)}"]
        for feature in DISABLED:
            command += ["--disable", feature]
        command += ["--enable", "skip_host_skill_discovery", "-"]
        metadata["cli_arguments"] = [item.replace(temp_name, "<isolated-temp-dir>") for item in command[1:]]
        try:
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
                    child.communicate(input_path.read_text(encoding="utf-8"), timeout=run_config["timeout_seconds"])
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    metadata["errors"].append("request_timeout")
                metadata["exit_code"] = child.returncode
            parse_events(events_path, metadata)
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode())
            if (
                metadata.get("exit_code")
                or metadata["errors"]
                or metadata["tool_events"]
                or not metadata["turn_started"]
                or not metadata["turn_completed"]
                or not output
            ):
                raise RunnerError("execution, isolation, or output completeness failed")
            if not metadata.get("usage") and run_config["stop_on_missing_usage"]:
                raise RunnerError("usage missing; budget safety stop")
            parsed = json.loads(output)
            validate_output(request, parsed)
            write_json(destination / "parsed.json", parsed)
            metadata["observation_count"] = sum(len(item["observations"]) for item in parsed["answers"])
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
    prepare.add_argument("--attempt-id", required=True)
    run = sub.add_parser("run")
    run.add_argument("request")
    sub.add_parser("run-all")
    args = parser.parse_args()
    if args.command == "prepare-all":
        for path in prepare_all():
            print(relative(path))
        return 0
    if args.command == "prepare":
        print(relative(prepare_request(args.attempt_id)))
        return 0
    if args.command == "run":
        with exclusive_slot():
            metadata = run_request(repo_path(args.request))
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    failures = 0
    for path in prepare_all():
        with exclusive_slot():
            metadata = run_request(path)
        print(json.dumps({
            "attempt_id": metadata["attempt_id"],
            "status": metadata["status"],
            "observations": metadata.get("observation_count"),
            "usage": metadata.get("usage"),
        }, ensure_ascii=False))
        failures += metadata["status"] != "ok"
        if metadata["status"] == "failed" and "usage missing; budget safety stop" in metadata["errors"]:
            break
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
