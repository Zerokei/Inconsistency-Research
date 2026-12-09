import json

import pytest

from builder import HERE, OLD, SOURCE, group_parameters
from entry_review import packet, request, summarize


def test_archive_coverage_and_evidence():
    archive = json.loads((OLD / "relations.json").read_bytes())
    groups = json.loads((HERE / "groups.json").read_bytes())
    inventory = json.loads((SOURCE / "inventory.json").read_bytes())
    assert set(groups) == set(archive) == {k for k, r in inventory.items() if r["family"] == "identity"}
    for key, rows in archive.items():
        assert group_parameters(rows) == groups[key]
        by_address = {(p["file"], p["address"]): p for p in groups[key]}
        assert len(by_address) == len(groups[key])
        for r in rows.values():
            p = by_address[r["file"], r["address"]]
            kind = r["use"]["kind"]
            expected_lines = set()
            for w in r["evidence"]:
                if "query_line" in w:
                    expected_lines.add(w["query_line"])
                else:
                    expected_lines.update(s[1] for s in w["trace"])
            if kind == "sequence":
                assert any(s["later_line"] == r["effect_line"] and
                           expected_lines <= set(s["earlier_lines"]) for s in p["sequence_context"])
            else:
                assert any(s["line"] == r["effect_line"] and any(o["kind"] == kind and
                           expected_lines <= set(o["evidence_lines"]) for o in s["observations"])
                           for s in p["sites"])


def test_pickle_wire():
    key = "80907581bfb71de9a142"
    manifest, prompt, task = packet(key)
    params = task["parameters"]
    assert [p["address"] for p in params] == ["_fromJar", "_toJar"]
    assert 1162 in [s["line"] for s in params[0]["sites"]]
    assert 1195 in [s["line"] for s in params[1]["sites"]]
    assert all(o["kind"] != "sequence" for p in params for s in p["sites"] for o in s["observations"])
    wire = json.loads(request(manifest, prompt, task)["input"])
    assert wire["documents"] == json.loads((SOURCE / "inputs.json").read_bytes())[key]["documents"]
    assert set(wire) == {"entry", "question", "parameters", "documents"}


def sample():
    params = [{"id": "p1", "address": "a", "file": "s",
               "sites": [{"line": 1, "observations": []}], "sequence_context": []},
              {"id": "p2", "address": "b", "file": "s", "sites": [],
               "sequence_context": [{"earlier_lines": [2], "later_line": 3}]}]
    task = {"parameters": params, "documents": [{"file": "s", "lines": ["1 x", "2 y", "3 z"]}]}
    answers = [{"id": p["id"], "source_refs": [{"file": "s", "line": i}],
                "verdict": "refuted", "reason": "guard applies"} for i, p in enumerate(params, 1)]
    return task, answers


@pytest.mark.parametrize(("verdict", "expected"), [
    ("confirmed", "confirmed"), ("refuted", "refuted"), ("unresolved", "unresolved")])
def test_entry_verdict(verdict, expected):
    task, answers = sample()
    answers[0]["verdict"] = verdict
    result = summarize(task, answers)
    assert result["complete"] and result["entry_verdict"] == expected


def test_invalid_response_does_not_clear_entry():
    task, answers = sample()
    first, second = answers
    for rows in ([], [first], [first, second, second],
                 [first, {**second, "source_refs": first["source_refs"]}],
                 [first, {**second, "source_refs": [{"file": "s", "line": 50}]}]):
        assert summarize(task, rows)["entry_verdict"] == "incomplete"
    partial = summarize(task, [{**first, "verdict": "confirmed"}])
    assert partial["entry_verdict"] == "confirmed" and partial["incomplete_ids"] == ["p2"]
    with pytest.raises(ValueError, match="Foreign"):
        summarize(task, [{**first, "id": "unknown"}])
