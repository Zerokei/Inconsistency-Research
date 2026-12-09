"""Replay one frozen Perplexity Decisions comparison through OpenRouter."""

import argparse
from collections import Counter
import fcntl
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import time

import httpx
from dotenv import dotenv_values


HERE = Path(__file__).resolve().parent
ENDPOINT = "https://openrouter.ai/api/alpha/decisions"
MODEL = "perplexity/pplx-decider-v1.3:free"
KEY_NAME = "OPENROUTER_DECISION_MODEL_API_KEY"
FORWARD = {"concern", "insufficient"}
OPTIONS = FORWARD | {"compliant", "out_of_scope"}


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return sha256(raw).hexdigest()


def source_span(span):
    return {key: span[key] for key in ("path", "startLine", "endLine")}


def request(packet, questions):
    state = {
        "entry": {
            "receiver": packet["receiver"],
            "signature": packet["signature"],
            **source_span(packet["entry"]),
        },
        "production_calls": [
            {
                "caller": edge["caller"],
                "signature": edge["signature"],
                "mechanism": edge["mechanism"],
                "resolution": edge["resolution"],
                "site": source_span(edge["site"]),
            }
            for edge in packet["edges"]
        ],
        "context_incomplete": packet["coverage"]["incomplete"],
        "source_fragments": [
            {**source_span(part), "source": part["source"]}
            for part in packet["evidence"]
        ],
    }
    return {"model": MODEL, "state": state, "questions": questions}


def prepare(manifest, questions, retained, baseline):
    packets = {}
    for item in manifest["items"]:
        directory = retained if item["retained_117"] else baseline
        task_id = item["task_id"]
        raw = (directory / f"{task_id}.json").read_bytes()
        if digest(raw) != item["packet_sha256"]:
            raise ValueError(f"Packet hash differs for {task_id}")
        packet = json.loads(raw)
        if packet["id"] != task_id:
            raise ValueError(f"Packet identity differs for {task_id}")
        packets[task_id] = request(packet, questions)
    return packets


def validated_answer(body, version):
    answer = body["answers"]["route"]
    probabilities = answer["probabilities"]
    usage = body["usage"]
    if (
        body["model"] != version
        or answer["type"] != "choice"
        or set(probabilities) != OPTIONS
        or any(type(p) not in (int, float) or not 0 <= p <= 1 for p in probabilities.values())
        or not math.isclose(sum(probabilities.values()), 1.0, abs_tol=0.001)
        or answer["choice"] not in OPTIONS
        or probabilities[answer["choice"]] != max(probabilities.values())
        or any(type(usage[key]) not in (int, float) or not math.isfinite(usage[key])
               or usage[key] < 0 for key in ("input_tokens", "output_tokens", "cost"))
    ):
        raise ValueError("Decision differs from the pinned version or response schema")
    return answer


def record(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(encoded(value))
    temporary.replace(path)


def require_inputs(manifest, questions, packets, raw):
    item_ids = [item["task_id"] for item in manifest["items"]]
    if (
        manifest["endpoint"] != ENDPOINT
        or manifest["model"] != MODEL
        or manifest["budget"]["requests"] != 8
        or len(item_ids) != 8
        or len(set(item_ids)) != 8
        or not all(re.fullmatch(r"xcc116-[0-9a-f]{24}", item_id) for item_id in item_ids)
        or set(packets) != set(item_ids)
        or digest(raw) != manifest["requests_sha256"]
        or set(questions["route"]["criteria"]) != OPTIONS
    ):
        raise ValueError("Requests do not match the frozen cohort")
    for packet in packets.values():
        if set(packet) != {"model", "state", "questions"} or packet["model"] != MODEL or packet["questions"] != questions:
            raise ValueError("Request contains unexpected fields, model or question")


def submit(client, manifest, packets, dest, key):
    for item in manifest["items"]:
        task_id = item["task_id"]
        raw = encoded(packets[task_id])
        req_hash = digest(raw)
        path = dest / f"{task_id}.json"
        if path.exists():
            previous = read(path)
            if previous.get("status") != "answered" or previous.get("request_sha256") != req_hash:
                raise SystemExit(f"Prior unsuccessful or uncertain dispatch at {task_id}")
            validated_answer(previous["response"], manifest["response_version"])
            continue
        receipt = {"task_id": task_id, "request_sha256": req_hash, "status": "dispatch_started"}
        with path.open("xb") as stream:
            stream.write(encoded(receipt))
        started = time.monotonic()
        try:
            response = client.post(
                ENDPOINT, content=raw,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            )
        except httpx.TransportError as exc:
            receipt.update(status="transport_failure", error=type(exc).__name__)
            record(path, receipt)
            raise SystemExit(f"Decisions transport stopped at {task_id}: {type(exc).__name__}") from None
        receipt.update(http_status=response.status_code, elapsed_seconds=round(time.monotonic() - started, 3))
        if response.status_code != 200:
            receipt["status"] = "service_failure"
            record(path, receipt)
            raise SystemExit(f"Decisions service stopped at {task_id}: HTTP {response.status_code}")
        try:
            body = response.json()
            validated_answer(body, manifest["response_version"])
        except (KeyError, TypeError, ValueError) as exc:
            receipt.update(status="invalid_answer", error=type(exc).__name__)
            record(path, receipt)
            raise SystemExit(f"Invalid Decisions answer at {task_id}: {type(exc).__name__}") from None
        receipt.update(status="answered", response=body)
        record(path, receipt)
        print(f"{task_id} {body['answers']['route']['choice']}", flush=True)


def score(manifest, packets, dest):
    rows, usage, dispositions = [], Counter(), Counter()
    for item in manifest["items"]:
        task_id = item["task_id"]
        path = dest / f"{task_id}.json"
        packet = packets[task_id]
        row = {
            **item,
            "request_sha256": digest(encoded(packet)),
            "context_incomplete": packet["state"]["context_incomplete"],
            "status": "not_attempted",
            "forward": True,
        }
        if path.exists():
            receipt = read(path)
            if receipt["request_sha256"] != row["request_sha256"]:
                raise ValueError(f"Receipt request hash differs for {task_id}")
            row["status"] = receipt["status"]
            row.update({key: receipt[key] for key in ("http_status", "elapsed_seconds", "error") if key in receipt})
            if row["status"] == "answered":
                body = receipt["response"]
                answer = validated_answer(body, manifest["response_version"])
                choice = answer["choice"]
                row.update(choice=choice, probabilities=answer["probabilities"], forward=choice in FORWARD)
                for key in ("input_tokens", "output_tokens", "cost"):
                    usage[key] += body["usage"][key]
        dispositions[row["status"]] += 1
        rows.append(row)
    return {"status": dict(dispositions), "usage": dict(usage), "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    build = subcommands.add_parser("prepare")
    build.add_argument("--retained", type=Path, required=True)
    build.add_argument("--baseline", type=Path, required=True)
    subcommands.add_parser("run")
    subcommands.add_parser("score")
    args = parser.parse_args()

    manifest = read(HERE / "decider-manifest.json")
    questions = read(HERE / "decider-questions.json")
    requests_path = HERE / "decider-requests.json"
    if args.command == "prepare":
        packets = prepare(manifest, questions, args.retained, args.baseline)
        raw = encoded(packets)
        require_inputs(manifest, questions, packets, raw)
        if requests_path.is_file():
            if requests_path.read_bytes() != raw:
                raise ValueError("Existing request fixture differs")
        else:
            with requests_path.open("xb") as stream:
                stream.write(raw)
        return

    raw = requests_path.read_bytes()
    packets = json.loads(raw)
    require_inputs(manifest, questions, packets, raw)
    dest = HERE / "decider-receipts"
    if args.command == "score":
        print(encoded(score(manifest, packets, dest)).decode(), end="")
        return

    key = os.getenv(KEY_NAME) or dotenv_values(HERE.parents[1] / ".env", interpolate=False).get(KEY_NAME)
    if not key:
        raise SystemExit("No OpenRouter Decisions credential")
    dest.mkdir(exist_ok=True)
    with (dest / ".lock").open("a") as lock, httpx.Client(timeout=60, follow_redirects=False) as client:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        submit(client, manifest, packets, dest, key)


if __name__ == "__main__":
    main()
