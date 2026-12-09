"""Isolated Codex CLI transport v4 with narrowly typed source-tool recovery."""
from __future__ import annotations

import hashlib
import errno
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import tempfile
import time
from functools import lru_cache
from typing import Any

from codex_transport_v2 import (
    DISABLED_FEATURES,
    EAGAIN_RETRY_DELAY_SECONDS,
    MAX_SPAWN_RETRIES,
    _before_spawn,
    _terminate_process_group,
    write_json,
)


SERVER = "case_sources"
TOOLS = ("list_files", "search_code", "read_lines")
ALLOWED_TEXT_TYPES = {"agent_message", "reasoning"}
STARTUP_CODE_MODE_NOTICE = "Code Mode is unavailable because code-mode host is disabled."
WEBSOCKET_FALLBACK_NOTICE = "Falling back from WebSockets to HTTPS transport."


class TransportFailure(RuntimeError):
    def __init__(self, category: str, message: str):
        super().__init__(message)
        self.error_category = category


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _toml_array(values: list[str]) -> str:
    return "[" + ", ".join(_toml_string(value) for value in values) + "]"


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@lru_cache(maxsize=1)
def resolve_codex_runtime() -> dict[str, Any]:
    """Bind the CLI and code-mode host to one installed packaged release."""
    found = shutil.which("codex")
    if not found:
        raise RuntimeError("Codex CLI executable is not available on PATH")
    cli = Path(found).resolve(strict=True)
    package_root = cli.parent.parent
    package_file = package_root / "codex-package.json"
    package = json.loads(package_file.read_text(encoding="utf-8"))
    version = package.get("version")
    if not isinstance(version, str) or not version:
        raise RuntimeError("Installed Codex package has no version")
    host = cli.parent / "codex-code-mode-host"
    if not host.is_file() or not os.access(host, os.X_OK):
        raise RuntimeError("The matching codex-code-mode-host is missing from the Codex package")
    return {
        "cli_path": str(cli), "cli_version": version,
        "cli_sha256": _file_sha256(cli),
        "host_path": str(host.resolve(strict=True)), "host_package_version": version,
        "host_sha256": _file_sha256(host),
        "package_manifest_sha256": _file_sha256(package_file),
        "package_root": str(package_root.resolve()),
    }


def _resolve_absolute_file(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"screen_local_read.{label} must be a nonempty absolute path")
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(f"screen_local_read.{label} must be absolute")
    resolved = path.resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"screen_local_read.{label} is not a file")
    return resolved


def _reader_config(settings: dict[str, Any], stage: str) -> dict[str, Any] | None:
    local = settings.get("screen_local_read")
    if local is None or stage != "screen":
        return None
    if not isinstance(local, dict):
        raise ValueError("screen_local_read must be an object")
    required = {"reader_script", "catalog", "audit"}
    if not required.issubset(local):
        raise ValueError("screen_local_read requires reader_script, catalog, and audit")
    reader = _resolve_absolute_file(local["reader_script"], "reader_script")
    catalog = _resolve_absolute_file(local["catalog"], "catalog")
    audit = Path(str(local["audit"]))
    if not audit.is_absolute():
        raise ValueError("screen_local_read.audit must be absolute")
    audit = audit.resolve()
    if audit.exists() and not audit.is_file():
        raise ValueError("screen_local_read.audit must name a file")
    uv = local.get("uv") or shutil.which("uv")
    python = local.get("python") or sys.executable
    if not isinstance(uv, str) or not Path(uv).is_absolute() or not Path(uv).is_file():
        raise ValueError("screen_local_read.uv must be an absolute executable path")
    if not isinstance(python, str) or not Path(python).is_absolute() or not Path(python).is_file():
        raise ValueError("screen_local_read.python must be an absolute executable path")
    limits = {
        "max_tool_calls": local.get("max_tool_calls", 128),
        "max_returned_chars": local.get("max_returned_chars", 1_000_000),
        "max_lines_per_read": local.get("max_lines_per_read", 300),
    }
    if any(type(value) is not int or value <= 0 for value in limits.values()):
        raise ValueError("screen_local_read limits must be positive integers")
    args = [
        "run", "--offline", "--no-cache", "--no-project", "--python", str(Path(python).resolve()),
        str(reader), "--catalog", str(catalog), "--audit", str(audit),
        "--max-tool-calls", str(limits["max_tool_calls"]),
        "--max-returned-chars", str(limits["max_returned_chars"]),
        "--max-lines-per-read", str(limits["max_lines_per_read"]),
    ]
    return {
        "server": SERVER,
        "command": str(Path(uv).resolve()),
        "args": args,
        "reader_script": str(reader),
        "catalog": str(catalog),
        "audit": str(audit),
        "enabled_tools": list(TOOLS),
        "read_only_policy": "single stdio server exposing three bounded read-only methods; no write/network tools",
        "limits": limits,
    }


def command(model: str, effort: str, workspace: Path, system: Path, final: Path,
            schema: Path, reader: dict[str, Any] | None, codex_executable: str = "codex") -> list[str]:
    args = [
        codex_executable, "exec", "--ignore-user-config", "--strict-config", "--ephemeral",
        "--skip-git-repo-check", "--sandbox", "read-only", "--model", model,
        "--cd", str(workspace), "--json", "--output-last-message", str(final),
        "--output-schema", str(schema),
    ]
    disabled_features = tuple(feature for feature in DISABLED_FEATURES
                               if not (reader is not None and feature == "code_mode_host"))
    for feature in disabled_features:
        args += ["--disable", feature]
    if reader is not None:
        # The packaged Code Mode host is required by this Codex CLI build to
        # expose the configured MCP bridge. Shell and all unrelated tools stay
        # disabled; screen still receives only the required case_sources MCP.
        args += ["--enable", "code_mode_host"]
    settings = [
        "project_doc_max_bytes=0", "skills.include_instructions=false",
        "skills.bundled.enabled=false", 'web_search="disabled"',
        "check_for_update_on_startup=false", f'model_reasoning_effort="{effort}"',
        "model_instructions_file=" + _toml_string(str(system)),
    ]
    if reader is not None:
        # These are host-side CLI configuration values, never prompt text.
        settings += [
            f"mcp_servers.{SERVER}.enabled=true",
            f"mcp_servers.{SERVER}.required=true",
            f"mcp_servers.{SERVER}.command=" + _toml_string(reader["command"]),
            f"mcp_servers.{SERVER}.args=" + _toml_array(reader["args"]),
            f"mcp_servers.{SERVER}.cwd=" + _toml_string(str(workspace)),
            f"mcp_servers.{SERVER}.env_vars=[]",
            f"mcp_servers.{SERVER}.env.PYTHONNOUSERSITE=" + _toml_string("1"),
            f"mcp_servers.{SERVER}.env.PYTHONDONTWRITEBYTECODE=" + _toml_string("1"),
            f"mcp_servers.{SERVER}.enabled_tools=" + _toml_array(list(TOOLS)),
            f"mcp_servers.{SERVER}.default_tools_approval_mode=" + _toml_string("writes"),
            *[f"mcp_servers.{SERVER}.tools.{tool}.approval_mode=" + _toml_string("auto") for tool in TOOLS],
        ]
    for setting in settings:
        args += ["-c", setting]
    return args + ["-"]


def _spawn_interrupt_safe(args: list[str], prompt: str, environment: dict[str, str], stdout, stderr,
                           timeout: float, settings: dict[str, Any], meta: dict[str, Any] | None = None,
                           meta_path: Path | None = None) -> int:
    """Spawn one task; preserve existing EAGAIN policy and always reap on interrupt."""
    _before_spawn(settings)
    process = None
    try:
        for retry_index in range(MAX_SPAWN_RETRIES + 1):
            if meta is not None:
                meta["cli_spawn_attempts"] = meta.get("cli_spawn_attempts", 0) + 1
                if meta_path is not None:
                    write_json(meta_path, meta)
            try:
                process = subprocess.Popen(
                    args, stdin=subprocess.PIPE, stdout=stdout, stderr=stderr,
                    text=True, env=environment, start_new_session=True,
                )
                if meta is not None:
                    meta["cli_process_started"] = True
                    if meta_path is not None:
                        write_json(meta_path, meta)
                break
            except OSError as error:
                if error.errno not in {errno.EAGAIN, errno.ENOMEM}:
                    raise
                _before_spawn(settings, spawn_error=error)
                if retry_index >= MAX_SPAWN_RETRIES:
                    raise
                if not callable(settings.get("_before_cli_spawn")):
                    time.sleep(EAGAIN_RETRY_DELAY_SECONDS * (retry_index + 1))
        process.communicate(input=prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        if process is not None:
            _terminate_process_group(process)
        raise
    except BaseException:
        # KeyboardInterrupt and other asynchronous exits must not orphan the
        # new-session Codex process or any children in its process group.
        if process is not None:
            _terminate_interrupted_group(process)
        raise
    return process.returncode


def _terminate_interrupted_group(process: subprocess.Popen) -> None:
    """Terminate the new session even if its leader exited before its children."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, 0)
    except ProcessLookupError:
        process.wait()
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def _read_events(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    events: list[dict[str, Any]] = []
    errors: list[str] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as error:
            errors.append(f"line {line_number}: {error.msg}")
            continue
        if not isinstance(event, dict):
            errors.append(f"line {line_number}: event is not an object")
            continue
        events.append(event)
    return events, errors


def _analyze(events: list[dict[str, Any]]) -> dict[str, Any]:
    completed = [event for event in events if event.get("type") == "turn.completed"]
    failed = [event for event in events if event.get("type") == "turn.failed"]
    usage = completed[-1].get("usage") if completed and isinstance(completed[-1].get("usage"), dict) else None
    if usage is None:
        usage = next((event["usage"] for event in reversed(events) if isinstance(event.get("usage"), dict)), None)
    transports: list[str] = []
    startup: list[str] = []
    fallback: list[str] = []
    disallowed: list[dict[str, Any]] = []
    mcp_events: dict[str, dict[str, Any]] = {}
    unexplained_errors: list[str] = []
    item_types: set[str] = set()
    turn_started = False
    for event in events:
        etype = event.get("type")
        if etype == "turn.started":
            turn_started = True
        if etype == "error":
            message = str(event.get("message") or event.get("error") or event)
            if not message.startswith("Reconnecting..."):
                transports.append(message)
            continue
        item = event.get("item")
        if not isinstance(item, dict):
            continue
        item_type = item.get("type")
        if isinstance(item_type, str):
            item_types.add(item_type)
        message = str(item.get("message", ""))
        if item_type == "error" and not turn_started and message.startswith(STARTUP_CODE_MODE_NOTICE):
            startup.append(message)
            continue
        if item_type == "error" and message.startswith(WEBSOCKET_FALLBACK_NOTICE):
            fallback.append(message)
            continue
        if item_type == "error":
            unexplained_errors.append(message or "unclassified item error")
        elif item_type == "mcp_tool_call":
            server, tool = item.get("server"), item.get("tool")
            call_id = item.get("id")
            if server != SERVER or tool not in TOOLS or not isinstance(call_id, str) or not call_id:
                disallowed.append({"type": item_type, "server": server, "tool": tool})
                continue
            record = mcp_events.setdefault(call_id, {"server": server, "tool": tool, "statuses": [], "arguments": item.get("arguments")})
            if record["server"] != server or record["tool"] != tool:
                disallowed.append({"type": item_type, "server": server, "tool": tool, "reason": "call_identity_changed"})
                continue
            status = item.get("status")
            if status not in {"in_progress", "completed", "failed"}:
                disallowed.append({"type": item_type, "server": server, "tool": tool, "reason": "invalid_status"})
                continue
            record["statuses"].append(status)
        elif item_type in ALLOWED_TEXT_TYPES:
            continue
        else:
            disallowed.append({"type": item_type})
    mcp_calls = list(mcp_events.values())
    failed_mcp = [call for call in mcp_calls if call["statuses"][-1:] != ["completed"]]
    return {
        "completed_turns": len(completed), "failed_turns": len(failed), "usage": usage,
        "transport_errors": transports, "startup_notices": startup,
        "websocket_fallback_notices": fallback, "unexplained_item_errors": unexplained_errors,
        "disallowed_activity": disallowed, "mcp_calls": mcp_calls,
        "failed_mcp_calls": failed_mcp, "event_item_types": sorted(item_types),
    }


def _recoverable_validation_errors(events: list[dict[str, Any]], audit_path: Path) -> list[dict[str, Any]] | None:
    """Accept only over-limit positive integer search requests when source was actually read.

    This typed compatibility path is for older reader versions that rejected a
    search request above 50. New reader v2 caps such requests explicitly. Every
    failure must match the exact tool, argument type, server error, and audit
    position. Any other invalid_params/quota/path/source/host/transport failure
    stays fatal. Final citation validation is still enforced by local-read.
    """
    audit_rows = []
    if any((event.get("type") == "error") or
           (event.get("item", {}).get("type") == "error" and
            str(event.get("item", {}).get("message", "")).startswith(WEBSOCKET_FALLBACK_NOTICE))
           for event in events):
        return None
    try:
        audit_rows = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()
                      if line.strip()]
    except (OSError, json.JSONDecodeError):
        return None
    failed_audit = [row for row in audit_rows if row.get("ok") is False]
    if not failed_audit or any(
        row.get("tool") != "search_code" or row.get("error_code") != "invalid_params"
        for row in failed_audit
    ):
        return None
    final_calls = []
    for index, event in enumerate(events):
        item = event.get("item", {})
        if event.get("type") != "item.completed" or item.get("type") != "mcp_tool_call":
            continue
        if item.get("status") not in {"completed", "failed"}:
            continue
        final_calls.append((index, item))
    if len(final_calls) != len(audit_rows):
        return None

    failed_events = []
    successful_read_count = 0
    for (_, item), row in zip(final_calls, audit_rows, strict=True):
        arguments = item.get("arguments")
        if item.get("tool") != row.get("tool"):
            return None
        if isinstance(row.get("arguments"), dict) and row["arguments"] != arguments:
            return None
        if item.get("status") == "completed":
            if row.get("ok") is not True:
                return None
            if item.get("tool") == "read_lines":
                successful_read_count += 1
                if not isinstance(arguments, dict):
                    return None
                # v1 audit did not store full original arguments; it did store
                # the exact path/range/hash returned by read_lines.
                for key in ("path", "start_line", "end_line"):
                    if row.get(key) != arguments.get(key):
                        return None
            continue
        if row.get("ok") is not False:
            return None
        result = item.get("result") or {}
        content = result.get("content", []) if isinstance(result, dict) else []
        try:
            detail = json.loads(content[0]["text"]) if content else {}
        except (KeyError, TypeError, json.JSONDecodeError):
            return None
        if item.get("tool") != "search_code" or detail.get("error_code") != "invalid_params" \
                or detail.get("message") != "max_results must be an integer in 1..50":
            return None
        if not isinstance(arguments, dict) or set(arguments) - {"query", "literal", "path", "max_results"} \
                or not isinstance(arguments.get("query"), str) or not arguments["query"] \
                or ("literal" in arguments and arguments["literal"] is not True) \
                or type(arguments.get("max_results")) is not int or arguments["max_results"] <= 50:
            return None
        if isinstance(row.get("arguments"), dict) and row["arguments"] != arguments:
            return None
        failed_events.append({"tool": "search_code", "query": arguments["query"],
                              "max_results": arguments.get("max_results"), "error_code": "invalid_params"})
    if len(failed_events) != len(failed_audit) or successful_read_count < 1:
        return None
    return failed_events


def _validate_final(content: str) -> dict[str, Any]:
    try:
        value = json.loads(content)
    except json.JSONDecodeError as error:
        raise TransportFailure("schema_json_invalid", f"Final response is not JSON: {error.msg}") from error
    if not isinstance(value, dict):
        raise TransportFailure("schema_json_invalid", "Final response must be a JSON object")
    return value


def run_job(job: Path, settings: dict[str, Any], runtime: Path) -> None:
    """Run one schema-constrained Judge task; MCP is enabled only for screen."""
    request = json.loads(job.read_text(encoding="utf-8"))
    number = request["number"]
    if type(number) is not int or number < 1 or number > settings["max_requests"]:
        raise ValueError("Judge request number exceeds budget")
    if not isinstance(request.get("output_schema"), dict):
        raise ValueError("Judge job must contain an output_schema object")
    prefix = job.parent / f"{number:04d}"
    reply_path = prefix.with_suffix(".codex-reply.json")
    messages = request.get("payload", {}).get("messages")
    if not isinstance(messages, list) or [m.get("role") for m in messages] != ["system", "user", "assistant"]:
        raise ValueError("Judge messages have an invalid role contract")
    if any(not isinstance(m.get("content"), str) for m in messages):
        raise ValueError("Judge message content must be text")
    stage_path = prefix.with_suffix(".stage.json")
    stage_data = json.loads(stage_path.read_text(encoding="utf-8")) if stage_path.is_file() else {}
    stage = stage_data.get("stage")
    reader = _reader_config(settings, stage)
    codex_runtime = resolve_codex_runtime()
    prompt = messages[1]["content"] + "\n\n" + messages[2]["content"]
    prefix.with_suffix(".cli-prompt.txt").write_text(prompt, encoding="utf-8")
    prefix.with_suffix(".cli-system.txt").write_text(messages[0]["content"], encoding="utf-8")
    final = prefix.with_suffix(".cli-final.txt").resolve()
    events_path = prefix.with_suffix(".cli-events.jsonl")
    stderr_path = prefix.with_suffix(".cli-stderr.txt")
    started = time.monotonic()
    meta: dict[str, Any] = {
        "backend": "codex_cli_subscription", "requested_model": settings["model"],
        "reasoning_effort": settings["reasoning_effort"], "number": number,
        "stage": stage, "budget_unit": "CLI tasks; no automatic retry after process start",
        "schema_sha256": hashlib.sha256(json.dumps(request["output_schema"], sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "disabled_features": [feature for feature in DISABLED_FEATURES
                               if not (reader is not None and feature == "code_mode_host")],
        "enabled_features": (["code_mode_host"] if reader is not None else []),
        "codex_runtime": codex_runtime,
        "shell_snapshot_disabled": True,
        "neutral_shell_environment": {"SHELL": "/bin/sh", "rc_files": "redirected to empty temporary directory"},
        "code_mode_host_bin_prepend": (str(Path(codex_runtime["host_path"]).parent)
                                        if reader is not None else None),
        "cli_process_started": False, "cli_spawn_attempts": 0,
        "mcp": ({"enabled": True, "server": SERVER, "required": True,
                 "allowed_tools": list(TOOLS), "default_tools_approval_mode": "writes",
                 "read_only_policy": reader["read_only_policy"],
                 "audit_path": reader["audit"], "command": reader["command"], "args": reader["args"],
                 "limits": reader["limits"]} if reader else {"enabled": False}),
        "usage": None,
    }
    events: list[dict[str, Any]] = []
    analysis: dict[str, Any] = {"usage": None}
    try:
        runtime.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="judge-isolated-", dir=runtime) as temp_dir:
            workspace = Path(temp_dir)
            system = workspace / "system.txt"
            system.write_text(messages[0]["content"], encoding="utf-8")
            schema_path = workspace / "output-schema.json"
            schema_path.write_text(json.dumps(request["output_schema"], ensure_ascii=False, indent=2), encoding="utf-8")
            neutral_shell = workspace / "neutral-shell"
            neutral_shell.mkdir()
            args = command(settings["model"], settings["reasoning_effort"], workspace, system, final,
                           schema_path, reader, codex_runtime["cli_path"])
            meta["argv"] = args
            environment = os.environ.copy()
            for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "ACTAINT_API_KEY"):
                environment.pop(key, None)
            environment.update({"SHELL": "/bin/sh", "ZDOTDIR": str(neutral_shell), "ENV": "/dev/null", "BASH_ENV": "/dev/null"})
            if reader is not None:
                # Make only the same packaged CLI's host discoverable. Do not
                # fall back to the older ChatGPT.app resource directory.
                environment["PATH"] = str(Path(codex_runtime["host_path"]).parent) + os.pathsep + environment.get("PATH", "")
            meta["spawn_start_new_session"] = True
            meta["spawn_retry_limit"] = MAX_SPAWN_RETRIES
            with events_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
                code = _spawn_interrupt_safe(args, prompt, environment, stdout, stderr,
                                             settings["request_timeout_seconds"], settings,
                                             meta, prefix.with_suffix(".cli-meta.json"))
            meta["exit_code"] = code
        events, parse_errors = _read_events(events_path)
        analysis = _analyze(events)
        meta.update({key: value for key, value in analysis.items() if key != "usage"})
        meta["usage"] = analysis["usage"]
        if parse_errors:
            meta["event_parse_errors"] = parse_errors
            raise TransportFailure("event_parse_error", "; ".join(parse_errors))
        if analysis["failed_turns"]:
            raise TransportFailure("model_turn_failed", str(next((e.get("error") for e in events if e.get("type") == "turn.failed"), "turn failed")))
        if reader is not None and analysis["startup_notices"]:
            raise TransportFailure("mcp_host_unavailable", "; ".join(analysis["startup_notices"]))
        if analysis["disallowed_activity"]:
            raise TransportFailure("unexpected_tool_activity", json.dumps(analysis["disallowed_activity"]))
        if reader is None and analysis["mcp_calls"]:
            raise TransportFailure("unexpected_tool_activity", "MCP source reads are allowed only in screen tasks")
        recoverable_tool_errors = None
        if analysis["failed_mcp_calls"]:
            if reader is not None:
                recoverable_tool_errors = _recoverable_validation_errors(events, Path(reader["audit"]))
            if recoverable_tool_errors is None:
                raise TransportFailure("mcp_tool_failed", "An allowed MCP call did not complete successfully")
            meta["recoverable_tool_validation_errors"] = recoverable_tool_errors
        if reader is not None and not analysis["mcp_calls"]:
            raise TransportFailure("mcp_unavailable", "Screen completed without any configured case_sources MCP calls")
        if reader is not None and not any(
                call["tool"] == "read_lines" and call["statuses"][-1:] == ["completed"]
                for call in analysis["mcp_calls"]):
            raise TransportFailure("mcp_no_source_reads", "Screen completed without a successful read_lines call")
        if analysis["unexplained_item_errors"]:
            raise TransportFailure("item_error", "; ".join(analysis["unexplained_item_errors"]))
        if analysis["transport_errors"]:
            raise TransportFailure("transport_error", "; ".join(analysis["transport_errors"]))
        if code != 0:
            raise TransportFailure("cli_nonzero_exit", f"Codex CLI exited with {code}")
        if analysis["completed_turns"] != 1:
            raise TransportFailure("turn_completion_count", f"Expected one completed turn, saw {analysis['completed_turns']}")
        content = final.read_text(encoding="utf-8") if final.is_file() else ""
        parsed = _validate_final(content)
        meta["status"] = "completed"
        write_json(reply_path, {"ok": True, "content": json.dumps(parsed, ensure_ascii=False),
                                "usage": analysis["usage"], "model": settings["model"]})
    except subprocess.TimeoutExpired as error:
        meta["status"] = "failed"
        meta["error_category"] = "cli_timeout"
        meta["error_type"] = type(error).__name__
        meta["error"] = f"Codex CLI exceeded {settings['request_timeout_seconds']} seconds"
        if events_path.is_file():
            events, parse_errors = _read_events(events_path)
            analysis = _analyze(events)
            meta.update({key: value for key, value in analysis.items() if key != "usage"})
            meta["usage"] = analysis["usage"]
            if parse_errors:
                meta["event_parse_errors"] = parse_errors
        write_json(reply_path, {"ok": False, "error_category": "cli_timeout", "usage": meta.get("usage")})
    except Exception as error:
        is_resource_unavailable = type(error).__name__ == "ResourceUnavailable"
        meta["status"] = "failed"
        meta["error_category"] = getattr(error, "error_category", None) or ("resource_unavailable" if is_resource_unavailable else "transport_or_validation_error")
        meta["error_type"] = type(error).__name__
        meta["error"] = str(error)
        if events_path.is_file() and not analysis.get("mcp_calls"):
            try:
                events, parse_errors = _read_events(events_path)
                analysis = _analyze(events)
                meta.update({key: value for key, value in analysis.items() if key != "usage"})
                meta["usage"] = analysis["usage"]
                if parse_errors:
                    meta["event_parse_errors"] = parse_errors
            except Exception as parse_error:
                meta["event_parse_error"] = f"{type(parse_error).__name__}: {parse_error}"
        write_json(reply_path, {"ok": False, "error_type": type(error).__name__,
                                "error_category": meta["error_category"], "usage": meta.get("usage")})
        if is_resource_unavailable:
            raise
    finally:
        meta["seconds"] = round(time.monotonic() - started, 3)
        write_json(prefix.with_suffix(".cli-meta.json"), meta)

