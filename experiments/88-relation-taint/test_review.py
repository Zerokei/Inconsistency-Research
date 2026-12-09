import json

import pytest

from review import HERE, PREVIOUS, evaluate, packet, request, summarize


def fixture():
    task = {"relations": [{"relation_id": "a"}, {"relation_id": "b"}],
            "documents": [{"file": "f", "lines": ["2 source", "3 effect"]}]}
    row = {"relation_id": "a", "verdict": "refuted", "reason": "guard covers operand",
           "source_refs": [{"file": "f", "line": 2}]}
    return task, row


@pytest.mark.parametrize(("second", "expected"), [
    ("confirmed", "confirmed"), ("unresolved", "unresolved"), ("refuted", "refuted")])
def test_mixed_relations(second, expected):
    task, row = fixture()
    result = summarize(task, [row, {**row, "relation_id": "b", "verdict": second}])
    assert result["complete"] and result["entry_verdict"] == expected


def test_partial_responses():
    task, row = fixture()
    for rows in ([], [row], [row, row], [row, {**row, "relation_id": "b", "source_refs": []}],
                 [row, {**row, "relation_id": "b", "source_refs": [{"file": "f", "line": 50}]}]):
        result = summarize(task, rows)
        assert not result["complete"] and result["entry_verdict"] == "incomplete"
    result = summarize(task, [{**row, "verdict": "confirmed"}])
    assert result["entry_verdict"] == "confirmed" and result["incomplete_ids"] == ["b"]
    assert evaluate(task, {"status": "incomplete"})["entry_verdict"] == "incomplete"
    with pytest.raises(ValueError, match="Foreign"):
        summarize(task, [{**row, "relation_id": "unknown"}])


def test_archive_and_pickle_request():
    inventory = json.loads((PREVIOUS / "inventory.json").read_bytes())
    relations = json.loads((HERE / "relations.json").read_bytes())
    assert set(relations) == {key for key, r in inventory.items() if r["family"] == "identity"}
    assert all(relations.values())
    entry = "80907581bfb71de9a142"
    manifest, prompt, task = packet(entry)
    rels = task["relations"]
    assert any(r["address"] == "_toJar" and r["effect_line"] == 1195 and
               r["use"]["kind"] == "direct-argument" and r["use"]["argument_index_zero_based"] == 0
               for r in rels)
    assert any(r["address"] == "_fromJar" and r["effect_line"] == 1162 and
               r["use"]["kind"] == "external-argument" for r in rels)
    wire = request(manifest, prompt, task)
    assert json.loads(wire["input"])["documents"] == json.loads(
        (PREVIOUS / "inputs.json").read_bytes())[entry]["documents"]
    assert len({r["relation_id"] for r in rels}) == len(rels)
