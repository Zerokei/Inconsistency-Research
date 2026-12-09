"""Build a Taint request or resume its review, including one orphaned submission."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import httpx

from recovery import PREVIOUS, submit
from review_taint import build_request, classify_attempt, routed_packets, transport

# A 199 sender and a 200 sender must contend for the same per-request lock.
JOURNAL = PREVIOUS / "receipts"
LEGACY_REVIEW = PREVIOUS.parent / "197-taint-authorization-evidence"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("request", "taint"))
    parser.add_argument("--routed", nargs=2, metavar=("RUN_DIR", "ENTRY_KEY"))
    parser.add_argument("--retry-unknown", type=int, metavar="ATTEMPT",
                        help="explicitly retry another ambiguous outcome for this attempt number")
    args = parser.parse_args()
    if args.retry_unknown is not None and (args.action != "taint" or args.retry_unknown < 1):
        parser.error("--retry-unknown requires taint and a positive attempt number")
    if args.routed:
        run = Path(args.routed[0])
        entry = args.routed[1]
        packet = next((p for k, p in routed_packets(run) if k == entry), None)
        if packet is None:
            parser.error("entry is absent from this Taint queue")
    else:
        packet = json.load(sys.stdin)
    body = build_request(packet)
    if args.action == "request":
        sys.stdout.buffer.write(body)
        return
    digest = hashlib.sha256(body).hexdigest()
    sources = [LEGACY_REVIEW / "receipts" / f"{digest}-taint.json"]
    if args.routed and transport.read(run / "taint/requests.json")[entry] == digest:
        sources.append(run / "taint/receipts" / f"{entry}-taint.json")
    with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
        attempt = submit(body, JOURNAL, client, transport.api_key, legacy=sources,
                         retry_unknown=args.retry_unknown)
    result = classify_attempt(attempt, packet)
    print(json.dumps({**result, "request_sha256": digest, "attempt": attempt["number"]}, ensure_ascii=False))
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
