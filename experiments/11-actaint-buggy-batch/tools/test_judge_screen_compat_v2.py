from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path

import pytest

import judge_screen_compat_v2 as compat
import judge_screen_finding_recovery_v2 as recovery
import judge_effective_review_v2 as review
from llm_judge_v9 import verify_prepared
from test_judge_offline_source_recovery_v1 import fixture

EXP = Path(__file__).resolve().parents[1]
RUN = EXP / "evaluation/judge-tranches/20261031-remaining-all-v1-run"
PARENT = EXP / "results/20261031-matching-consensus-v1"
HPAY = "sample-94a3af0f3d62468bcaba"
HOLO = "sample-0d3e01406192306dbc8e"


@lru_cache
def case(sid):
    bundle = verify_prepared(EXP / "evaluation/judge-tranches/20261031-remaining-all-v1-prepared/inputs" / sid)
    result = compat.read(RUN / "cases" / sid / "result.incomplete.json")
    return bundle, result


def prefix(sid, fid):
    bundle, result = case(sid)
    finding = next(f for f in result["findings"] if f["id"] == fid)
    return recovery.find_call(RUN / "cases" / sid / "calls", finding, bundle["sources"])


@pytest.mark.parametrize("sid,fid,expected", [
    (HPAY, "F-5", "possible_tp"), (HPAY, "F-2", "possible_tp"),
    (HOLO, "F-6", "possible_tp"), (HOLO, "F-7", "fp"), (HOLO, "F-8", "possible_tp"),
    (HOLO, "F-9", "fp"), (HOLO, "F-22", "possible_tp"), (HOLO, "F-35", "possible_tp")])
def test_actual_completed_answers_recover_without_model_calls(sid, fid, expected, monkeypatch):
    monkeypatch.setattr(compat.local.parent.transport, "run_job",
                        lambda *a, **kw: pytest.fail("Offline recovery attempted a model call"))
    bundle, _ = case(sid)
    p = prefix(sid, fid)
    original = compat.read(p.with_suffix(".cli-final.txt"))
    fixed, proof = compat.checked_call(p, bundle["sources"])
    assert fixed["decision"] == original["decision"] == expected
    assert proof["new_model_calls"] == 0
    assert compat.read(p.with_suffix(".cli-final.txt")) == original
    assert {k: v for k, v in fixed.items() if k != "source_evidence"} == {
        k: v for k, v in original.items() if k != "source_evidence"}


@pytest.mark.parametrize("sid,fid", [(HPAY, "F-2"), (HOLO, "F-35")])
def test_new_cases_are_rejected_without_new_compatibility(sid, fid):
    with pytest.raises(ValueError):
        compat.checked_call(prefix(sid, fid), case(sid)[0]["sources"], allow_new_compat=False)


def search_fixture():
    p = prefix(HPAY, "F-2")
    events, _ = compat.local.parent.transport._read_events(p.with_suffix(".cli-events.jsonl"))
    audit = compat.local.parent.read_audit(p.with_suffix(".source-reads.jsonl"))
    return events, audit, case(HPAY)[0]["sources"]


@pytest.mark.parametrize("mutation", ["no_equivalent", "wrong_query", "regex", "wrong_scope", "quota", "host_error", "unbound_audit"])
def test_search_compatibility_never_hides_other_failures(mutation):
    events, audit, sources = search_fixture()
    finals = [e["item"] for e in events if e.get("type") == "item.completed"
              and e.get("item", {}).get("type") == "mcp_tool_call"]
    fail_index = next(i for i, item in enumerate(finals) if item["status"] == "failed")
    failed = finals[fail_index]
    if mutation == "no_equivalent":
        for item, row in zip(finals, audit, strict=True):
            if item["status"] == "completed" and item["arguments"].get("query") == "contract ":
                item["arguments"]["query"] = row["arguments"]["query"] = "other"
    elif mutation in {"wrong_query", "regex", "wrong_scope"}:
        field, value = {"wrong_query": ("query", "modifier "), "regex": ("query", "contract.*"),
                        "wrong_scope": ("path", "Unregistered.sol")}[mutation]
        failed["arguments"][field] = audit[fail_index]["arguments"][field] = value
    elif mutation == "quota":
        audit[fail_index]["error_code"] = "tool_budget_exhausted"
    elif mutation == "host_error":
        failed["error"] = {"message": "host unavailable"}
    else:
        audit[fail_index]["arguments"]["query"] = "tampered"
    with pytest.raises(ValueError):
        compat.recover_search_mode(events, audit, sources)


def test_end_line_recovery_preserves_quote_and_requires_real_read(tmp_path):
    value, sources, audit = fixture(tmp_path)
    value["source_evidence"][0]["end_line"] = 2
    old = deepcopy(value)
    fixed, changes = compat.canonical_citations(value, sources, audit, allow_missing_end_line=True)
    assert value == old and fixed["source_evidence"][0]["end_line"] == 3
    assert "same_start_exact_full_quote_end_plus_one" in changes[0]["rules"]
    assert fixed["decision"] == old["decision"]


@pytest.mark.parametrize("mutation", ["unread", "wrong_text", "shift_start", "two_missing_lines", "source_hash"])
def test_quote_repairs_cannot_create_evidence(tmp_path, mutation):
    value, sources, audit = fixture(tmp_path, read_hi=2 if mutation == "unread" else 3)
    value["source_evidence"][0]["end_line"] = 2
    if mutation == "wrong_text": value["source_evidence"][0]["quote"] += "invented"
    elif mutation == "shift_start": value["source_evidence"][0]["start_line"] = 1
    elif mutation == "two_missing_lines": value["source_evidence"][0]["quote"] += "}\n"
    elif mutation == "source_hash": sources[0]["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        compat.canonical_citations(value, sources, audit, allow_missing_end_line=True)


def recovered_hpay(fid="F-5"):
    bundle, old = case(HPAY)
    answer, _ = compat.checked_call(prefix(HPAY, fid), bundle["sources"])
    return recovery.apply_findings(old, {fid: answer}, {fid: "proof.json"})


def test_partial_finding_recovery_does_not_require_whole_case_success():
    _, old = case(HPAY)
    before = deepcopy(old)
    new = recovered_hpay()
    assert old == before and new["summary"]["operational_incomplete_count"] == 1
    assert [e["finding_id"] for e in new["errors"]] == ["F-2"]
    assert next(f for f in new["findings"] if f["id"] == "F-2")["status"] == "evaluation_incomplete"
    assert new["summary"]["extra_tp"] == 0 and new["execution"] == old["execution"]


def test_cannot_overwrite_successful_or_human_reviewed_finding():
    _, old = case(HPAY)
    reply, _ = compat.checked_call(prefix(HPAY, "F-5"), case(HPAY)[0]["sources"])
    modified = deepcopy(old)
    next(f for f in modified["findings"] if f["id"] == "F-5")["human_review"] = {"decision": "fp"}
    with pytest.raises(ValueError): recovery.apply_findings(modified, {"F-5": reply}, {"F-5": "proof"})
    with pytest.raises(ValueError): recovery.apply_findings(old, {"F-1": reply}, {"F-1": "proof"})


def test_view_composition_preserves_other_cases_and_prevents_stale_overwrite(tmp_path):
    projected = tmp_path / "result.json"
    review.write(projected, recovered_hpay())
    parent_result = RUN / "cases" / HPAY / "result.incomplete.json"
    change = {HPAY: {"result_path": str(projected), "expected_parent_sha256": compat.sha(parent_result)}}
    output = tmp_path / "view"
    review.compose(PARENT, change, output, protocol=compat.PROTOCOL_ID, provenance={}, new_usage={"cli_tasks_started": 0})
    review.verify(output)
    before = compat.read(PARENT / "human-review.json")["cases"]
    after = compat.read(output / "human-review.json")["cases"]
    assert [r for r in before if r["sample_id"] != HPAY] == [r for r in after if r["sample_id"] != HPAY]
    assert compat.sha(PARENT / "reference-metrics.json") == compat.sha(output / "reference-metrics.json")
    with pytest.raises(ValueError, match="changed since preparation"):
        review.compose(output, change, tmp_path / "stale", protocol="test", provenance={}, new_usage={})


def test_later_seven_case_result_does_not_overwrite_finding_recovery(tmp_path):
    first_result = tmp_path / "recovered.json"
    review.write(first_result, recovered_hpay())
    first_view = tmp_path / "first"
    review.compose(PARENT, {HPAY: {"result_path": str(first_result), "expected_parent_sha256": compat.sha(
        RUN / "cases" / HPAY / "result.incomplete.json")}}, first_view,
        protocol="partial", provenance={}, new_usage={})
    sid = "sample-ba7de7f5ece2b3211eca"
    old_entry = next(r for r in compat.read(PARENT / "human-review.json")["cases"] if r["sample_id"] == sid)
    new_result = EXP / "evaluation/judge-tranches/20261031-rule-rejudge7-v1-run/cases" / sid / "result.json"
    second_view = tmp_path / "second"
    review.compose(first_view, {sid: {"result_path": str(new_result),
                   "expected_parent_sha256": compat.sha(old_entry["result_path"])}}, second_view,
                   protocol="seven", provenance={}, new_usage={})
    before = next(r for r in compat.read(first_view / "human-review.json")["cases"] if r["sample_id"] == HPAY)
    after = next(r for r in compat.read(second_view / "human-review.json")["cases"] if r["sample_id"] == HPAY)
    assert before == after and compat.read(after["result_path"])["summary"]["operational_incomplete_count"] == 1
    assert all(r["sample_id"] != sid for r in compat.read(second_view / "human-review.json")["cases"])


def test_view_rejects_invented_human_review(tmp_path):
    result = recovered_hpay()
    result["findings"][0]["human_review"] = {"decision": "fp", "reviewer": "user"}
    path = tmp_path / "bad.json"; review.write(path, result)
    with pytest.raises(ValueError, match="human decisions changed"):
        review.compose(PARENT, {HPAY: {"result_path": str(path), "expected_parent_sha256": compat.sha(
            RUN / "cases" / HPAY / "result.incomplete.json")}}, tmp_path / "bad-view",
            protocol="bad", provenance={}, new_usage={})
