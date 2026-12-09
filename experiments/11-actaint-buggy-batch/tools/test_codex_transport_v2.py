"""Transport harness tests use mocked CLI processes; they never run inference."""
from __future__ import annotations

import errno
import json
import signal
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import codex_transport_v2 as transport


MESSAGES = [{"role": role, "content": value} for role, value in (
    ("system", "system text"), ("user", "user text"), ("assistant", "format text"),
)]
SETTINGS = {"model": "gpt-6-luna", "reasoning_effort": "high", "max_requests": 1, "request_timeout_seconds": 5}
USAGE = {"input_tokens": 12, "output_tokens": 4, "reasoning_output_tokens": 2}


def setup_job(root: Path) -> Path:
    job = root / "0001.codex-job.json"
    job.write_text(json.dumps({"number": 1, "payload": {"messages": MESSAGES}}), encoding="utf-8")
    return job


class FakeProcess:
    pid = 424242

    def __init__(self, args, kwargs, events, final_text="valid output", returncode=0):
        self.args = args
        self.kwargs = kwargs
        self.events = events
        self.returncode = returncode
        self._polled = False
        final = Path(args[args.index("--output-last-message") + 1])
        final.write_text(final_text, encoding="utf-8")
        for event in events:
            kwargs["stdout"].write(json.dumps(event) + "\n")

    def communicate(self, input=None, timeout=None):
        assert input == "user text\n\nformat text"
        return "", ""

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode


def events_ok():
    return [
        {"type": "item.completed", "item": {"type": "error", "message": "Code Mode is unavailable because code-mode host is disabled. Code mode will fail closed."}},
        {"type": "turn.started"},
        {"type": "error", "message": "Reconnecting... 1/5 (workspace routing discovery failed)"},
        {"type": "item.completed", "item": {"type": "error", "message": "Falling back from WebSockets to HTTPS transport. workspace routing discovery failed"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "fresh model response"}},
        {"type": "turn.completed", "usage": USAGE},
    ]


def test_command_disables_snapshot_without_changing_model_or_prompt_controls(tmp_path):
    args = transport.command("gpt-6-luna", "high", tmp_path, tmp_path / "system", tmp_path / "final")
    assert args[args.index("--model") + 1] == "gpt-6-luna"
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert args[args.index("--disable") + 1] == "shell_tool"
    assert "shell_snapshot" in [args[index + 1] for index, value in enumerate(args[:-1]) if value == "--disable"]
    assert args[-1] == "-"


def test_transport_errors_and_disabled_startup_notice_are_not_tool_calls(tmp_path):
    job = setup_job(tmp_path)

    def fake_popen(args, **kwargs):
        assert kwargs["start_new_session"] is True
        assert kwargs["env"]["SHELL"] == "/bin/sh"
        assert kwargs["env"]["ENV"] == "/dev/null"
        return FakeProcess(args, kwargs, events_ok())

    with patch.object(transport.subprocess, "Popen", side_effect=fake_popen):
        transport.run_job(job, SETTINGS, tmp_path / "runtime")
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert reply["ok"] is True
    assert reply["usage"] == USAGE
    assert meta["status"] == "completed"
    assert meta["tool_activity"] == []
    assert len(meta["transport_error_events"]) == 1
    assert len(meta["websocket_fallback_notices"]) == 1
    assert len(meta["startup_notices"]) == 1
    assert meta["cli_process_started"] is True
    assert meta["cli_spawn_attempts"] == 1


def test_real_tool_item_fails_but_keeps_usage_in_meta_and_reply(tmp_path):
    setup_job(tmp_path)
    events = [
        {"type": "turn.started"},
        {"type": "item.started", "item": {"type": "command_execution", "command": "should-not-run"}},
        {"type": "turn.completed", "usage": USAGE},
    ]
    with patch.object(transport.subprocess, "Popen", side_effect=lambda args, **kwargs: FakeProcess(args, kwargs, events)):
        transport.run_job(tmp_path / "0001.codex-job.json", SETTINGS, tmp_path / "runtime")
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert reply["ok"] is False
    assert reply["error_category"] == "unexpected_tool_activity"
    assert reply["usage"] == USAGE
    assert meta["usage"] == USAGE
    assert meta["error_category"] == "unexpected_tool_activity"


def test_turn_failed_is_not_reused_and_usage_is_still_saved(tmp_path):
    setup_job(tmp_path)
    events = [{"type": "turn.started"}, {"type": "turn.failed", "error": {"message": "workspace routing discovery failed"}, "usage": USAGE}]
    with patch.object(transport.subprocess, "Popen", side_effect=lambda args, **kwargs: FakeProcess(args, kwargs, events, returncode=1)):
        transport.run_job(tmp_path / "0001.codex-job.json", SETTINGS, tmp_path / "runtime")
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert reply["ok"] is False
    assert reply["error_category"] == "model_turn_failed"
    assert reply["usage"] == USAGE
    assert meta["usage"] == USAGE


def test_eagain_retries_spawn_only_and_calls_resource_hook(tmp_path):
    setup_job(tmp_path)
    calls = []
    def hook(*, spawn_error=None):
        calls.append(spawn_error)
    settings = {**SETTINGS, "_before_cli_spawn": hook}
    attempts = 0

    def fake_popen(args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise BlockingIOError(errno.EAGAIN, "temporary process pressure")
        return FakeProcess(args, kwargs, events_ok())

    with patch.object(transport.subprocess, "Popen", side_effect=fake_popen):
        transport.run_job(tmp_path / "0001.codex-job.json", settings, tmp_path / "runtime")
    assert attempts == 2
    assert len(calls) == 2 and calls[0] is None and calls[1].errno == errno.EAGAIN
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert reply["ok"] is True
    assert meta["cli_process_started"] is True
    assert meta["cli_spawn_attempts"] == 2


def test_resource_unavailable_hook_propagates_and_never_spawns_cli(tmp_path):
    setup_job(tmp_path)
    class ResourceUnavailable(RuntimeError):
        pass
    def unavailable():
        raise ResourceUnavailable("host pressure remains high")
    with patch.object(transport.subprocess, "Popen") as popen:
        with pytest.raises(ResourceUnavailable):
            transport.run_job(tmp_path / "0001.codex-job.json", {**SETTINGS, "_before_cli_spawn": unavailable}, tmp_path / "runtime")
    popen.assert_not_called()
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert reply["error_category"] == "resource_unavailable"
    assert meta["error_type"] == "ResourceUnavailable"
    assert meta["cli_process_started"] is False
    assert meta["cli_spawn_attempts"] == 0


def test_last_eagain_is_reported_to_guard_before_spawn_failure_propagates(tmp_path):
    setup_job(tmp_path)
    class ResourceUnavailable(RuntimeError):
        pass
    hook_errors = []
    def hook(*, spawn_error=None):
        hook_errors.append(spawn_error)
        if spawn_error is not None and len(hook_errors) == 4:
            raise ResourceUnavailable("third consecutive EAGAIN")
    with patch.object(transport.subprocess, "Popen", side_effect=BlockingIOError(errno.EAGAIN, "pressure")) as popen:
        with pytest.raises(ResourceUnavailable):
            transport.run_job(tmp_path / "0001.codex-job.json", {**SETTINGS, "_before_cli_spawn": hook}, tmp_path / "runtime")
    assert popen.call_count == 3
    assert len(hook_errors) == 4  # Initial readiness plus all three spawn errors.
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert meta["cli_process_started"] is False
    assert meta["cli_spawn_attempts"] == 3


def test_malformed_event_stream_fails_but_preserves_prior_turn_usage(tmp_path):
    setup_job(tmp_path)
    class MalformedProcess(FakeProcess):
        def __init__(self, args, kwargs):
            final = Path(args[args.index("--output-last-message") + 1])
            final.write_text("nonempty", encoding="utf-8")
            kwargs["stdout"].write(json.dumps({"type": "turn.started"}) + "\n")
            kwargs["stdout"].write(json.dumps({"type": "turn.completed", "usage": USAGE}) + "\n")
            kwargs["stdout"].write("not-json\n")
            self.returncode = 0
        def communicate(self, input=None, timeout=None):
            return "", ""
        def poll(self):
            return 0

    with patch.object(transport.subprocess, "Popen", side_effect=lambda args, **kwargs: MalformedProcess(args, kwargs)):
        transport.run_job(tmp_path / "0001.codex-job.json", SETTINGS, tmp_path / "runtime")
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert reply["ok"] is False
    assert reply["error_category"] == "event_parse_error"
    assert reply["usage"] == USAGE
    assert meta["usage"] == USAGE
    assert meta["event_parse_errors"]


def test_timeout_terminates_the_noninteractive_cli_process_group(tmp_path):
    class HungProcess:
        pid = 778899
        returncode = None
        def __init__(self, *args, **kwargs):
            self.kwargs = kwargs
            assert kwargs["start_new_session"] is True
        def communicate(self, input=None, timeout=None):
            raise subprocess.TimeoutExpired("codex", timeout)
        def poll(self):
            return self.returncode
        def wait(self, timeout=None):
            self.returncode = -signal.SIGTERM
            return self.returncode

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        with patch.object(transport.subprocess, "Popen", side_effect=HungProcess), patch.object(transport.os, "killpg") as killpg:
            with pytest.raises(subprocess.TimeoutExpired):
                transport._spawn(["codex", "exec"], "prompt", {"SHELL": "/bin/sh"}, None, None, 1, SETTINGS)
        killpg.assert_called_once_with(778899, signal.SIGTERM)


def test_container_spawn_hook_is_not_reentered_for_later_cli_resource_failure(tmp_path):
    class ResourceUnavailable(RuntimeError):
        pass
    class ContainerProcess:
        def __init__(self):
            self.returncode = None
            self.did_poll = False
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def poll(self):
            if not self.did_poll:
                (tmp_path / "calls/0001.codex-job.json").parent.mkdir(parents=True, exist_ok=True)
                (tmp_path / "calls/0001.codex-job.json").write_text("{}")
                self.did_poll = True
                return None
            return None
    spawn_calls = []
    def guarded_container_spawn(factory):
        spawn_calls.append("spawn")
        return factory()
    settings = {"wall_timeout_seconds": 10, "max_requests": 1, "_spawn_container": guarded_container_spawn,
                "model": "gpt-6-luna", "reasoning_effort": "high", "request_timeout_seconds": 5,
                "_before_cli_spawn": lambda: (_ for _ in ()).throw(ResourceUnavailable("nested CLI guard"))}
    with patch.object(transport.subprocess, "Popen", return_value=ContainerProcess()), patch.object(
        transport, "run_job", side_effect=ResourceUnavailable("nested CLI guard")
    ):
        with pytest.raises(ResourceUnavailable):
            transport.supervise(["docker"], {}, None, None, tmp_path, settings, tmp_path, lambda: None)
    assert spawn_calls == ["spawn"]
