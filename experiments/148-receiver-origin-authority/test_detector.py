import json
from unittest.mock import patch

import pytest

from detector import BASES, api, decide
from experiment import inputs


@pytest.fixture(scope="module")
def jobs():
    return inputs()


def test_paired_model_inputs(jobs):
    for packet, body in jobs:
        request = json.loads(body)
        assert json.loads(request["input"]) == packet
        assert request["tools"] == [] and not request["store"]
        assert request["model"] == "gpt-6-luna" and request["reasoning"]["effort"] == "high"
        assert "authority_basis" in request["text"]["format"]["schema"]["properties"]["effects"]["items"]["required"]
    assert sum(json.loads(b)["max_output_tokens"] == 10_000 for _, b in jobs) == 22
    assert sum(json.loads(b)["max_output_tokens"] == 20_000 for _, b in jobs) == 10


@pytest.mark.parametrize("basis,verdict,valid", [
    *((basis, verdict, True) for basis, verdict in BASES.items()),
    ("independent_operation", "confirmed", False),
    ("undetermined", "confirmed", False),
])
def test_verdict_requires_compatible_authority(jobs, tmp_path, basis, verdict, valid):
    packet, body = jobs[0]
    entry_id = packet["entry"]["evidenceIds"][0]
    site_id = next(e["site"]["evidenceIds"][0] for e in packet["edges"] if e["site"]["evidenceIds"])
    effect = {k: "source evidence" for k in ("effect", "obligation", "authorized_sources", "current_checks",
              "entry_difference", "repair_and_legal_paths", "conditions_or_gaps")}
    effect.update(authority_basis=basis, verdict=verdict, evidence_ids=sorted({entry_id, site_id}))
    receipt = dict(status="completed", answer={"task_id": packet["id"], "effects": [effect]})
    with patch.object(api, "request", return_value=receipt):
        result = decide(packet, body, tmp_path, False)
    assert result["status"] == ("completed" if valid else "invalid_answer")
