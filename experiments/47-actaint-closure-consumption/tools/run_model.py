#!/usr/bin/env python3
"""Run isolated ACTaint-style Sink -> Taint pipelines for experiment 47."""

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

from common47 import EXP_DIR, load_json, parse_anchor, relative, repo_path, sha256_bytes, sha256_file, write_json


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
ALLOWED_ITEM_PREFIXES = (
    "Under-development features enabled: skip_host_skill_discovery.",
    "Code Mode is unavailable because code-mode host is disabled.",
    "Exceeded skills context budget.",
)


class RunnerError(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def toml(value: Any) -> str:
    return "{}" if value == {} else json.dumps(value, ensure_ascii=False)


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value.get("schema_version") != "actaint-closure-run-v1":
        raise RunnerError("unexpected run config schema")
    if value.get("status") != "frozen_before_first_model_turn":
        raise RunnerError("run config is not frozen")
    if value.get("model") != "gpt-6-luna" or value.get("reasoning_effort") != "high":
        raise RunnerError("model must remain gpt-6-luna / high")
    if value.get("concurrency") != 1 or value.get("automatic_semantic_retries") != 0:
        raise RunnerError("concurrency or retry policy changed")
    if value.get("planned_pipelines") != 48 or value.get("planned_sink_tasks") != 48:
        raise RunnerError("pipeline cardinality changed")
    if value.get("max_taint_tasks") != 48 or value.get("max_cli_tasks") != 192:
        raise RunnerError("task bound changed")
    if value.get("allowed_tools"):
        raise RunnerError("formal tasks must expose no tools")
    for binding in value["bindings"].values():
        if sha256_file(repo_path(binding["path"])) != binding["sha256"]:
            raise RunnerError(f"frozen binding changed: {binding['path']}")
    rows = value["execution_order"]
    if len(rows) != 48 or len({row["pipeline_id"] for row in rows}) != 48:
        raise RunnerError("execution order must contain 48 unique pipelines")
    if {row["arm"] for row in rows} != {"SOURCE", "CLOSURE"}:
        raise RunnerError("arm set changed")
    for parent_task in {row["parent_task_id"] for row in rows}:
        arms = {row["arm"] for row in rows if row["parent_task_id"] == parent_task}
        if arms != {"SOURCE", "CLOSURE"}:
            raise RunnerError("each relation must have both arms")
    return value


def config_path(value: str | None) -> Path:
    if value is None:
        return DEFAULT_CONFIG
    path = repo_path(value)
    path.relative_to((EXP_DIR / "config").resolve())
    return path


def input_index(run_config: dict[str, Any]) -> dict[str, Any]:
    return load_json(repo_path(run_config["bindings"]["input_index"]["path"]))


def input_rows(index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["task_id"]: row for row in index["model_visible_inputs"]}


def request_root(run_config: dict[str, Any]) -> Path:
    return repo_path(run_config["requests_root"])


def result_root(run_config: dict[str, Any]) -> Path:
    return repo_path(run_config["results_root"])


def request_id(pipeline_id: str, stage: str, retry_suffix: str | None = None) -> str:
    if stage not in {"sink", "taint"}:
        raise RunnerError("invalid stage")
    value = f"run-v1-{pipeline_id}-{stage}"
    if retry_suffix:
        if retry_suffix != "preturn1":
            raise RunnerError("only preturn1 retry is allowed")
        value += "-preturn1"
    return value


def execution_row(run_config: dict[str, Any], pipeline_id: str) -> dict[str, Any]:
    rows = {row["pipeline_id"]: row for row in run_config["execution_order"]}
    if pipeline_id not in rows:
        raise RunnerError(f"pipeline is not frozen: {pipeline_id}")
    return rows[pipeline_id]


def packet_row(run_config: dict[str, Any], task_id: str) -> dict[str, Any]:
    rows = input_rows(input_index(run_config))
    if task_id not in rows:
        raise RunnerError("task input is not frozen")
    return rows[task_id]


def packet_bytes(row: dict[str, Any]) -> bytes:
    path = repo_path(row["input"]["path"])
    if sha256_file(path) != row["input"]["sha256"] or path.stat().st_size != row["input"]["bytes"]:
        raise RunnerError("evidence packet changed")
    return path.read_bytes()


def build_sink_payload(task_id: str, row: dict[str, Any]) -> bytes:
    return (
        f"TASK_ID: {task_id}\n\n"
        "Analyze the following neutral source-derived evidence as the Sink Agent.\n\n"
        "BEGIN EVIDENCE PACKET\n"
    ).encode() + packet_bytes(row) + b"END EVIDENCE PACKET\n"


def build_taint_payload(task_id: str, row: dict[str, Any], sink_output: dict[str, Any]) -> bytes:
    sink_bytes = (json.dumps(sink_output, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    return (
        f"TASK_ID: {task_id}\n\n"
        "Analyze the following neutral evidence and frozen Sink Agent output as the Taint Agent.\n\n"
        "BEGIN EVIDENCE PACKET\n"
    ).encode() + packet_bytes(row) + b"END EVIDENCE PACKET\n\nBEGIN SINK OUTPUT\n" + sink_bytes + b"END SINK OUTPUT\n"


def retry_binding(run_config: dict[str, Any], original_request_id: str) -> str:
    original_path = request_root(run_config) / f"{original_request_id}.json"
    if not original_path.is_file():
        raise RunnerError("transport retry requires original request")
    metadata_path = result_root(run_config) / original_request_id / "metadata.json"
    if not metadata_path.is_file():
        raise RunnerError("transport retry requires original metadata")
    metadata = load_json(metadata_path)
    if metadata.get("turn_started"):
        raise RunnerError("a started model turn cannot be retried")
    return original_request_id


def request_common(
    run_config_path: Path,
    pipeline: dict[str, Any],
    row: dict[str, Any],
    stage: str,
    payload_path: Path,
    payload: bytes,
    retry_suffix: str | None,
) -> dict[str, Any]:
    run_config = config(run_config_path)
    rid = request_id(pipeline["pipeline_id"], stage, retry_suffix)
    original = request_id(pipeline["pipeline_id"], stage)
    packet = load_json(repo_path(row["input"]["path"]))
    prompt_key = "sink_prompt" if stage == "sink" else "taint_prompt"
    schema_key = "sink_schema" if stage == "sink" else "taint_schema"
    return {
        "schema_version": "actaint-closure-request-v1",
        "request_id": rid,
        "logical_attempt_id": f"{pipeline['pipeline_id']}-{stage}",
        "retry_of": retry_binding(run_config, original) if retry_suffix else None,
        "phase": "formal",
        "stage": stage,
        "arm": pipeline["arm"],
        "pipeline_id": pipeline["pipeline_id"],
        "task_id": pipeline["task_id"],
        "task_kind": pipeline["task_kind"],
        "case_id": pipeline["case_id"],
        "control_id": pipeline.get("control_id"),
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "model_context_window": run_config["model_context_window"],
        "automatic_semantic_retries": 0,
        "allowed_tools": [],
        "payload": {"path": relative(payload_path), "sha256": sha256_bytes(payload), "bytes": len(payload)},
        "packet": row["input"],
        "instructions": [run_config["bindings"]["common_prompt"], run_config["bindings"][prompt_key]],
        "response_schema": run_config["bindings"][schema_key],
        "source_line_counts": {source["id"]: source["line_count"] for source in packet["sources"]},
        "source_windows": [
            {"source_id": window["source_id"], "start": window["start"], "end": window["end"]}
            for window in packet["source_windows"]
        ],
        "run_config": {"path": relative(run_config_path), "sha256": sha256_file(run_config_path)},
    }


def write_payload_and_request(
    run_config: dict[str, Any], request: dict[str, Any], payload: bytes
) -> Path:
    payload_path = repo_path(request["payload"]["path"])
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    if payload_path.exists() and payload_path.read_bytes() != payload:
        raise RunnerError("immutable payload differs")
    if not payload_path.exists():
        payload_path.write_bytes(payload)
    output = request_root(run_config) / f"{request['request_id']}.json"
    immutable = result_root(run_config).exists() and any(result_root(run_config).iterdir())
    write_json(output, request, immutable=immutable)
    return output


def prepare_sink_request(
    pipeline_id: str, run_config_path: Path = DEFAULT_CONFIG, retry_suffix: str | None = None
) -> Path:
    run_config = config(run_config_path)
    pipeline = execution_row(run_config, pipeline_id)
    row = packet_row(run_config, pipeline["task_id"])
    if row["arm"] != pipeline["arm"]:
        raise RunnerError("pipeline arm and input arm disagree")
    payload = build_sink_payload(pipeline["task_id"], row)
    payload_path = request_root(run_config) / "payloads" / f"{request_id(pipeline_id, 'sink', retry_suffix)}.txt"
    request = request_common(run_config_path, pipeline, row, "sink", payload_path, payload, retry_suffix)
    return write_payload_and_request(run_config, request, payload)


def effective_stage_result(run_config: dict[str, Any], pipeline_id: str, stage: str) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    candidates = [request_id(pipeline_id, stage, "preturn1"), request_id(pipeline_id, stage)]
    for rid in candidates:
        root = result_root(run_config) / rid
        metadata_path = root / "metadata.json"
        parsed_path = root / "parsed.json"
        if metadata_path.is_file():
            metadata = load_json(metadata_path)
            if metadata.get("status") == "ok" and parsed_path.is_file():
                return root, metadata, load_json(parsed_path)
    raise RunnerError(f"no successful {stage} result for {pipeline_id}")


def prepare_taint_request(
    pipeline_id: str, run_config_path: Path = DEFAULT_CONFIG, retry_suffix: str | None = None
) -> Path:
    run_config = config(run_config_path)
    pipeline = execution_row(run_config, pipeline_id)
    row = packet_row(run_config, pipeline["task_id"])
    sink_root, sink_metadata, sink_output = effective_stage_result(run_config, pipeline_id, "sink")
    if sink_output.get("status") != "sinks_identified" or not sink_output.get("sinks"):
        raise RunnerError("taint stage requires identified sinks")
    payload = build_taint_payload(pipeline["task_id"], row, sink_output)
    payload_path = request_root(run_config) / "payloads" / f"{request_id(pipeline_id, 'taint', retry_suffix)}.txt"
    request = request_common(run_config_path, pipeline, row, "taint", payload_path, payload, retry_suffix)
    request["sink_result"] = {
        "request_id": sink_metadata["request_id"],
        "parsed_path": relative(sink_root / "parsed.json"),
        "sha256": sha256_file(sink_root / "parsed.json"),
    }
    return write_payload_and_request(run_config, request, payload)


def prepare_all_sinks(run_config_path: Path = DEFAULT_CONFIG) -> list[Path]:
    run_config = config(run_config_path)
    return [prepare_sink_request(row["pipeline_id"], run_config_path) for row in run_config["execution_order"]]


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


def validate_refs(request: dict[str, Any], refs: list[str]) -> None:
    if not refs:
        raise RunnerError("output lacks source references")
    for ref in refs:
        if not citation_in_packet(request, ref):
            raise RunnerError(f"citation outside supplied evidence windows: {ref}")


def validate_sink_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "actaint-closure-sink-output-v1":
        raise RunnerError("unexpected sink output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RunnerError("sink task identity mismatch")
    status = parsed.get("status")
    sinks = parsed.get("sinks")
    if status not in {"sinks_identified", "no_sink", "insufficient_evidence"} or not isinstance(sinks, list):
        raise RunnerError("invalid sink status")
    if (status == "sinks_identified") != bool(sinks):
        raise RunnerError("sink status and cardinality disagree")
    ids: set[str] = set()
    for sink in sinks:
        if sink.get("sink_id") in ids:
            raise RunnerError("duplicate sink id")
        ids.add(sink.get("sink_id"))
        validate_refs(request, sink.get("source_refs", []))
    if not isinstance(parsed.get("review_summary"), str) or not parsed["review_summary"].strip():
        raise RunnerError("sink review summary is empty")


def validate_taint_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "actaint-closure-taint-output-v1":
        raise RunnerError("unexpected taint output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RunnerError("taint task identity mismatch")
    verdict = parsed.get("verdict")
    findings = parsed.get("findings")
    if verdict not in {"vulnerability_supported", "no_vulnerability_supported", "insufficient_evidence"}:
        raise RunnerError("invalid taint verdict")
    if not isinstance(findings, list) or (verdict == "vulnerability_supported") != bool(findings):
        raise RunnerError("taint verdict and finding cardinality disagree")
    sink_binding = request.get("sink_result")
    if not isinstance(sink_binding, dict):
        raise RunnerError("taint request lacks sink binding")
    sink_path = repo_path(sink_binding["parsed_path"])
    if sha256_file(sink_path) != sink_binding["sha256"]:
        raise RunnerError("bound sink result changed")
    known_sinks = {sink["sink_id"] for sink in load_json(sink_path)["sinks"]}
    for finding in findings:
        if not set(finding.get("sink_ids", [])).issubset(known_sinks):
            raise RunnerError("taint finding refers to unknown sink")
        refs = list(finding.get("source_refs", []))
        refs.extend(step.get("source_ref", "") for step in finding.get("call_path", []))
        refs.extend(guard.get("source_ref", "") for guard in finding.get("guards", []))
        validate_refs(request, [ref for ref in refs if ref])
    if not isinstance(parsed.get("review_summary"), str) or not parsed["review_summary"].strip():
        raise RunnerError("taint review summary is empty")


def validate_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if request["stage"] == "sink":
        validate_sink_output(request, parsed)
    else:
        validate_taint_output(request, parsed)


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
            message = str(item.get("message", ""))
            if message.startswith(ALLOWED_ITEM_PREFIXES):
                metadata["nonfatal_interface_diagnostics"].append(item)
            else:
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
            raise RunnerError("another experiment 47 model task is running") from exc
        yield


def run_request(path: Path, run_config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    run_config = config(run_config_path)
    request = load_json(path)
    if request.get("run_config") != {"path": relative(run_config_path), "sha256": sha256_file(run_config_path)}:
        raise RunnerError("request belongs to another run config")
    if request.get("phase") != "formal" or request.get("allowed_tools") or request.get("stage") not in {"sink", "taint"}:
        raise RunnerError("request is not a tool-free formal task")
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
        "schema_version": "actaint-closure-attempt-v1",
        "status": "starting",
        "request_id": request["request_id"],
        "logical_attempt_id": request["logical_attempt_id"],
        "retry_of": request.get("retry_of"),
        "pipeline_id": request["pipeline_id"],
        "stage": request["stage"],
        "arm": request["arm"],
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
    with tempfile.TemporaryDirectory(prefix=f"ac47-{request['stage']}-") as temp_name:
        work = Path(temp_name)
        try:
            visible = materialize_workspace(request, work)
            if visible != ["instructions.md", "response.schema.json"]:
                raise RunnerError(f"unexpected model workspace files: {visible}")
            write_json(destination / "workspace-manifest.json", {
                "schema_version": "actaint-closure-workspace-v1",
                "task_id": request["task_id"],
                "stage": request["stage"],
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
            parse_events(events_path, metadata)
            if metadata["tool_events"]:
                raise RunnerError("tool-free task emitted a tool event")
            if metadata["item_errors"]:
                metadata["errors"].extend(metadata["item_errors"])
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode())
            if metadata.get("exit_code") or metadata["errors"] or not metadata["turn_started"] or not metadata["turn_completed"] or not output:
                raise RunnerError("execution, isolation, or output completeness failed")
            parsed = json.loads(output)
            validate_output(request, parsed)
            write_json(destination / "parsed.json", parsed)
            if request["stage"] == "sink":
                metadata["model_status"] = parsed["status"]
                metadata["sink_count"] = len(parsed["sinks"])
            else:
                metadata["model_verdict"] = parsed["verdict"]
                metadata["finding_count"] = len(parsed["findings"])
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


def run_with_transport_policy(path: Path, run_config_path: Path, pipeline_id: str, stage: str) -> dict[str, Any]:
    with exclusive_slot():
        metadata = run_request(path, run_config_path)
    if metadata["status"] == "ok" or metadata["turn_started"] or metadata.get("retry_of"):
        return metadata
    if stage == "sink":
        retry = prepare_sink_request(pipeline_id, run_config_path, "preturn1")
    else:
        retry = prepare_taint_request(pipeline_id, run_config_path, "preturn1")
    with exclusive_slot():
        return run_request(retry, run_config_path)


def run_pipeline(pipeline_id: str, run_config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    run_config = config(run_config_path)
    pipeline = execution_row(run_config, pipeline_id)
    sink_request = prepare_sink_request(pipeline_id, run_config_path)
    sink_metadata = run_with_transport_policy(sink_request, run_config_path, pipeline_id, "sink")
    result: dict[str, Any] = {
        "pipeline_id": pipeline_id,
        "task_id": pipeline["task_id"],
        "task_kind": pipeline["task_kind"],
        "arm": pipeline["arm"],
        "sink": sink_metadata,
        "taint": None,
        "status": "failed" if sink_metadata["status"] != "ok" else "sink_complete",
    }
    if sink_metadata["status"] != "ok":
        return result
    _, _, sink_output = effective_stage_result(run_config, pipeline_id, "sink")
    if sink_output["status"] != "sinks_identified":
        result["status"] = "sink_filtered" if sink_output["status"] == "no_sink" else "sink_insufficient"
        return result
    taint_request = prepare_taint_request(pipeline_id, run_config_path)
    taint_metadata = run_with_transport_policy(taint_request, run_config_path, pipeline_id, "taint")
    result["taint"] = taint_metadata
    result["status"] = "complete" if taint_metadata["status"] == "ok" else "failed"
    return result


def compact(result: dict[str, Any]) -> dict[str, Any]:
    sink = result["sink"]
    taint = result.get("taint") or {}
    return {
        "pipeline_id": result["pipeline_id"],
        "arm": result["arm"],
        "task_kind": result["task_kind"],
        "status": result["status"],
        "sink_status": sink.get("model_status"),
        "sink_count": sink.get("sink_count"),
        "verdict": taint.get("model_verdict"),
        "findings": taint.get("finding_count"),
        "sink_usage": sink.get("usage"),
        "taint_usage": taint.get("usage"),
        "errors": list(sink.get("errors", [])) + list(taint.get("errors", [])),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare-all-sinks")
    prepare_sink = sub.add_parser("prepare-sink")
    prepare_sink.add_argument("--pipeline-id", required=True)
    prepare_taint = sub.add_parser("prepare-taint")
    prepare_taint.add_argument("--pipeline-id", required=True)
    run = sub.add_parser("run-request")
    run.add_argument("request")
    pipeline = sub.add_parser("run-pipeline")
    pipeline.add_argument("--pipeline-id", required=True)
    sub.add_parser("run-all")
    args = parser.parse_args()
    run_config_path = config_path(args.config)
    if args.command == "prepare-all-sinks":
        for path in prepare_all_sinks(run_config_path):
            print(relative(path))
        return 0
    if args.command == "prepare-sink":
        print(relative(prepare_sink_request(args.pipeline_id, run_config_path)))
        return 0
    if args.command == "prepare-taint":
        print(relative(prepare_taint_request(args.pipeline_id, run_config_path)))
        return 0
    if args.command == "run-request":
        request_path = repo_path(args.request)
        request = load_json(request_path)
        metadata = run_with_transport_policy(
            request_path, run_config_path, request["pipeline_id"], request["stage"]
        )
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    if args.command == "run-pipeline":
        result = run_pipeline(args.pipeline_id, run_config_path)
        print(json.dumps(compact(result), ensure_ascii=False, indent=2))
        return 0 if result["status"] in {"complete", "sink_filtered", "sink_insufficient"} else 1

    failures = 0
    for row in config(run_config_path)["execution_order"]:
        result = run_pipeline(row["pipeline_id"], run_config_path)
        print(json.dumps(compact(result), ensure_ascii=False), flush=True)
        failures += result["status"] == "failed"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
