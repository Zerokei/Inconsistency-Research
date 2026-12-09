"""Offline integration of bounded search with the existing citation gate."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import judge_local_read_v4 as local
from judge_source_reader_v2 import FrozenSourceReader


def sources():
    text = "contract Vault {\n    function withdraw() public {}\n}\n"
    return [{"path": "Vault.sol", "text": text,
             "sha256": hashlib.sha256(text.encode()).hexdigest()}]


def payload():
    rows = sources()
    return {"finding": {"id": "F-1", "summary": "Reported missing authorization.",
                        "root_cause": "The reported function is public.", "in_scope": True,
                        "evidence": [{"block_id": "B-1", "quote": "withdraw"}]},
            "sources": [{"path": row["path"], "numbered_source": "\n".join(
                f"{n}: {line}" for n, line in enumerate(row["text"].splitlines(), 1))}
                        for row in rows], "neutral_context": "Solidity 0.8.0."}


def reply():
    return {"decision": "insufficient_evidence", "reason": "Protocol context is missing.",
            "authorization_boundary": "Unknown.", "guard_analysis": "Unknown.",
            "attack_path": "Unknown.", "impact": "Unknown.", "preconditions": [],
            "source_evidence": [{"source_path": "Vault.sol", "start_line": 2,
                                 "end_line": 2, "quote": "    function withdraw() public {}"}]}


@pytest.mark.parametrize("read_line,accepted", [(2, True), (1, False)])
def test_new_reader_is_wired_and_capped_search_does_not_replace_citable_read(
        tmp_path, monkeypatch, read_line, accepted):
    calls = []

    def offline_transport(job, settings, runtime):
        calls.append(job)
        config = settings["screen_local_read"]
        assert Path(config["reader_script"]).name == "judge_source_reader_v2.py"
        reader = FrozenSourceReader(config["catalog"], config["audit"])
        try:
            search = reader.call_tool("search_code", {"query": "withdraw", "max_results": 60})
            assert search["ok"] is True
            assert search["requested_max_results"] == 60
            assert search["effective_max_results"] == 50
            assert reader.call_tool("read_lines", {"path": "Vault.sol", "start_line": read_line,
                                                   "end_line": read_line})["ok"] is True
        finally:
            reader.close()
        response_path = job.with_name(job.name.replace(".codex-job.json", ".codex-reply.json"))
        response_path.write_text(json.dumps({"ok": True, "content": json.dumps(reply())}))

    monkeypatch.setattr(local.transport, "run_job", offline_transport)
    judge = local.LocalReadJudge(sources(), tmp_path / "case", {"max_requests": 1})
    if accepted:
        assert judge("screen", payload()) == reply()
        assert (tmp_path / "case/calls/0001.parsed.json").is_file()
    else:
        with pytest.raises(ValueError, match="never returned by read_lines"):
            judge("screen", payload())
        assert not (tmp_path / "case/calls/0001.parsed.json").exists()
    assert len(calls) == 1
    assert local.transport.__name__ == "judge_codex_transport_v4"


def test_protocol_and_prompt_keep_explicit_limits_and_zero_read_gate():
    protocol = json.loads((local.EXPERIMENT / "evaluation/protocol-screen-local-read-v4.json").read_text())
    assert protocol["protocol_id"] == local.PROTOCOL_ID == "actaint-screen-local-read-v4"
    assert protocol["source_access"]["search_result_limit"]["maximum_returned_matches"] == 50
    assert protocol["source_access"]["reading_limits_per_finding"]["returned_chars"] == 1_000_000
    assert "effective_max_results" in local.PROMPT.read_text()
    assert "at least one successful read_lines" in local.PROMPT.read_text()
