"""Offline policy tests for v3 source-screen acceptance; no model or MCP is run."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import judge_local_read_v3 as local


def source_rows():
    text = "contract Vault {\n    function withdraw() public {}\n}\n"
    return [{"path": "Vault.sol", "text": text,
             "sha256": hashlib.sha256(text.encode()).hexdigest()}]


def reply(decision="insufficient_evidence"):
    return {"decision": decision, "reason": "Not established.",
            "authorization_boundary": "Unknown.", "guard_analysis": "Unknown.",
            "attack_path": "Unknown.", "impact": "Unknown.", "preconditions": [],
            "source_evidence": []}


def audit(path: Path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def read_row():
    source = source_rows()[0]
    text = source["text"].splitlines(keepends=True)[1]
    return {"tool": "read_lines", "ok": True, "path": "Vault.sol", "start_line": 2,
            "end_line": 2, "source_sha256": source["sha256"],
            "returned_text_sha256": hashlib.sha256(text.encode()).hexdigest(), "returned_chars": len(text)}


def test_zero_read_insufficient_evidence_is_incomplete_not_a_valid_result(tmp_path):
    audit_path = tmp_path / "empty.jsonl"
    audit(audit_path, [])
    with pytest.raises(ValueError, match="No successful read_lines"):
        local.validate_read_screening(reply(), source_rows(), audit_path)


def test_search_only_and_failed_read_do_not_satisfy_source_access_gate(tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    audit(audit_path, [{"tool": "search_code", "ok": True, "matches": []},
                       {"tool": "read_lines", "ok": False, "error_code": "file_not_found"}])
    with pytest.raises(ValueError, match="No successful read_lines"):
        local.validate_read_screening(reply(), source_rows(), audit_path)


def test_successful_read_allows_insufficient_evidence_and_validates_any_citations(tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    audit(audit_path, [read_row()])
    result = local.validate_read_screening(reply(), source_rows(), audit_path)
    assert result["decision"] == "insufficient_evidence"


def test_budget_exhaustion_after_read_may_remain_insufficient_evidence(tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    audit(audit_path, [read_row(), {"tool": "read_lines", "ok": False,
                                   "error_code": "read_budget_exhausted"}])
    result = local.validate_read_screening(reply(), source_rows(), audit_path)
    assert result["decision"] == "insufficient_evidence"


def test_v3_protocol_and_prompt_bind_host_and_zero_read_policy():
    protocol = json.loads((TOOLS.parent / "evaluation/protocol-screen-local-read-v3.json").read_text())
    prompt = local.PROMPT.read_text()
    assert protocol["protocol_id"] == local.PROTOCOL_ID == "actaint-screen-local-read-v3"
    assert "zero-read" in protocol["failed_or_exhausted"]
    assert "code-mode host" in protocol["source_access"]["execution"]
    assert "at least one successful read_lines" in prompt
