import json

import httpx
import pytest

from decider import ENDPOINT, HERE, digest, encoded, read, require_inputs, score, submit


def frozen():
    manifest = read(HERE / "decider-manifest.json")
    questions = read(HERE / "decider-questions.json")
    raw = (HERE / "decider-requests.json").read_bytes()
    packets = json.loads(raw)
    require_inputs(manifest, questions, packets, raw)
    return manifest, packets


def test_frozen_service_input_excludes_evaluation_metadata():
    manifest, packets = frozen()
    for item in manifest["items"]:
        state = packets[item["task_id"]]["state"]
        assert set(state) == {"entry", "production_calls", "context_incomplete", "source_fragments"}
        assert state["source_fragments"]
        assert all(part["path"].startswith("source-") for part in state["source_fragments"])
        assert all(set(part) == {"path", "startLine", "endLine", "source"} for part in state["source_fragments"])


def test_stops_on_first_service_failure_without_replaying(tmp_path):
    manifest, packets = frozen()
    first = manifest["items"][0]["task_id"]
    sent = []

    def unavailable(request):
        assert str(request.url) == ENDPOINT
        sent.append(request.content)
        return httpx.Response(429)

    with httpx.Client(transport=httpx.MockTransport(unavailable)) as client:
        with pytest.raises(SystemExit, match="HTTP 429"):
            submit(client, manifest, packets, tmp_path, "test-key")
        with pytest.raises(SystemExit, match="Prior unsuccessful"):
            submit(client, manifest, packets, tmp_path, "test-key")
    assert sent == [encoded(packets[first])]
    receipt = read(tmp_path / f"{first}.json")
    assert receipt["request_sha256"] == digest(sent[0])
    assert receipt["status"] == "service_failure"
    result = score(manifest, packets, tmp_path)
    assert result["status"] == {"service_failure": 1, "not_attempted": 7}
    assert all(row["forward"] for row in result["rows"])
