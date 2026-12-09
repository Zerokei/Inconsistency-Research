"""Offline tests for the Judge v1 transport; no model or MCP process is launched."""
from __future__ import annotations

import json
from pathlib import Path
import signal
import subprocess
import sys
from unittest.mock import patch

import pytest

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))

import judge_codex_transport_v1 as transport


MESSAGES = [{"role": role, "content": text} for role, text in (
    ("system", "screen system"), ("user", "neutral source report"),
    ("assistant", "Return JSON only"),
)]
SCHEMA = {"type": "object", "required": ["decision"], "properties": {"decision": {"type": "string"}}, "additionalProperties": False}
USAGE = {"input_tokens": 23, "output_tokens": 7, "reasoning_output_tokens": 3}
SETTINGS = {"model": "gpt-6-luna", "reasoning_effort": "high", "max_requests": 4,
            "request_timeout_seconds": 5}


def setup_job(tmp_path: Path, *, stage: str = "screen", local_read: bool = False) -> Path:
    job = tmp_path / "0001.codex-job.json"
    job.write_text(json.dumps({"number": 1, "output_schema": SCHEMA,
                               "payload": {"messages": MESSAGES}}), encoding="utf-8")
    (tmp_path / "0001.stage.json").write_text(json.dumps({"stage": stage}), encoding="utf-8")
    return job


def local_read_config(tmp_path: Path) -> dict:
    reader = tmp_path / "reader.py"
    catalog = tmp_path / "catalog.json"
    audit = tmp_path / "audit.jsonl"
    reader.write_text("# mocked reader", encoding="utf-8")
    catalog.write_text("{}", encoding="utf-8")
    return {"reader_script": str(reader), "catalog": str(catalog), "audit": str(audit),
            "uv": sys.executable, "python": sys.executable,
            "max_tool_calls": 128, "max_returned_chars": 1_000_000, "max_lines_per_read": 300}


def mcp_item(tool="list_files", *, server="case_sources", call_id="call-1", status="completed"):
    return {"type": "item.completed", "item": {"id": call_id, "type": "mcp_tool_call", "server": server,
            "tool": tool, "arguments": {"pattern": "*.sol"}, "status": status,
            "result": {"structured_content": {"files": ["source-1.sol"]}}}}


def success_events(*, tool_events=()):
    return [{"type": "item.completed", "item": {"id": "msg-1", "type": "agent_message", "text": "done"}},
            *tool_events, {"type": "turn.completed", "usage": USAGE}]


class FakeProcess:
    pid = 424242

    def __init__(self, args, kwargs, events, final_text='{"decision":"supported"}', returncode=0):
        self.args, self.kwargs, self.returncode = args, kwargs, returncode
        final = Path(args[args.index("--output-last-message") + 1])
        final.write_text(final_text, encoding="utf-8")
        for event in events:
            kwargs["stdout"].write(json.dumps(event) + "\n")

    def communicate(self, input=None, timeout=None):
        assert input == "neutral source report\n\nReturn JSON only"
        return "", ""

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode


def run_mock(tmp_path: Path, events, *, stage="screen", local_read=False, **kwargs):
    job = setup_job(tmp_path, stage=stage)
    settings = {**SETTINGS, **kwargs}
    if local_read:
        settings["screen_local_read"] = local_read_config(tmp_path)
    def fake_popen(args, **popen_kwargs):
        assert popen_kwargs["start_new_session"] is True
        assert popen_kwargs["env"]["SHELL"] == "/bin/sh"
        assert popen_kwargs["env"]["ENV"] == "/dev/null"
        return FakeProcess(args, popen_kwargs, events)
    with patch.object(transport.subprocess, "Popen", side_effect=fake_popen):
        transport.run_job(job, settings, tmp_path / "runtime")
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    return reply, meta


def test_screen_mcp_config_is_exact_allowlist_and_host_side_only(tmp_path):
    reply, meta = run_mock(tmp_path, success_events(tool_events=[mcp_item()]), local_read=True)
    assert reply["ok"] is True and reply["usage"] == USAGE
    assert meta["mcp"]["enabled"] is True
    assert meta["mcp"]["allowed_tools"] == ["list_files", "search_code", "read_lines"]
    assert meta["mcp"]["audit_path"] == str(tmp_path / "audit.jsonl")
    argv = meta["argv"]
    assert argv[argv.index("--output-schema") + 1].endswith("output-schema.json")
    config = [argv[index + 1] for index, value in enumerate(argv[:-1]) if value == "-c"]
    assert 'mcp_servers.case_sources.required=true' in config
    assert 'mcp_servers.case_sources.enabled_tools=["list_files", "search_code", "read_lines"]' in config
    assert any(value.startswith("mcp_servers.case_sources.command=") for value in config)
    assert not any(str(tmp_path / "catalog.json") in message["content"] for message in MESSAGES)
    assert meta["mcp_calls"][0]["tool"] == "list_files"


def test_non_screen_stage_never_receives_local_read_server(tmp_path):
    reply, meta = run_mock(tmp_path, success_events(), stage="normalize", local_read=True)
    assert reply["ok"] is True
    assert meta["mcp"] == {"enabled": False}
    assert not any("mcp_servers.case_sources" in arg for arg in meta["argv"])


def test_even_allowlisted_mcp_activity_is_rejected_outside_screen(tmp_path):
    reply, meta = run_mock(tmp_path, success_events(tool_events=[mcp_item()]),
                           stage="match", local_read=True)
    assert reply["ok"] is False and reply["error_category"] == "unexpected_tool_activity"
    assert meta["usage"] == USAGE


@pytest.mark.parametrize("item", [mcp_item(server="other"), mcp_item(tool="write_file"),
                                   {"type": "item.started", "item": {"id": "x", "type": "command_execution", "command": "cat"}},
                                   {"type": "item.completed", "item": {"id": "x", "type": "web_search_call", "query": "x"}}])
def test_unknown_mcp_or_plain_text_tool_activity_fails_closed_and_keeps_usage(tmp_path, item):
    reply, meta = run_mock(tmp_path, success_events(tool_events=[item]), local_read=True)
    assert reply["ok"] is False
    assert reply["error_category"] == "unexpected_tool_activity"
    assert reply["usage"] == USAGE and meta["usage"] == USAGE


def test_mcp_started_then_completed_is_one_allowed_call(tmp_path):
    started = {"type": "item.started", "item": {"id": "call-1", "type": "mcp_tool_call", "server": "case_sources",
               "tool": "read_lines", "arguments": {"file": "source-1.sol"}, "status": "in_progress"}}
    completed = mcp_item(tool="read_lines", call_id="call-1")
    reply, meta = run_mock(tmp_path, success_events(tool_events=[started, completed]), local_read=True)
    assert reply["ok"] is True
    assert len(meta["mcp_calls"]) == 1 and meta["mcp_calls"][0]["statuses"] == ["in_progress", "completed"]


def test_failed_mcp_call_and_multiple_turns_are_failures(tmp_path):
    reply, meta = run_mock(tmp_path, success_events(tool_events=[mcp_item(status="failed")]), local_read=True)
    assert reply["ok"] is False and reply["error_category"] == "mcp_tool_failed"
    assert meta["usage"] == USAGE
    reply, _ = run_mock(tmp_path, success_events() + [{"type": "turn.completed", "usage": USAGE}])
    assert reply["ok"] is False and reply["error_category"] == "turn_completion_count"


def test_failed_turn_never_reads_schema_response_as_success_and_keeps_usage(tmp_path):
    job = setup_job(tmp_path)
    events = [{"type": "turn.started"}, {"type": "turn.failed", "error": {"message": "failed"}, "usage": USAGE}]
    def fake_popen(args, **kwargs):
        return FakeProcess(args, kwargs, events, returncode=1)
    with patch.object(transport.subprocess, "Popen", side_effect=fake_popen):
        transport.run_job(job, SETTINGS, tmp_path / "runtime")
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    assert reply["ok"] is False and reply["error_category"] == "model_turn_failed"
    assert reply["usage"] == USAGE


def test_schema_cli_arg_and_invalid_final_json(tmp_path):
    job = setup_job(tmp_path)
    def fake_popen(args, **kwargs):
        assert "--output-schema" in args
        return FakeProcess(args, kwargs, success_events(), final_text="not-json")
    with patch.object(transport.subprocess, "Popen", side_effect=fake_popen):
        transport.run_job(job, SETTINGS, tmp_path / "runtime")
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    assert reply["ok"] is False and reply["error_category"] == "schema_json_invalid"


def test_resource_guard_runs_before_spawn_and_propagates(tmp_path):
    job = setup_job(tmp_path)
    class ResourceUnavailable(RuntimeError):
        pass
    def guard():
        raise ResourceUnavailable("headroom insufficient")
    with patch.object(transport.subprocess, "Popen") as popen:
        with pytest.raises(ResourceUnavailable):
            transport.run_job(job, {**SETTINGS, "_before_cli_spawn": guard}, tmp_path / "runtime")
    popen.assert_not_called()
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert meta["cli_process_started"] is False and meta["cli_spawn_attempts"] == 0


def test_timeout_kills_process_group_without_retry(tmp_path):
    job = setup_job(tmp_path)
    class HungProcess:
        pid, returncode = 777, None
        def __init__(self, args, kwargs):
            self.args = args
            self.kwargs = kwargs
        def communicate(self, input=None, timeout=None):
            raise subprocess.TimeoutExpired("codex", timeout)
        def poll(self):
            return self.returncode
        def wait(self, timeout=None):
            self.returncode = -signal.SIGTERM
            return self.returncode
    with patch.object(transport.subprocess, "Popen", side_effect=lambda args, **kwargs: HungProcess(args, kwargs)), \
         patch.object(transport.os, "killpg") as killpg:
        transport.run_job(job, SETTINGS, tmp_path / "runtime")
    assert killpg.call_count == 1 and killpg.call_args.args == (777, signal.SIGTERM)
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    assert reply["error_category"] == "cli_timeout" and reply["usage"] is None
    assert meta["cli_spawn_attempts"] == 1

