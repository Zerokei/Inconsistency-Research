"""Check and submit the two frozen evidence-choice controls for experiment 72."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import sys

import httpx
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "argument-options-v3"
sys.path.insert(0, str(HERE.parent))
import run as benchmark
from shadow import gate


def checked_requests():
    plan = json.loads((HERE / "manifest.json").read_bytes())
    parent_bytes = (PARENT / "shadow-input.json").read_bytes()
    parent = json.loads(parent_bytes)
    [task] = parent["tasks"]
    if benchmark.sha(parent_bytes) != plan["parent_input_sha256"] or task["family"] not in gate():
        raise ValueError("Unexpected parent run or property family")
    orders = ["forward", "reverse"]
    if [r["order"] for r in plan["requests"]] != orders:
        raise ValueError("Expected one request per choice order")
    result = {}
    for row in plan["requests"]:
        order = row["order"]
        original = (PARENT / "requests" / f"{order}.json").read_bytes()
        baseline = benchmark.make_request(task, order)
        if original != benchmark.serialize(baseline) or benchmark.sha(original) != row["previous_sha256"]:
            raise ValueError(f"Changed baseline for {order}")
        [line_question] = [q for q in baseline["questions"] if q["name"] == "line"]
        keep = plan["line_choices_forward"]
        if keep != ["L12", "L13", "无可引行"] or len(line_question["choices"]) != 12:
            raise ValueError("Unexpected evidence choices")
        line_question["choices"] = [c for c in line_question["choices"] if c["value"] in keep]
        payload = (HERE / "requests" / f"{order}.json").read_bytes()
        if payload != benchmark.serialize(baseline) or benchmark.sha(payload) != row["sha256"]:
            raise ValueError(f"Request differs outside the intended evidence choices for {order}")
        result[order] = payload
    return result


def submit(requests, *, response_dir=None, expected_answers=2):
    key = os.getenv("OPENAI_API_KEY") or dotenv_values(benchmark.ROOT / ".env", interpolate=False).get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("Missing OPENAI_API_KEY")
    out = HERE / "responses" if response_dir is None else response_dir
    out.mkdir(exist_ok=True)
    with (out / ".run.lock").open("a") as lock, httpx.Client(timeout=40, follow_redirects=False) as client:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for order, payload in requests.items():
            path = out / f"{order}.json"
            digest = benchmark.sha(payload)
            if path.exists():
                saved = json.loads(path.read_bytes())
                if saved["request_sha256"] != digest:
                    raise ValueError("Attempt hash mismatch")
                if saved["state"] == "received" and "body" in saved:
                    continue
                if saved["state"] != "not_connected":
                    raise SystemExit(f"Unresolved prior attempt for {order}")
            record = {"request_sha256": digest, "state": "sending"}
            benchmark.write_json(path, record)
            try:
                response = client.post(benchmark.ENDPOINT, content=payload, headers={
                    "Content-Type": "application/json", "Authorization": f"Bearer {key}",
                })
            except (httpx.ConnectError, httpx.ConnectTimeout):
                benchmark.write_json(path, {**record, "state": "not_connected"})
                raise SystemExit("No service connection before delivery")
            except httpx.RequestError as error:
                benchmark.write_json(path, {**record, "state": "delivery_unknown"})
                raise SystemExit(f"Delivery uncertain: {type(error).__name__}")
            if not response.is_success:
                benchmark.write_json(path, {**record, "state": f"http_{response.status_code}"})
                raise SystemExit(f"Decision service returned HTTP {response.status_code}")
            body = response.json()
            benchmark.write_json(path, {**record, "state": "received", "body": body})
            if body.get("model") != benchmark.MODEL or len(body.get("answers", [])) != expected_answers:
                raise SystemExit("Unexpected service response")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "run"))
    args = parser.parse_args()
    requests = checked_requests()
    if args.mode == "run":
        submit(requests)
    else:
        print("Both controls differ from their baseline only in the nine removed evidence choices.")
