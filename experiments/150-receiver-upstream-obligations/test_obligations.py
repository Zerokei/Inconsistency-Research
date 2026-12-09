from copy import deepcopy
import json

import pytest

from obligations import make_request, previous, validate


PACKET = {"id": "unit", "receiver": "Book", "signature": "record()",
          "entry": {"evidenceIds": ["entry"]}, "edges": [{"site": {"evidenceIds": ["call"]}}],
          "evidence": [{"id": "entry"}, {"id": "call"}]}
EFFECT = dict.fromkeys(previous.taint.TEXT_FIELDS, "test")
EFFECT.update(authority_basis="undetermined", verdict="unresolved", evidence_ids=["entry", "call"])
DUTY = dict(holder="owner", condition_and_duty="payout under active agreement", evidence_id="call", effect_index=0)
ANSWER = dict(task_id="unit", upstream_obligations=[DUTY], effects=[EFFECT])


def test_request_matches_control_except_treatment():
    v1 = json.loads(previous.make_request(PACKET, 10_000))
    v2 = json.loads(make_request(PACKET, 10_000))
    assert v2.pop("instructions").startswith(v1.pop("instructions"))
    assert v1.pop("text") != v2.pop("text")
    assert v1 == v2


def test_validate_duty_and_empty_inventory():
    assert validate(PACKET, ANSWER) == ANSWER
    no_duty = {**ANSWER, "upstream_obligations": []}
    assert validate(PACKET, no_duty) == no_duty


@pytest.mark.parametrize("change", [
    {"effect_index": -1}, {"effect_index": 1}, {"effect_index": True},
    {"holder": "  "}, {"evidence_id": "absent"},
])
def test_unbound_duty(change):
    answer = deepcopy(ANSWER)
    answer["upstream_obligations"][0].update(change)
    with pytest.raises(ValueError):
        validate(PACKET, answer)


def test_cannot_coalesce_two_duties_under_one_decision():
    answer = deepcopy(ANSWER)
    answer["upstream_obligations"].append({**DUTY, "holder": "another holder"})
    with pytest.raises(ValueError):
        validate(PACKET, answer)


def test_literal_evidence_lists_never_guess_ids(monkeypatch,tmp_path):
    import literal_lists
    import json

    answer = deepcopy(ANSWER)
    body = b"frozen response"
    path = tmp_path / "receipts"
    path.mkdir()
    key = literal_lists.api.sha(body)
    receipt = path / (key+"-taint.json")
    monkeypatch.setattr(literal_lists, "decide", lambda *args: {
        "status":"invalid_answer", "error":"Invalid upstream duty or source"})
    for raw,expected in (("call、entry","completed"), ("call、missing","invalid_answer"),
                         ("call,call","invalid_answer"), ("call because entry","invalid_answer")):
        answer["upstream_obligations"][0]["evidence_id"] = raw
        receipt.write_text(json.dumps({"answer":answer}))
        result = literal_lists.read_with_lists(PACKET,body,tmp_path)
        assert result["status"] == expected
        if expected == "completed":
            assert result["answer"] == answer
            assert result["exact_source_lists"] == [["call","entry"]]
