import hashlib
import gzip
import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from email.utils import formatdate
from pathlib import Path

import httpx
import pytest

import retry
import review_taint
from review_taint import classify_attempt

BODY = b'{"model":"offline-fixture"}'
DIGEST = hashlib.sha256(BODY).hexdigest()
PACKET = {"documents": [{"lines": ["12 example"]}]}
ANSWER = dict(address_role="role", effect="effect", authorization="evidence",
              legal_explanation="scope", missing="", verdict="unresolved", source_lines=[])


def provider(answer):
    return {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": json.dumps(answer)}]}]}


class Fixture:
    def __init__(self, path, events):
        self.path = path
        self.events = iter(events)
        self.calls = []
        self.clock = 2000.0
        self.client = httpx.Client(transport=httpx.MockTransport(self.send))

    def send(self, request):
        assert request.content == BODY
        self.calls.append(request.headers["X-Client-Request-Id"])
        event = next(self.events)
        if isinstance(event, BaseException):
            raise event
        return event

    def sleep(self, seconds):
        self.clock += seconds

    def submit(self, **kwargs):
        return retry.submit(BODY, self.path, self.client, lambda: "fixture", now=lambda: self.clock,
                            sleep=self.sleep, **kwargs)

    def history(self):
        return json.loads((self.path / f"{DIGEST}-taint.json").read_bytes())["attempts"]


def test_known_failures_then_success_and_offline_reuse(tmp_path):
    f = Fixture(tmp_path, [httpx.ConnectError("dns"), httpx.Response(429, headers={"Retry-After": "7"}),
                           httpx.Response(200, json=provider(ANSWER), headers={"x-request-id": "provider-id"})])
    result = f.submit()
    assert classify_attempt(result, PACKET)["answer"] == ANSWER
    assert [a["state"] for a in f.history()] == ["retryable", "retryable", "received"]
    assert f.history()[2]["started_at"] >= f.history()[1]["finished_at"] + 7
    assert len(set(f.calls)) == 3 and result["provider_request_id"] == "provider-id"
    assert f.submit() == result


def test_restart_honors_retry_after_and_lifetime_budget(tmp_path):
    f = Fixture(tmp_path, [httpx.Response(429, headers={"Retry-After": formatdate(2125, usegmt=True)}),
                           httpx.PoolTimeout("pool"), httpx.ConnectTimeout("connect")])

    def interrupt_sleep(_seconds):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        retry.submit(BODY, tmp_path, f.client, lambda: "fixture", now=lambda: f.clock, sleep=interrupt_sleep)
    assert f.history()[0]["retry_at"] == 2125
    result = f.submit()
    assert result["budget_exhausted"] and f.history()[1]["started_at"] >= 2125
    assert f.submit() == result and len(f.calls) == 3


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("read"), httpx.WriteError("write"),
                                     httpx.Response(503), httpx.Response(408)])
def test_ambiguous_requires_its_attempt_number(tmp_path, failure):
    f = Fixture(tmp_path, [failure, httpx.ReadError("read"), httpx.Response(200, json=provider(ANSWER))])
    assert f.submit()["state"] == "unknown"
    assert f.submit()["number"] == f.submit(retry_unknown=8)["number"] == 1
    assert f.submit(retry_unknown=1)["number"] == 2
    assert f.submit(retry_unknown=1)["number"] == 2
    assert f.submit(retry_unknown=2)["state"] == "received"
    assert [a.get("explicit_retry_of") for a in f.history()] == [None, 1, 2]


def test_orphaned_dispatch_and_reply_persist_before_classification(tmp_path):
    f = Fixture(tmp_path, [KeyboardInterrupt(), httpx.Response(200, text="unparseable")])
    with pytest.raises(KeyboardInterrupt):
        f.submit()
    assert f.history()[0]["state"] == "dispatching"
    assert f.submit()["error"] == "interrupted_dispatch"
    first = f.submit(retry_unknown=1)
    assert classify_attempt(first, PACKET) == {"status": "invalid_answer"}
    assert f.submit() == first and first["raw_response"] == "unparseable"


@pytest.mark.parametrize("response", [httpx.Response(401), httpx.Response(400),
                                       httpx.Response(429, json={"error": {"code": "insufficient_quota"}})])
def test_permanent_http_errors_are_not_resubmitted(tmp_path, response):
    f = Fixture(tmp_path, [response])
    assert f.submit()["state"] == "http_error"
    assert f.submit(retry_unknown=1)["state"] == "http_error" and len(f.calls) == 1


def test_invalid_citation_records_the_bad_line_without_resampling(tmp_path):
    answer = dict(ANSWER, verdict="confirmed", source_lines=[12, 1170])
    f = Fixture(tmp_path, [httpx.Response(200, json=provider(answer))])
    assert classify_attempt(f.submit(), PACKET) == {"status": "invalid_answer", "invalid_source_lines": [1170]}
    assert f.submit()["number"] == 1


def test_legacy_started_preserved_only_for_matching_body(tmp_path):
    old = tmp_path / "old.json"
    raw = json.dumps({"request_sha256": DIGEST, "status": "started"}).encode()
    old.write_bytes(raw)
    f = Fixture(tmp_path / "new", [httpx.Response(200, json=provider(ANSWER))])
    assert f.submit(legacy=[old])["error"] == "legacy_started" and not f.calls
    assert f.submit(retry_unknown=1)["explicit_retry_of"] == 1
    assert old.read_bytes() == raw
    old.write_text(json.dumps({"request_sha256": "0" * 64, "status": "started"}))
    fresh = Fixture(tmp_path / "different", [httpx.Response(200, json=provider(ANSWER))])
    assert fresh.submit(legacy=[old])["number"] == 1


def test_concurrent_callers_share_one_submission(tmp_path):
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def send(request):
        calls.append(request.content)
        entered.set()
        assert release.wait(5)
        return httpx.Response(200, json=provider(ANSWER))

    with httpx.Client(transport=httpx.MockTransport(send)) as client, ThreadPoolExecutor(2) as pool:
        first = pool.submit(retry.submit, BODY, tmp_path, client, lambda: "fixture")
        assert entered.wait(5)
        second = pool.submit(retry.submit, BODY, tmp_path, client, lambda: "fixture")
        release.set()
        assert first.result() == second.result()
    assert calls == [BODY]


def test_process_death_releases_lock_without_a_second_post(tmp_path):
    script = """
import os, sys
from pathlib import Path
import httpx
from retry import submit
with httpx.Client(transport=httpx.MockTransport(lambda request: os._exit(17))) as client:
    submit(sys.argv[1].encode(), Path(sys.argv[2]), client, lambda: 'fixture')
"""
    child = subprocess.run([sys.executable, "-c", script, BODY.decode(), str(tmp_path)],
                           cwd=Path(__file__).resolve().parent, timeout=10)
    assert child.returncode == 17
    recovered = Fixture(tmp_path, [])
    assert recovered.submit()["error"] == "interrupted_dispatch" and not recovered.calls


def test_cli_taint_uses_journal_and_cached_response(tmp_path, monkeypatch, capsys):
    import io

    original_client = httpx.Client
    sent = []

    def send(request):
        sent.append(request.content)
        return httpx.Response(200, json=provider(ANSWER))

    monkeypatch.setattr(review_taint, "HERE", tmp_path)
    monkeypatch.setattr(review_taint.transport, "api_key", lambda: "fixture")
    monkeypatch.setattr(httpx, "Client", lambda **kw: original_client(transport=httpx.MockTransport(send), **kw))
    monkeypatch.setattr(sys, "argv", ["review_taint.py", "taint"])
    for _ in range(2):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(PACKET)))
        review_taint.main()
        result = json.loads(capsys.readouterr().out)
        assert result["status"] == "completed" and result["attempt"] == 1
    assert len(sent) == 1


def test_xbridge_request_is_byte_identical_to_197():
    exp = Path(__file__).resolve().parent.parent
    key = "f9e53980b08f635ed26a8ccec5b68b2aed2775d093323ff2e92ef4ec04e3a6a6"
    args = ["request", "--routed", exp / "191-business-config-transfer-corpus", key]
    prior = subprocess.check_output([sys.executable, exp / "197-taint-authorization-evidence/review.py", *args])
    current = subprocess.check_output([sys.executable, exp / "199-taint-retry/review_taint.py", *args])
    assert current == prior


def test_frozen_transport_inputs():
    here = Path(__file__).resolve().parent
    config = json.loads((here / "manifest.json").read_bytes())
    assert config["max_attempts"] == retry.MAX_ATTEMPTS
    for path, digest in config["sha256"].items():
        assert hashlib.sha256((here / path).read_bytes()).hexdigest() == digest, path
    snapshot = gzip.decompress((here / config["registry_snapshot"]).read_bytes())
    assert hashlib.sha256(snapshot).hexdigest() == config["registry_sha256"]
