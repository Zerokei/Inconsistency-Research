"""Offline regression tests for the repaired screen Codex transport."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from unittest.mock import patch

import pytest

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import judge_codex_transport_v2 as transport


USAGE = {"input_tokens": 19, "output_tokens": 5, "reasoning_output_tokens": 2}
MESSAGES = [{"role": role, "content": text} for role, text in (
    ("system", "screen system"), ("user", "neutral finding"), ("assistant", "Return JSON only"))]
SCHEMA = {"type": "object", "required": ["decision"],
          "properties": {"decision": {"type": "string"}}, "additionalProperties": False}
SETTINGS = {"model": "gpt-6-astra", "reasoning_effort": "high", "max_requests": 4,
            "request_timeout_seconds": 5}


def setup_job(path: Path, stage="screen"):
    path.mkdir(parents=True, exist_ok=True)
    job = path / "0001.codex-job.json"
    job.write_text(json.dumps({"number": 1, "output_schema": SCHEMA,
                               "payload": {"messages": MESSAGES}}))
    (path / "0001.stage.json").write_text(json.dumps({"stage": stage}))
    return job


def runtime_installation(tmp_path: Path):
    root = tmp_path / "codex-package"
    bindir = root / "bin"
    bindir.mkdir(parents=True)
    cli = bindir / "codex"
    host = bindir / "codex-code-mode-host"
    cli.write_bytes(b"mock codex cli 0.165.0")
    host.write_bytes(b"mock code mode host 0.165.0")
    cli.chmod(0o755); host.chmod(0o755)
    (root / "codex-package.json").write_text(json.dumps({"version": "0.165.0"}))
    return cli, host


def reader_config(tmp_path: Path):
    reader = tmp_path / "reader.py"; reader.write_text("# test reader")
    catalog = tmp_path / "catalog.json"; catalog.write_text("{}")
    return {"reader_script": str(reader), "catalog": str(catalog),
            "audit": str(tmp_path / "audit.jsonl"), "uv": sys.executable,
            "python": sys.executable, "max_tool_calls": 128,
            "max_returned_chars": 10000, "max_lines_per_read": 300}


def event(item_type="agent_message", *, item=None):
    return {"type": "item.completed", "item": item or {"type": item_type, "text": "done"}}


def mcp(tool="read_lines", status="completed"):
    return event(item={"type": "mcp_tool_call", "id": f"id-{tool}", "server": "case_sources",
                       "tool": tool, "arguments": {"path": "A.sol"}, "status": status})


def events(*items):
    return [*items, {"type": "turn.started"}, event(), {"type": "turn.completed", "usage": USAGE}]


class FakeProcess:
    pid = 4312

    def __init__(self, args, kwargs, rows, *, interrupt=False):
        self.returncode = None if interrupt else 0
        self.kwargs = kwargs
        self.interrupt = interrupt
        final = Path(args[args.index("--output-last-message") + 1])
        final.write_text('{"decision":"insufficient_evidence"}')
        for row in rows:
            kwargs["stdout"].write(json.dumps(row) + "\n")

    def communicate(self, input=None, timeout=None):
        if self.interrupt:
            raise KeyboardInterrupt()
        assert input == "neutral finding\n\nReturn JSON only"

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = -signal.SIGTERM
        return self.returncode


def run(tmp_path, rows, *, stage="screen", reader=True, interrupt=False):
    job = setup_job(tmp_path, stage)
    settings = dict(SETTINGS)
    if reader:
        settings["screen_local_read"] = reader_config(tmp_path)
    cli, host = runtime_installation(tmp_path)
    transport.resolve_codex_runtime.cache_clear()
    spawned = []
    def fake_popen(args, **kwargs):
        proc = FakeProcess(args, kwargs, rows, interrupt=interrupt)
        spawned.append(proc)
        return proc
    with patch.object(transport.shutil, "which", return_value=str(cli)), \
         patch.object(transport.subprocess, "Popen", side_effect=fake_popen):
        if interrupt:
            def killpg_side_effect(pgid, sig):
                if sig == 0:
                    raise ProcessLookupError()
            with patch.object(transport.os, "killpg", side_effect=killpg_side_effect) as killpg:
                with pytest.raises(KeyboardInterrupt):
                    transport.run_job(job, settings, tmp_path / "runtime")
                assert killpg.call_args_list[0].args == (FakeProcess.pid, signal.SIGTERM)
                assert len(killpg.call_args_list) == 2
        else:
            transport.run_job(job, settings, tmp_path / "runtime")
    if interrupt:
        return {}, {}, cli, host, spawned
    meta = json.loads((tmp_path / "0001.cli-meta.json").read_text())
    reply = json.loads((tmp_path / "0001.codex-reply.json").read_text())
    return meta, reply, cli, host, spawned


def test_screen_enables_only_packaged_host_and_records_hashes(tmp_path):
    meta, reply, cli, host, spawned = run(tmp_path, events(mcp()))
    assert meta["enabled_features"] == ["code_mode_host"]
    assert "code_mode_host" not in meta["disabled_features"]
    assert "shell_tool" in meta["disabled_features"]
    assert meta["codex_runtime"]["cli_path"] == str(cli)
    assert meta["codex_runtime"]["host_path"] == str(host)
    assert meta["codex_runtime"]["cli_version"] == meta["codex_runtime"]["host_package_version"] == "0.165.0"
    assert len(meta["codex_runtime"]["cli_sha256"]) == len(meta["codex_runtime"]["host_sha256"]) == 64
    assert meta["code_mode_host_bin_prepend"] == str(host.parent)
    assert spawned[0].kwargs["env"]["PATH"].split(os.pathsep)[0] == str(host.parent)
    assert reply["ok"] is True
    assert meta["argv"][0] == str(cli)
    assert "--enable" in meta["argv"] and meta["argv"][meta["argv"].index("--enable") + 1] == "code_mode_host"
    assert "--disable" in meta["argv"]
    assert any("web_search=\"disabled\"" in meta["argv"][i + 1]
               for i, value in enumerate(meta["argv"][:-1]) if value == "-c")


def test_screen_host_disabled_startup_notice_is_fatal_even_with_valid_json(tmp_path):
    notice = event(item={"type": "error", "message": transport.STARTUP_CODE_MODE_NOTICE + " enable features.code_mode_host"})
    meta, reply, *_ = run(tmp_path, events(notice), reader=True)
    assert reply["ok"] is False and reply["error_category"] == "mcp_host_unavailable"
    assert meta["status"] == "failed" and meta["usage"] == USAGE


def test_screen_without_mcp_calls_or_successful_read_lines_is_fatal(tmp_path):
    meta, reply, *_ = run(tmp_path, events(), reader=True)
    assert reply["ok"] is False and reply["error_category"] == "mcp_unavailable"
    other = tmp_path / "search-only"
    meta, reply, *_ = run(other, events(mcp("search_code")), reader=True)
    assert reply["ok"] is False and reply["error_category"] == "mcp_no_source_reads"
    assert meta["usage"] == USAGE


def test_non_screen_does_not_enable_code_host_and_mcp_remains_disallowed(tmp_path):
    meta, reply, *_ = run(tmp_path, events(), stage="normalize", reader=True)
    assert "code_mode_host" not in meta["enabled_features"]
    assert meta["mcp"] == {"enabled": False}
    assert reply["ok"] is True


def test_keyboard_interrupt_terminates_spawned_process_group(tmp_path):
    _, _, _, _, spawned = run(tmp_path, [], interrupt=True)
    assert spawned[0].returncode == -signal.SIGTERM


def test_interrupt_escalates_only_when_group_leader_does_not_reap(tmp_path):
    class StubbornProcess:
        pid = 4512
        waits = 0
        def wait(self, timeout=None):
            self.waits += 1
            if self.waits == 1:
                raise subprocess.TimeoutExpired("codex", timeout)
            return -signal.SIGKILL

    process = StubbornProcess()
    with patch.object(transport.os, "killpg") as killpg:
        transport._terminate_interrupted_group(process)
    assert [call.args[1] for call in killpg.call_args_list] == [signal.SIGTERM, 0, signal.SIGKILL]
    assert process.waits == 2
