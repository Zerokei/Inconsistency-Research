"""Literal, already-read quotations only; no semantic or model-call changes."""
from copy import deepcopy
import json

import pytest

import judge_citation_newline_v1 as compat
from test_judge_binary_screen_v1 import sources, reply, audit, screen_payload


@pytest.mark.parametrize("decision", ["possible_tp", "fp"])
def test_only_trailing_terminator_changes_and_original_reply_is_immutable(tmp_path, decision):
    path = tmp_path / "audit.jsonl"; audit(path)
    value = reply(decision)
    value["source_evidence"][0]["quote"] += "\n"
    original = deepcopy(value)
    fixed, changes = compat.normalize(value, sources(), path)
    assert value == original
    assert fixed == reply(decision)
    assert len(changes) == 1 and changes[0]["start_line"] == changes[0]["end_line"] == 3


@pytest.mark.parametrize("quote", ["invented privileged call\n", "function setFee() public { … }\n",
                                  "    function setFee() public {} \n"])
def test_fabrication_ellipsis_and_whitespace_changes_are_not_repaired(tmp_path, quote):
    path = tmp_path / "audit.jsonl"; audit(path)
    value = reply(); value["source_evidence"][0]["quote"] = quote
    with pytest.raises(ValueError, match="not an exact"):
        compat.normalize(value, sources(), path)


def test_unread_source_and_reading_exhaustion_still_reject_fp(tmp_path):
    path = tmp_path / "audit.jsonl"
    value = reply("fp"); value["source_evidence"][0]["quote"] += "\n"
    audit(path, line=2)
    with pytest.raises(ValueError, match="never returned"):
        compat.normalize(value, sources(), path)
    audit(path, budget=True)
    with pytest.raises(ValueError, match="budget exhausted"):
        compat.normalize(value, sources(), path)


def test_valid_reply_is_not_rewritten(tmp_path):
    path = tmp_path / "audit.jsonl"; audit(path)
    value = reply()
    fixed, changes = compat.normalize(value, sources(), path)
    assert fixed is value and changes == []


def test_live_adapter_uses_one_transport_call_and_retains_raw_newline(tmp_path, monkeypatch):
    attempts = []
    def fake_transport(job, settings, runtime):
        attempts.append(job)
        from judge_source_reader_v2 import FrozenSourceReader
        config = settings["screen_local_read"]
        reader = FrozenSourceReader(config["catalog"], config["audit"])
        reader.call_tool("read_lines", {"path": "Vault.sol", "start_line": 3, "end_line": 3})
        reader.close()
        raw = reply(); raw["source_evidence"][0]["quote"] += "\n"
        job.with_name("0001.codex-reply.json").write_text(json.dumps({"ok": True, "content": json.dumps(raw)}))
        job.with_name("0001.cli-meta.json").write_text(json.dumps({"status": "completed"}))
    monkeypatch.setattr(compat.parent.parent.transport, "run_job", fake_transport)
    judge = compat.LocalReadJudge(sources(), tmp_path / "case", {"max_requests": 1})
    result = judge("screen", screen_payload())
    assert len(attempts) == judge.attempted == 1
    assert result == reply()
    calls = tmp_path / "case/calls"
    raw = json.loads(json.loads((calls / "0001.codex-reply.json").read_text())["content"])
    assert raw["source_evidence"][0]["quote"].endswith("\n")
    assert json.loads((calls / "0001.citation-format-recovery.json").read_text())["new_model_calls"] == 0
