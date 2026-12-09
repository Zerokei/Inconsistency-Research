import json

import pytest

from review import evaluate, FACETS, BOUNDARY


def task():
    return {"parameters":[{"id":"p1","address":"u","file":"f","sites":[{"line":7,"observations":[]}],
                           "sequence_context":[]}],"documents":[{"file":"f","lines":["1 guard","7 effect"]}]}


def answer(boundary):
    return {"id":"p1", "boundary":boundary, "missing":"which fact is lacking" if boundary=="undetermined" else "",
            "consequence_conditions":"", **{f:{"statement":"evidence","refs":[{"file":"f","line":7}]} for f in FACETS}}


def result(*rows):
    return evaluate(task(), {"status":"completed","output":[{"content":[{"type":"output_text",
                     "text":json.dumps({"decisions":rows})}]}]})


@pytest.mark.parametrize("boundary",BOUNDARY)
def test_boundary(boundary):
    r=result(answer(boundary))
    assert r["complete"] and r["entry_verdict"]==BOUNDARY[boundary]
    assert all(f in r["parameters"]["p1"] for f in FACETS)


@pytest.mark.parametrize("facet", FACETS)
def test_cannot_clear_with_an_unsupported_facet(facet):
    row=answer("within")
    row[facet]["refs"]=[{"file":"f","line":6}]
    assert result(row)["entry_verdict"]=="incomplete"
    row[facet]["refs"]=[]
    assert not result(row)["complete"]


def test_empty_missing_and_duplicate_answers():
    row=answer("undetermined")
    row["missing"]="   "
    assert result(row)["entry_verdict"]=="incomplete"
    assert result(answer("within"),answer("within"))["entry_verdict"]=="incomplete"
    assert evaluate(task(),{"status":"incomplete"})["entry_verdict"]=="incomplete"


def test_references_must_reach_the_parameter_under_review():
    row = answer("within")
    for facet in FACETS:
        row[facet]["refs"] = [{"file": "f", "line": 1}]
    assert result(row)["incomplete_ids"] == ["p1"]


def test_confirmed_parameter_does_not_hide_a_missing_sibling():
    packet = task()
    packet["parameters"].append({**packet["parameters"][0], "id": "p2", "address": "other"})
    content = {"type": "output_text", "text": json.dumps({"decisions": [answer("exceeds")]})}
    review = evaluate(packet, {"status": "completed", "output": [{"content": [content]}]})
    assert review["entry_verdict"] == "confirmed"
    assert not review["complete"] and review["incomplete_ids"] == ["p2"]
