"""Consensus must not alter detector claims or erase real disagreements/errors."""
from copy import deepcopy
import json

import pytest

import judge_matching_consensus_v1 as consensus
from test_judge_binary_screen_v1 import ask, bundle


def make_result(*, lenient_match=True, screen_fails=False):
    original = ask(fail=screen_fails)
    data = bundle()
    data["report_blocks"][0]["text"] += " A second explanation of known withdraw."

    def call(stage, payload):
        if stage == "match_lenient":
            return {"reference_id": "V-1", "decision": "matched" if lenient_match else "not_matched",
                    "reason": "Independent synthetic vote.", "report_evidence": [
                        {"block_id": "B-1", "quote": "A second explanation of known withdraw."}
                    ] if lenient_match else []}
        return original(stage, payload)
    return consensus.binary.evaluate(data, call)


def policy():
    return json.loads(consensus.DEFAULT_POLICY.read_text())


def test_distinct_valid_quotes_finalize_one_gt_without_changing_claims_or_votes():
    original = make_result()
    frozen = deepcopy(original)
    assert original["summary"]["strict_matching_final"] is False
    updated, audit = consensus.apply_consensus(original, policy())
    assert original == frozen
    assert updated["summary"]["strict_matching_final"] is True
    assert updated["summary"]["known_tp"] == 1
    assert updated["summary"]["known_fn"] == 0
    assert updated["summary"]["known_reference_total"] == 1
    assert updated["summary"]["possible_tp"] == 1
    assert updated["summary"]["precision"] is None
    assert updated["findings"] == original["findings"]
    assert updated["raw_matching"] == original["raw_matching"]
    assert audit["resolved_references"][0]["strict"] != audit["resolved_references"][0]["lenient"]
    assert updated["disagreements"][0]["review_status"] == "reviewed"
    assert audit["new_model_calls"] == 0


def test_real_decision_disagreement_is_not_automatically_closed():
    original = make_result(lenient_match=False)
    updated, audit = consensus.apply_consensus(original, policy())
    assert updated == original
    assert not audit["resolved_references"]
    assert updated["summary"]["strict_matching_final"] is False


@pytest.mark.parametrize("corruption", ["quote", "block", "digest"])
def test_corrupt_citations_and_stale_pair_are_not_accepted(corruption):
    original = make_result()
    if corruption == "quote":
        original["references"][0]["report_evidence"][0]["quote"] = "not in report"
    elif corruption == "block":
        original["lenient_references"][0]["report_evidence"][0]["block_id"] = "B-unknown"
    else:
        original["disagreements"][0]["digest"] = "0" * 64
    with pytest.raises(ValueError):
        consensus.apply_consensus(original, policy())


def test_unrelated_screen_failure_stays_pending_while_known_gt_finalizes():
    original = make_result(screen_fails=True)
    updated, _ = consensus.apply_consensus(original, policy())
    assert updated["summary"]["strict_matching_final"] is True
    assert updated["summary"]["screening_complete"] is False
    assert updated["errors"] == original["errors"]
    assert updated["findings"] == original["findings"]
    assert updated["summary"]["possible_tp"] == updated["summary"]["fp"] == 0


def test_policy_cannot_resolve_a_raw_disagreement_by_mislabelling_it():
    original = make_result()
    original["raw_matching"]["lenient"][0].update(decision="not_matched", report_evidence=[])
    updated, audit = consensus.apply_consensus(original, policy())
    assert updated == original
    assert not audit["resolved_references"]


def test_reapplication_is_idempotent_and_requires_explicit_policy():
    original = make_result()
    updated, _ = consensus.apply_consensus(original, policy())
    same, audit = consensus.apply_consensus(updated, policy())
    assert same == updated
    assert not audit["resolved_references"]
    invalid = policy(); invalid["authorized_by"] = "model"
    with pytest.raises(ValueError):
        consensus.apply_consensus(original, invalid)
