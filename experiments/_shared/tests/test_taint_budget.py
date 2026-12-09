import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from src.detection import taint_budget


def digest(body):
    return hashlib.sha256(body).hexdigest()


@pytest.mark.parametrize("old_cap", [None, 4000, 8000, 10000, 16000, 20000])
def test_new_request_changes_only_output_budget(old_cap):
    payload = {"model": "archived-model", "input": "中性证据", "reasoning": {"effort": "high"},
               "text": {"format": {"type": "json_object"}}, "tools": [], "store": False}
    old = dict(payload) if old_cap is None else dict(payload, max_output_tokens=old_cap)
    new = taint_budget.prepare_request(json.dumps(old).encode())
    assert json.loads(new) == dict(payload, max_output_tokens=taint_budget.MAX_OUTPUT_TOKENS)
    assert taint_budget.prepare_request(new) == new
    taint_budget.check_request(new, digest(new))
    if old_cap != taint_budget.MAX_OUTPUT_TOKENS:
        old_body = json.dumps(old).encode()
        with pytest.raises(ValueError, match="max_output_tokens"):
            taint_budget.check_request(old_body, digest(old_body))
    with pytest.raises(ValueError, match="SHA-256"):
        taint_budget.check_request(new + b" ", digest(new))


def test_frozen_request_and_truncated_receipt_through_cli(tmp_path):
    script = Path(taint_budget.__file__)
    def run(*args, body):
        return subprocess.run([sys.executable, str(script), *args], input=body, capture_output=True)

    wire = run("prepare", body=b'{"model":"archived-model","input":"fixture","max_output_tokens":4000}')
    wire.check_returncode()
    identity = wire.stderr.decode().strip()
    assert identity == digest(wire.stdout)
    run("check", "--sha256", identity, body=wire.stdout).check_returncode()

    # A received, truncated turn must be returned without another POST.
    journal = tmp_path / (identity + "-taint.json")
    response = {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}
    journal.write_text(json.dumps({"request_sha256": identity, "attempts": [
        {"number": 1, "state": "received", "raw_response": json.dumps(response)}]}))
    before = journal.read_bytes()
    result = run("submit", "--sha256", identity, "--journal", str(tmp_path), body=wire.stdout)
    assert result.returncode == 1
    assert json.loads(result.stdout) == {"request_sha256": identity, "state": "received", **response}
    assert journal.read_bytes() == before


def test_submit_sends_frozen_bytes(tmp_path, monkeypatch):
    body = taint_budget.prepare_request(b'{"model":"fixture","input":"neutral","max_output_tokens":4000}')
    sent = []

    def handle(request):
        sent.append(request.content)
        return httpx.Response(200, json={"status": "completed"})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    monkeypatch.setattr(sys, "argv", ["taint_budget", "submit", "--journal", str(tmp_path), "--sha256", digest(body)])
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(body)))
    assert taint_budget.main() == 0
    assert sent == [body]
    assert json.loads(sent[0])["max_output_tokens"] == taint_budget.MAX_OUTPUT_TOKENS
