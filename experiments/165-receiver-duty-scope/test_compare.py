import pytest
from compare import duty_answer,rule

PACKET={"evidence":[{"id":"E1"}]}
LINES={"test-01/2":"receipt"}
def answer(axes):
    return {**{k:dict(value=v,reason="source-bound",source_id="E1")
                for k,v in zip(("normal_due","direct_due","direct_skips"),axes,strict=True)},"test_line":"test-01/2"}


@pytest.mark.parametrize("axes,expected",[(("yes","yes","yes"),"established"),
                                           (("yes","unknown","yes"),"inconclusive"),
                                           (("yes","no","yes"),"inconclusive"),
                                           (("no","yes","yes"),"inconclusive"),
                                           (("yes","yes","unknown"),"inconclusive")])
def test_each_burden_is_independent(axes,expected):
    assert duty_answer(answer(axes),PACKET,LINES)["basis"] == expected


def test_state_assertion_gates_demotions_only():
    claims={"p0":"original","d0":"unresolved"}
    pair=[{"answer":{"p0":{"basis":"entitlement_unestablished","state_assertion":a},
                     "d0":{"basis":"established","state_assertion":""}}} for a in ("ref","")]
    assert rule.actions(claims,pair) == {"d0":"promote"}
    assert rule.actions(claims,pair,False) == {"p0":"manual","d0":"promote"}
    pair[1]["answer"]["p0"]["state_assertion"]="ref"
    assert rule.actions(claims,pair) == {"p0":"manual","d0":"promote"}
