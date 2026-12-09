import json

import pytest

from review_claims import propositions, request, review, validate


PACKET = {"id":"test","evidence":[{"id":"E1"}]}
CLAIMS = {"p0":"Update a third party record"}


def test_only_first_pass_machine_effect_is_sent():
    first={"effects":[{"verdict":"confirmed","effect":CLAIMS["p0"],"label":"secret"},
                      {"verdict":"excluded","effect":"not a claim"}]}
    claims=propositions(first)
    body=json.loads(request(PACKET,claims))
    assert json.loads(body["input"])=={"packet":PACKET,"propositions":CLAIMS}
    assert "secret" not in body["input"]
    assert body["text"]["format"]["schema"]["required"]==["p0"]
    assert review(PACKET,{})["status"]=="not_applicable"


@pytest.mark.parametrize("row", [
    {}, {"p0":{"judgment":"open","reason":"","evidence":["E1"]}},
    {"p0":{"judgment":"refuted","reason":"one party","evidence":["E2"]}},
    {"p0":{"judgment":"supported","reason":"one party","evidence":[]}},
])
def test_every_claim_needs_source_and_decision(row):
    with pytest.raises(ValueError):
        validate(row,PACKET,CLAIMS)


def test_retraction_preserves_primary_and_reports_fallback(monkeypatch):
    import apply_review
    first={"task_id":"test","effects":[{"verdict":"confirmed","authority_basis":"designated_component",
                                        "effect":"write a ledger"}]}
    for status,decision,expected in (("completed","open","confirmed"),("completed","refuted","excluded"),
                                     ("invalid_answer",None,"confirmed")):
        rows={"p0":{"judgment":decision}} if decision else {}
        monkeypatch.setattr(apply_review,"review",lambda *args:{"status":status,"answer":rows})
        after=apply_review.apply(PACKET,first,directory=None)
        assert after["effects"][0]["verdict"]==expected
        assert after["review_status"]==status
        assert first["effects"][0]["verdict"]=="confirmed"
