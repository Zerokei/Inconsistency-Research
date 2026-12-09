"""Exercise the same request serialization, response parsing and validation as the CLI."""
import json
from unittest.mock import patch

import pytest

import taint


def packet():
    return {"id": "task-example", "receiver": "Ledger", "signature": "record(uint256)",
            "entry": {"evidenceIds": ["receiver"]},
            "edges": [{"site": {"evidenceIds": ["caller"]}}],
            "evidence": [{"id": "receiver"}, {"id": "caller"}]}


def answer():
    effect = {key: "example" for key in taint.TEXT_FIELDS}
    effect.update(verdict="confirmed", evidence_ids=["caller", "receiver"])
    return {"task_id": "task-example", "effects": [effect]}


def test_tool_free_transport_and_offline_verification(tmp_path):
    task = packet()
    body = taint.make_request(task)
    request = json.loads(body)
    assert request["tools"] == [] and not request["store"]
    assert json.loads(request["input"]) == task
    output = {"status": "completed", "output": [{"type": "message", "phase": "final_answer",
              "content": [{"type": "output_text", "text": json.dumps(answer())}]}]}
    from io import BytesIO
    with patch.object(taint.transport, "api_key", return_value="local-test"), patch(
        "urllib.request.urlopen", return_value=BytesIO(json.dumps(output).encode())
    ) as send:
        assert taint.decide(task, body, tmp_path, True)["answer"] == answer()
        assert taint.decide(task, body, tmp_path, True)["status"] == "completed"
        assert taint.decide(task, body, tmp_path, False)["answer"] == answer()
        assert send.call_count == 1
    # A changed packet cannot reuse the receipt.
    changed = dict(task, receiver="OtherLedger")
    with pytest.raises(FileNotFoundError):
        taint.decide(changed, taint.make_request(changed), tmp_path, False)


@pytest.mark.parametrize("refs", [[], ["caller"], ["receiver"], ["caller", "unavailable"], ["caller", "caller"]])
def test_confirmed_needs_in_packet_evidence_from_both_sides(refs):
    result = answer()
    result["effects"][0]["evidence_ids"] = refs
    with pytest.raises(ValueError):
        taint.validate_answer(packet(), result)


def test_unresolved_is_explicit_and_empty_effects_invalid():
    result = answer()
    result["effects"][0].update(verdict="unresolved", evidence_ids=[])
    assert taint.validate_answer(packet(), result) == result
    with pytest.raises(ValueError):
        taint.validate_answer(packet(), dict(result, effects=[]))


def test_incomplete_receipt_has_no_verdict(tmp_path):
    task = packet()
    body = taint.make_request(task)
    folder = tmp_path / "receipts"
    folder.mkdir()
    digest = taint.transport.sha(body)
    path = folder / f"{digest}-taint.json"
    path.write_text(json.dumps({"status": "incomplete", "request_sha256": digest}))
    assert taint.decide(task, body, tmp_path, False) == {"request_sha256": digest, "status": "incomplete"}


def test_evaluation_fields_cannot_enter_model_request():
    with pytest.raises(ValueError):
        taint.make_request(dict(packet(), findings=["example"]))
    with pytest.raises(ValueError):
        taint.make_request(dict(packet(), evidence=[{"id": "dup"}, {"id": "dup"}]))
