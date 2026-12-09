from __future__ import annotations

import json
from pathlib import Path

import judge_codex_transport_v4 as transport


ROOT = Path(__file__).resolve().parents[1]
PILOTS = ROOT / "evaluation" / "judge-pilots"


def _history(run: str, sample: str, attempt: str, call: str):
    base = PILOTS / run / "cases" / sample / "attempts" / attempt / "calls"
    events = [json.loads(line) for line in (base / f"{call}.cli-events.jsonl").read_text().splitlines()]
    audit = base / f"{call}.source-reads.jsonl"
    return events, audit


def test_replay_first_historical_screen_with_two_exact_search_limit_errors():
    events, audit = _history(
        "20261030-cost10-v2", "sample-527232f672b606605ca1", "attempt-002", "0001"
    )
    recovered = transport._recoverable_validation_errors(events, audit)
    assert recovered == [
        {"tool": "search_code", "query": "initialize", "max_results": 60, "error_code": "invalid_params"},
        {"tool": "search_code", "query": "contract ", "max_results": 60, "error_code": "invalid_params"},
    ]


def test_replay_second_historical_screen_without_same_query_correction():
    # The failed "contract" request is followed by a different bounded search,
    # then successful reads. Recovery requires source reads, not query repetition.
    events, audit = _history(
        "20261030-cost10-v3", "sample-213c65db8aa8a3546304", "attempt-002", "0005"
    )
    recovered = transport._recoverable_validation_errors(events, audit)
    assert recovered == [
        {"tool": "search_code", "query": "contract", "max_results": 60, "error_code": "invalid_params"}
    ]


def _call_event(status: str, tool: str, args: dict, result: dict, call_id: str):
    return {
        "type": "item.completed",
        "item": {
            "id": call_id, "type": "mcp_tool_call", "server": "case_sources",
            "tool": tool, "arguments": args, "status": status,
            "result": {"content": [{"type": "text", "text": json.dumps(result)}]},
        },
    }


def test_other_invalid_params_and_budget_failures_remain_fatal(tmp_path: Path):
    cases = [
        ("search_code", {"query": "x", "max_results": 0}, "invalid_params",
         "max_results must be an integer in 1..50"),
        ("read_lines", {"path": "A.sol", "start_line": 1, "end_line": 2}, "source_not_found",
         "source unavailable"),
        ("search_code", {"query": "x", "max_results": 60}, "tool_budget_exhausted",
         "budget exceeded"),
        ("search_code", {"query": "x", "max_results": "60"}, "invalid_params",
         "max_results must be an integer in 1..50"),
    ]
    for n, (tool, args, error, message) in enumerate(cases):
        audit = tmp_path / f"audit-{n}.jsonl"
        audit.write_text(json.dumps({"tool": tool, "ok": False, "error_code": error}) + "\n" +
                         json.dumps({"tool": "read_lines", "ok": True, "path": "A.sol",
                                     "start_line": 1, "end_line": 2}) + "\n")
        events = [
            _call_event("failed", tool, args, {"error_code": error, "message": message}, f"bad-{n}"),
            _call_event("completed", "read_lines", {"path": "A.sol", "start_line": 1, "end_line": 2},
                        {"ok": True}, f"read-{n}"),
        ]
        assert transport._recoverable_validation_errors(events, audit) is None


def test_recovery_requires_matching_audit_and_successful_read(tmp_path: Path):
    audit = tmp_path / "audit.jsonl"
    audit.write_text(json.dumps({"tool": "search_code", "ok": False, "error_code": "invalid_params"}) + "\n")
    event = _call_event("failed", "search_code", {"query": "x", "max_results": 60},
                        {"error_code": "invalid_params",
                         "message": "max_results must be an integer in 1..50"}, "bad")
    assert transport._recoverable_validation_errors([event], audit) is None

    read = _call_event("completed", "read_lines",
                       {"path": "A.sol", "start_line": 1, "end_line": 1}, {"ok": True}, "read")
    assert transport._recoverable_validation_errors([event, read], audit) is None


def test_transport_or_source_events_stay_fatal_even_with_typed_error(tmp_path: Path):
    audit = tmp_path / "audit.jsonl"
    audit.write_text("\n".join(json.dumps(row) for row in [
        {"tool": "search_code", "ok": False, "error_code": "invalid_params"},
        {"tool": "read_lines", "ok": True, "path": "A.sol", "start_line": 1, "end_line": 1},
    ]) + "\n")
    events = [
        _call_event("failed", "search_code", {"query": "x", "max_results": 60},
                    {"error_code": "invalid_params",
                     "message": "max_results must be an integer in 1..50"}, "bad"),
        _call_event("completed", "read_lines", {"path": "A.sol", "start_line": 1, "end_line": 1},
                    {"ok": True}, "read"),
        {"type": "error", "message": "connection lost"},
    ]
    assert transport._recoverable_validation_errors(events, audit) is None
