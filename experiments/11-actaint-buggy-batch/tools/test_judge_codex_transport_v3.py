from __future__ import annotations

import json
from pathlib import Path

import judge_codex_transport_v3 as transport


def _event(status, tool, args, payload=None, call_id="c1"):
    item = {"id": call_id, "type": "mcp_tool_call", "server": "case_sources", "tool": tool,
            "arguments": args, "status": status}
    if payload is not None:
        item["result"] = {"content": [{"type": "text", "text": json.dumps(payload)}]}
    return {"type": "item.completed", "item": item}


def test_only_invalid_params_followed_by_correction_and_read_are_recoverable(tmp_path: Path):
    events = [
        _event("failed", "search_code", {"query": "initialize", "max_results": 60},
               {"error_code": "invalid_params", "message": "max_results must be an integer in 1..50"}),
        _event("completed", "search_code", {"query": "initialize", "max_results": 50},
               {"ok": True}, "c2"),
        _event("completed", "read_lines", {"path": "A.sol", "start_line": 1, "end_line": 2},
               {"ok": True}, "c3"),
    ]
    audit = tmp_path / "audit.jsonl"
    audit.write_text("\n".join(json.dumps(x) for x in [
        {"tool": "search_code", "arguments": {"query": "initialize", "max_results": 60},
         "ok": False, "error_code": "invalid_params"},
        {"tool": "search_code", "ok": True},
        {"tool": "read_lines", "ok": True},
    ]))
    errors = transport._recoverable_validation_errors(events, audit)
    assert errors == [{"tool": "search_code", "query": "initialize", "max_results": 60,
                       "error_code": "invalid_params"}]


def test_invalid_params_without_later_bounded_correction_is_fatal(tmp_path: Path):
    audit = tmp_path / "audit.jsonl"
    audit.write_text(json.dumps({"tool": "search_code", "arguments": {"query": "x", "max_results": 60},
                                 "ok": False, "error_code": "invalid_params"}) + "\n" +
                     json.dumps({"tool": "read_lines", "ok": True}))
    events = [_event("failed", "search_code", {"query": "x", "max_results": 60},
                     {"error_code": "invalid_params", "message": "max_results must be an integer in 1..50"})]
    assert transport._recoverable_validation_errors(events, audit) is None


def test_quota_or_source_errors_are_never_recoverable(tmp_path: Path):
    audit = tmp_path / "audit.jsonl"
    audit.write_text(json.dumps({"tool": "search_code", "arguments": {"query": "x", "max_results": 60},
                                 "ok": False, "error_code": "read_budget_exhausted"}) + "\n" +
                     json.dumps({"tool": "read_lines", "ok": True}))
    assert transport._recoverable_validation_errors([], audit) is None


def test_invalid_params_without_any_source_read_is_fatal(tmp_path: Path):
    audit = tmp_path / "audit.jsonl"
    audit.write_text(json.dumps({"tool": "search_code", "ok": False, "error_code": "invalid_params"}))
    events = [_event("failed", "search_code", {"query": "x", "max_results": 60},
                     {"error_code": "invalid_params", "message": "max_results must be an integer in 1..50"}),
              _event("completed", "search_code", {"query": "x", "max_results": 50}, {"ok": True}, "c2")]
    assert transport._recoverable_validation_errors(events, audit) is None
