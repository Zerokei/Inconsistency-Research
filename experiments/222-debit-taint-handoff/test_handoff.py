"""The mocked transport exercises the real wire format without sending source off-host."""
from collections import Counter
from copy import deepcopy
from io import BytesIO
import json
import sys
import urllib.request

import pytest

import detector


def test_all_effects_and_evidence_reach_reviewer():
    files = detector.artifacts()
    tasks = json.loads(files["inputs.json"])
    counts = Counter()
    for t in tasks.values():
        visible = {int(line.split()[0]) for line in t["documents"][0]["lines"]}
        for candidate in t["observations"]["candidates"]:
            hint = candidate["static_hint"]
            counts[hint["assessment"]] += 1
            assert candidate["source"]["start_line"] in visible
            assert candidate["ledger"]["source"]["start_line"] in visible
            assert all(e["start_line"] in visible for e in hint["evidence"])
            assert any(e["id"] == candidate["effect"] for e in hint["evidence"])
            assert "final_verdict" not in candidate
        assert "analysis_limits" in t["observations"]
    assert len(tasks) == 15
    assert counts == {"potential_unauthorized_debit": 6, "needs_review": 32, "authorization_evidence": 2}


@pytest.mark.parametrize("wrong", ["ir", "queue", "missing_effect", "duplicate_effect"])
def test_preliminary_evidence_bound_to_effect(wrong):
    q = detector.archived.read(detector.archived.QUEUE / "candidates.json")[0]
    review = detector.archived.read(detector.archived.QUEUE / "reviews.json")[0]
    if wrong in ("ir", "queue"):
        review[wrong + "_sha256"] = "different"
    elif wrong == "missing_effect":
        review["judgments"].pop()
    else:
        review["judgments"].append(deepcopy(review["judgments"][0]))
    with pytest.raises(ValueError):
        detector.attach_hints(None, q, review, b"", [])


def test_normal_entry_point_with_mocked_taint(tmp_path, monkeypatch, capsys):
    # Only the provider is simulated. The runner writes and the result reader verifies the real request hashes.
    monkeypatch.setattr(detector, "HERE", tmp_path)
    monkeypatch.setattr(sys, "argv", ["detector.py", "run", "--workers", "1"])
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    sent = []

    def respond(req, timeout):
        payload = json.loads(req.data)
        assert payload["tools"] == [] and "static_hint" in payload["instructions"]
        packet = json.loads(payload["input"])
        hints = [c["static_hint"]["assessment"] for c in packet["observations"]["candidates"]]
        if "potential_unauthorized_debit" in hints:
            verdict = "refuted"  # Taint can overturn a static suspicion.
        elif "authorization_evidence" in hints:
            verdict = "confirmed"  # A preliminary authorization match still goes to Taint.
        else:
            verdict = "unresolved"
        sent.append((packet, verdict))
        answer = dict(verdict=verdict, address_role="test", effect="test", authorization="test",
                      legal_explanation="test", missing="", source_lines=[packet["observations"]["entry"][1]])
        return BytesIO(json.dumps({"status": "completed", "output": [
            {"content": [{"type": "output_text", "text": json.dumps(answer)}]}]}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", respond)
    detector.prepare(create=True)
    initial = detector.entry_results()
    assert Counter(x["state"] for x in initial) == {"no_candidate": 3, "awaiting_taint": 15}
    assert all(x["final_verdict"] is None for x in initial)
    detector.main()
    capsys.readouterr()
    results = detector.entry_results()
    assert len(sent) == 15 and sum(x["state"] == "completed" for x in results) == 15
    expected = {detector.archived.digest(detector.archived.encode(p))[:20]: v for p, v in sent}
    assert {x["task"]: x["final_verdict"] for x in results if x["task"]} == expected
    detector.main()  # already-bound receipts are reused without another call
    assert len(sent) == 15
    row = next(x for x in results if x["task"])
    path = tmp_path / "receipts" / (row["task"] + ".json")
    receipt = json.loads(path.read_text())
    receipt["status"] = "incomplete"
    path.write_text(json.dumps(receipt))
    incomplete = next(x for x in detector.entry_results() if x["task"] == row["task"])
    assert (incomplete["state"], incomplete["final_verdict"]) == ("incomplete", None)
    receipt["request_sha256"] = "prior-prompt"
    path.write_text(json.dumps(receipt))
    rejected = detector.entry_results()
    invalid = next(x for x in rejected if x["task"] == row["task"])
    assert (invalid["state"], invalid["final_verdict"]) == ("invalid_receipt", None)
    assert sum(x["state"] == "completed" for x in rejected) == 14
