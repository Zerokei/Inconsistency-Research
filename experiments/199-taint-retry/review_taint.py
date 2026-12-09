"""Build a 197 Taint request, or submit it with durable retry history."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import httpx
from retry import submit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "197-taint-authorization-evidence"))
from review import build_request, classify, routed_packets, transport


def classify_attempt(attempt, packet):
    if attempt["state"] != "received":
        details = {k: v for k, v in attempt.items() if k not in {"state", "started_at", "finished_at"}}
        status = "retry_exhausted" if attempt["state"] == "retryable" else attempt["state"]
        return {"status": status, **details}
    try:
        raw = json.loads(attempt["raw_response"])
        if not isinstance(raw["status"], str):
            raise ValueError("invalid provider status")
        if raw["status"] != "completed":
            return {"status": raw["status"]}
        answer = transport.unpack(raw)
        if not isinstance(answer, dict):
            return {"status": "invalid_answer"}
        result = classify({"status": "completed", "answer": answer}, packet)
    except (ValueError, TypeError, KeyError, AttributeError):
        return {"status": "invalid_answer"}
    if result["status"] == "invalid_answer" and isinstance(answer.get("source_lines"), list):
        supplied = {int(line.split(" ", 1)[0]) for doc in packet["documents"] for line in doc["lines"]}
        invalid = {n for n in answer["source_lines"] if type(n) is int and n not in supplied}
        if invalid:
            result["invalid_source_lines"] = sorted(invalid)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("request", "taint"))
    parser.add_argument("--routed", nargs=2, metavar=("RUN_DIR", "ENTRY_KEY"))
    parser.add_argument("--retry-unknown", type=int, metavar="ATTEMPT",
                        help="allow one possibly duplicate submission for this numbered ambiguous attempt")
    args = parser.parse_args()
    if args.retry_unknown is not None and (args.action != "taint" or args.retry_unknown < 1):
        parser.error("--retry-unknown requires taint and a positive attempt number")
    if args.routed:
        run, entry = args.routed
        packet = next((p for k, p in routed_packets(Path(run)) if k == entry), None)
        if packet is None:
            parser.error("entry is absent from this Taint queue")
    else:
        packet = json.load(sys.stdin)
    body = build_request(packet)
    if args.action == "request":
        sys.stdout.buffer.write(body)
        return
    digest = hashlib.sha256(body).hexdigest()
    legacy = [HERE.parent / "197-taint-authorization-evidence/receipts" / f"{digest}-taint.json"]
    if args.routed:
        legacy.append(Path(run) / "taint/receipts" / f"{entry}-taint.json")
    with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
        attempt = submit(body, HERE / "receipts", client, transport.api_key,
                         retry_unknown=args.retry_unknown, legacy=legacy)
    result = classify_attempt(attempt, packet)
    print(json.dumps({**result, "request_sha256": digest,
                      "attempt": attempt["number"]}, ensure_ascii=False))
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
