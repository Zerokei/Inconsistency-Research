from copy import deepcopy
import pytest
from review import actions,bind,api,validate

P = {"id":"opaque","evidence":[{"id":"E","roles":["receiver_entry"],"source":"body"}]}
T = [{"id":"test-01","source":"assertBalance(fund, value);"}]


def checks(a,b,second="completed"):
    return [{"status":s,"answer":{k:{"basis":j} for k in ("p0","d0")}} for j,s in ((a,"completed"),(b,second))]


def test_admission_needs_same_evidence_category_twice():
    claims={"p0":"existing","d0":"open"}
    assert actions(claims,checks("established","established")) == {"d0":"promote"}
    assert actions(claims,checks("contradicted","contradicted")) == {"p0":"exclude"}
    assert actions(claims,checks("entitlement_unestablished","entitlement_unestablished")) == {"p0":"manual"}
    assert not actions(claims,checks("contradicted","entitlement_unestablished"))
    assert not actions(claims,checks("established","established","invalid_answer"))


def test_text_and_body_binding():
    row = {"body_sha256":api.sha(b"body"),"test_suites":["suite"]}
    book = {"bindings":{"opaque":row},"metadata":{"local":{"excerpt_sha256":api.sha(b"x")}},
            "passages":{"suite":[{"id":"local","source":"x"}]}}
    assert bind(P,book) == [{"id":"test-01","source":"x"}]
    assert not bind({**P,"id":"other"},book)
    for key in ("source","body"):
        other=deepcopy(book)
        if key=="source":other["passages"]["suite"][0]["source"]="altered"
        else:other["bindings"]["opaque"]["body_sha256"]="altered"
        with pytest.raises(ValueError):
            bind(P,other)


def test_positive_requires_a_literal_test_reference():
    one = dict(basis="established",terse_reason="witness",tested_scope="normal case",source_id="E",test_id="test-01",quote="assertBalance(fund, value)")
    assert validate({"p0":one},P,T,{"p0":""})["p0"] == one
    for change in (dict(test_id=""),dict(quote="not in source"),dict(source_id="missing"),dict(basis="bogus")):
        with pytest.raises(ValueError):
            validate({"p0":{**one,**change}},P,T,{"p0":""})
