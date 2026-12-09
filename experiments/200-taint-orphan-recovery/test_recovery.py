import fcntl
import hashlib
import io
import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest

import recovery
import taint

HERE = Path(__file__).resolve().parent
PACKET = {"documents": [{"lines": ["1 fixture"]}]}
BODY = taint.build_request(PACKET)
DIGEST = hashlib.sha256(BODY).hexdigest()
ANSWER = dict(address_role="role", effect="effect", authorization="evidence",
              legal_explanation="scope", missing="", verdict="unresolved", source_lines=[])
RAW = {"status": "completed", "output": [{"type": "message", "content": [
    {"type": "output_text", "text": json.dumps(ANSWER)}]}]}


def history(directory):
    return json.loads((directory / f"{DIGEST}-taint.json").read_bytes())["attempts"]


def crash(directory, *, previous=False):
    script = """
import os, sys
from pathlib import Path
import httpx
from MODULE import submit
with httpx.Client(transport=httpx.MockTransport(lambda _: os._exit(17))) as client:
    submit(sys.stdin.buffer.read(), Path(sys.argv[1]), client, lambda: "fixture")
""".replace("MODULE", "retry" if previous else "recovery")
    result = subprocess.run([sys.executable, "-c", script, str(directory)], input=BODY,
                            cwd=recovery.PREVIOUS if previous else HERE, timeout=10)
    assert result.returncode == 17


def no_key():
    pytest.fail("unexpected new submission")


def test_cli_automatically_recovers_dead_199_process_and_reuses_response(tmp_path, monkeypatch, capsys):
    crash(tmp_path, previous=True)
    first, = history(tmp_path)
    assert first["state"] == "dispatching"
    posts = []

    def reply(request):
        posts.append(request.content)
        assert history(tmp_path)[1]["automatic_retry_of"] == 1
        return httpx.Response(200, json=RAW)

    client_type = httpx.Client
    monkeypatch.setattr(taint, "JOURNAL", tmp_path)
    monkeypatch.setattr(taint.httpx, "Client", lambda **kw: client_type(transport=httpx.MockTransport(reply), **kw))
    monkeypatch.setattr(taint.transport, "api_key", lambda: "fixture")
    monkeypatch.setattr(sys, "argv", ["taint.py", "taint"])
    for _ in range(2):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(PACKET)))
        taint.main()
        result = json.loads(capsys.readouterr().out)
        assert (result["status"], result["attempt"], result["answer"]) == ("completed", 2, ANSWER)
        # The cached read must work even without credentials.
        monkeypatch.setattr(taint.transport, "api_key", no_key)
    old, new = history(tmp_path)
    assert old["client_request_id"] == first["client_request_id"] != new["client_request_id"]
    assert old["error"] == "interrupted_dispatch" and posts == [BODY]


def test_second_process_death_survives_repeated_restarts_without_third_post(tmp_path):
    crash(tmp_path)
    crash(tmp_path)
    for _ in range(2):
        result = recovery.submit(BODY, tmp_path, None, no_key)
        assert result["needs_review"] and result["reason"] == "repeated_interruption"
        assert result["number"] == 2
    old, replay = history(tmp_path)
    assert old["error"] == replay["error"] == "interrupted_dispatch"
    assert replay["automatic_retry_of"] == 1


def legacy_source(root, status="started", *, queue=False, digest=DIGEST):
    run = root / "taint" if queue else root
    (run / "receipts").mkdir(parents=True)
    owner_lock = run / ("requests.json" if queue else "manifest.json")
    owner_lock.write_text("{}")
    path = run / "receipts/request-taint.json"
    path.write_text(json.dumps({"request_sha256": digest, "status": status}))
    return path, owner_lock


@pytest.mark.parametrize("cached", [False, True])
def test_waits_for_active_legacy_sender_then_uses_its_final_state(tmp_path, monkeypatch, cached):
    old, owner_lock = legacy_source(tmp_path / "upstream", queue=True)
    canon = old.read_bytes()
    waiter = threading.Event()
    flock = fcntl.flock

    def watch(stream, mode):
        if stream.name == str(owner_lock) and mode == fcntl.LOCK_SH:
            waiter.set()
        return flock(stream, mode)

    monkeypatch.setattr(fcntl, "flock", watch)
    posts = []

    def reply(request):
        posts.append(request.content)
        return httpx.Response(200, json=RAW)

    spool = tmp_path / "journal"
    with httpx.Client(transport=httpx.MockTransport(reply)) as client, ThreadPoolExecutor(1) as pool:
        with owner_lock.open("rb") as writer:
            flock(writer, fcntl.LOCK_EX)
            future = pool.submit(recovery.submit, BODY, spool, client, lambda: "fixture", legacy=[old])
            assert waiter.wait(5) and not future.done() and not posts
            if cached:
                old.write_text(json.dumps({"request_sha256": DIGEST, "status": "completed", "response": RAW}))
        result = future.result(timeout=5)
    assert result["state"] == "received"
    if cached:
        assert result["number"] == 1 and not posts
    else:
        assert result["automatic_retry_of"] == 1 and posts == [BODY] and old.read_bytes() == canon


@pytest.mark.parametrize("orphan", [False, True])
def test_two_waiters_share_live_199_or_active_recovery(tmp_path, monkeypatch, orphan):
    import retry

    if orphan:
        crash(tmp_path)
    entered = threading.Event()
    waited = threading.Barrier(3)
    release = threading.Event()
    posts = []
    flock = fcntl.flock

    def watch(stream, mode):
        if entered.is_set() and mode == fcntl.LOCK_EX:
            waited.wait(timeout=5)
        return flock(stream, mode)

    def reply(request):
        posts.append(request.content)
        entered.set()
        assert release.wait(6)
        return httpx.Response(200, json=RAW)

    monkeypatch.setattr(fcntl, "flock", watch)
    with httpx.Client(transport=httpx.MockTransport(reply)) as client, ThreadPoolExecutor(3) as pool:
        sender = recovery.submit if orphan else retry.submit
        live = pool.submit(sender, BODY, tmp_path, client, lambda: "fixture")
        assert entered.wait(5)
        waiters = [pool.submit(recovery.submit, BODY, tmp_path, client, no_key) for _ in range(2)]
        waited.wait(timeout=5)
        release.set()
        assert all(w.result(timeout=5) == live.result(timeout=5) for w in waiters)
    assert posts == [BODY]
    assert len(history(tmp_path)) == (2 if orphan else 1)


@pytest.mark.parametrize("staged", [True, False])
def test_recovers_existing_reply_even_after_importing_legacy_started(tmp_path, staged):
    import retry

    old, _ = legacy_source(tmp_path / "prior")
    spool = tmp_path / "journal"
    assert retry.submit(BODY, spool, None, no_key, legacy=[old])["error"] == "legacy_started"
    other, _ = legacy_source(tmp_path / "another", queue=True)
    target = old.with_suffix(".tmp") if staged else other
    target.write_text(json.dumps({"request_sha256": DIGEST, "status": "completed", "response": RAW}))
    if not staged:
        old.with_suffix(".tmp").write_text("{")
    result = recovery.submit(BODY, spool, None, no_key, legacy=[other])
    assert json.loads(result["raw_response"]) == RAW
    assert recovery.submit(BODY, spool, None, no_key) == result


def test_different_request_is_fresh_and_read_timeout_stays_unknown(tmp_path):
    old, _ = legacy_source(tmp_path / "old", digest="f" * 64)

    def timeout(_request):
        raise httpx.ReadTimeout("read")

    spool = tmp_path / "journal"
    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        result = recovery.submit(BODY, spool, client, lambda: "fixture", legacy=[old])
    assert result["number"] == 1 and result["error"] == "ReadTimeout"
    assert recovery.submit(BODY, spool, None, no_key) == result
    assert recovery.submit(BODY, spool, None, no_key, retry_unknown=9) == result
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=RAW))) as client:
        assert recovery.submit(BODY, spool, client, lambda: "fixture", retry_unknown=1)["explicit_retry_of"] == 1


def test_retryable_transport_and_orphan_share_lifetime_budget(tmp_path):
    old, _ = legacy_source(tmp_path / "old")
    spool = tmp_path / "journal"
    clock = [100.]

    def wait(seconds):
        clock[0] += seconds

    def limited(_request):
        return httpx.Response(429, headers={"Retry-After": "5"})

    with httpx.Client(transport=httpx.MockTransport(limited)) as client:
        result = recovery.submit(BODY, spool, client, lambda: "fixture", now=lambda: clock[0],
                                 sleep=wait, legacy=[old])
    assert result["budget_exhausted"] and result["number"] == 3 and clock == [105.]
    assert history(spool)[1]["automatic_retry_of"] == 1
    assert recovery.submit(BODY, spool, None, no_key) == result


def test_real_xbridge_queue_preserves_request_identity():
    config = json.loads((recovery.PREVIOUS / "manifest.json").read_bytes())
    entry = config["selection"]["entry_key"]
    upstream = HERE.parent / "191-business-config-transfer-corpus"
    args = ["request", "--routed", str(upstream), entry]
    previous = subprocess.check_output([sys.executable, recovery.PREVIOUS / "review_taint.py", *args])
    current = subprocess.check_output([sys.executable, HERE / "taint.py", *args])
    assert current == previous
    pin = json.loads((upstream / "taint/requests.json").read_bytes())[entry]
    assert hashlib.sha256(current).hexdigest() != pin


def test_manifest_matches_frozen_dependencies_and_budget():
    config = json.loads((HERE / "manifest.json").read_bytes())
    assert config["max_attempts"] == recovery.MAX_ATTEMPTS
    assert config["budget"]["live_requests"] == 0
    for name, expected in config["sha256"].items():
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == expected, name
