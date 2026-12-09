#!/usr/bin/env python3
"""Execute isolated, tool-free Luna J tasks."""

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

from common46 import EXP_DIR, canonical_bytes, load_json, parse_anchor, relative, repo_path, sha256_bytes, sha256_file, write_json


DEFAULT_CONFIG = EXP_DIR / "config/run-v1.json"
LOCK = EXP_DIR / "results/.runner.lock"
CODEX = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")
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
EXPECTED_CODE_MODE_ERROR = "Code Mode is unavailable because code-mode host is disabled."


class RunnerError(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def toml(value: Any) -> str:
    return "{}" if value == {} else json.dumps(value, ensure_ascii=False)


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value.get("status") != "frozen_before_first_model_turn":
        raise RunnerError("run config is not frozen")
    if value.get("model") != "gpt-6-luna" or value.get("reasoning_effort") != "high":
        raise RunnerError("model must remain gpt-6-luna / high")
    if value.get("concurrency") != 1 or value.get("automatic_semantic_retries") != 0:
        raise RunnerError("concurrency or semantic retry policy changed")
    if value.get("planned_main_tasks") != 24 or value.get("max_cli_tasks") != 48:
        raise RunnerError("task cardinality changed")
    if value.get("allowed_tools"):
        raise RunnerError("J-only tasks must expose no tools")
    for binding in value["bindings"].values():
        if sha256_file(repo_path(binding["path"])) != binding["sha256"]:
            raise RunnerError(f"frozen binding changed: {binding['path']}")
    rows = value["execution_order"]
    if len(rows) != 24 or len({row["attempt_id"] for row in rows}) != 24:
        raise RunnerError("execution order must contain 24 unique attempts")
    if sum(row["task_kind"] == "finding" for row in rows) != 14:
        raise RunnerError("finding count changed")
    if sum(row["task_kind"] == "legal_control" for row in rows) != 10:
        raise RunnerError("legal-control count changed")
    return value


def config_path(value: str | None) -> Path:
    if value is None:
        return DEFAULT_CONFIG
    path = repo_path(value)
    path.relative_to((EXP_DIR / "config").resolve())
    return path


def input_index(run_config: dict[str, Any]) -> dict[str, Any]:
    return load_json(repo_path(run_config["bindings"]["input_index"]["path"]))


def task_rows(index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["task_id"]: row for row in index["tasks"]}


def request_root(run_config: dict[str, Any]) -> Path:
    return repo_path(run_config["requests_root"])


def result_root(run_config: dict[str, Any]) -> Path:
    return repo_path(run_config["results_root"])


def request_id(attempt_id: str, retry_suffix: str | None = None) -> str:
    value = f"run-v1-{attempt_id}"
    if retry_suffix:
        if retry_suffix != "preturn1":
            raise RunnerError("only preturn1 retry is allowed")
        value += f"-{retry_suffix}"
    return value


def build_payload(task_id: str, row: dict[str, Any]) -> bytes:
    packet_path = repo_path(row["input"]["path"])
    if sha256_file(packet_path) != row["input"]["sha256"] or packet_path.stat().st_size != row["input"]["bytes"]:
        raise RunnerError("judgment packet changed")
    return (
        f"TASK_ID: {task_id}\n\n"
        "Review the following neutral evidence packet. Selection does not imply a vulnerability.\n\n"
        "BEGIN EVIDENCE PACKET\n"
        f"{packet_path.read_text(encoding='utf-8')}"
        "END EVIDENCE PACKET\n"
    ).encode()


def prepare_request(attempt_id: str, run_config_path: Path = DEFAULT_CONFIG, retry_suffix: str | None = None) -> Path:
    run_config = config(run_config_path)
    execution = {row["attempt_id"]: row for row in run_config["execution_order"]}
    run_row = execution.get(attempt_id)
    if run_row is None:
        raise RunnerError(f"attempt is not frozen: {attempt_id}")
    index = input_index(run_config)
    source_row = task_rows(index)[run_row["task_id"]]
    payload = build_payload(run_row["task_id"], source_row)
    requests = request_root(run_config)
    payload_path = requests / "payloads" / f"{request_id(attempt_id)}.txt"
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    if payload_path.exists() and payload_path.read_bytes() != payload:
        raise RunnerError("immutable payload differs")
    if not payload_path.exists():
        payload_path.write_bytes(payload)

    retry_of = None
    if retry_suffix:
        original_path = requests / f"{request_id(attempt_id)}.json"
        if not original_path.exists():
            raise RunnerError("transport retry requires original request")
        original = load_json(original_path)
        metadata_path = result_root(run_config) / original["request_id"] / "metadata.json"
        if not metadata_path.exists():
            raise RunnerError("transport retry requires original metadata")
        metadata = load_json(metadata_path)
        if metadata.get("turn_started"):
            raise RunnerError("a started model turn cannot be retried")
        retry_of = original["request_id"]

    packet = load_json(repo_path(source_row["input"]["path"]))
    request = {
        "schema_version": "j-only-request-v1",
        "request_id": request_id(attempt_id, retry_suffix),
        "logical_attempt_id": attempt_id,
        "retry_of": retry_of,
        "phase": "formal",
        "arm": "J",
        "task_id": run_row["task_id"],
        "task_kind": run_row["task_kind"],
        "case_id": run_row["case_id"],
        "control_id": run_row.get("control_id"),
        "replication": 1,
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "model_context_window": run_config["model_context_window"],
        "automatic_semantic_retries": 0,
        "allowed_tools": [],
        "payload": {"path": relative(payload_path), "sha256": sha256_bytes(payload), "bytes": len(payload)},
        "packet": source_row["input"],
        "instructions": [run_config["bindings"]["common_prompt"], run_config["bindings"]["judgment_prompt"]],
        "response_schema": run_config["bindings"]["output_schema"],
        "source_line_counts": {source["id"]: source["line_count"] for source in packet["sources"]},
        "source_windows": [
            {"source_id": window["source_id"], "start": window["start"], "end": window["end"]}
            for window in packet["source_windows"]
        ],
        "run_config": {"path": relative(run_config_path), "sha256": sha256_file(run_config_path)},
    }
    output = requests / f"{request['request_id']}.json"
    immutable = result_root(run_config).exists() and any(result_root(run_config).iterdir())
    write_json(output, request, immutable=immutable)
    return output


def prepare_all(run_config_path: Path = DEFAULT_CONFIG) -> list[Path]:
    run_config = config(run_config_path)
    return [prepare_request(row["attempt_id"], run_config_path) for row in run_config["execution_order"]]


def combined_instructions(request: dict[str, Any]) -> bytes:
    values = []
    for binding in request["instructions"]:
        path = repo_path(binding["path"])
        if sha256_file(path) != binding["sha256"]:
            raise RunnerError("instruction changed")
        values.append(path.read_text(encoding="utf-8").strip())
    return ("\n\n".join(values) + "\n").encode()


def materialize_workspace(request: dict[str, Any], work: Path) -> list[str]:
    (work / "instructions.md").write_bytes(combined_instructions(request))
    schema = repo_path(request["response_schema"]["path"])
    if sha256_file(schema) != request["response_schema"]["sha256"]:
        raise RunnerError("response schema changed")
    (work / "response.schema.json").write_bytes(schema.read_bytes())
    return sorted(path.name for path in work.iterdir())


def citation_in_packet(request: dict[str, Any], value: str) -> bool:
    source_id, start, end = parse_anchor(value)
    if source_id not in request["source_line_counts"] or end > request["source_line_counts"][source_id]:
        return False
    return any(
        window["source_id"] == source_id and window["start"] <= start and window["end"] >= end
        for window in request["source_windows"]
    )


def validate_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "j-only-authorization-output-v1":
        raise RunnerError("unexpected output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RunnerError("output task identity mismatch")
    verdict = parsed.get("verdict")
    findings = parsed.get("findings")
    if verdict not in {"vulnerability_supported", "no_vulnerability_supported", "insufficient_evidence"}:
        raise RunnerError("invalid verdict")
    if not isinstance(findings, list) or (verdict == "vulnerability_supported") != bool(findings):
        raise RunnerError("verdict and finding cardinality disagree")
    if not isinstance(parsed.get("review_summary"), str) or not parsed["review_summary"].strip():
        raise RunnerError("review summary is empty")
    if not isinstance(parsed.get("unresolved_evidence"), list):
        raise RunnerError("unresolved evidence must be an array")
    required_strings = (
        "title", "protected_object", "effect", "observed_authorization", "required_authorization",
        "violation", "benign_boundary",
    )
    required_lists = ("entrypoints", "call_path", "principals", "preconditions", "source_refs")
    titles: set[str] = set()
    for finding in findings:
        if not isinstance(finding, dict):
            raise RunnerError("finding is not an object")
        for field in required_strings:
            if not isinstance(finding.get(field), str) or not finding[field].strip():
                raise RunnerError(f"finding has empty {field}")
        if finding["title"] in titles:
            raise RunnerError("duplicate finding title")
        titles.add(finding["title"])
        for field in required_lists:
            if not isinstance(finding.get(field), list):
                raise RunnerError(f"finding has invalid {field}")
        if not finding["entrypoints"] or not finding["principals"] or not finding["source_refs"]:
            raise RunnerError("finding lacks entrypoint, principal, or source evidence")
        for ref in finding["source_refs"]:
            if not citation_in_packet(request, ref):
                raise RunnerError(f"citation outside supplied evidence windows: {ref}")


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
        item_type = item.get("type")
        if item_type == "error":
            metadata["item_errors"].append(item)
        elif item_type not in {None, "agent_message", "reasoning"}:
            metadata["tool_events"].append(item)


@contextmanager
def exclusive_slot():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment 46 model task is running") from exc
        yield


def run_request(path: Path, run_config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    run_config = config(run_config_path)
    request = load_json(path)
    if request["run_config"] != {"path": relative(run_config_path), "sha256": sha256_file(run_config_path)}:
        raise RunnerError("request belongs to another run config")
    if request.get("arm") != "J" or request.get("phase") != "formal" or request.get("allowed_tools"):
        raise RunnerError("request is not a tool-free formal J task")
    destination = result_root(run_config) / request["request_id"]
    destination.mkdir(parents=True, exist_ok=True)
    metadata_path = destination / "metadata.json"
    request_hash = sha256_file(path)
    if metadata_path.exists():
        prior = load_json(metadata_path)
        if prior.get("request_sha256") != request_hash:
            raise RunnerError("existing result belongs to another request")
        return prior
    if sum(1 for _ in result_root(run_config).glob("*/metadata.json")) >= run_config["max_cli_tasks"]:
        raise RunnerError("CLI task bound exhausted")
    payload_path = repo_path(request["payload"]["path"])
    if sha256_file(payload_path) != request["payload"]["sha256"] or payload_path.stat().st_size != request["payload"]["bytes"]:
        raise RunnerError("request payload changed")
    if not CODEX.is_file():
        raise RunnerError("Codex CLI not found")

    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run([str(CODEX), "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([str(CODEX), "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required")

    metadata: dict[str, Any] = {
        "schema_version": "j-only-attempt-v1",
        "status": "starting",
        "request_id": request["request_id"],
        "logical_attempt_id": request["logical_attempt_id"],
        "retry_of": request.get("retry_of"),
        "task_id": request["task_id"],
        "task_kind": request["task_kind"],
        "case_id": request["case_id"],
        "control_id": request.get("control_id"),
        "request_path": relative(path),
        "request_sha256": request_hash,
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "started_at": utc(),
        "timeout_seconds": run_config["timeout_seconds"],
        "automatic_semantic_retries": 0,
        "allowed_tools": [],
        "tools_disabled": DISABLED,
        "tool_events": [],
        "item_errors": [],
        "nonfatal_interface_diagnostics": [],
        "errors": [],
        "turn_started": False,
        "turn_completed": False,
        "cli_version": version.stdout.strip(),
    }
    write_json(metadata_path, metadata)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac46-j-") as temp_name:
        work = Path(temp_name)
        try:
            visible = materialize_workspace(request, work)
            if visible != ["instructions.md", "response.schema.json"]:
                raise RunnerError(f"unexpected model workspace files: {visible}")
            write_json(destination / "workspace-manifest.json", {
                "schema_version": "j-only-workspace-v1",
                "task_id": request["task_id"],
                "files": [
                    {"path": name, "sha256": sha256_file(work / name), "bytes": (work / name).stat().st_size}
                    for name in visible
                ],
            })
            final_file = work / "response.txt"
            command = [
                str(CODEX), "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json", "--color", "never",
                "--model", request["model"], "--cd", str(work), "--output-schema", str(work / "response.schema.json"),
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
                ("skills.max_context_tokens", 1),
                ("model_instructions_file", str(work / "instructions.md")),
                ("developer_instructions", ""),
                ("check_for_update_on_startup", False),
                ("mcp_servers", {}),
            ]
            for key, value in settings:
                command.extend(["-c", f"{key}={toml(value)}"])
            for feature in DISABLED:
                command.extend(["--disable", feature])
            command.extend(["--enable", "skip_host_skill_discovery", "-"])
            metadata["cli_arguments"] = [item.replace(temp_name, "<isolated-temp-dir>") for item in command[1:]]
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
            parse_events(events_path, metadata)
            for item in metadata["item_errors"]:
                if str(item.get("message", "")).startswith(EXPECTED_CODE_MODE_ERROR):
                    metadata["nonfatal_interface_diagnostics"].append(item)
                else:
                    metadata["errors"].append(item)
            if metadata["tool_events"]:
                raise RunnerError("tool-free judgment task emitted a tool event")
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode())
            if metadata.get("exit_code") or metadata["errors"] or not metadata["turn_started"] or not metadata["turn_completed"] or not output:
                raise RunnerError("execution, isolation, or output completeness failed")
            parsed = json.loads(output)
            validate_output(request, parsed)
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


def run_one(path: Path, run_config_path: Path) -> dict[str, Any]:
    with exclusive_slot():
        return run_request(path, run_config_path)


def compact(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        "logical_attempt_id": metadata["logical_attempt_id"],
        "request_id": metadata["request_id"],
        "task_kind": metadata["task_kind"],
        "status": metadata["status"],
        "turn_started": metadata["turn_started"],
        "verdict": metadata.get("model_verdict"),
        "findings": metadata.get("finding_count"),
        "usage": metadata.get("usage"),
        "errors": metadata["errors"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare-all")
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--attempt-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = sub.add_parser("run")
    run.add_argument("request")
    sub.add_parser("run-all")
    args = parser.parse_args()
    run_config_path = config_path(args.config)
    if args.command == "prepare-all":
        for path in prepare_all(run_config_path):
            print(relative(path))
        return 0
    if args.command == "prepare":
        print(relative(prepare_request(args.attempt_id, run_config_path, args.retry_suffix)))
        return 0
    if args.command == "run":
        metadata = run_one(repo_path(args.request), run_config_path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1

    failures = 0
    for path in prepare_all(run_config_path):
        metadata = run_one(path, run_config_path)
        print(json.dumps(compact(metadata), ensure_ascii=False), flush=True)
        if metadata["status"] == "ok":
            continue
        if not metadata["turn_started"] and not metadata.get("retry_of"):
            retry = prepare_request(metadata["logical_attempt_id"], run_config_path, "preturn1")
            retry_metadata = run_one(retry, run_config_path)
            print(json.dumps(compact(retry_metadata), ensure_ascii=False), flush=True)
            failures += retry_metadata["status"] != "ok"
        else:
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

