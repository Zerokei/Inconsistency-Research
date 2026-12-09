"""Real saved failure regressions and synthetic contract/isolated-flow checks.

Explicit evidence bridges in tests are synthetic test data, NOT new model
responses or adjudications of the historical cases. No inference is permitted.
"""
from copy import deepcopy
import json
from pathlib import Path

import pytest

import judge_rules_v1 as rules
import judge_local_read_v6 as local
import judge_matching_consensus_v1 as consensus
from test_judge_binary_screen_v1 import bundle, ask as old_ask, sources

EXP = Path(__file__).resolve().parents[1]
RUN = EXP / "evaluation/judge-tranches/20261031-remaining-all-v1-run/cases"


def saved(sample, number):
    prefix = RUN / sample / "calls" / number
    job = json.loads(prefix.with_suffix(".codex-job.json").read_text())
    response = json.loads(prefix.with_suffix(".codex-reply.json").read_text())
    assert response["ok"] is True
    return json.loads(job["payload"]["messages"][1]["content"]), json.loads(response["content"])


def link(rid="V-1", finding_index=0, match_index=0):
    return {"reference_id": rid, "finding_evidence_index": finding_index,
            "match_evidence_index": match_index,
            "same_root_cause": "SYNTHETIC TEST: both evidence endpoints describe the same missing guard."}


def add_test_bridges(reply):
    out = deepcopy(reply)
    for row in out["findings"]:
        row["evidence_links"] = [link(rid) for rid in row["reference_ids"]]
        row["additional_claims"] = []
    return out


def synthetic_ask(stage, payload):
    reply = old_ask()(stage, payload)
    return add_test_bridges(reply) if stage == "align" else reply


def small_inputs():
    data = bundle()
    extraction = old_ask()("normalize", {})
    matches = [old_ask()("match", {})]
    alignment = add_test_bridges(old_ask()("align", {}))
    return data, extraction, matches, alignment


@pytest.mark.parametrize("sample,count", [
    ("sample-172d6eedd4f989c82a37", 47),
    ("sample-2d4c7953cec60102b02e", 46),
])
def test_original_normalization_accepts_distinct_claims_with_equal_prose(sample, count):
    payload, reply = saved(sample, "0003")
    before = deepcopy(reply)
    with pytest.raises(ValueError, match="Duplicate normalized root cause"):
        rules.legacy.validate_extraction(reply, payload["report_blocks"])
    assert len(rules.validate_extraction(reply, payload["report_blocks"])) == count
    assert reply == before


@pytest.mark.parametrize("sample", [
    "sample-9082a7aebb3f95ea227c",  # EtherCartel
    "sample-dd367c4148f010f66fd1",  # AIRDROPX BORN
    "sample-19d071c0f95b347c1c62",  # Stader H-01
])
def test_real_quote_containment_failures_need_explicit_new_bridges(sample):
    payload, reply = saved(sample, "0004")
    matches = [dict(row, decision="matched") for row in payload["known_matches"]]
    with pytest.raises(ValueError, match="not linked"):
        rules.v6.validate_alignment(reply, payload["findings"], matches, payload["report_blocks"])
    # Legacy outputs cannot silently gain a fabricated bridge in production.
    with pytest.raises(ValueError, match="exact object keys"):
        rules.validate_alignment(reply, payload["findings"], matches, payload["report_blocks"])
    example = add_test_bridges(reply)
    accepted = rules.validate_alignment(example, payload["findings"], matches, payload["report_blocks"])
    assert [r["relation"] for r in accepted] == [r["relation"] for r in reply["findings"]]


def test_openleverage_context_includes_full_admitted_scope_without_changing_old_mixed():
    sample = "sample-ba7de7f5ece2b3211eca"
    old_payload, reply = saved(sample, "0004")
    parent = json.loads((RUN / sample / "result.incomplete.json").read_text())
    before = deepcopy(parent)
    payload = rules.alignment_input(old_payload["findings"], parent["references"],
                                    parent["report_blocks"], parent["reference_context"])
    assert "admin、distributor" in payload["known_matches"][0]["reference"]["description"]
    assert "reference" not in old_payload["known_matches"][0]
    assert reply["findings"][0]["relation"] == "mixed"
    assert before == parent


@pytest.mark.parametrize("corrupt", ["quote", "block", "coverage", "duplicate_id", "exact_duplicate", "duplicate_evidence"])
def test_normalization_preserves_evidence_identity_and_coverage_guards(corrupt):
    data, extraction, _, _ = small_inputs()
    if corrupt == "quote":
        extraction["findings"][0]["evidence"][0]["quote"] = "fabricated quote"
    elif corrupt == "block":
        extraction["findings"][0]["evidence"][0]["block_id"] = "B-other"
    elif corrupt == "coverage":
        extraction["blocks"] = []
    elif corrupt == "duplicate_id":
        extraction["findings"][1]["id"] = "F-1"
    elif corrupt == "exact_duplicate":
        extraction["findings"][1] = dict(deepcopy(extraction["findings"][0]), id="F-2")
    else:
        extraction["findings"][0]["evidence"] *= 2
    with pytest.raises(ValueError):
        rules.validate_extraction(extraction, data["report_blocks"])


@pytest.mark.parametrize("corrupt", ["no_link", "wrong_ref", "finding_index", "match_index", "boolean_index", "reason", "missing_finding", "forged_quote", "unmatched_ref"])
def test_alignment_preserves_integrity_without_substring_similarity(corrupt):
    data, extraction, matches, aligned = small_inputs()
    row = aligned["findings"][0]
    if corrupt == "no_link":
        row["evidence_links"] = []
    elif corrupt == "wrong_ref":
        row["evidence_links"][0]["reference_id"] = "V-missing"
    elif corrupt == "finding_index":
        row["evidence_links"][0]["finding_evidence_index"] = 20
    elif corrupt == "match_index":
        row["evidence_links"][0]["match_evidence_index"] = -1
    elif corrupt == "boolean_index":
        row["evidence_links"][0]["finding_evidence_index"] = True
    elif corrupt == "reason":
        row["evidence_links"][0]["same_root_cause"] = " "
    elif corrupt == "missing_finding":
        aligned["findings"].pop()
    elif corrupt == "forged_quote":
        matches[0]["report_evidence"][0]["quote"] = "fabricated"
    else:
        aligned["findings"][1]["reference_ids"] = ["V-1"]
    with pytest.raises(ValueError):
        rules.validate_alignment(aligned, extraction["findings"], matches, data["report_blocks"])


def test_cross_block_equivalent_claims_are_allowed_but_same_block_alone_is_insufficient():
    data, extraction, matches, aligned = small_inputs()
    data["report_blocks"].append({"id": "B-2", "text": "Different explanation of withdraw missing authorization."})
    matches[0]["report_evidence"] = [{"block_id": "B-2", "quote": data["report_blocks"][1]["text"]}]
    assert rules.validate_alignment(aligned, extraction["findings"], matches, data["report_blocks"])
    aligned["findings"][1].update(relation="known", reference_ids=["V-1"])
    with pytest.raises(ValueError, match="explicit evidence link"):
        rules.validate_alignment(aligned, extraction["findings"], matches, data["report_blocks"])


def test_overlapping_quote_is_not_proof_of_same_root():
    data, extraction, matches, aligned = small_inputs()
    # The matcher quotes the whole block, containing two distinct synthetic claims.
    matches[0]["report_evidence"][0]["quote"] = data["report_blocks"][0]["text"]
    aligned["findings"][1]["reason"] = "Fee setter and withdrawal have independently missing guards."
    assert rules.validate_alignment(aligned, extraction["findings"], matches, data["report_blocks"])[1]["relation"] == "unmatched"


def test_mixed_requires_cited_separately_repairable_residual():
    data, extraction, matches, aligned = small_inputs()
    row = aligned["findings"][0]
    row["relation"] = "mixed"
    with pytest.raises(ValueError, match="separately repairable"):
        rules.validate_alignment(aligned, extraction["findings"], matches, data["report_blocks"])
    extraction["findings"][0]["evidence"].extend(extraction["findings"][1]["evidence"])
    row["additional_claims"] = [{"root_cause": "Separate fee setter guard", "evidence_indices": [1],
                                 "independent_fix_reason": "Protecting withdrawal leaves fee setter public."}]
    rules.validate_alignment(aligned, extraction["findings"], matches, data["report_blocks"])
    row["additional_claims"][0]["evidence_indices"] = [2]
    with pytest.raises(ValueError, match="additional claim evidence index"):
        rules.validate_alignment(aligned, extraction["findings"], matches, data["report_blocks"])


def test_full_flow_matches_old_metrics_and_keeps_gt_out_of_normalize_and_screen():
    data = bundle()
    data["references"][0]["reviewer_notes"] = "PRIVATE-REVIEW-NOTE"
    data["references"][0]["structured_context"] = {"review_status": "PRIVATE-STATUS",
                                                   "deployment": {"chain": "ethereum", "secret": "PRIVATE-NESTED"}}
    calls = []

    def call(stage, payload):
        calls.append(stage)
        serialized = json.dumps(payload)
        assert "PRIVATE-REVIEW-NOTE" not in serialized
        assert "PRIVATE-STATUS" not in serialized and "PRIVATE-NESTED" not in serialized
        if stage in {"normalize", "screen"}:
            assert "PRIVATE-KNOWN-GT-FACT" not in serialized
            assert "known_matches" not in serialized and "same_root_cause" not in serialized
        if stage == "align":
            assert "PRIVATE-KNOWN-GT-FACT" in serialized
            assert payload["known_matches"][0]["reference"]["structured_context"]["deployment"] == {"chain": "ethereum"}
        return synthetic_ask(stage, payload)

    before = deepcopy(data)
    result = rules.evaluate(data, call)
    old = rules.binary.evaluate(data, old_ask())
    assert data == before
    assert result["raw_matching"] == old["raw_matching"]
    assert result["summary"]["known_tp"] == 1 and result["summary"]["known_fn"] == 0
    assert result["summary"]["possible_tp"] == 1 and result["summary"]["extra_tp"] == 0
    assert result["rules_protocol_id"] == rules.PROTOCOL_ID
    assert calls == ["match", "match_lenient", "normalize", "align", "screen"]


@pytest.mark.parametrize("failure_stage", ["match", "normalize", "align", "screen"])
def test_errors_do_not_become_fp_or_automatic_retries(failure_stage):
    calls = []

    def call(stage, payload):
        calls.append(stage)
        if stage == failure_stage:
            raise RuntimeError("synthetic failure")
        return synthetic_ask(stage, payload)

    result = rules.evaluate(bundle(), call)
    assert calls.count(failure_stage) == 1
    assert result["summary"]["fp"] == result["summary"]["possible_tp"] == 0
    assert result["errors"]
    if failure_stage != "match":
        assert result["summary"]["known_tp"] == 1
    else:
        assert result["summary"]["known_fn"] == 0


def test_empty_reports_and_withheld_gt_never_dispatch_extra_stages():
    data = bundle(); data["report_blocks"] = []
    result = rules.evaluate(data, lambda *args: pytest.fail("empty report dispatched inference"))
    assert result["summary"]["known_fn"] == 1
    data = bundle(); data["references"] = []
    data["reference_registry"][0]["status"] = "withheld"
    data["gt_readiness"].update(status="not_ready", accepted=0, withheld=1)
    result = rules.evaluate(data, lambda *args: pytest.fail("withheld GT dispatched inference"))
    assert result["summary"]["known_fn"] is None
    assert result["summary"]["fp"] == 0


def test_source_hash_corruption_is_rejected_before_dispatch():
    data = bundle(); data["sources"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="hash differs"):
        rules.evaluate(data, lambda *args: pytest.fail("bad source dispatched"))


def test_consensus_adapter_accepts_new_result_without_changing_alignment():
    data = bundle(); data["report_blocks"][0]["text"] += " Another withdraw explanation."

    def call(stage, payload):
        reply = synthetic_ask(stage, payload)
        if stage == "match_lenient":
            reply["report_evidence"][0]["quote"] = "Another withdraw explanation."
        return reply

    original = rules.evaluate(data, call)
    result, audit = consensus.apply_consensus(original, json.loads(consensus.DEFAULT_POLICY.read_text()))
    assert result["summary"]["strict_matching_final"] is True
    assert result["alignment"] == original["alignment"]
    assert result["rules_protocol_id"] == rules.PROTOCOL_ID
    assert audit["new_model_calls"] == 0


@pytest.mark.parametrize("stage", ["normalize", "align", "match"])
def test_runtime_uses_new_prompt_and_schema_only_for_changed_stages(tmp_path, monkeypatch, stage):
    def fake_transport(job, settings, runtime):
        value = json.loads(job.read_text())
        prompt = value["payload"]["messages"][0]["content"]
        if stage in local.RULE_PROMPTS:
            assert prompt == local.RULE_PROMPTS[stage].read_text()
            assert value["output_schema"] == json.loads(local.RULE_SCHEMAS[stage].read_text())
        else:
            assert prompt == (local.parent.BASELINE / "evaluation/prompts/match-strict-v3.txt").read_text()
        job.with_name(job.name.replace(".codex-job.json", ".codex-reply.json")).write_text(
            json.dumps({"ok": True, "content": "{}"}))

    monkeypatch.setattr(local.parent.transport, "run_job", fake_transport)
    judge = local.LocalReadJudge(sources(), tmp_path, {"max_requests": 1})
    assert judge(stage, {}) == {}
    assert judge.attempted == 1
    with pytest.raises(ValueError, match="budget exhausted"):
        judge(stage, {})


def test_new_screen_route_keeps_actual_read_requirement(tmp_path):
    from test_judge_binary_screen_v1 import reply
    audit = tmp_path / "audit.jsonl"; audit.write_text("")
    with pytest.raises(ValueError, match="No successful read_lines"):
        local.validate_read_screening(reply(), sources(), audit)


def test_prepared_entry_records_new_contract_and_keeps_source_only_reading(tmp_path, monkeypatch):
    import llm_judge_v9
    from judge_source_reader_v2 import FrozenSourceReader
    from test_judge_binary_screen_v1 import reply

    prepared = tmp_path / "prepared"; prepared.mkdir()
    (prepared / "prepared.json").write_text("{}")
    data = bundle()
    data["report_blocks"][0]["text"] += " Another withdraw explanation."
    monkeypatch.setattr(llm_judge_v9, "verify_prepared", lambda path: deepcopy(data))
    observed = []

    def fake_transport(job, settings, runtime):
        stem = job.name.replace(".codex-job.json", "")
        stage = json.loads(job.with_name(stem + ".stage.json").read_text())["stage"]
        value = json.loads(job.read_text())
        payload = json.loads(value["payload"]["messages"][1]["content"])
        observed.append(stage)
        if stage == "screen":
            assert set(payload) == {"finding", "source_files", "neutral_context", "source_access"}
            assert "PRIVATE-KNOWN-GT-FACT" not in json.dumps(payload)
            config = settings["screen_local_read"]
            reader = FrozenSourceReader(config["catalog"], config["audit"])
            try:
                assert reader.call_tool("read_lines", {"path": "Vault.sol", "start_line": 3, "end_line": 3})["ok"]
            finally:
                reader.close()
            response = reply()
        else:
            response = synthetic_ask(stage, payload)
            if stage == "match_lenient":
                response["report_evidence"][0]["quote"] = "Another withdraw explanation."
        job.with_name(stem + ".codex-reply.json").write_text(
            json.dumps({"ok": True, "content": json.dumps(response)}))

    monkeypatch.setattr(local.parent.transport, "run_job", fake_transport)
    output = tmp_path / "new-run"
    local.run_prepared(prepared, output, {"max_requests": 5, "model": "synthetic-no-model", "reasoning_effort": "high"})
    result = json.loads((output / "result.json").read_text())
    manifest = json.loads((output / "manifest.json").read_text())
    assert observed == ["match", "match_lenient", "normalize", "align", "screen"]
    assert manifest["rules_protocol_id"] == result["rules_protocol_id"] == rules.PROTOCOL_ID
    assert result["summary"]["strict_matching_final"] is True
    assert result["summary"]["possible_tp"] == 1
    assert result["execution"]["case_tool_calls"] == 1
    assert (output / "effective-rules/align.json").read_bytes() == local.RULE_SCHEMAS["align"].read_bytes()
    assert json.loads((output / "possible_tp.json").read_text())
