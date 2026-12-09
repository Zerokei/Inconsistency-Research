"""Persist one submission history per exact request body."""
import fcntl
import hashlib
import json
import math
import os
from email.utils import parsedate_to_datetime
import random
import tempfile
import time
import uuid

import httpx

ENDPOINT = "https://api.openai.com/v1/responses"
MAX_ATTEMPTS = 3


def save(path, record):
    # The rename and the directory entry must survive restart before dispatch.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        tmp = stream.name
        try:
            json.dump(record, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def retry_delay(header, attempt, now):
    delay = (2 ** (attempt - 1)) + random.random()
    if header:
        try:
            seconds = float(header)
        except ValueError:
            try:
                seconds = parsedate_to_datetime(header).timestamp() - now
            except (TypeError, ValueError, OverflowError, OSError):
                return delay
        if math.isfinite(seconds):
            return max(delay, seconds)
    return delay


def dispatch(client, body, headers, attempt, now):
    try:
        response = client.post(ENDPOINT, content=body, headers=headers)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as exc:
        timestamp = now()
        return dict(state="retryable", error=type(exc).__name__,
                    retry_at=timestamp + retry_delay(None, attempt, timestamp))
    except httpx.RequestError as exc:
        # Once bytes may have left the client, another POST can start a second review.
        return dict(state="unknown", error=type(exc).__name__)

    status = response.status_code
    meta = dict(http_status=status, provider_request_id=response.headers.get("x-request-id"))
    if 200 <= status < 300:
        return dict(state="received", raw_response=response.text, **meta)
    if status == 429:
        try:
            error = response.json()["error"]
            quota = error.get("code") == "insufficient_quota" or error.get("type") == "insufficient_quota"
        except (ValueError, KeyError, TypeError, AttributeError):
            quota = False
        if not quota:
            timestamp = now()
            return dict(state="retryable", retry_at=timestamp + retry_delay(
                response.headers.get("retry-after"), attempt, timestamp), **meta)
        return dict(state="http_error", error="insufficient_quota", **meta)
    return dict(state="unknown" if status == 408 or status >= 500 else "http_error", **meta)


def legacy_attempts(sources, digest):
    """Honor a matching historical receipt, including any archived pre-dispatch DNS failure."""
    for source in sources:
        if not source.is_file():
            continue
        receipt = json.loads(source.read_bytes())
        if receipt["request_sha256"] != digest:
            continue
        attempts = []
        dns = source.with_suffix(".dns.json")
        if dns.is_file():
            prior = json.loads(dns.read_bytes())
            if prior["request_sha256"] != digest or prior["status"] != "dns_failure":
                raise ValueError("inconsistent archived DNS receipt")
            attempts.append(dict(number=1, state="retryable", error="dns_failure", legacy_source=str(dns)))
        last = dict(number=len(attempts) + 1, legacy_source=str(source))
        status = receipt["status"]
        if "response" in receipt:
            last.update(state="received", raw_response=json.dumps(receipt["response"], ensure_ascii=False))
        elif status == "dns_failure":
            last.update(state="retryable", error=status, retry_at=0)
        elif status in ("started", "unknown"):
            last.update(state="unknown", error="legacy_" + status)
        else:
            last.update(state="legacy_failure", error=status)
        return [*attempts, last]
    return []


def submit(body, directory, client, get_key, *, retry_unknown=None, legacy=(), now=time.time, sleep=time.sleep):
    """Return the last transport outcome; never submit again to recover a saved response."""
    digest = hashlib.sha256(body).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{digest}-taint.json"
    with (directory / f"{digest}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists():
            record = json.loads(path.read_bytes())
        else:
            record = dict(request_sha256=digest, attempts=legacy_attempts(legacy, digest))
            if record["attempts"]:
                save(path, record)
        if record["request_sha256"] != digest:
            raise ValueError("receipt does not match the request")
        attempts = record["attempts"]
        while True:
            if attempts:
                last = attempts[-1]
                if last["state"] == "dispatching":
                    last.update(state="unknown", error="interrupted_dispatch", observed_at=now())
                    save(path, record)
                if last["state"] not in {"retryable", "unknown"}:
                    return last
                if len(attempts) >= MAX_ATTEMPTS:
                    return {**last, "budget_exhausted": True}
                if last["state"] == "unknown" and retry_unknown != len(attempts):
                    return last
                if last["state"] == "retryable":
                    remaining = last["retry_at"] - now()
                    if remaining > 0:
                        sleep(min(60, remaining))
                        continue
            elif retry_unknown is not None:
                raise ValueError("no ambiguous attempt exists for this request")

            # Credential lookup can fail locally without consuming an attempt.
            token = get_key()
            if not token:
                raise ValueError("missing Taint credential")
            attempt = dict(number=len(attempts) + 1, client_request_id=str(uuid.uuid4()),
                           started_at=now(), state="dispatching")
            if attempts and attempts[-1]["state"] == "unknown":
                attempt["explicit_retry_of"] = retry_unknown
            attempts.append(attempt)
            save(path, record)
            headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json",
                       "X-Client-Request-Id": attempt["client_request_id"]}
            outcome = dispatch(client, body, headers, attempt["number"], now)
            attempt.update(outcome, finished_at=now())
            save(path, record)
            retry_unknown = None
