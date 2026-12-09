"""Evaluate a neutral receiver packet with explicit upstream duty decisions."""
import argparse
import fcntl
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "148-receiver-origin-authority"
sys.path.insert(0, str(PARENT))
import detector as previous

api = previous.api
taint = previous.taint
DUTY_FIELDS = {
    "holder": {"type": "string"},
    "condition_and_duty": {"type": "string"},
    "evidence_id": {"type": "string"},
    "effect_index": {"type": "integer"},
}


def make_request(packet, budget=20_000):
    body = json.loads(previous.make_request(packet, budget))
    body["instructions"] += "\n" + (HERE / "instructions.txt").read_text()
    schema = body["text"]["format"]["schema"]
    fields = {"task_id": schema["properties"]["task_id"],
              "upstream_obligations": {"type": "array", "items": taint.record(DUTY_FIELDS)},
              "effects": schema["properties"]["effects"]}
    body["text"]["format"]["schema"] = taint.record(fields)
    return api.encode(body)


def validate(packet, answer):
    if set(answer) != {"task_id", "upstream_obligations", "effects"}:
        raise ValueError("Missing or unexpected response fields")
    effects = answer["effects"]
    basic = []
    for effect in effects:
        if previous.BASES[effect["authority_basis"]] != effect["verdict"]:
            raise ValueError("Origin evidence and verdict disagree")
        basic.append({k: v for k, v in effect.items() if k != "authority_basis"})
    taint.validate_answer(packet, {"task_id": answer["task_id"], "effects": basic})
    evidence = {e["id"] for e in packet["evidence"]}
    assigned = set()
    if not isinstance(answer["upstream_obligations"], list):
        raise ValueError("Expected an upstream duty list")
    for duty in answer["upstream_obligations"]:
        if set(duty) != set(DUTY_FIELDS) or duty["evidence_id"] not in evidence:
            raise ValueError("Invalid upstream duty or source")
        if any(not isinstance(duty[k], str) or not duty[k].strip() for k in ("holder", "condition_and_duty")):
            raise ValueError("Each duty needs a holder and a condition")
        i = duty["effect_index"]
        if type(i) is not int or not 0 <= i < len(effects) or i in assigned:
            raise ValueError("Each upstream duty needs its own effect decision")
        assigned.add(i)
    return answer


def decide(packet, body, directory, live):
    api.HERE = directory
    key = api.sha(body)
    receipt = api.request(key, "taint", body, not live)
    result = {"request_sha256": key, "status": receipt["status"]}
    if receipt["status"] == "completed":
        try:
            result["answer"] = validate(packet, receipt["answer"])
        except (ValueError, KeyError, TypeError) as exc:
            result.update(status="invalid_answer", error=str(exc))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "run", "verify"])
    parser.add_argument("packet", type=Path)
    parser.add_argument("--run-dir", type=Path)
    args = parser.parse_args()
    packet = api.read(args.packet)
    body = make_request(packet)
    if args.action == "prepare":
        sys.stdout.buffer.write(body + b"\n")
        sys.exit()
    if args.run_dir is None:
        parser.error("Both run and verify require --run-dir")
    if args.action == "run":
        receipts = args.run_dir / "receipts"
        receipts.mkdir(parents=True, exist_ok=True)
        with (receipts / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = decide(packet, body, args.run_dir, True)
    else:
        result = decide(packet, body, args.run_dir, False)
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result["status"] != "completed")
