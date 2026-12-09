"""Resume a Taint submission under the original sender's lock."""
import fcntl
import hashlib
import json
import sys
import time
import uuid
from contextlib import ExitStack
from pathlib import Path

PREVIOUS = Path(__file__).resolve().parent.parent / "199-taint-retry"
sys.path.insert(0, str(PREVIOUS))
from retry import MAX_ATTEMPTS, dispatch, legacy_attempts, save

ORPHAN_ERRORS = {"interrupted_dispatch", "legacy_started"}


def legacy_snapshot(source, digest):
    attempts = legacy_attempts([source], digest)
    if attempts and attempts[-1].get("error") == "legacy_started":
        # The legacy writer can die between writing the final JSON and renaming it.
        staged = source.with_suffix(".tmp")
        if staged.is_file():
            try:
                receipt = json.loads(staged.read_bytes())
            except ValueError:
                return attempts
            if (isinstance(receipt, dict) and receipt.get("request_sha256") == digest
                    and isinstance(receipt.get("response"), dict)):
                attempts[-1].update(state="received", raw_response=json.dumps(receipt["response"]),
                                    recovered_from=str(staged))
                attempts[-1].pop("error")
    return attempts


def sync_legacy(record, sources, locks):
    attempts = record["attempts"]
    changed = False
    by_source = {Path(a["legacy_source"]).resolve(): a for a in attempts if "legacy_source" in a}
    sources = {Path(s).resolve() for s in sources}
    # Also recheck receipts imported by 199 when resuming via stdin.
    sources.update(p for p in by_source if not p.name.endswith(".dns.json"))
    owner_locks = set()
    for source in sources:
        run = source.parent.parent
        owner_locks.add(run / ("requests.json" if run.name == "taint" else "manifest.json"))
    for path in sorted(owner_locks):
        stream = locks.enter_context(path.open("rb"))
        fcntl.flock(stream, fcntl.LOCK_SH)
    for source in sorted(sources):
        for observed in legacy_snapshot(source, record["request_sha256"]):
            path = Path(observed["legacy_source"]).resolve()
            if path in by_source:
                attempt = by_source[path]
                if attempt["state"] == observed["state"] and attempt.get("error") == observed.get("error"):
                    continue
                attempt.pop("error", None)
                attempt.update(observed, number=attempt["number"])
            else:
                observed["number"] = len(attempts) + 1
                attempts.append(observed)
                by_source[path] = observed
            changed = True
    return changed


def submit(body, directory, client, get_key, *, retry_unknown=None, legacy=(), now=time.time, sleep=time.sleep):
    digest = hashlib.sha256(body).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{digest}-taint.json"
    with ExitStack() as locks:
        lock = locks.enter_context((directory / f"{digest}.lock").open("a"))
        fcntl.flock(lock, fcntl.LOCK_EX)
        record = json.loads(path.read_bytes()) if path.exists() else dict(request_sha256=digest, attempts=[])
        if record["request_sha256"] != digest:
            raise ValueError("receipt does not match the request")
        attempts = record["attempts"]
        for attempt in attempts:
            if attempt["state"] == "received":
                return attempt
            if attempt["state"] == "dispatching":
                attempt.update(state="unknown", error="interrupted_dispatch", observed_at=now())
                save(path, record)
        if not attempts or attempts[-1]["state"] in {"unknown", "retryable"}:
            if sync_legacy(record, legacy, locks):
                save(path, record)
            for attempt in attempts:
                if attempt["state"] == "received":
                    return attempt

        while True:
            link = {}
            if attempts:
                last = attempts[-1]
                if last["state"] not in {"unknown", "retryable"}:
                    return last
                if last["state"] == "unknown":
                    if retry_unknown == last["number"]:
                        link["explicit_retry_of"] = last["number"]
                    elif retry_unknown is None and last.get("error") in ORPHAN_ERRORS:
                        if (any("automatic_retry_of" in a or "explicit_retry_of" in a for a in attempts)
                                or any(a["state"] == "unknown" for a in attempts[:-1])):
                            return {**last, "needs_review": True, "reason": "repeated_interruption"}
                        link["automatic_retry_of"] = last["number"]
                if len(attempts) >= MAX_ATTEMPTS:
                    return {**last, "budget_exhausted": True}
                if last["state"] == "unknown" and not link:
                    return last
                if last["state"] == "retryable":
                    remaining = last["retry_at"] - now()
                    if remaining > 0:
                        sleep(min(60, remaining))
                        continue
            elif retry_unknown is not None:
                raise ValueError("no ambiguous attempt exists for this request")

            token = get_key()
            if not token:
                raise ValueError("missing Taint credential")
            attempt = dict(number=len(attempts) + 1, state="dispatching", started_at=now(),
                           client_request_id=str(uuid.uuid4()), **link)
            attempts.append(attempt)
            save(path, record)
            headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json",
                       "X-Client-Request-Id": attempt["client_request_id"]}
            outcome = dispatch(client, body, headers, attempt["number"], now)
            attempt.update(outcome, finished_at=now())
            save(path, record)
            retry_unknown = None
