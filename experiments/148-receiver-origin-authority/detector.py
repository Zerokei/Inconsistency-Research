"""Review one neutral receiver packet under the origin-authorization definition."""
import argparse
import fcntl
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "116-cross-contract-source-authorization"))
import taint

api = taint.transport
BASES = {
    "designated_component": "confirmed",
    "authorized_set": "confirmed",
    "operation_credential": "confirmed",
    "independent_operation": "excluded",
    "no_source_gap": "excluded",
    "undetermined": "unresolved",
}


def make_request(task, max_output_tokens=20_000):
    body = json.loads(taint.make_request(task))
    original = (ROOT / "misc/planning/cross-contract-public-substep-v2.prompt.txt").read_text()
    if not body["instructions"].startswith(original):
        raise ValueError("Unexpected parent instructions")
    body["instructions"] = (HERE / "prompt.txt").read_text() + body["instructions"][len(original):]
    item = body["text"]["format"]["schema"]["properties"]["effects"]["items"]
    item["properties"]["authority_basis"] = {"type": "string", "enum": list(BASES)}
    item["required"].append("authority_basis")
    body["max_output_tokens"] = max_output_tokens
    return api.encode(body)


def decide(task, body, directory, live):
    api.HERE = directory
    digest = api.sha(body)
    receipt = api.request(digest, "taint", body, not live)
    if receipt["status"] != "completed":
        return {"status": receipt["status"], "request_sha256": digest}
    try:
        answer = receipt["answer"]
        basic_effects = []
        for effect in answer["effects"]:
            if BASES[effect["authority_basis"]] != effect["verdict"]:
                raise ValueError("Origin evidence and verdict disagree")
            basic_effects.append({k: v for k, v in effect.items() if k != "authority_basis"})
        taint.validate_answer(task, {**answer, "effects": basic_effects})
    except (KeyError, TypeError, ValueError) as error:
        return {"status": "invalid_answer", "request_sha256": digest, "reason": str(error)}
    return {"status": "completed", "request_sha256": digest, "answer": answer}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "verify"))
    parser.add_argument("packet", type=Path)
    parser.add_argument("--run-dir", type=Path)
    args = parser.parse_args()
    task = api.read(args.packet)
    body = make_request(task)
    if args.action == "prepare":
        sys.stdout.buffer.write(body + b"\n")
        return
    if args.run_dir is None:
        parser.error("run and verify require --run-dir")
    if args.action == "run":
        receipts = args.run_dir / "receipts"
        receipts.mkdir(parents=True, exist_ok=True)
        with (receipts / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = decide(task, body, args.run_dir, True)
    else:
        result = decide(task, body, args.run_dir, False)
    print(json.dumps(result, ensure_ascii=False))
    return int(result["status"] != "completed")


if __name__ == "__main__":
    sys.exit(main())
