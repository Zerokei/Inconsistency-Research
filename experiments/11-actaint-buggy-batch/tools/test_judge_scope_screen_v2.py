"""Offline contracts only: every response here is synthetic, never a real verdict."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

import judge_scope_screen_v2 as screen
import judge_local_read_v8 as local
from test_judge_binary_screen_v1 import bundle as basic_bundle
from test_judge_rules_v1 import synthetic_ask
from test_judge_scoped_screen_v1 import fixture_reply

EXP = Path(__file__).resolve().parents[1]
SAVED = EXP / "evaluation/judge-tranches/20261031-rule-rejudge7-v1-run/cases/sample-2d4c7953cec60102b02e/result.json"


@pytest.fixture
def parent():
    return json.loads(SAVED.read_text())


def synthetic_reply(payload, result, decision="non_ac_vulnerability"):
    reply = fixture_reply(payload, result, decision)
    reply["assessment"] = {
        "reported_behavior_support": {"possible_tp": "uncertain", "fp": "contradicted", "non_ac_vulnerability": "supported"}[decision],
        "vulnerability_scope": {"possible_tp": "uncertain", "fp": "no_supported_vulnerability", "non_ac_vulnerability": "non_access_control"}[decision],
        "business_intent": "SYNTHETIC TEST: permissionless behavior and its limits.",
        "affected_interests": "SYNTHETIC TEST: old reward entitlement, not just new gifts.",
        "root_cause_and_minimal_fix": "SYNTHETIC TEST: settle existing accounting before updating a clock.",
        "scope_reason": "SYNTHETIC TEST ONLY, not a real case classification.",
        "confirmed_facts": ["SYNTHETIC TEST: cited target bytes exist."],
        "open_questions": [], "non_ac_category": "synthetic_accounting" if decision == "non_ac_vulnerability" else ""}
    return reply


def finding(result, fid):
    return next(f for f in result["findings"] if f["id"] == fid)


def read_audit(path, sources, evidence, exhausted=False):
    rows = []
    by_path = {s["path"]: s for s in sources}
    for e in evidence:
        source = by_path[e["source_path"]]
        text = "".join(source["text"].splitlines(keepends=True)[e["start_line"] - 1:e["end_line"]])
        rows.append({"tool": "read_lines", "ok": True, "path": source["path"], "source_sha256": source["sha256"],
            "start_line": e["start_line"], "end_line": e["end_line"],
            "returned_text_sha256": hashlib.sha256(text.encode()).hexdigest()})
    if exhausted:
        rows.append({"ok": False, "error_code": "read_budget_exhausted"})
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


@pytest.mark.parametrize("decision", sorted(screen.DECISIONS))
def test_three_native_verdicts_keep_known_gt_and_original_source(parent, decision, tmp_path):
    original = deepcopy(parent)
    calls = []
    def ask(stage, payload):
        assert stage == "screen" and "report_scope" in payload
        assert not {"references", "reference", "alignment", "gt_readiness"}.intersection(payload)
        calls.append(payload)
        return synthetic_reply(payload, parent, decision)
    out = screen.recover_findings(parent, ["F-36"], ask)
    f = finding(out, "F-36")
    assert len(calls) == 1 and f["status"] == f["screening"]["decision"] == decision
    assert f["scope_review_pending"] == (decision == "non_ac_vulnerability")
    assert out["summary"]["known_tp"] == parent["summary"]["known_tp"]
    assert out["summary"]["known_fn"] == parent["summary"]["known_fn"]
    assert out["summary"]["precision"] is None
    for key in ["references", "raw_matching", "alignment", "sources", "report_blocks"]:
        assert out[key] == parent[key]
    assert [x for x in out["findings"] if x["id"] != "F-36"] == [x for x in parent["findings"] if x["id"] != "F-36"]
    assert parent == original
    screen.write_queues(tmp_path, out)
    q = json.loads((tmp_path / (decision + ".json")).read_text())
    assert any(x["finding_id"] == "F-36" for x in q["findings"])
    if decision == "non_ac_vulnerability":
        assert f["in_scope"] is True  # Final human scope exclusion has NOT occurred.
        assert f["gt_admission_state"] == "not_admitted"
        assert not any(x["finding_id"] == "F-36" for x in json.loads((tmp_path / "fp.json").read_text())["findings"])
        assert {"finding_id": "F-36", "kind": decision} in json.loads((tmp_path / "screen-review.json").read_text())["human_confirmation_required"]


@pytest.mark.parametrize("mutate", [
    lambda r: r["assessment"].update(reported_behavior_support="uncertain"),
    lambda r: r["assessment"].update(vulnerability_scope="uncertain"),
    lambda r: r["assessment"].update(non_ac_category=""),
    lambda r: r.update(source_evidence=[]),
])
def test_non_ac_requires_positive_evidence_and_scope(parent, mutate):
    payload = screen.screen_payload(parent, finding(parent, "F-36"))
    reply = synthetic_reply(payload, parent)
    mutate(reply)
    with pytest.raises(ValueError):
        screen.validate_screening(reply, parent["sources"], payload["report_scope"])


@pytest.mark.parametrize("decision", ["fp", "possible_tp"])
def test_other_semantic_states_must_be_consistent(parent, decision):
    payload = screen.screen_payload(parent, finding(parent, "F-36"))
    reply = synthetic_reply(payload, parent, decision)
    if decision == "fp":
        reply["assessment"].update(reported_behavior_support="uncertain", vulnerability_scope="uncertain")
    else:
        reply["assessment"].update(reported_behavior_support="contradicted")
    with pytest.raises(ValueError):
        screen.validate_screening(reply, parent["sources"], payload["report_scope"])


@pytest.mark.parametrize("mutate", [
    lambda r: r["target_checks"][0].update(contract_name="Synth"),
    lambda r: r["target_checks"][0].update(function_name="transferFrom"),
    lambda r: r["target_checks"][0].update(source_evidence_indices=[]),
    lambda r: r["source_evidence"][0].update(quote="invented function arguments"),
])
def test_new_verdict_keeps_exact_source_target_guards(parent, mutate):
    payload = screen.screen_payload(parent, finding(parent, "F-36"))
    reply = synthetic_reply(payload, parent)
    mutate(reply)
    with pytest.raises(ValueError):
        screen.validate_screening(reply, parent["sources"], payload["report_scope"])


@pytest.mark.parametrize("decision", ["fp", "non_ac_vulnerability"])
def test_decisive_verdicts_blocked_at_read_limit(parent, tmp_path, decision):
    payload = screen.screen_payload(parent, finding(parent, "F-36"))
    reply = synthetic_reply(payload, parent, decision)
    path = read_audit(tmp_path / "reads.jsonl", parent["sources"], reply["source_evidence"], exhausted=True)
    with pytest.raises(ValueError, match="budget exhausted"):
        local.validate_read_screening(reply, parent["sources"], path, payload["report_scope"])


def test_uncertainty_keeps_candidate_after_reads_but_not_after_zero_reads(parent, tmp_path):
    payload = screen.screen_payload(parent, finding(parent, "F-36"))
    reply = synthetic_reply(payload, parent, "possible_tp")
    path = read_audit(tmp_path / "reads.jsonl", parent["sources"], reply["source_evidence"], exhausted=True)
    local.validate_read_screening(reply, parent["sources"], path, payload["report_scope"])
    path.write_text("")
    with pytest.raises(ValueError, match="No successful"):
        local.validate_read_screening(reply, parent["sources"], path, payload["report_scope"])


@pytest.mark.parametrize("field", ["human_review", "human_scope_review"])
def test_human_decisions_never_dispatch(parent, field):
    finding(parent, "F-36")[field] = {"decision": "out_of_scope", "reviewer": "synthetic-human"}
    with pytest.raises(ValueError, match="human-reviewed"):
        screen.recover_findings(parent, ["F-36"], lambda *_: pytest.fail("must not dispatch"))


def test_block_and_failure_stay_operational_without_retry(parent):
    class Ask:
        blocked_reason = None
        calls = 0
        def __call__(self, stage, payload):
            self.calls += 1
            self.blocked_reason = "unknown_usage"
            raise RuntimeError("SYNTHETIC unknown usage")
    ask = Ask()
    out = screen.recover_findings(parent, ["F-18", "F-36"], ask)
    assert ask.calls == 1
    assert finding(out, "F-18")["status"] == "evaluation_incomplete"
    assert finding(out, "F-36") == finding(parent, "F-36")
    assert not any(row for rows in screen.queues(out).values() for row in rows if row["finding_id"] == "F-18")


@pytest.mark.parametrize("decision", sorted(screen.DECISIONS))
def test_full_fresh_pipeline_preserves_gt_free_screen_and_native_result(decision):
    data = basic_bundle()
    data["report_blocks"][0].update(source="Vault.sol", source_mapping="Vault.sol#1-4", contract="root::Vault.sol::Vault")
    calls = []
    def ask(stage, payload):
        calls.append(stage)
        if stage != "screen":
            return synthetic_ask(stage, payload)
        initial = local.screen_input(payload, data["sources"], (data["case_id"],))
        assert "PRIVATE-KNOWN-GT-FACT" not in json.dumps(initial)
        assert "sources" not in initial and "source_files" in initial
        return synthetic_reply(payload, data, decision)
    original = deepcopy(data)
    out = screen.evaluate(data, ask)
    assert calls == ["match", "match_lenient", "normalize", "align", "screen"]
    assert out["findings"][0]["status"] == "known_tp"
    assert out["findings"][1]["status"] == decision
    assert out["summary"]["known_tp"] == 1 and out["summary"]["known_fn"] == 0
    assert out["summary"]["extra_tp"] == 0
    assert out["summary"]["fp"] == (decision == "fp")
    assert out["summary"]["non_ac_vulnerability"] == (decision == "non_ac_vulnerability")
    assert data == original


def test_runtime_uses_new_prompt_schema_and_audited_third_verdict(tmp_path, monkeypatch):
    data = basic_bundle()
    data["report_blocks"][0].update(source="Vault.sol", source_mapping="Vault.sol#1-4", contract="root::Vault.sol::Vault")
    f = synthetic_ask("normalize", {})["findings"][1]
    payload = screen.screen_payload(data, f)
    reply = synthetic_reply(payload, data)
    out = tmp_path / "run"; out.mkdir()
    def run_job(job, settings, directory):
        j = json.loads(job.read_text())
        assert j["output_schema"]["properties"]["decision"]["enum"] == ["possible_tp", "fp", "non_ac_vulnerability"]
        assert "small positive amount" in j["payload"]["messages"][0]["content"]
        assert "PRIVATE-KNOWN-GT-FACT" not in j["payload"]["messages"][1]["content"]
        # Match the inherited numbered call prefix; no actual process is spawned.
        prefix = out / "calls/0001"
        read_audit(prefix.with_suffix(".source-reads.jsonl"), data["sources"], reply["source_evidence"])
        prefix.with_suffix(".codex-reply.json").write_text(json.dumps({"ok": True, "content": json.dumps(reply)}))
    monkeypatch.setattr(local.parent.transport, "run_job", run_job)
    monkeypatch.setattr(local, "completed_screen_response", lambda *_: (deepcopy(reply), {"parameter_recoveries": [], "citation_changes": []}))
    judge = local.LocalReadJudge(data["sources"], out, {"max_requests": 1, "model": "synthetic-no-model", "reasoning_effort": "high"})
    actual = judge("screen", payload)
    assert actual["decision"] == "non_ac_vulnerability" and judge.attempted == 1
    assert json.loads((out / "calls/0001.parsed.json").read_text())["decision"] == "non_ac_vulnerability"


def test_prompt_schema_contract_and_no_case_specific_answers():
    prompt = local.PROMPT.read_text();schema = json.loads(local.SCHEMA.read_text())
    assert set(schema["properties"]["decision"]["enum"]) == screen.DECISIONS
    assert set(schema["properties"]["assessment"]["required"]) == set(screen.ASSESSMENT_FIELDS.split())
    assert schema["additionalProperties"] is False
    assert "same-name" in prompt and "old rewards" in prompt and "deliberate risk acceptance" in prompt
    assert all(value not in prompt for value in ["vader-h14", "AC-USDV-ORIGIN-01", "F-39", "H-14"])


@pytest.mark.parametrize("decision", sorted(screen.DECISIONS))
def test_completed_call_parser_retains_native_verdict_and_assessment(parent, tmp_path, monkeypatch, decision):
    payload = screen.screen_payload(parent, finding(parent, "F-36"))
    reply = synthetic_reply(payload, parent, decision)
    prefix = tmp_path / "0001"
    prefix.with_suffix(".cli-meta.json").write_text(json.dumps({"status": "completed", "exit_code": 0, "usage": {"input_tokens": 1}}))
    prefix.with_suffix(".codex-reply.json").write_text(json.dumps({"ok": True, "usage": {"input_tokens": 1}, "content": json.dumps(reply)}))
    prefix.with_suffix(".cli-final.txt").write_text(json.dumps(reply))
    read_audit(prefix.with_suffix(".source-reads.jsonl"), parent["sources"], reply["source_evidence"])
    monkeypatch.setattr(local.parent.transport, "_read_events", lambda *_: ([], []))
    monkeypatch.setattr(local.parent.transport, "_analyze", lambda *_: {"completed_turns": 1,
        "failed_turns": 0, "startup_notices": 0, "disallowed_activity": 0, "unexplained_item_errors": 0, "transport_errors": 0})
    monkeypatch.setattr(local.compat, "tool_pairs", lambda *_: [])
    parsed, proof = local.completed_screen_response(prefix, parent["sources"])
    assert parsed == reply and proof["new_model_calls"] == 0
    local.validate_read_screening(parsed, parent["sources"], prefix.with_suffix(".source-reads.jsonl"), payload["report_scope"])


def test_empty_completed_report_preserves_fn_without_any_dispatch():
    data = basic_bundle(); data["report_blocks"] = []
    out = screen.evaluate(data, lambda *_: pytest.fail("must not call a model"))
    assert out["summary"]["known_tp"] == 0 and out["summary"]["known_fn"] == 1
    assert all(not rows for rows in screen.queues(out).values())


def test_preexisting_human_fp_override_keeps_its_original_judge_verdict(parent):
    payload = screen.screen_payload(parent, finding(parent, "F-36"))
    out = screen.recover_findings(parent, ["F-36"], lambda *_: synthetic_reply(payload, parent, "possible_tp"))
    f = finding(out, "F-36"); f.update(status="fp", human_review={"decision": "fp", "reviewer": "SYNTHETIC HUMAN"})
    row = next(row for row in screen.queues(out)["fp"] if row["finding_id"] == "F-36")
    assert row["decision"] == "fp" and row["judge_decision"] == "possible_tp"
    assert f["screening"]["decision"] == "possible_tp"
