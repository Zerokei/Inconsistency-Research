import json
from unittest.mock import patch

import pytest

from rights import HERE, api, prepare, review, validate

FIX = api.read(HERE / "fixtures.json")[0]
P, A, C = FIX["packet"], FIX["primary"], FIX["proof"]
CLAIMS = {"p0": "certification"}
REF = "evidence-0001"


def verdict(basis):
    yes = basis == "effective"
    return {"p0": dict(basis=basis, protected_object="certification", business_consequence="recipient eligibility",
                       reason="matches the selected row", evidence=[REF], witness_id=REF if yes else "",
                       quote="return entries[issuer][subject]" if yes else "")}


@pytest.mark.parametrize("bases,expected", [
    (("isolated","isolated"),"excluded"),
    (("isolated","declaration_only"),"unresolved"),
    (("effective","declaration_only"),"confirmed"),
    (("indeterminate","isolated"),"confirmed")
])
def test_paired_policy(bases,expected):
    receipts = [dict(status="completed",answer=verdict(b)) for b in bases]
    with patch.object(api,"request",side_effect=receipts):
        result,checks = review(P,A,C,HERE)
    assert all(c["status"] == "completed" for c in checks)
    assert A["effects"][0]["verdict"] == "confirmed"
    assert result["effects"][0]["verdict"] == expected


@pytest.mark.parametrize("quote",["a fabricated line","the subject holds a certification","Whether the subject holds"])
def test_comment_or_absent_quote_is_insufficient(quote):
    r = verdict("effective")
    r["p0"]["quote"] = quote
    with pytest.raises(ValueError):
        validate(r,P,CLAIMS)


def test_other_effect_and_errors_survive():
    bad = verdict("effective")
    bad["p0"]["quote"] = "missing"
    with patch.object(api,"request",side_effect=[dict(status="completed",answer=bad),dict(status="incomplete")]):
        result,checks = review(P,A,C,HERE)
    assert checks[0]["status"] == "invalid_answer" and checks[1]["status"] == "incomplete"
    assert result == A
    with patch.object(api,"request",side_effect=AssertionError("Unexpected model call")):
        assert review(P,A,{**C,"certificate":None},HERE) == (A,[])


def test_no_scoring_fields_enter_prompt():
    primary = {**A,"effects":[{**A["effects"][0],"label":"TEST-PRIVATE-VERDICT"}]}
    body,_ = prepare(P,primary,C)
    assert b"TEST-PRIVATE-VERDICT" not in body
    assert set(json.loads(json.loads(body)["input"])) == {"packet","certificate","claims"}
