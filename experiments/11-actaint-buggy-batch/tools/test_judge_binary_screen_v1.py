"""Binary verdict/counting invariants; all model responses are synthetic."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

import judge_binary_screen_v1 as binary
import judge_local_read_v5 as local
from judge_source_reader_v2 import FrozenSourceReader


def sources():
    text = "contract Vault {\n    function withdraw() public {}\n    function setFee() public {}\n}\n"
    return [{"path": "Vault.sol", "text": text, "sha256": hashlib.sha256(text.encode()).hexdigest()}]


def bundle():
    return {"case_id": "case-neutral", "detector_run_id": "run-neutral", "sources": sources(),
            "report_blocks": [{"id": "B-1", "text": "Known withdraw claim. Extra fee claim."}],
            "references": [{"id": "V-1", "description": "PRIVATE-KNOWN-GT-FACT"}],
            "reference_registry": [{"reference_id": "V-1", "status": "accepted", "review_status": "source_checked"}],
            "gt_readiness": {"status": "ready", "total": 1, "accepted": 1, "withheld": 0,
                             "accepted_review_statuses": ["source_checked"]},
            "neutral_context": "Solidity 0.8.20", "calibration": {"version": "empty", "examples": []}}


def reply(decision="possible_tp"):
    return {"decision": decision, "reason": "Synthetic source review.",
            "authorization_boundary": "Expected authorized fee setter.",
            "guard_analysis": "Synthetic guard analysis.", "attack_path": "Synthetic reported path.",
            "impact": "Synthetic material impact or unknown context.", "preconditions": [],
            "source_evidence": [{"source_path": "Vault.sol", "start_line": 3, "end_line": 3,
                                 "quote": "    function setFee() public {}"}]}


def ask(decision="possible_tp", fail=False):
    def call(stage, payload):
        if stage in {"match", "match_lenient"}:
            return {"reference_id": "V-1", "decision": "matched", "reason": "Same known claim.",
                    "report_evidence": [{"block_id": "B-1", "quote": "Known withdraw claim."}]}
        if stage == "normalize":
            return {"findings": [
                {"id": "F-1", "summary": "Known withdraw", "root_cause": "Withdraw authorization gap.",
                 "in_scope": True, "evidence": [{"block_id": "B-1", "quote": "Known withdraw claim."}]},
                {"id": "F-2", "summary": "Extra fee", "root_cause": "Fee authorization gap.",
                 "in_scope": True, "evidence": [{"block_id": "B-1", "quote": "Extra fee claim."}]}],
                    "blocks": [{"block_id": "B-1", "finding_ids": ["F-1", "F-2"], "reason": "Two claims."}]}
        if stage == "align":
            return {"findings": [
                {"finding_id": "F-1", "relation": "known", "reference_ids": ["V-1"], "reason": "Known claim."},
                {"finding_id": "F-2", "relation": "unmatched", "reference_ids": [], "reason": "Distinct root."}]}
        assert stage == "screen"
        assert set(payload) == {"finding", "sources", "neutral_context"}
        assert "PRIVATE-KNOWN-GT-FACT" not in json.dumps(payload)
        if fail:
            raise RuntimeError("Synthetic source host failure")
        return reply(decision)
    return call


@pytest.mark.parametrize("decision", ["possible_tp", "fp"])
def test_live_core_uses_two_decisions_without_changing_known_metrics(decision):
    result = binary.evaluate(bundle(), ask(decision))
    assert result["findings"][1]["screening"]["decision"] == decision
    assert result["findings"][1]["status"] == decision
    assert result["summary"]["known_tp"] == 1
    assert result["summary"]["known_fn"] == 0
    assert result["summary"]["known_recall"] == 1
    assert result["summary"]["extra_tp"] == 0
    assert result["summary"]["fp"] == (decision == "fp")
    assert result["summary"]["possible_tp"] == (decision == "possible_tp")
    assert result["summary"]["precision"] == (0.5 if decision == "fp" else None)
    assert set(binary.queues(result)) == {"possible_tp", "fp"}
    assert sum(map(len, binary.queues(result).values())) == 1


@pytest.mark.parametrize("old,expected", list(binary.LEGACY_DECISIONS.items()))
def test_legacy_projection_is_immutable_and_does_not_rejudge_missing_evidence(old, expected):
    parent = binary.v9.evaluate(bundle(), ask(old))
    original = deepcopy(parent)
    projected = binary.project_result(parent)
    assert parent == original
    assert projected["matching_metrics"] == original["matching_metrics"]
    assert projected["references"] == original["references"]
    assert projected["summary"]["extra_tp"] == 0
    assert projected["findings"][1]["screening"]["decision"] == expected


@pytest.mark.parametrize("decision", list(binary.LEGACY_DECISIONS) + ["tp", "unknown"])
def test_new_schema_rejects_legacy_or_final_positive_decisions(decision):
    with pytest.raises(ValueError, match="possible_tp or fp"):
        binary.validate_screening(reply(decision), sources())


def test_fp_needs_real_source_evidence_while_uncertainty_can_retain_no_quote():
    finding = reply("fp"); finding["source_evidence"] = []
    with pytest.raises(ValueError, match="FP needs source evidence"):
        binary.validate_screening(finding, sources())
    finding["decision"] = "possible_tp"
    binary.validate_screening(finding, sources())
    finding["source_evidence"] = reply()["source_evidence"]
    finding["source_evidence"][0]["quote"] = "nonexistent owner check"
    with pytest.raises(ValueError, match="does not occur"):
        binary.validate_screening(finding, sources())


def test_failure_and_invalid_response_never_become_fp_or_possible_tp():
    for callback in (ask(fail=True), ask("unsupported-decision")):
        result = binary.evaluate(bundle(), callback)
        assert result["summary"]["fp"] == result["summary"]["possible_tp"] == 0
        assert result["summary"]["operational_incomplete_count"] == 1
        assert result["summary"]["precision"] is None
        assert all(not rows for rows in binary.queues(result).values())


def test_human_confirmation_and_override_are_explicit_and_do_not_expand_recall_denominator():
    for initial, final in [("possible_tp", "tp"), ("possible_tp", "fp"), ("fp", "tp")]:
        result = binary.evaluate(bundle(), ask(initial))
        review = {"review_type": "human", "reviewer": "synthetic-human", "case_id": result["case_id"],
                  "decisions": [{"finding_id": "F-2", "decision": final, "reason": "Explicit synthetic decision."}]}
        original = deepcopy(result)
        updated = binary.apply_reviews(result, review)
        assert original == result
        assert updated["summary"]["extra_tp"] == (final == "tp")
        assert updated["summary"]["fp"] == (final == "fp")
        assert updated["summary"]["possible_tp"] == 0
        assert updated["summary"]["known_reference_total"] == 1
        assert updated["summary"]["known_recall"] == 1
        assert updated["summary"]["precision"] == (1 if final == "tp" else 0.5)
        if final == "fp":
            queue = binary.queues(updated)["fp"]
            assert queue[0]["reason"] == "Explicit synthetic decision."
            assert queue[0]["judge_reason"] == "Synthetic source review."
        review["review_type"] = "model"
        with pytest.raises(ValueError, match="human"):
            binary.apply_reviews(result, review)


def test_known_gt_and_wrong_case_cannot_be_relabelled_as_extra():
    result = binary.evaluate(bundle(), ask())
    review = {"review_type": "human", "reviewer": "synthetic-human", "case_id": "wrong-case",
              "decisions": [{"finding_id": "F-1", "decision": "fp", "reason": "Synthetic."}]}
    with pytest.raises(ValueError, match="same case"):
        binary.apply_reviews(result, review)
    review["case_id"] = result["case_id"]
    with pytest.raises(ValueError, match="screened extra"):
        binary.apply_reviews(result, review)


def test_empty_reports_and_withheld_gt_never_create_false_positives():
    value = bundle(); value["report_blocks"] = []
    result = binary.evaluate(value, lambda *args: pytest.fail("Empty report called a model"))
    assert result["summary"]["known_fn"] == 1
    assert result["summary"]["possible_tp"] == result["summary"]["fp"] == 0
    assert result["summary"]["precision"] is None
    value = bundle(); value["references"] = []
    value["reference_registry"][0].update(status="withheld", review_status="insufficient_evidence")
    value["gt_readiness"].update(status="not_ready", accepted=0, withheld=1)
    result = binary.evaluate(value, lambda *args: pytest.fail("Withheld GT called a model"))
    assert result["summary"]["possible_tp"] == result["summary"]["fp"] == 0
    assert result["summary"]["precision"] is None


def screen_payload():
    rows = sources()
    return {"finding": {"id": "F-2", "summary": "Fee claim", "root_cause": "Missing guard",
                        "in_scope": True, "evidence": [{"block_id": "B-1", "quote": "Fee claim"}]},
            "sources": [{"path": r["path"], "numbered_source": "\n".join(
                f"{n}: {line}" for n, line in enumerate(r["text"].splitlines(), 1))} for r in rows],
            "neutral_context": "Solidity 0.8.20"}


@pytest.mark.parametrize("decision", ["possible_tp", "fp"])
def test_transport_uses_binary_schema_and_real_local_reads_only(tmp_path, monkeypatch, decision):
    def fake_transport(job, settings, runtime):
        data = json.loads(job.read_text())
        assert data["output_schema"]["properties"]["decision"]["enum"] == ["possible_tp", "fp"]
        text = data["payload"]["messages"][1]["content"]
        assert "function setFee" not in text
        assert "source_files" in text
        config = settings["screen_local_read"]
        reader = FrozenSourceReader(config["catalog"], config["audit"])
        try:
            assert reader.call_tool("read_lines", {"path": "Vault.sol", "start_line": 3, "end_line": 3})["ok"]
        finally:
            reader.close()
        job.with_name(job.name.replace(".codex-job.json", ".codex-reply.json")).write_text(
            json.dumps({"ok": True, "content": json.dumps(reply(decision))}))
    monkeypatch.setattr(local.parent.transport, "run_job", fake_transport)
    judge = local.LocalReadJudge(sources(), tmp_path / "case", {"max_requests": 1})
    assert judge("screen", screen_payload())["decision"] == decision
    assert judge.attempted == 1


def audit(path, *, budget=False, line=3):
    row = {"tool": "read_lines", "ok": True, "path": "Vault.sol", "start_line": line, "end_line": line,
           "source_sha256": sources()[0]["sha256"],
           "returned_text_sha256": hashlib.sha256(sources()[0]["text"].splitlines(keepends=True)[line-1].encode()).hexdigest()}
    rows = [row]
    if budget:
        rows.append({"tool": "read_lines", "ok": False, "error_code": "tool_budget_exhausted"})
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_read_budget_and_unread_quotes_cannot_produce_fp(tmp_path):
    path = tmp_path / "audit.jsonl"; audit(path, budget=True)
    with pytest.raises(ValueError, match="budget exhausted"):
        local.validate_read_screening(reply("fp"), sources(), path)
    assert local.validate_read_screening(reply(), sources(), path)["decision"] == "possible_tp"
    audit(path, line=2)
    with pytest.raises(ValueError, match="never returned"):
        local.validate_read_screening(reply("fp"), sources(), path)
    path.write_text("")
    with pytest.raises(ValueError, match="No successful read_lines"):
        local.validate_read_screening(reply(), sources(), path)


def test_failed_attribution_does_not_retain_a_legacy_verdict():
    parent = binary.v9.evaluate(bundle(), ask("supported_serious"))
    parent["findings"][1]["status"] = "evaluation_incomplete"
    result = binary.project_result(parent)
    assert "screening" not in result["findings"][1]
    assert result["summary"]["possible_tp"] == result["summary"]["fp"] == 0
    assert result["summary"]["status"] == "evaluation_incomplete"


def test_protocol_is_binary_and_keeps_parent_access_limits():
    policy = json.loads(local.PROTOCOL.read_text())
    assert policy["outcomes"] == ["possible_tp", "fp"]
    assert policy["source_access"]["reading_limits_per_finding"] == {
        "tool_calls": 128, "returned_chars": 1_000_000, "lines_per_read": 300}
    assert policy["entrypoint"]["batch_continuation_authorized"] is False
    assert "insufficient_evidence" not in local.PROMPT.read_text()


def test_real_pilot_projection_uses_pinned_complete_results_and_preserves_all_parents(tmp_path):
    index = binary.EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v7-sol/effective-stage-map.live.json"
    before = binary.digest(index)
    summary = binary.project_pilot(index, tmp_path / "binary")
    assert before == binary.digest(index)
    assert summary["model_calls"] == 0
    assert summary["completed_cases"] == 7
    assert len(summary["unstarted_or_incomplete_cases"]) == 3
    assert (summary["known_tp"], summary["known_fn"]) == (2, 5)
    assert (summary["possible_tp"], summary["fp"], summary["extra_tp"]) == (5, 4, 0)
    assert summary["precision"] is None
    for decision in ("possible_tp", "fp"):
        data = json.loads((tmp_path / "binary" / f"{decision}.json").read_text())
        assert all(row["decision"] == decision for row in data["findings"])
    changed = json.loads(index.read_text())
    changed["effective_cases"][0]["result_ref"]["sha256"] = "0" * 64
    bad_index = tmp_path / "bad-index.json"; bad_index.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="identity changed"):
        binary.project_pilot(bad_index, tmp_path / "bad-output")
    assert not (tmp_path / "bad-output").exists()
