"""Hardened host-side Codex subscription transport for experiment 11."""
from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
from typing import Any


DISABLED_FEATURES = (
    "shell_tool", "apps", "plugins", "multi_agent", "browser_use", "computer_use",
    "image_generation", "view_image", "hooks", "skill_search", "sleep_tool",
    "code_mode_host", "unbounded_connection_retries", "memories", "tool_suggest",
    "in_app_browser", "workspace_dependencies", "goals", "shell_snapshot",
)
ALLOWED_ITEM_TYPES = {"agent_message", "reasoning", "error"}
TOOL_ITEM_TYPES = {"command_execution", "mcp_tool_call", "tool_call", "web_search_call", "computer_call", "image_generation_call", "code_interpreter_call"}
MAX_SPAWN_RETRIES = 2
EAGAIN_RETRY_DELAY_SECONDS = 0.25
STARTUP_CODE_MODE_NOTICE = "Code Mode is unavailable because code-mode host is disabled."
WEBSOCKET_FALLBACK_NOTICE = "Falling back from WebSockets to HTTPS transport."


def write_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def command(model: str, effort: str, workspace: Path, system: Path, final: Path) -> list[str]:
    args = [
        "codex", "exec", "--ignore-user-config", "--strict-config", "--ephemeral",
        "--skip-git-repo-check", "--sandbox", "read-only", "--model", model,
        "--cd", str(workspace), "--json", "--output-last-message", str(final),
    ]
    for feature in DISABLED_FEATURES:
        args += ["--disable", feature]
    for setting in (
        "project_doc_max_bytes=0", "skills.include_instructions=false",
        "skills.bundled.enabled=false", 'web_search="disabled"',
        "check_for_update_on_startup=false", f'model_reasoning_effort="{effort}"',
        "model_instructions_file=" + json.dumps(str(system)),
    ):
        args += ["-c", setting]
    return args + ["-"]


def _before_spawn(settings: dict[str, Any], spawn_error: OSError | None = None) -> None:
    hook = settings.get("_before_cli_spawn")
    if not callable(hook):
        return
    if spawn_error is None:
        hook()
    else:
        hook(spawn_error=spawn_error)


def _spawn(args: list[str], prompt: str, environment: dict[str, str], stdout, stderr,
           timeout: float, settings: dict[str, Any], meta: dict[str, Any] | None = None,
           meta_path: Path | None = None) -> int:
    # The callback is host-only and is injected after runtime settings are sealed.
    _before_spawn(settings)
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
    try:
        process.communicate(input=prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate_process_group(process)
        raise
    return process.returncode


def _terminate_process_group(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def _read_events(path: Path, parse_errors: list[str] | None = None) -> list[dict[str, Any]]:
    parse_errors = parse_errors if parse_errors is not None else []
    events = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as error:
            parse_errors.append(f"line {line_number}: {error.msg}")
            continue
        if not isinstance(value, dict):
            parse_errors.append(f"line {line_number}: event is not a JSON object")
            continue
        events.append(value)
    return events


def _event_analysis(events: list[dict[str, Any]]) -> dict[str, Any]:
    completed = [event for event in events if event.get("type") == "turn.completed"]
    failed_turns = [event for event in events if event.get("type") == "turn.failed"]
    transport_errors = []
    fallback_notices = []
    startup_notices = []
    unexplained_event_errors = []
    tool_items = []
    item_types = set()
    turn_started = False
    for event in events:
        event_type = event.get("type")
        if event_type == "turn.started":
            turn_started = True
        if event_type == "error":
            details = event.get("message") or event.get("error") or event
            transport_errors.append(details)
            continue  # Transport events are diagnostics, not tool execution.
        item = event.get("item")
        if not isinstance(item, dict):
            continue
        item_type = item.get("type")
        if isinstance(item_type, str):
            item_types.add(item_type)
        message = str(item.get("message", ""))
        if item_type == "error" and not turn_started and message.startswith(STARTUP_CODE_MODE_NOTICE):
            startup_notices.append(message)
            continue
        if item_type == "error" and message.startswith(WEBSOCKET_FALLBACK_NOTICE):
            fallback_notices.append(message)
            continue
        if item_type in TOOL_ITEM_TYPES or (isinstance(item_type, str) and (item_type.endswith("_call") or "tool" in item_type)):
            tool_items.append({"event_type": event_type, "item_type": item_type})
        elif item_type == "error":
            unexplained_event_errors.append(message or "unclassified item error")
        elif isinstance(item_type, str) and item_type not in ALLOWED_ITEM_TYPES:
            # Record unknown activity as disallowed without mislabeling transport errors as tools.
            tool_items.append({"event_type": event_type, "item_type": item_type, "classification": "unexpected_item_activity"})
    usage = completed[-1].get("usage") if completed and isinstance(completed[-1].get("usage"), dict) else None
    if usage is None:
        usage = next((event["usage"] for event in reversed(events) if isinstance(event.get("usage"), dict)), None)
    return {
        "completed_turns": len(completed), "failed_turns": len(failed_turns), "usage": usage,
        "event_item_types": sorted(item_types), "tool_activity": tool_items,
        "transport_error_events": transport_errors, "websocket_fallback_notices": fallback_notices,
        "startup_notices": startup_notices, "unexplained_item_errors": unexplained_event_errors,
    }


def _failure_category(events: list[dict[str, Any]], analysis: dict[str, Any], exit_code: int, content: str,
                      event_parse_errors: list[str] | None = None) -> tuple[str | None, str | None]:
    if analysis["failed_turns"]:
        failure = events[[event.get("type") for event in events].index("turn.failed")].get("error")
        message = failure.get("message") if isinstance(failure, dict) else str(failure or "Codex turn failed")
        return "model_turn_failed", message
    if analysis["tool_activity"]:
        return "unexpected_tool_activity", "A non-text/tool item appeared while tool use is disabled"
    if analysis["unexplained_item_errors"]:
        return "item_error", "; ".join(analysis["unexplained_item_errors"])
    if event_parse_errors:
        return "event_parse_error", "; ".join(event_parse_errors)
    fatal_transport = [
        str(value) for value in analysis["transport_error_events"]
        if not str(value).startswith("Reconnecting...")
    ]
    if fatal_transport:
        return "transport_error", "; ".join(fatal_transport)
    if exit_code:
        return "cli_nonzero_exit", f"Codex CLI exited with status {exit_code}"
    if analysis["completed_turns"] != 1:
        return "turn_completion_count", f"Expected exactly one completed turn; observed {analysis['completed_turns']}"
    if not content.strip():
        return "empty_final_response", "Codex CLI final response was empty"
    if not analysis["usage"]:
        return "usage_unavailable", "Codex CLI turn completed without usage metadata"
    return None, None


def run_job(job: Path, settings: dict[str, Any], runtime: Path) -> None:
    """Run one task; transport/resource errors remain distinguishable from model output."""
    request = json.loads(job.read_text(encoding="utf-8"))
    number = request["number"]
    assert 1 <= number <= settings["max_requests"]
    prefix = job.parent / f"{number:04d}"
    reply_path = prefix.with_suffix(".codex-reply.json")
    messages = request["payload"]["messages"]
    assert [message["role"] for message in messages] == ["system", "user", "assistant"]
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
        "budget_unit": "CLI tasks; internal HTTP attempts are not observable",
        "role_mapping": "system replaces built-in instructions; user and assistant content joined as CLI input",
        "temperature_and_top_p_applied": False,
        "disabled_features": list(DISABLED_FEATURES),
        "shell_snapshot_disabled": True,
        "neutral_shell_environment": {"SHELL": "/bin/sh", "rc_files": "redirected to empty temporary directory"},
        "model_identity_independently_verified": False,
        "cli_process_started": False,
        "cli_spawn_attempts": 0,
    }
    analysis: dict[str, Any] = {"usage": None}
    events: list[dict[str, Any]] = []
    exit_code: int | None = None
    content = ""
    try:
        runtime.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="isolated-", dir=runtime) as directory:
            workspace = Path(directory)
            system = workspace / "system.txt"
            system.write_text(messages[0]["content"], encoding="utf-8")
            neutral_shell = workspace / "neutral-shell"
            neutral_shell.mkdir()
            args = command(settings["model"], settings["reasoning_effort"], workspace, system, final)
            meta["argv"] = args
            environment = os.environ.copy()
            for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "ACTAINT_API_KEY"):
                environment.pop(key, None)
            environment.update({"SHELL": "/bin/sh", "ZDOTDIR": str(neutral_shell), "ENV": "/dev/null", "BASH_ENV": "/dev/null"})
            meta["spawn_start_new_session"] = True
            meta["spawn_retry_limit"] = MAX_SPAWN_RETRIES
            with events_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
                exit_code = _spawn(args, prompt, environment, stdout, stderr, settings["request_timeout_seconds"], settings, meta, prefix.with_suffix(".cli-meta.json"))
            meta["exit_code"] = exit_code
        # Capture the event stream and usage before validating success. Failed or
        # schema-invalid responses still preserve whatever usage was returned.
        event_parse_errors: list[str] = []
        events = _read_events(events_path, event_parse_errors) if events_path.is_file() else []
        analysis = _event_analysis(events)
        meta.update({key: value for key, value in analysis.items() if key != "usage"})
        meta["usage"] = analysis["usage"]
        if event_parse_errors:
            meta["event_parse_errors"] = event_parse_errors
        content = final.read_text(encoding="utf-8") if final.is_file() else ""
        error_category, error_message = _failure_category(events, analysis, exit_code, content, event_parse_errors)
        if error_category:
            raise _TransportFailure(error_category, error_message or "Codex CLI task failed")
        meta["status"] = "completed"
        write_json(reply_path, {"ok": True, "content": content, "usage": analysis["usage"], "model": settings["model"]})
    except subprocess.TimeoutExpired as error:
        meta["status"] = "failed"
        meta["error_category"] = "cli_timeout"
        meta["error_type"] = type(error).__name__
        meta["error"] = f"Codex CLI exceeded {settings['request_timeout_seconds']} seconds"
        if events_path.is_file():
            try:
                parse_errors: list[str] = []
                events = _read_events(events_path, parse_errors)
                analysis = _event_analysis(events)
                meta["usage"] = analysis["usage"]
                meta.update({key: value for key, value in analysis.items() if key != "usage"})
                if parse_errors:
                    meta["event_parse_errors"] = parse_errors
            except Exception as parse_error:
                meta["event_parse_error"] = f"{type(parse_error).__name__}: {parse_error}"
        write_json(reply_path, {"ok": False, "error_type": type(error).__name__, "error_category": "cli_timeout", "usage": meta.get("usage")})
    except Exception as error:
        # ResourceUnavailable must pass through to the host runner so its batch
        # circuit breaker can stop dispatch; never convert it into an ordinary
        # model response or retry a task after a process was created.
        category = getattr(error, "error_category", None)
        is_resource_unavailable = type(error).__name__ == "ResourceUnavailable"
        meta["status"] = "failed"
        meta["error_category"] = category or ("resource_unavailable" if is_resource_unavailable else "transport_or_validation_error")
        meta["error_type"] = type(error).__name__
        meta["error"] = str(error)
        if events_path.is_file():
            try:
                parse_errors: list[str] = []
                events = _read_events(events_path, parse_errors)
                analysis = _event_analysis(events)
                meta["usage"] = analysis["usage"]
                meta.update({key: value for key, value in analysis.items() if key != "usage"})
                if parse_errors:
                    meta["event_parse_errors"] = parse_errors
            except Exception as parse_error:
                meta["event_parse_error"] = f"{type(parse_error).__name__}: {parse_error}"
        write_json(reply_path, {"ok": False, "error_type": type(error).__name__, "error_category": meta["error_category"], "usage": meta.get("usage")})
        if is_resource_unavailable:
            raise
    finally:
        meta["seconds"] = round(time.monotonic() - started, 3)
        write_json(prefix.with_suffix(".cli-meta.json"), meta)


class _TransportFailure(RuntimeError):
    def __init__(self, category: str, message: str):
        super().__init__(message)
        self.error_category = category


def supervise(command_args: list[str], environment: dict[str, str], stdout, stderr, output: Path,
              settings: dict[str, Any], runtime: Path, stop_container) -> int:
    handled = set()
    deadline = time.monotonic() + settings["wall_timeout_seconds"]
    container_factory = lambda: subprocess.Popen(command_args, env=environment, stdout=stdout, stderr=stderr, start_new_session=True)
    spawn_container = settings.get("_spawn_container")
    process = spawn_container(container_factory) if callable(spawn_container) else container_factory()
    with process:
        while process.poll() is None:
            if time.monotonic() > deadline:
                stop_container()
                _terminate_process_group(process)
                raise subprocess.TimeoutExpired(command_args, settings["wall_timeout_seconds"])
            for job in sorted((output / "calls").glob("*.codex-job.json")):
                if job in handled:
                    continue
                handled.add(job)
                if len(handled) > settings["max_requests"]:
                    stop_container()
                    _terminate_process_group(process)
                    raise RuntimeError("CLI task budget exceeded")
                run_job(job, settings, runtime)
            time.sleep(0.1)
        return process.returncode
