from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


MODULE_PATH = Path(__file__).with_name("judge_source_reader_v2.py")
SPEC = importlib.util.spec_from_file_location("judge_source_reader_v2", MODULE_PATH)
reader_module = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(reader_module)
FrozenSourceReader = reader_module.FrozenSourceReader


def _reader(tmp_path: Path, text: str) -> FrozenSourceReader:
    source = {"path": "src/Vault.sol", "sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text}
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"schema_version": 1, "sources": [source]}), encoding="utf-8")
    return FrozenSourceReader(catalog, tmp_path / "audit.jsonl")


def test_over_limit_is_explicitly_capped_and_original_request_is_audited(tmp_path: Path):
    text = "".join(f"contract C{i} {{}}\n" for i in range(60))
    reader = _reader(tmp_path, text)
    result = reader.call_tool(
        "search_code", {"query": "contract", "max_results": 60}, request_id="cap-test"
    )
    reader.close()

    assert result["ok"] is True
    assert result["requested_max_results"] == 60
    assert result["effective_max_results"] == result["max_results_limit"] == 50
    assert result["max_results_capped"] is True
    assert result["returned_matches"] == 50
    assert result["total_matches"] == 60
    assert result["truncated"] is True

    audit = json.loads((tmp_path / "audit.jsonl").read_text(encoding="utf-8"))
    assert audit["arguments"] == {"query": "contract", "max_results": 60}
    assert audit["search_result_limit"] == {
        "requested": 60, "effective": 50, "limit": 50, "capped": True
    }
    search_tool = next(tool for tool in reader_module.TOOLS if tool["name"] == "search_code")
    assert "maximum" not in search_tool["inputSchema"]["properties"]["max_results"]
    assert "capped to 50" in search_tool["description"]


@pytest.mark.parametrize("value", [0, -1, True, "60", 50.5, None])
def test_non_positive_or_non_integer_max_results_still_fail(tmp_path: Path, value):
    reader = _reader(tmp_path, "contract A {}\n")
    result = reader.call_tool("search_code", {"query": "contract", "max_results": value})
    reader.close()
    assert result["ok"] is False
    assert result["error_code"] == "invalid_params"
    audit = json.loads((tmp_path / "audit.jsonl").read_text(encoding="utf-8"))
    assert audit["arguments"]["max_results"] == value


def test_in_range_search_reports_uncapped_limit(tmp_path: Path):
    reader = _reader(tmp_path, "contract A {}\ncontract B {}\n")
    result = reader.call_tool("search_code", {"query": "contract", "max_results": 2})
    reader.close()
    assert result["requested_max_results"] == result["effective_max_results"] == 2
    assert result["max_results_limit"] == 50
    assert result["max_results_capped"] is False
    assert result["truncated"] is False
