from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


MODULE_PATH = Path(__file__).with_name("judge_source_reader_v1.py")
SPEC = importlib.util.spec_from_file_location("judge_source_reader_v1", MODULE_PATH)
reader_module = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(reader_module)
FrozenSourceReader = reader_module.FrozenSourceReader
ReaderError = reader_module.ReaderError


SOURCE_PATH = "src/Vault.sol"
SOURCE_TEXT = "pragma solidity ^0.8.0;\nfunction owner() external view {}\n// owner check\nlast line"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _catalog(path: Path, *, text: str = SOURCE_TEXT, entries: list[dict] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    sources = entries if entries is not None else [{"path": SOURCE_PATH, "sha256": _sha(text), "text": text}]
    path.write_text(json.dumps({"schema_version": 1, "sources": sources}, ensure_ascii=False), encoding="utf-8")
    return path


def _reader(tmp_path: Path, *, text: str = SOURCE_TEXT, **limits) -> FrozenSourceReader:
    catalog = _catalog(tmp_path / "catalog.json", text=text)
    return FrozenSourceReader(catalog, tmp_path / "audit.jsonl", **limits)


def test_read_lines_has_exact_1_based_ranges_hashes_and_audit(tmp_path):
    reader = _reader(tmp_path)
    result = reader.call_tool("read_lines", {"path": SOURCE_PATH, "start_line": 2, "end_line": 3}, request_id=7)
    assert result == {
        "ok": True,
        "path": SOURCE_PATH,
        "start_line": 2,
        "end_line": 3,
        "source_sha256": _sha(SOURCE_TEXT),
        "returned_text_sha256": _sha("function owner() external view {}\n// owner check\n"),
        "lines": [
            {"line_number": 2, "text": "function owner() external view {}\n"},
            {"line_number": 3, "text": "// owner check\n"},
        ],
    }
    audit = json.loads((tmp_path / "audit.jsonl").read_text().splitlines()[0])
    assert audit["tool"] == "read_lines" and audit["ok"] is True
    assert (audit["path"], audit["start_line"], audit["end_line"]) == (SOURCE_PATH, 2, 3)
    assert audit["source_sha256"] == _sha(SOURCE_TEXT)
    assert audit["returned_text_sha256"] == result["returned_text_sha256"]
    assert isinstance(audit["returned_chars"], int) and audit["returned_chars"] > 0
    reader.close()


def test_list_and_literal_search_are_allowlist_only(tmp_path):
    reader = _reader(tmp_path)
    files = reader.call_tool("list_files", {})
    assert files["files"] == [{"path": SOURCE_PATH, "sha256": _sha(SOURCE_TEXT), "line_count": 4}]
    found = reader.call_tool("search_code", {"query": "owner", "path": SOURCE_PATH, "max_results": 5})
    assert found["query_mode"] == "literal"
    assert found["total_matches"] == found["returned_matches"] == 2
    assert found["truncated"] is False
    assert found["matches"] == [
        {"path": SOURCE_PATH, "line_number": 2, "text": "function owner() external view {}\n"},
        {"path": SOURCE_PATH, "line_number": 3, "text": "// owner check\n"},
    ]
    reader.close()


@pytest.mark.parametrize("bad_path", [
    "../Vault.sol", "src/../Vault.sol", "/etc/passwd.sol", "src\\Vault.sol", "src//Vault.sol", "Vault.txt",
    "datasets/sample/Vault.sol", "sample/buggy/Vault.sol", "sample/fixed/Vault.sol", "sample/description/Vault.sol",
])
def test_read_rejects_noncanonical_or_non_sol_paths(tmp_path, bad_path):
    reader = _reader(tmp_path)
    result = reader.call_tool("read_lines", {"path": bad_path, "start_line": 1, "end_line": 1})
    assert result["ok"] is False
    assert result["error_code"] == "invalid_path"
    audit = json.loads((tmp_path / "audit.jsonl").read_text().splitlines()[0])
    assert audit["ok"] is False and audit["error_code"] == "invalid_path"
    reader.close()


def test_catalog_rejects_absolute_duplicate_and_bad_hash(tmp_path):
    absolute = [{"path": "/tmp/Vault.sol", "sha256": _sha(SOURCE_TEXT), "text": SOURCE_TEXT}]
    catalog = _catalog(tmp_path / "absolute.json", entries=absolute)
    with pytest.raises(ValueError, match="Invalid catalog source path"):
        FrozenSourceReader(catalog, tmp_path / "absolute.audit")
    assert not (tmp_path / "absolute.audit").exists()

    duplicate = [
        {"path": SOURCE_PATH, "sha256": _sha(SOURCE_TEXT), "text": SOURCE_TEXT},
        {"path": SOURCE_PATH, "sha256": _sha(SOURCE_TEXT), "text": SOURCE_TEXT},
    ]
    catalog = _catalog(tmp_path / "duplicate.json", entries=duplicate)
    with pytest.raises(ValueError, match="Duplicate catalog source path"):
        FrozenSourceReader(catalog, tmp_path / "duplicate.audit")

    wrong_hash = [{"path": SOURCE_PATH, "sha256": "0" * 64, "text": SOURCE_TEXT}]
    catalog = _catalog(tmp_path / "hash.json", entries=wrong_hash)
    with pytest.raises(ValueError, match="Source hash mismatch"):
        FrozenSourceReader(catalog, tmp_path / "hash.audit")


def test_read_rejects_unlisted_path_and_bad_ranges_without_clipping(tmp_path):
    reader = _reader(tmp_path)
    missing = reader.call_tool("read_lines", {"path": "src/Other.sol", "start_line": 1, "end_line": 1})
    assert missing["error_code"] == "source_not_found"
    beyond = reader.call_tool("read_lines", {"path": SOURCE_PATH, "start_line": 1, "end_line": 5})
    assert beyond["error_code"] == "invalid_line_range"
    too_many = reader.call_tool("read_lines", {"path": SOURCE_PATH, "start_line": 1, "end_line": 4})
    assert too_many["ok"] is True
    audit = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert [row["error_code"] for row in audit[:2]] == ["source_not_found", "invalid_line_range"]
    assert all(row["ok"] is False for row in audit[:2])
    reader.close()


def test_tool_call_and_returned_character_budgets_fail_visibly(tmp_path):
    reader = _reader(tmp_path, max_tool_calls=1)
    first = reader.call_tool("list_files", {})
    assert first["ok"] is True
    second = reader.call_tool("list_files", {})
    assert second == {"ok": False, "error_code": "tool_budget_exhausted", "message": "Maximum tool-call budget has been exhausted"}
    reader.close()
    audit = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert [row["ok"] for row in audit] == [True, False]
    assert audit[1]["error_code"] == "tool_budget_exhausted"

    char_dir = tmp_path / "chars"
    char_dir.mkdir()
    reader = _reader(char_dir, max_returned_chars=30)
    too_large = reader.call_tool("read_lines", {"path": SOURCE_PATH, "start_line": 1, "end_line": 4})
    assert too_large["ok"] is False
    assert too_large["error_code"] == "returned_chars_budget_exhausted"
    assert "no content was returned" in too_large["message"]
    reader.close()
    audit = json.loads((char_dir / "audit.jsonl").read_text().splitlines()[0])
    assert audit["ok"] is False and audit["returned_chars"] == 0
    assert audit["error_code"] == "returned_chars_budget_exhausted"


def test_long_single_line_is_never_silently_truncated(tmp_path):
    long_text = "x" * 5000
    reader = _reader(tmp_path, text=long_text, max_returned_chars=1000)
    result = reader.call_tool("read_lines", {"path": SOURCE_PATH, "start_line": 1, "end_line": 1})
    assert result["ok"] is False
    assert result["error_code"] == "returned_chars_budget_exhausted"
    assert "x" * 100 not in result["message"]
    reader.close()


def test_limits_and_unknown_tool_arguments_are_rejected_and_audited(tmp_path):
    with pytest.raises(ValueError, match="max_lines_per_read"):
        _reader(tmp_path, max_lines_per_read=301)
    reader = _reader(tmp_path / "valid")
    too_many_lines = reader.call_tool("read_lines", {"path": SOURCE_PATH, "start_line": 1, "end_line": 4})
    assert too_many_lines["ok"] is True
    bad_search = reader.call_tool("search_code", {"query": "owner", "literal": False})
    assert bad_search["error_code"] == "invalid_params"
    extra_search = reader.call_tool("search_code", {"query": "owner", "regex": True})
    assert extra_search["error_code"] == "invalid_params"
    extra_read = reader.call_tool("read_lines", {"path": SOURCE_PATH, "start_line": 1, "end_line": 1, "file": "other.sol"})
    assert extra_read["error_code"] == "invalid_params"
    extra_list = reader.call_tool("list_files", {"path": SOURCE_PATH})
    assert extra_list["error_code"] == "invalid_params"
    unknown_tool = reader.call_tool("open_file", {"path": SOURCE_PATH})
    assert unknown_tool["error_code"] == "unknown_tool"
    reader.close()


def test_stdio_mcp_handshake_tools_and_read_call(tmp_path):
    catalog = _catalog(tmp_path / "catalog.json")
    audit = tmp_path / "audit.jsonl"
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "read_lines", "arguments": {"path": SOURCE_PATH, "start_line": 2, "end_line": 2}}},
    ]
    completed = subprocess.run(
        [sys.executable, str(MODULE_PATH), "--catalog", str(catalog), "--audit", str(audit),
         "--max-tool-calls", "128", "--max-returned-chars", "1000000", "--max-lines-per-read", "300"],
        input="".join(json.dumps(request) + "\n" for request in requests),
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    assert completed.returncode == 0, completed.stderr
    responses = [json.loads(line) for line in completed.stdout.splitlines()]
    assert [row["id"] for row in responses] == [1, 2, 3, 4]
    assert responses[0]["result"]["serverInfo"]["name"] == "actaint-case-sources"
    assert responses[1]["result"] == {}
    tools = responses[2]["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["list_files", "search_code", "read_lines"]
    assert all(tool["annotations"] == {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False} for tool in tools)
    call = responses[3]["result"]
    assert call["isError"] is False
    body = json.loads(call["content"][0]["text"])
    assert body["ok"] is True and body["lines"] == [{"line_number": 2, "text": "function owner() external view {}\n"}]
    audit_rows = [json.loads(line) for line in audit.read_text().splitlines()]
    assert len(audit_rows) == 1 and audit_rows[0]["tool"] == "read_lines" and audit_rows[0]["ok"] is True


def test_stdio_tool_error_uses_is_error_and_json_error_is_protocol_level(tmp_path):
    catalog = _catalog(tmp_path / "catalog.json")
    audit = tmp_path / "audit.jsonl"
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "read_lines", "arguments": {"path": "../bad.sol", "start_line": 1, "end_line": 1}}},
        {"jsonrpc": "2.0", "id": 2, "method": "no_such_method"},
    ]
    completed = subprocess.run(
        [sys.executable, str(MODULE_PATH), "--catalog", str(catalog), "--audit", str(audit)],
        input="".join(json.dumps(request) + "\n" for request in requests),
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0
    first, second = [json.loads(line) for line in completed.stdout.splitlines()]
    assert first["result"]["isError"] is True
    assert json.loads(first["result"]["content"][0]["text"])["error_code"] == "invalid_path"
    assert second["error"]["code"] == -32601
    audit_row = json.loads(audit.read_text().splitlines()[0])
    assert audit_row["ok"] is False and audit_row["error_code"] == "invalid_path"
