import itertools

import pytest

from review_pair import OPTIONS, classify, jobs, parent


@pytest.fixture(scope="module")
def packet():
    return next(p for i,p,_ in jobs() if i==2)


def example(imp, app):
    a=dict(side="A",unit="u001",line=149)
    b=dict(side="B",unit="u001",line=98)
    return {k:dict(status=v,reason="校验用例",missing="测试证据缺口" if v==OPTIONS[k][-1] else "",
                   evidence=[a,b]) for k,v in (("implementation",imp),("applicability",app))}


@pytest.mark.parametrize("imp,app",itertools.product(*OPTIONS.values()))
def test_separate_axes(packet,imp,app):
    result=classify(packet,example(imp,app))
    expected={
        "different": ["confirmed","refuted","unresolved"],
        "equivalent":["refuted","refuted","refuted"],
        "unknown":   ["unresolved","refuted","unresolved"],
    }
    assert (result["implementation"],result["applicability"])==(imp,app)
    assert result["verdict"]==expected[imp][OPTIONS["applicability"].index(app)]


def test_invalid_unit_and_missing_reference(packet):
    answer=example("different","applicable")
    answer["implementation"]["evidence"][0]["unit"]="missing-unit"
    with pytest.raises(ValueError):
        classify(packet,answer)
    answer=example("different","unproven")
    answer["implementation"]["evidence"].pop()
    with pytest.raises(ValueError):
        classify(packet,answer)


def test_uncertain_needs_reason_and_legacy_answer_rejected(packet):
    answer=example("different","unproven")
    answer["applicability"]["missing"]=""
    with pytest.raises(ValueError):
        classify(packet,answer)
    with pytest.raises(ValueError):
        classify(packet,{"verdict":"confirmed"})


def test_input_bytes_unchanged():
    import json
    old={r["pair"]:json.loads(body) for r,_,body in parent.materials() if r["arm"]=="state"}
    for index,_,body in jobs():
        new=json.loads(body)
        assert new["input"]==old[index]["input"]
        for k in old[index].keys()-{"instructions","text"}:
            assert new[k]==old[index][k]
