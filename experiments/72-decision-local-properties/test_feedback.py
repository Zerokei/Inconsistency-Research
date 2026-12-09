from feedback import apply_feedback, reconcile_feedback


def task(**overrides):
    value = {
        "family": "prefix",
        "source": ["if (empty) {", "    payload = data;", "}"],
        "start_line": 40,
        "choices": ["data", "signature hash", "evidence insufficient"],
        "anchors": {"data": [2], "signature hash": [3]},
        "property": "prefix_source",
        "branch": "empty_signature",
        "fact_id": "local-fact-1",
    }
    value.update(overrides)
    return value


def response(fact="data", line="L2"):
    answers = [{"name": "fact", "type": "choice", "choice": fact}]
    if line is not None:
        answers.append({"name": "line", "type": "choice", "choice": line})
    return {"model": "gpt-6-luna", "answers": answers}


def test_records_supported_answer_without_mutating_task():
    item = task()
    original = dict(item)
    result = apply_feedback(item, response(), {"prefix"})
    assert result["status"] == "confirmed"
    assert result["reason"] == "choice_and_source_anchor_match"
    assert result["authority"] == "local_fact_record_only"
    assert result["absolute_line"] == 41
    assert result["source_text"] == "    payload = data;"
    assert item == original


def test_disabled_family_records_status_without_accepting_response():
    result = apply_feedback(task(), response(), set())
    assert (result["status"], result["reason"]) == ("disabled", "family_not_enabled")
    assert result["selected_choice"] is None


def test_unavailable_refusal_unknown_and_illegal_response_are_distinct():
    assert apply_feedback(task(), None, {"prefix"})["reason"] == "service_unavailable"

    refusal = {"model": "gpt-6-luna", "answers": [{"name": "fact", "type": "refusal"}]}
    assert apply_feedback(task(), refusal, {"prefix"})["reason"] == "model_refusal"

    unknown = apply_feedback(task(), response("evidence insufficient", None), {"prefix"})
    assert (unknown["status"], unknown["reason"]) == ("uncertain", "model_could_not_determine_fact")

    illegal = apply_feedback(task(), response("invented source", "L2"), {"prefix"})
    assert (illegal["status"], illegal["reason"]) == ("degraded", "choice_outside_candidates")


def test_model_observation_without_static_anchor_is_not_authoritative():
    result = apply_feedback(task(anchors={"signature hash": [3]}), response(), {"prefix"})
    assert (result["status"], result["reason"]) == ("uncertain", "no_static_anchor_observation_only")
    assert result["authority"] == "none"
    assert result["absolute_line"] == 41


def test_evidence_must_be_inside_slice_and_match_the_selected_option():
    out_of_slice = apply_feedback(task(), response("data", "L4"), {"prefix"})
    assert out_of_slice["reason"] == "line_outside_source_slice"

    wrong_anchor = apply_feedback(task(), response("signature hash", "L2"), {"prefix"})
    assert wrong_anchor["reason"] == "line_not_anchored_to_selected_choice"
    assert wrong_anchor["status"] == "degraded"


def test_conflict_reconciliation_preserves_both_observations():
    left = apply_feedback(task(), response("data", "L2"), {"prefix"})
    right = apply_feedback(task(), response("signature hash", "L3"), {"prefix"})
    result = reconcile_feedback(left, right)
    assert result["status"] == "conflict"
    assert result["reason"] == "confirmed_answers_disagree"
    assert result["records"] == [left, right]


def test_reconciliation_rejects_different_fact_keys_and_does_not_promote_unknown():
    left = apply_feedback(task(), response("data", "L2"), {"prefix"})
    other_fact = apply_feedback(task(fact_id="local-fact-2"), response("data", "L2"), {"prefix"})
    assert reconcile_feedback(left, other_fact)["reason"] == "incompatible_fact_keys"

    unknown = apply_feedback(task(), response("evidence insufficient", None), {"prefix"})
    result = reconcile_feedback(unknown, unknown)
    assert result["status"] == "uncertain"
    assert result["reason"] == "both_confirmations_required"


def test_reconciliation_requires_both_directions_to_confirm():
    confirmed = apply_feedback(task(), response("data", "L2"), {"prefix"})
    unknown = apply_feedback(task(), response("evidence insufficient", None), {"prefix"})
    assert reconcile_feedback(confirmed, unknown)["status"] == "uncertain"

    bad_evidence = apply_feedback(task(), response("signature hash", "L2"), {"prefix"})
    result = reconcile_feedback(confirmed, bad_evidence)
    assert result["status"] == "degraded"
    assert result["records"] == [confirmed, bad_evidence]

